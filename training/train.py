"""Fit a relational GGNN, select a checkpoint on validation, and export it."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
from time import perf_counter

import numpy as np
import psutil
from safetensors.torch import save_file
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, roc_auc_score
import torch
from torch_geometric.loader import DataLoader

from isvd.features import Features
from isvd.model import GGNN, checkpoint_metadata
from training.data import ROOT, graph_path, read_graph, write_json


def load_selection(manifest: Path, selection: Path) -> tuple[dict, dict]:
    split = json.loads(manifest.read_text(encoding="utf-8"))
    index = json.loads(selection.read_text(encoding="utf-8"))
    if index["manifest_sha256"] != sha256(manifest.read_bytes()).hexdigest():
        raise ValueError("Graph selection was produced from a different split.")
    return split, index


def subset(split: dict, selection: dict, name: str):
    cache = Path(selection["cache"])
    rows = [(key, split["rows"][str(key)]["target"])
            for key in selection["available"] if split["rows"][str(key)]["split"] == name]
    result = [(key, label, read_graph(graph_path(cache, key))) for key, label in rows]
    if {label for _, label, _ in result} != {0, 1} or any(graph is None for _, _, graph in result):
        raise ValueError(f"{name} requires cached graphs and both labels")
    return result


def run_batches(model, loader, device, criterion, optimizer=None):
    training = optimizer is not None
    model.train(training)
    total_loss = 0.0
    targets, scores = [], []
    with torch.set_grad_enabled(training):
        for batch in loader:
            batch = batch.to(device)
            if training:
                optimizer.zero_grad(set_to_none=True)
            logits = model(batch)
            loss = criterion(logits, batch.y)
            if training:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
                optimizer.step()
            total_loss += loss.item() * batch.y.numel()
            targets.extend(batch.y.tolist())
            scores.extend(logits.detach().sigmoid().tolist())
    return total_loss / len(targets), np.asarray(targets, dtype=int), np.asarray(scores)


def choose_threshold(targets, scores) -> tuple[float, float, float]:
    candidates = []
    for step in range(5, 101):
        threshold = step / 100
        flagged = scores >= threshold
        fpr = float(flagged[targets == 0].mean())
        f1 = f1_score(targets, flagged, zero_division=0)
        candidates.append((float(f1), -fpr, threshold))
    feasible = [candidate for candidate in candidates if candidate[1] >= -0.25]
    f1, neg_fpr, threshold = (max(feasible) if feasible else
                              max(candidates, key=lambda row: (row[1], row[0], row[2])))
    return threshold, f1, -neg_fpr


def validation_rank(entry: dict, metric: str) -> tuple[float, ...]:
    loss = -entry["validation_loss"]
    if metric == "loss":
        return (loss,)
    return (entry["validation_f1"], -entry["validation_fpr"], loss)


def objective(weight, gamma: float):
    def loss(logits, targets):
        base = torch.nn.functional.binary_cross_entropy_with_logits(
            logits, targets, pos_weight=weight, reduction="none")
        if gamma:
            missed = torch.sigmoid(torch.where(targets.bool(), -logits, logits))
            base = base * missed.pow(gamma)
        return base.mean()
    return loss


def operating_point(targets, scores, threshold):
    tn, fp, fn, tp = confusion_matrix(targets, scores >= threshold, labels=[0, 1]).ravel()
    return {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
            "recall": float(tp / (tp + fn)), "roc_auc": float(roc_auc_score(targets, scores)),
            "average_precision": float(average_precision_score(targets, scores))}


def train(args):
    torch.set_num_threads(args.threads)
    torch.use_deterministic_algorithms(True)
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if args.device == "auto" and torch.cuda.is_available()
                          else "cpu" if args.device == "auto" else args.device)
    split, index = load_selection(args.manifest, args.selection)
    if args.dependencies and index.get("dependency_layer") != "joern-reaching-def-cdg-v1":
        raise ValueError("Dependency training requires a versioned Joern dependency selection.")
    training = subset(split, index, "train")
    validation = subset(split, index, "validation")
    features = Features.fit([graph for _, _, graph in training], args.context_width, args.source_order,
                            dependencies=args.dependencies)
    train_items = [features.encode(graph, label) for _, label, graph in training]
    valid_items = [features.encode(graph, label) for _, label, graph in validation]
    positive = sum(label for _, label, _ in training)
    balanced = (len(training) - positive) / positive
    weight = torch.tensor(balanced if args.class_weight == "balanced" else 1.0, device=device)
    criterion = objective(weight, args.focal_gamma)
    model = GGNN(len(features.kinds), len(features.tokens), args.hidden, args.steps,
                 relations=features.relations, context_width=features.context_width,
                 pooling=args.pooling, dropout=args.dropout).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    args.output.mkdir(parents=True, exist_ok=True)
    resume_path = args.output / "training-state.pt"
    best_path = args.output / "model.safetensors"
    metadata_path = args.output / "model.json"
    defaults = {"context_width": 0, "source_order": False, "dependencies": False, "pooling": "mean-max",
                "dropout": .2, "class_weight": "balanced", "focal_gamma": 0.0,
                "schedule": "constant", "selection_metric": "loss"}
    config = {
        "seed": args.seed, "device": str(device), "threads": args.threads,
        "batch_size": args.batch_size, "hidden": args.hidden, "steps": args.steps, "lr": args.lr,
        "patience": args.patience, "train_count": len(training), "validation_count": len(validation),
        "train_positive": positive, "validation_positive": sum(label for _, label, _ in validation),
        "graph_schema": index["schema"], "selection_sha256": sha256(args.selection.read_bytes()).hexdigest(),
        "manifest_sha256": index["manifest_sha256"], "pytorch": str(torch.__version__),
        "selection_metric": args.selection_metric,
        **{key: getattr(args, key) for key in defaults if key != "selection_metric"},
    }
    start, best, stale, curve = 0, (float("-inf"),), 0, []
    best_weights = None
    if args.resume:
        state = torch.load(resume_path, map_location="cpu", weights_only=True)
        if {**defaults, **state["config"]} != config:
            raise ValueError("Training configuration differs from the saved state")
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        start, stale, curve = state["epoch"], state["stale"], state["curve"]
        best = max(validation_rank(entry, args.selection_metric) for entry in curve)
        best_weights = state["best_weights"]
        torch.set_rng_state(state["cpu_rng"])
        if device.type == "cuda":
            torch.cuda.set_rng_state(state["cuda_rng"])
    elif resume_path.exists():
        raise ValueError("Output directory already contains a training run. Use --resume or a new directory.")
    print(json.dumps(config), flush=True)
    valid_loader = DataLoader(valid_items, batch_size=args.batch_size)
    process = psutil.Process()
    for epoch in range(start + 1, args.epochs + 1):
        if stale >= args.patience:
            break
        started = perf_counter()
        learning_rate = args.lr if args.schedule == "constant" else args.lr * (0.8 ** ((epoch - 1) // 2))
        for group in optimizer.param_groups:
            group["lr"] = learning_rate
        loader = DataLoader(train_items, batch_size=args.batch_size, shuffle=True,
                            generator=torch.Generator().manual_seed(args.seed + epoch))
        loss, _, _ = run_batches(model, loader, device, criterion, optimizer)
        val_loss, targets, scores = run_batches(model, valid_loader, device, criterion)
        threshold, f1, fpr = choose_threshold(targets, scores)
        entry = {"epoch": epoch, "train_loss": loss, "validation_loss": val_loss,
                 "validation_f1": f1, "validation_fpr": fpr, "threshold": threshold,
                 "seconds": round(perf_counter() - started, 3), "lr": learning_rate,
                 "process_rss_mib": round(process.memory_info().rss / 2**20, 1)}
        if device.type == "cuda":
            entry["gpu_peak_allocated_mib"] = round(torch.cuda.max_memory_allocated() / 2**20, 1)
        curve.append(entry)
        rank = validation_rank(entry, args.selection_metric)
        if rank > best:
            best, stale = rank, 0
            best_weights = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
        else:
            stale += 1
        tmp = resume_path.with_suffix(".tmp")
        torch.save({"config": config, "epoch": epoch, "best": best, "stale": stale, "curve": curve,
                    "model": model.state_dict(), "optimizer": optimizer.state_dict(), "best_weights": best_weights,
                    "cpu_rng": torch.get_rng_state(),
                    "cuda_rng": torch.cuda.get_rng_state() if device.type == "cuda" else None}, tmp)
        tmp.replace(resume_path)
        print(json.dumps(entry), flush=True)
    if best_weights is None:
        raise ValueError("Training did not produce a valid checkpoint.")
    best_entry = max(curve, key=lambda row: validation_rank(row, args.selection_metric))
    model.load_state_dict(best_weights)
    _, targets, scores = run_batches(model, valid_loader, device, criterion)
    threshold, f1, fpr = choose_threshold(targets, scores)
    tmp = best_path.with_suffix(".tmp")
    save_file(best_weights, tmp)
    digest = sha256(tmp.read_bytes()).hexdigest()
    tmp.replace(best_path)
    metadata = checkpoint_metadata(features, args.hidden, args.steps, threshold, digest, args.pooling, args.dropout)
    metadata.update({"manifest_sha256": config["manifest_sha256"], "validation_f1": f1, "validation_fpr": fpr})
    write_json(metadata_path, metadata)
    report = {"config": config, "epochs": curve, "best_epoch": best_entry["epoch"],
              "model_version": metadata["version"], "sha256": digest, "threshold": threshold,
              "validation_f1": f1, "validation_fpr": fpr,
              "validation_operating_point": operating_point(targets, scores, threshold),
              "threshold_policy": "Maximum validation F1 at FPR <= 0.25 on a 0.01 grid. Tie: lower FPR, higher threshold."}
    write_json(args.output / "training.json", report)
    print(json.dumps({k: v for k, v in report.items() if k not in ("config", "epochs")}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "split.json")
    parser.add_argument("--selection", type=Path, default=ROOT / "data" / "selection.json")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "current")
    parser.add_argument("--epochs", type=int, default=18)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--hidden", type=int, default=48)
    parser.add_argument("--steps", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    parser.add_argument("--selection-metric", choices=("validation-f1", "loss"), default="validation-f1")
    parser.add_argument("--context-width", type=int, choices=(0, 128, 256, 512), default=0)
    parser.add_argument("--source-order", action="store_true")
    parser.add_argument("--dependencies", action="store_true", help="Include Joern reaching definitions and control dependencies.")
    parser.add_argument("--pooling", choices=("mean-max", "attention-max"), default="mean-max")
    parser.add_argument("--dropout", type=float, default=.2)
    parser.add_argument("--class-weight", choices=("balanced", "none"), default="balanced")
    parser.add_argument("--focal-gamma", type=float, default=0)
    parser.add_argument("--schedule", choices=("constant", "decay"), default="constant")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if min(args.epochs, args.patience, args.batch_size, args.threads) < 1 or not 4 <= args.hidden <= 256:
        parser.error("Positive counts and hidden dimension from 4 to 256 are required")
    if not 1 <= args.steps <= 8 or args.lr <= 0:
        parser.error("Choose 1–8 steps and a positive learning rate")
    if not 0 <= args.dropout < 1 or not 0 <= args.focal_gamma <= 5:
        parser.error("Dropout must be in [0, 1) and focal gamma in [0, 5]")
    train(args)


if __name__ == "__main__":
    main()
