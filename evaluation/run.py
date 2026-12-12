"""Evaluate one frozen GGNN on held-out data and a static API-check baseline."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np
from sklearn.metrics import (accuracy_score, average_precision_score, confusion_matrix, f1_score,
                             precision_recall_curve, precision_score, recall_score, roc_auc_score, roc_curve)
import torch
from torch_geometric.loader import DataLoader

from isvd.model import Predictor
from isvd.source import parse
from training.data import ROOT, load_records, write_json
from training.train import load_selection, subset

RISKY_CALLS = {"gets", "strcpy", "strcat", "sprintf", "vsprintf", "wcscpy", "wcscat"}


def static_baseline(source: str) -> bool:
    """Flag direct calls to a fixed list of unbounded-copy/format APIs."""
    pending = [parse(source).root_node]
    while pending:
        node = pending.pop()
        if node.type == "call_expression":
            callee = node.child_by_field_name("function")
            if callee is not None and callee.type == "identifier" and callee.text.decode() in RISKY_CALLS:
                return True
        pending.extend(node.named_children)
    return False


def metrics(y, labels, scores):
    tn, fp, fn, tp = confusion_matrix(y, labels, labels=[0, 1]).ravel()
    return {"count": len(y), "positive": int(sum(y)), "negative": int(len(y) - sum(y)),
            "accuracy": float(accuracy_score(y, labels)), "precision": float(precision_score(y, labels, zero_division=0)),
            "recall": float(recall_score(y, labels)), "f1": float(f1_score(y, labels)),
            "fpr": float(fp / (fp + tn)), "fnr": float(fn / (fn + tp)),
            "roc_auc": float(roc_auc_score(y, scores)), "pr_auc_average_precision": float(average_precision_score(y, scores)),
            "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}}


def plots(output, y, scores, model_results, baseline_results, curve):
    figure, axes = plt.subplots(1, 2, figsize=(9.2, 4.3), layout="constrained")
    for axis, title, result in zip(axes, ("GGNN", "Static API baseline"), (model_results, baseline_results), strict=True):
        h = result["confusion_matrix"]
        grid = [[h["tn"], h["fp"]], [h["fn"], h["tp"]]]
        axis.imshow(grid, cmap="Blues", vmin=0)
        for i in range(2):
            for j in range(2):
                axis.text(j, i, str(grid[i][j]), ha="center", va="center", fontsize=16,
                          color="white" if grid[i][j] > max(h.values()) * .65 else "#17233d")
        axis.set(xticks=[0, 1], yticks=[0, 1], xlabel="Predicted label", ylabel="Dataset label", title=title)
    figure.savefig(output / "confusion.png", dpi=160)
    plt.close(figure)
    figure, axes = plt.subplots(1, 2, figsize=(9.2, 4.0), layout="constrained")
    fpr, tpr, _ = roc_curve(y, scores)
    precision, recall, _ = precision_recall_curve(y, scores)
    axes[0].plot(fpr, tpr, color="#435bb4")
    axes[0].plot([0, 1], [0, 1], linestyle="--", color="#768496")
    axes[0].set(xlabel="False positive rate", ylabel="True positive rate", title="ROC")
    axes[1].plot(recall, precision, color="#435bb4")
    axes[1].axhline(np.mean(y), linestyle="--", color="#768496")
    axes[1].set(xlabel="Recall", ylabel="Precision", title="Precision–recall")
    figure.savefig(output / "curves.png", dpi=160)
    plt.close(figure)
    figure, axis = plt.subplots(figsize=(6.6, 3.8), layout="constrained")
    epochs = [row["epoch"] for row in curve]
    axis.plot(epochs, [row["train_loss"] for row in curve], marker=".", label="Training")
    axis.plot(epochs, [row["validation_loss"] for row in curve], marker=".", label="Validation")
    axis.set(xlabel="Epoch", ylabel="Weighted binary cross-entropy", xticks=epochs, title="GGNN training history")
    axis.legend()
    figure.savefig(output / "learning.png", dpi=160)
    plt.close(figure)


def evaluate(args):
    torch.set_num_threads(args.threads)
    split, selection = load_selection(args.manifest, args.selection)
    observations = subset(split, selection, args.partition)
    model = Predictor(args.checkpoint, selection["schema"])
    info = json.loads((args.checkpoint / "model.json").read_text(encoding="utf-8"))
    if info.get("manifest_sha256") != selection["manifest_sha256"]:
        raise ValueError("Checkpoint is unrelated to this split.")
    training = json.loads((args.checkpoint / "training.json").read_text(encoding="utf-8"))
    records, _, hashes = load_records(args.data)
    if hashes != split["input_hashes"]:
        raise ValueError("Dataset differs from the audited selection.")
    by_id = {row.id: row for row in records}
    target = np.asarray([label for _, label, _ in observations])
    data = [model.features.encode(graph) for _, _, graph in observations]
    with torch.inference_mode():
        scores = np.asarray([score for batch in DataLoader(data, batch_size=24)
                             for score in model.model(batch).sigmoid().tolist()])
    labels = scores >= model.threshold
    baseline = np.asarray([static_baseline(by_id[key].code) for key, _, _ in observations])
    prior = np.full(len(target), training["config"]["train_positive"] / training["config"]["train_count"])
    aggregate = metrics(target, labels, scores)
    static = metrics(target, baseline, baseline)
    timings = []
    for index, (_, _, graph) in enumerate(observations[:101]):
        started = perf_counter()
        prediction = model.predict(graph)
        elapsed = (perf_counter() - started) * 1000
        if not np.isclose(prediction.score, scores[index], atol=2e-5):
            raise RuntimeError("Single-graph and batched inference disagree.")
        if index:
            timings.append(elapsed)
    result = {"partition": args.partition, "schema": selection["schema"], "model_version": model.version,
              "weights_sha256": model.digest, "threshold": model.threshold,
              "manifest_sha256": selection["manifest_sha256"], "threads": args.threads,
              "dataset_revision": split["revision"], "dataset_hashes": hashes,
              "projects": Counter(by_id[key].project for key, _, _ in observations),
              "ggnn": aggregate, "static_baseline": static, "static_calls": sorted(RISKY_CALLS),
              "majority_baseline": metrics(target, prior >= .5, prior),
              "single_graph_ms": {"count": len(timings), "median": float(np.median(timings)),
                                  "p95": float(np.percentile(timings, 95))}}
    args.output.mkdir(parents=True, exist_ok=True)
    write_json(args.output / "metrics.json", result)
    plots(args.output, target, scores, aggregate, static, training["epochs"])
    if args.case_output:
        cases = {}
        # Select documented representatives after evaluation. These choices
        # never enter fitting or aggregate metrics. Only local record IDs are written.
        for predicted, expected, (key, _, _) in zip(labels, target, observations, strict=True):
            if predicted == expected:
                cases.setdefault("flagged" if predicted else "unflagged", key)
        write_json(args.case_output, {"model_version": model.version, "partition": args.partition, "cases": cases})
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "split.json")
    parser.add_argument("--selection", type=Path, default=ROOT / "data" / "selection.json")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "artifacts" / "current")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "evaluation")
    parser.add_argument("--partition", choices=("test", "validation"), default="test")
    parser.add_argument("--case-output", type=Path)
    parser.add_argument("--threads", type=int, default=4)
    evaluate(parser.parse_args())


if __name__ == "__main__":
    main()
