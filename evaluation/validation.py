"""Compare fixed checkpoints and a graph-motif linear model on Devign validation only."""

import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from sklearn.feature_extraction import FeatureHasher
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize
import torch
from torch_geometric.loader import DataLoader

from evaluation.run import metrics
from isvd.features import node_token
from isvd.model import Predictor
from training.data import ROOT, write_json
from training.train import choose_threshold, load_selection, subset


def motifs(observations):
    for _, _, graph in observations:
        descriptors = [f"{node.kind}:{node_token(node)}" for node in graph.nodes]
        features = Counter(descriptors)
        features.update(f"{kind}|{descriptors[a]}|{descriptors[b]}" for a, b, kind in graph.edges)
        yield features


def matrix(hasher, observations):
    result = hasher.transform(motifs(observations))
    result.data = np.log1p(result.data)
    return normalize(result, copy=False)


def slices(observations, manifest, targets, scores, threshold):
    project = np.asarray([manifest["rows"][str(key)]["project"] for key, _, _ in observations])
    nodes = np.asarray([len(graph.nodes) for _, _, graph in observations])
    length = {"under_32": nodes < 32, "32_to_127": (nodes >= 32) & (nodes < 128), "128_or_more": nodes >= 128}

    def group(choices):
        return {str(name): metrics(targets[mask], scores[mask] >= threshold, scores[mask])
                for name, mask in choices.items() if len(np.unique(targets[mask])) == 2}

    return {"project": group({value: project == value for value in sorted(set(project))}), "nodes": group(length)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--linear", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(4)
    manifest, index = load_selection(ROOT / "data" / "split.json", ROOT / "data" / "selection.json")
    valid = subset(manifest, index, "validation")
    targets = np.asarray([label for _, label, _ in valid])
    figures = []
    for directory in args.checkpoint:
        started = perf_counter()
        model = Predictor(directory, index["schema"])
        batches = DataLoader([model.features.encode(graph) for _, _, graph in valid], batch_size=24)
        with torch.inference_mode():
            scores = np.asarray([score for batch in batches for score in model.model(batch).sigmoid().tolist()])
        figures.append({"name": model.version, "weights_sha256": model.digest, "threshold": model.threshold,
                        "seconds": round(perf_counter() - started, 3),
                        "metrics": metrics(targets, scores >= model.threshold, scores),
                        "slices": slices(valid, manifest, targets, scores, model.threshold)})
    if args.linear:
        started = perf_counter()
        training = subset(manifest, index, "train")
        labels = [label for _, label, _ in training]
        hasher = FeatureHasher(n_features=2**16, alternate_sign=False)
        linear = LogisticRegression(C=1, class_weight="balanced", max_iter=400, random_state=2026)
        linear.fit(matrix(hasher, training), labels)
        scores = linear.predict_proba(matrix(hasher, valid))[:, 1]
        threshold, _, _ = choose_threshold(targets, scores)
        figures.append({"name": "graph-motif-linear", "threshold": threshold, "iterations": int(linear.n_iter_[0]),
                        "training_count": len(labels), "seconds": round(perf_counter() - started, 3),
                        "process_rss_mib": round(psutil.Process().memory_info().rss / 2**20, 1),
                        "metrics": metrics(targets, scores >= threshold, scores),
                        "slices": slices(valid, manifest, targets, scores, threshold)})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, {"partition": "validation", "manifest_sha256": index["manifest_sha256"], "runs": figures})


if __name__ == "__main__":
    main()
