"""Measure one representation change on matched Devign training and validation samples."""

import argparse
from collections import Counter
from pathlib import Path
from threading import Event
from time import perf_counter

import numpy as np
import psutil
from sklearn.feature_extraction import FeatureHasher
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize

from evaluation.run import metrics
from isvd.features import node_token
from isvd.joern_graph import JoernExtractor
from training.data import ROOT, cache_graph, digest, graph_path, load_records, read_graph, write_json
from training.train import choose_threshold, load_selection


def projection(rows, hasher, dependence):
    def motifs():
        for _, graph in rows:
            kinds = [f"{node.kind}:{node_token(node)}" for node in graph.nodes]
            values = Counter(kinds)
            for start, finish, relation in graph.edges + (graph.dependencies if dependence else []):
                values[f"{relation}|{kinds[start]}|{kinds[finish]}"] += 1
            yield values

    result = hasher.transform(motifs())
    result.data = np.log1p(result.data)
    return normalize(result, copy=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/split.json")
    parser.add_argument("--selection", type=Path, default=ROOT / "data/selection.json")
    parser.add_argument("--export-selection", type=Path, help="Write matched train and validation graph IDs for a GGNN ablation.")
    parser.add_argument("--train-count", type=int, default=384)
    parser.add_argument("--validation-count", type=int, default=192)
    args = parser.parse_args()
    start = perf_counter()
    manifest, index = load_selection(args.manifest, args.selection)
    records, _, hashes = load_records(args.data)
    if hashes != manifest["input_hashes"]:
        raise ValueError("Input hashes changed.")
    by_id = {row.id: row for row in records}
    folder = args.data / "dependency-probe-v1" / index["manifest_sha256"][:12]
    folder.mkdir(parents=True, exist_ok=True)
    extractor = JoernExtractor(ROOT, timeout=90, dependencies=True)

    def load(split, count):
        members = [key for key in index["available"] if manifest["rows"][str(key)]["split"] == split]
        keys = sorted(members, key=lambda key: digest(f"joern-deps-v1:{key}"))[:count]
        pending = [key for key in keys if not graph_path(folder, key).exists()]
        for offset in range(0, len(pending), 32):
            batch = pending[offset:offset + 32]
            graphs = extractor.batch({str(key): by_id[key].code for key in batch}, Event())
            for key in batch:
                cache_graph(graph_path(folder, key), graphs.get(str(key)))
            print(f"{split} extraction {min(offset + len(batch), len(pending))}/{len(pending)}", flush=True)
        graphs = [(key, read_graph(graph_path(folder, key))) for key in keys]
        return [(key, graph) for key, graph in graphs if graph and graph.dependencies_ready]

    training_graphs = load("train", args.train_count)
    validation_graphs = load("validation", args.validation_count)
    if args.export_selection:
        args.export_selection.parent.mkdir(parents=True, exist_ok=True)
        write_json(args.export_selection, {"schema": extractor.schema, "manifest_sha256": index["manifest_sha256"],
                                          "cache": str(folder.resolve()),
                                          "available": [key for key, _ in training_graphs + validation_graphs],
                                          "dependency_layer": "joern-reaching-def-cdg-v1"})
    train = [(by_id[key].target, graph) for key, graph in training_graphs]
    validation = [(by_id[key].target, graph) for key, graph in validation_graphs]
    true = np.asarray([label for label, _ in validation])
    hasher = FeatureHasher(n_features=2**16, alternate_sign=False)
    reports = {}
    for name, include_dependencies in (("ast_cfg", False), ("ast_cfg_reaching_def_cdg", True)):
        linear = LogisticRegression(C=1, class_weight="balanced", max_iter=400, random_state=2026)
        linear.fit(projection(train, hasher, include_dependencies), [label for label, _ in train])
        values = linear.predict_proba(projection(validation, hasher, include_dependencies))[:, 1]
        threshold, _, _ = choose_threshold(true, values)
        reports[name] = {"threshold": threshold, **metrics(true, values >= threshold, values)}
    edges = Counter(kind for _, graph in train + validation for _, _, kind in graph.dependencies)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, {"manifest_sha256": index["manifest_sha256"], "schema": extractor.schema,
                             "requested": {"train": args.train_count, "validation": args.validation_count},
                             "coverage": {"train": len(train), "validation": len(validation), "edges": dict(edges)},
                             "seconds": round(perf_counter() - start, 3),
                             "process_rss_mib": round(psutil.Process().memory_info().rss / 2**20, 1), "runs": reports})


if __name__ == "__main__":
    main()
