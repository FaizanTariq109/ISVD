"""Prepare a separate, deterministic PrimeVul evaluation cohort and score frozen classifiers."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import Event

import numpy as np
import torch
from torch_geometric.loader import DataLoader

from evaluation.run import metrics
from isvd.joern_graph import JoernExtractor
from isvd.model import Predictor
from isvd.source import InputError, validate
from training.data import (ROOT, cache_graph, digest, graph_path, load_records, read_graph,
                           shape, shingle_set, tokens, write_json)


DATA_HASH = "c9dcab5ee897da36eccf0dbb3b510de2dab66a7dec681af29a7a28c8a53331c4"
PROTOCOL = "primevul-c-project-disjoint-v1"
LIMIT = 1536


def normalized(text):
    return [shape(token) for token in tokens(text)]


def copy_candidates(rows):
    exact, buckets, shingles = set(), defaultdict(list), []
    for row in rows:
        code = normalized(row.code)
        exact.add(digest("\x1f".join(code)))
        signature = shingle_set(code)
        if len(signature) < 10:
            continue
        index = len(shingles)
        shingles.append(signature)
        for anchor in sorted(signature)[:8]:
            if len(buckets[anchor]) < 48:
                buckets[anchor].append(index)
    return exact, buckets, shingles


def close_copy(code, buckets, references):
    signature = shingle_set(code)
    if len(signature) < 10:
        return False
    candidates = {index for anchor in sorted(signature)[:8] for index in buckets.get(anchor, ())}
    for index in candidates:
        ref = references[index]
        if min(len(ref), len(signature)) >= .88 * max(len(ref), len(signature)):
            overlap = len(ref & signature)
            if overlap >= .88 * (len(ref) + len(signature) - overlap):
                return True
    return False


def prepare(folder):
    test = folder / "test.jsonl"
    if sha256(test.read_bytes()).hexdigest() != DATA_HASH:
        raise ValueError("PrimeVul test SHA-256 mismatch")
    devign, _, _ = load_records(ROOT / "data")
    commits = {row.commit for row in devign}
    exact, buckets, fingerprints = copy_candidates(devign)
    counts = Counter()
    unique = defaultdict(list)
    with test.open(encoding="utf-8") as records:
        for raw in records:
            row = json.loads(raw)
            counts["raw"] += 1
            filename, project = row.get("file_name"), row.get("project")
            code, key, label = row.get("func"), row.get("idx"), row.get("target")
            if not isinstance(project, str) or not isinstance(code, str) or type(key) is not int or label not in (0, 1):
                counts["malformed"] += 1
                continue
            if not isinstance(filename, str) or not filename.lower().endswith(".c"):
                counts["outside_c_file_scope"] += 1
                continue
            if ({"ffmpeg", "qemu"} & set(re.split(r"[^a-z0-9]+", project.lower()))
                    or row.get("commit_id") in commits):
                counts["devign_project_or_commit"] += 1
                continue
            try:
                source = validate(code.encode())
            except InputError:
                counts["unsupported_c"] += 1
                continue
            shape_tokens = normalized(source.text)
            fingerprint = digest("\x1f".join(shape_tokens))
            if fingerprint in exact or close_copy(shape_tokens, buckets, fingerprints):
                counts["devign_clone"] += 1
                continue
            unique[fingerprint].append((key, label, project, source.text))
    eligible = []
    for variants in unique.values():
        if len({variant[1] for variant in variants}) != 1:
            counts["conflicting_normalized_clone"] += len(variants)
            continue
        eligible.append(min(variants))
        counts["duplicate_normalized_clone"] += len(variants) - 1
    by_order = sorted(eligible, key=lambda row: (digest(f"{PROTOCOL}:{row[0]}"), row[0]))
    selection = by_order[:LIMIT]
    cache = folder / "graphs"
    cache.mkdir(exist_ok=True)
    engine = JoernExtractor(ROOT, timeout=95)
    if not engine.ready():
        raise ValueError("Joern runtime is unavailable")
    included = []
    pending = [row for row in selection if not graph_path(cache, row[0]).exists()]
    for start in range(0, len(pending), 64):
        batch = pending[start:start + 64]
        graphs = engine.batch({str(key): code for key, _, _, code in batch}, Event())
        for key, _, _, _ in batch:
            cache_graph(graph_path(cache, key), graphs.get(str(key)))
        print(f"Independent graph cache {start + len(batch)}/{len(pending)}", flush=True)
    for key, label, project, _ in selection:
        if read_graph(graph_path(cache, key)) is not None:
            included.append({"id": key, "target": label, "project": project})
        else:
            counts["unsupported_graph"] += 1
    cohort = {"protocol": PROTOCOL, "source_sha256": DATA_HASH, "schema": engine.schema,
              "eligible": len(eligible), "attempted": len(selection), "counts": counts, "rows": included}
    write_json(folder / "cohort.json", cohort)
    print(json.dumps({"counts": counts, "eligible": len(eligible), "attempted": len(selection),
                      "supported": len(included)}, indent=2), flush=True)


def evaluate(folder, checkpoint, output):
    torch.set_num_threads(4)
    cohort_file = folder / "cohort.json"
    cohort = json.loads(cohort_file.read_text(encoding="utf-8"))
    model = Predictor(checkpoint, cohort["schema"])
    data = [model.features.encode(read_graph(graph_path(folder / "graphs", row["id"])))
            for row in cohort["rows"]]
    with torch.inference_mode():
        scores = np.asarray([score for batch in DataLoader(data, batch_size=24)
                             for score in model.model(batch).sigmoid().tolist()])
    targets = np.asarray([row["target"] for row in cohort["rows"]])
    result = {key: value for key, value in cohort.items() if key != "rows"}
    result.update({"model_version": model.version, "weights_sha256": model.digest, "threshold": model.threshold,
                   "cohort_sha256": sha256(cohort_file.read_bytes()).hexdigest(),
                   "project_count": len({row["project"] for row in cohort["rows"]}),
                   "ggnn": metrics(targets, scores >= model.threshold, scores)})
    write_json(output, result)
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "evaluate"))
    parser.add_argument("--folder", type=Path, default=ROOT / "data" / "primevul")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.folder)
    elif args.checkpoint and args.output:
        evaluate(args.folder, args.checkpoint, args.output)
    else:
        parser.error("Evaluation requires an explicitly frozen checkpoint and output path.")


if __name__ == "__main__":
    main()
