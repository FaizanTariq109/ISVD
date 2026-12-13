"""Freeze and evaluate a project-disjoint complement to the earlier PrimeVul cohort."""

import argparse
from collections import Counter, defaultdict
from hashlib import file_digest
import json
from pathlib import Path
import re
from threading import Event
from types import SimpleNamespace

import numpy as np
from sklearn.metrics import precision_recall_curve
import torch

from evaluation.independent import DATA_HASH, close_copy, copy_candidates, normalized
from evaluation.run import metrics, plt
from isvd.contracts import ContractAnalyzer
from isvd.hybrid import decide
from isvd.joern_graph import JoernExtractor
from isvd.model import Predictor
from isvd.source import InputError, validate
from isvd.static_analysis import configured_tools
from training.data import ROOT, digest, load_records, write_json

PROTOCOL = {"project": "primevul-project-complement-v1", "commit": "primevul-commit-complement-v1"}
LIMIT = 384


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def rows_from(folder):
    data = folder / "test.jsonl"
    if checksum(data) != DATA_HASH:
        raise ValueError("PrimeVul source checksum mismatch.")
    with data.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def project_slug(value):
    return re.sub(r"[^a-z0-9/_-]", "", value.lower().strip().removesuffix(".git"))


def reserve(folder, stratum):
    past = folder / "cohort.json"
    previous = json.loads(past.read_text(encoding="utf-8"))
    ids = {row["id"] for row in previous["rows"]}
    rows = rows_from(folder)
    prior = [row for row in rows if row["idx"] in ids]
    excluded_projects = {project_slug(row["project"]) for row in prior}
    excluded_commits = {row["commit_id"] for row in prior}
    if stratum == "commit":
        first = json.loads((folder / "hybrid-reserved.json").read_text(encoding="utf-8"))
        reserved = {row["id"] for row in first["rows"]}
        supplement = [row for row in rows if row["idx"] in reserved]
        excluded_commits.update(row["commit_id"] for row in supplement)
        prior.extend(supplement)
    development, _, _ = load_records(ROOT / "data")
    excluded_commits.update(row.commit for row in development)
    references = development + [SimpleNamespace(code=row["func"]) for row in prior]
    exact, buckets, fingerprints = copy_candidates(references)
    counts = Counter()
    groups = defaultdict(list)
    for row in rows:
        counts["raw"] += 1
        if row["target"] not in (0, 1) or not str(row.get("file_name", "")).lower().endswith(".c"):
            counts["language_or_label"] += 1
            continue
        project = project_slug(row["project"])
        if ((stratum == "project" and project in excluded_projects) or row["commit_id"] in excluded_commits
                or {"ffmpeg", "qemu"} & set(re.split(r"[^a-z0-9]+", project))):
            counts["prior_project_or_commit"] += 1
            continue
        try:
            validated = validate(row["func"].encode())
        except InputError:
            counts["function_scope"] += 1
            continue
        shape = normalized(validated.text)
        fingerprint = digest("\x1f".join(shape))
        if fingerprint in exact or close_copy(shape, buckets, fingerprints):
            counts["training_or_prior_clone"] += 1
            continue
        groups[fingerprint].append((row["idx"], row["target"], project))

    candidates = []
    for group in groups.values():
        if len({row[1] for row in group}) != 1:
            counts["conflicting_labels"] += len(group)
            continue
        candidates.append(min(group))
        counts["internal_exact_clones"] += len(group) - 1
    protocol = PROTOCOL[stratum]
    selection = sorted(candidates, key=lambda row: digest(f"{protocol}:{row[0]}"))[:LIMIT]
    artifact = {"protocol": protocol, "source_sha256": DATA_HASH, "prior_cohort_sha256": checksum(past),
                "counts": dict(counts), "eligible": len(candidates),
                "rows": [{"id": key, "label": label, "project": project} for key, label, project in selection]}
    target = folder / ("hybrid-reserved.json" if stratum == "project" else "hybrid-commit-reserved.json")
    write_json(target, artifact)
    print(json.dumps({"protocol": protocol, "eligibility": len(candidates), "reserved": len(selection),
                      "projects": len({row[2] for row in selection}), "sha256": checksum(target),
                      "exclusions": counts}, indent=2), flush=True)


def evaluate(folder, checkpoint, output, stratum):
    torch.set_num_threads(4)
    manifest = folder / ("hybrid-reserved.json" if stratum == "project" else "hybrid-commit-reserved.json")
    selection = json.loads(manifest.read_text(encoding="utf-8"))
    if (selection["protocol"] != PROTOCOL[stratum] or selection["source_sha256"] != DATA_HASH
            or checksum(folder / "cohort.json") != selection["prior_cohort_sha256"]):
        raise ValueError("The frozen selection does not match its inputs.")
    data = {row["idx"]: row for row in rows_from(folder)}
    engine = JoernExtractor(ROOT, timeout=100, dependencies=True)
    model = Predictor(checkpoint, engine.schema)
    samples = selection["rows"]
    tools = [*configured_tools(ROOT), ContractAnalyzer()]
    if not all(tool.ready() for tool in tools if tool.name != "clang"):
        raise RuntimeError("The core local static analyzers are unavailable.")
    stop = Event()
    evaluated = []
    counts = Counter()
    categories = defaultdict(Counter)
    for i in range(0, len(samples), 32):
        batch = samples[i:i + 32]
        graphs = engine.batch({str(row["id"]): data[row["id"]]["func"] for row in batch}, stop)
        for row in batch:
            key = str(row["id"])
            record = data[row["id"]]
            source = validate(record["func"].encode())
            findings = [tool.analyze(source, stop) for tool in tools]
            for item in findings:
                counts[(item.detector, item.status)] += 1
            prediction = model.predict(graphs[key]) if key in graphs else None
            decision = decide(prediction, "complete" if prediction else "failed", findings, graphs.get(key))
            if prediction is None:
                counts[("ggnn", "no_graph")] += 1
            # Matched coverage lets head-to-head metrics use identical functions.
            if prediction is None or any(item.status != "complete" for item in findings if item.detector != "clang"):
                continue
            values = {"ggnn": prediction.flagged, "hybrid": decision["flagged"],
                      "static_union": bool(decision["findings"])}
            for item in findings:
                values[item.detector] = bool(item.findings) if item.status == "complete" else None
            evaluated.append((row["label"], prediction.score, values))
            # Dataset categories are evaluated only where annotations are present.
            for cwe in record.get("cwe", []) if isinstance(record.get("cwe"), list) else []:
                if isinstance(cwe, str) and re.fullmatch(r"CWE-[0-9]+", cwe) and row["label"]:
                    categories[cwe]["positive"] += 1
                    for detector, value in values.items():
                        if value:
                            categories[cwe][detector] += 1
        print(f"Inspected {min(i + len(batch), len(samples))}/{len(samples)} reserved inputs", flush=True)

    results = {}
    for name in ("ggnn", "cppcheck", "clang", "source-contracts", "static_union", "hybrid"):
        available = [row for row in evaluated if row[2][name] is not None]
        truth = np.asarray([row[0] for row in available])
        if len(set(truth)) < 2:
            results[name] = {"count": len(truth), "status": "insufficient_support"}
            continue
        labels = np.asarray([row[2][name] for row in available])
        scores = np.asarray([row[1] for row in available]) if name == "ggnn" else labels
        report = metrics(truth, labels, scores)
        if name != "ggnn":
            report["roc_auc"] = None
            report["pr_auc_average_precision"] = None
        results[name] = report
    output.parent.mkdir(exist_ok=True, parents=True)
    if results["ggnn"].get("roc_auc") is not None:
        truth = np.asarray([row[0] for row in evaluated])
        precision, recall, _ = precision_recall_curve(truth, [row[1] for row in evaluated])
        figure, axis = plt.subplots(figsize=(6, 4), layout="constrained")
        axis.plot(recall, precision, label="GGNN score curve", color="#4257a8")
        axis.axhline(truth.mean(), color="#8a96a7", linestyle="--", label="Sample prevalence")
        for name in ("cppcheck", "source-contracts", "hybrid"):
            report = results[name]
            if "recall" in report:
                axis.scatter(report["recall"], report["precision"], label=name)
        axis.set(xlabel="Recall", ylabel="Precision", xlim=(-.02, 1.02), ylim=(-.02, 1.02))
        axis.legend(loc="best")
        figure.savefig(output.with_suffix(".png"), dpi=145)
        plt.close(figure)
    write_json(output, {"protocol": PROTOCOL[stratum], "cohort_sha256": checksum(manifest), "weights_sha256": model.digest,
                        "model_version": model.version, "threshold": model.threshold, "reserved": len(samples),
                        "projects": len({row["project"] for row in samples}), "evaluated": len(evaluated),
                        "coverage": {f"{key}:{value}": count for (key, value), count in counts.items()},
                        "results": results, "cwe_positive_hits": dict(categories)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("reserve", "evaluate"))
    parser.add_argument("--folder", type=Path, default=ROOT / "data" / "primevul")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--stratum", choices=tuple(PROTOCOL), default="project")
    args = parser.parse_args()
    if args.action == "reserve":
        reserve(args.folder, args.stratum)
    elif args.checkpoint and args.output:
        evaluate(args.folder, args.checkpoint, args.output, args.stratum)
    else:
        parser.error("Evaluation needs an explicit frozen checkpoint and output.")


if __name__ == "__main__":
    main()
