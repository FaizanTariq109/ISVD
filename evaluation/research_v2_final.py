"""Apply one preselected transformer checkpoint and threshold to the sealed Big-Vul cohort."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from torch.utils.data import DataLoader

from isvd.source import validate
from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.gpu_finetune_v2 import MODELS, collate, encode_fold, infer, measures, pretrained_encoder
from training.research_v2_data import PROTOCOL, TEST_MIN_POSITIVES, project_key, raw_rows

WEIGHTS = {"lora": "adapter_model.safetensors", "full": "model.safetensors"}
SETTINGS = ("encoder", "fine_tune", "context", "window_policy", "max_windows", "batch_size", "model_revision",
            "base_weights_sha256", "development_index_sha256")


def frozen_spec(training, checkpoint, index):
    report = json.loads(training.read_bytes())
    recipe = {key: report["experiment"][key] for key in SETTINGS}
    best = next(row for row in report["epochs"] if row["checkpoint"] == report["best_checkpoint"])
    _, revision, base_digest = MODELS[recipe["encoder"]]
    if (checkpoint.name != best["checkpoint"] or digest(index) != recipe["development_index_sha256"]
            or (recipe["model_revision"], recipe["base_weights_sha256"]) != (revision, base_digest)
            or best["validation"]["fpr"] > .25 or not 0 < best["threshold"] <= np.nextafter(1., np.inf)):
        raise ValueError("The checkpoint and settings do not match validation selection.")
    model = checkpoint / "model"
    names = (WEIGHTS[recipe["fine_tune"]], "adapter_config.json" if recipe["fine_tune"] == "lora" else "config.json")
    development = json.loads(index.read_bytes())
    if development.get("protocol") != PROTOCOL or development.get("dataset") != "diversevul":
        raise ValueError("The frozen DiverseVul index is required.")
    return {"protocol": PROTOCOL, "threshold": best["threshold"], "checkpoint": checkpoint.name,
            "training_report_sha256": digest(training), "sealed_commitment": development["test_commitment"],
            "checkpoint_digests": {name: digest(model / name) for name in names}, "recipe": recipe}


def read_reserved(directory, manifest, commitment):
    if digest(manifest) != commitment:
        raise ValueError("The independent cohort does not match the frozen commitment.")
    observed = json.loads(manifest.read_bytes())
    rows = observed["rows"]
    lookup = {(row["shard"], row["offset"]): row for row in rows}
    if (observed["protocol"] != PROTOCOL or observed["status"] != "sealed" or len(rows) != len(lookup)
            or any(row["label"] not in (0, 1) for row in rows)
            or sum(row["label"] for row in rows) < TEST_MIN_POSITIVES or all(row["label"] for row in rows)):
        raise ValueError("The cohort is invalid or lacks positive and negative support.")
    selected = []
    for shard, offset, raw in raw_rows(directory, "bigvul"):
        row = lookup.pop((shard, offset), None)
        if row is None:
            continue
        if (row["label"] != raw["vul"] or row["commit"] != str(raw["commit_id"]).lower()
                or row["project"] != project_key(raw["project"]) or str(raw["lang"]).strip().upper() != "C"):
            raise ValueError("The corpus disagrees with a frozen locator.")
        before = validate(raw["func_before"].encode()).text
        after = validate(raw["func_after"].encode()).text if row["fixed"] else None
        selected.append((row, before, after))
    if lookup:
        raise ValueError("One or more reserved functions are missing.")
    return selected


def intervals(labels, flagged, projects, replicates=1000):
    unique, groups = np.unique(projects, return_inverse=True)
    counts = np.zeros((len(unique), 4), dtype=int)
    cells = 2 * labels + flagged
    np.add.at(counts, (groups, cells), 1)
    draw = np.random.default_rng(2026).integers(len(unique), size=(replicates, len(unique)))
    tn, fp, fn, tp = counts[draw].sum(axis=1).T
    usable = ((tp + fn) > 0) & ((fp + tn) > 0)
    if not usable.any():
        return {"replicates_with_both_classes": 0}
    rates = {"f1": (2 * tp[usable]) / (2 * tp[usable] + fp[usable] + fn[usable]),
             "fpr": fp[usable] / (fp[usable] + tn[usable])}
    return {"replicates_with_both_classes": int(usable.sum()),
            **{key: np.quantile(value, [.025, .975]).tolist() for key, value in rates.items()}}


def evaluate(spec, rows, checkpoint, device):
    recipe = SimpleNamespace(**spec["recipe"])
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("The chosen evaluation device does not have CUDA.")
    model, tokenizer = pretrained_encoder(recipe.encoder, recipe.fine_tune, checkpoint / "model", inference=True)
    model.to(device)
    dtype = (torch.bfloat16 if device == "cuda" and torch.cuda.get_device_capability()[0] >= 8
             and torch.cuda.is_bf16_supported() else torch.float16)

    def score(source_rows):
        encoded, coverage = encode_fold(source_rows, tokenizer, recipe)
        batches = DataLoader(encoded, batch_size=recipe.batch_size,
                             collate_fn=lambda items: collate(items, tokenizer.pad_token_id))
        y, predictions = infer(model, batches, dtype, device=device)
        if not np.isfinite(predictions).all():
            raise ValueError("The checkpoint returned a nonfinite score.")
        return y, predictions, coverage

    truth, scores, coverage = score([(code, row["label"]) for row, code, _ in rows])
    threshold = spec["threshold"]
    predictions = scores >= threshold
    metrics = measures(truth, scores, threshold)
    projects = [row["project"] for row, _, _ in rows]
    cwes = defaultdict(list)
    fixed = []
    for i, (row, _, after) in enumerate(rows):
        if row["label"]:
            for cwe in row["cwes"]:
                cwes[cwe].append(i)
        if after is not None:
            fixed.append((i, after))
    pair_metrics = {"support": len(fixed)}
    if fixed:
        _, after_scores, _ = score([(after, 0) for _, after in fixed])
        before_scores = scores[[index for index, _ in fixed]]
        pair_metrics["correct_before_after_order"] = int((before_scores > after_scores).sum())
        pair_metrics["both_labels_at_frozen_threshold"] = int(((before_scores >= threshold) & (after_scores < threshold)).sum())
    return {"frozen_spec": spec, "partition": "independent_test", "standalone_neural": metrics,
            "meets_gate": metrics["f1"] >= .70 and metrics["fpr"] <= .25,
            "project_bootstrap_95pct": intervals(truth, predictions, projects),
            "cwe_positive_recall": {key: {"support": len(ids), "recall": float(predictions[ids].mean())}
                                    for key, ids in cwes.items()},
            "vulnerable_fixed_pairs": pair_metrics, "token_coverage_by_label": coverage}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "evaluate"))
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v2-development.json")
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    plan = frozen_spec(args.training, args.checkpoint, args.index)
    if args.action == "freeze":
        if args.plan.exists():
            parser.error("Specify a new plan path.")
        write_json(args.plan, plan)
        return
    if args.output is None or args.output.exists() or json.loads(args.plan.read_bytes()) != plan:
        parser.error("Use the precommitted plan and a new evaluation output path.")
    rows = read_reserved(args.directory, args.directory / "manifests/sealed-bigvul.json", plan["sealed_commitment"])
    torch.set_num_threads(4)
    write_json(args.output, evaluate(plan, rows, args.checkpoint, args.device))


if __name__ == "__main__":
    main()
