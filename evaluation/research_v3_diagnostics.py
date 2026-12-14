"""Measure calibration, category recall and anchored real-pair behavior on V3 validation."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np
import torch
from torch.utils.data import DataLoader

from evaluation.research_v2_final import intervals
from isvd.source import validate
from training.acquire_v2 import digest
from training.checkpoint_store import verify
from training.data import ROOT, write_json
from training.gpu_finetune_v2 import collate, encode_fold, infer, measures, pretrained_encoder
from training.research_v2_data import cwe_ids, project_key, raw_rows
from training.research_v3_data import PROTOCOL
from training.research_v3_objectives import calculate, calibration_metrics


def rows_for(directory, manifest):
    chosen = {(shard, offset): label for shard, offset, label in manifest["validation"]}
    rows = []
    for shard, offset, raw in raw_rows(directory, "diversevul"):
        picked = chosen.pop((shard, offset), None)
        if picked is not None:
            if picked != raw["target"]:
                raise ValueError("A validation label differs from the pinned index.")
            rows.append(((shard, offset), validate(raw["func"].encode()).text, picked, project_key(raw["project"]),
                         cwe_ids(raw["cwe"])))
    if chosen:
        raise ValueError("A validation row is missing from the corpus.")
    return rows


def pair_results(path, index_hash, rows, scores, threshold):
    if path is None:
        return None
    index = json.loads(path.read_bytes())
    if index.get("protocol") != "primevul-paired-training-intersection-v1" or index.get("development_sha256") != index_hash:
        raise ValueError("The audited real pair intersection is required.")
    predictions = {row[0]: float(value) for row, value in zip(rows, scores, strict=True)}
    before, after = [], []
    for pair in index["splits"]["validation"]:
        before.append(predictions[tuple(pair["before"])])
        after.append(predictions[tuple(pair["after"])])
    a, b = np.asarray(before), np.asarray(after)
    return {"pairs": len(a), "correct_order": int((a > b).sum()), "ties": int((a == b).sum()),
            "both_correct": int(((a >= threshold) & (b < threshold)).sum())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--pairs", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not torch.cuda.is_available():
        parser.error("Select a CUDA runtime for the archived GPU replay.")
    report = json.loads((args.run / "training.json").read_bytes())
    recipe = SimpleNamespace(**report["experiment"])
    index_hash = digest(args.index)
    index = json.loads(args.index.read_bytes())
    if index.get("protocol") != PROTOCOL or recipe.development_index_sha256 != index_hash or recipe.validation_limit:
        raise ValueError("This diagnostic requires a checkpoint run on the full V3 validation partition.")
    epoch = report["best_checkpoint"]
    candidate = next(row for row in report["epochs"] if row["checkpoint"] == epoch)
    checkpoint = args.run / epoch
    checksums = verify(checkpoint)
    model, tokenizer = pretrained_encoder(recipe.encoder, recipe.fine_tune, checkpoint / "model", inference=True)
    model.cuda()
    rows = rows_for(args.directory, index)
    rows_encoded, coverage = encode_fold([(text, label) for _, text, label, _, _ in rows], tokenizer, recipe)

    def batch(values):
        return collate(values, tokenizer.pad_token_id)

    loader = DataLoader(rows_encoded, batch_size=recipe.batch_size, collate_fn=batch)
    dtype = torch.bfloat16 if report["precision"] == "torch.bfloat16" else torch.float16
    truth, raw = infer(model, loader, dtype, pooling=recipe.pooling)
    scores = calculate(raw, candidate["calibration_transform"])
    threshold = candidate["threshold"]
    flagged = scores >= threshold
    cwes = defaultdict(list)
    for index, (_, _, label, _, categories) in enumerate(rows):
        if label:
            for category in categories:
                cwes[category].append(index)
    single = DataLoader(rows_encoded[:52], batch_size=1, collate_fn=batch)
    durations = []
    for values in single:
        torch.cuda.synchronize()
        started = perf_counter()
        infer(model, [values], dtype, pooling=recipe.pooling)
        torch.cuda.synchronize()
        durations.append(1000 * (perf_counter() - started))
    write_json(args.output, {"partition": "development_validation", "checkpoint": epoch, "checksums": checksums,
                             "development_sha256": index_hash, "threshold": threshold, "validation": measures(truth, scores, threshold),
                             "validation_calibration": calibration_metrics(truth, raw, scores), "token_coverage": coverage,
                             "project_bootstrap_95pct": intervals(truth, flagged, [row[3] for row in rows]),
                             "cwe_positive_recall": {cwe: {"positive": len(ids), "hits": int(flagged[ids].sum())}
                                                     for cwe, ids in cwes.items()},
                             "anchored_primevul_pairs": pair_results(args.pairs, index_hash, rows, scores, threshold),
                             "warm_encoded_inference_ms": {"count": len(durations[2:]), "median": float(np.median(durations[2:])),
                                                           "p95": float(np.quantile(durations[2:], .95))}})


if __name__ == "__main__":
    main()
