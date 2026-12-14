"""Compare score fusion using project-disjoint calibration and validation subsets."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluation.research_v2_final import intervals
from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.gpu_finetune_v2 import measures, select_threshold
from training.research_v2_data import cwe_ids, project_key, raw_rows


def align_projects(directory, index, amount, seed=2026):
    manifest = json.loads(index.read_bytes())
    ranked = sorted(manifest["validation"], key=lambda row: sha256(f"{seed}:{row[0]}:{row[1]}".encode()).digest())
    targets = {(shard, offset): label for shard, offset, label in ranked[:amount]}
    rows = []
    for shard, offset, row in raw_rows(directory, "diversevul"):
        label = targets.pop((shard, offset), None)
        if label is not None:
            if row["target"] != label:
                raise ValueError("The public label differs from validation selection.")
            rows.append((project_key(row["project"]), label, cwe_ids(row["cwe"])))
    if targets or len(rows) != amount:
        raise ValueError("The selected validation corpus is incomplete.")
    return rows


def compare(projects, truth, inputs, categories):
    calibration = np.array([int(sha256(f"isvd-fusion:{key}".encode()).hexdigest()[:8], 16) % 2 == 0
                            for key in projects])
    for mask in (calibration, ~calibration):
        if set(truth[mask]) != {0, 1} or int(truth[mask].sum()) < 5:
            raise ValueError("Both project partitions need at least five positives and a negative.")
    transformer, graph, dependency, static = inputs.T
    candidates = {"transformer": transformer, "frozen_ggnn": graph, "dependency_ggnn": dependency}
    names = {"transformer_graph": inputs[:, [0, 1]], "transformer_dependency": inputs[:, [0, 2]],
             "transformer_graph_static": inputs[:, [0, 1, 3]]}
    for name, values in names.items():
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1., class_weight="balanced", random_state=2026))
        model.fit(values[calibration], truth[calibration])
        candidates[name] = model.predict_proba(values)[:, 1]
    candidates["transformer_or_static"] = np.maximum(transformer, static)
    held_truth = truth[~calibration]
    held_projects = np.asarray(projects)[~calibration]
    annotated = defaultdict(list)
    for position, row in enumerate(np.flatnonzero(~calibration)):
        if truth[row]:
            for cwe in categories[row]:
                annotated[cwe].append(position)
    results = {}
    for name, scores in candidates.items():
        threshold = select_threshold(truth[calibration], scores[calibration])
        held_scores = scores[~calibration]
        flagged = held_scores >= threshold
        results[name] = {"threshold": threshold, "calibration": measures(truth[calibration], scores[calibration], threshold),
                         "grouped_validation": measures(held_truth, held_scores, threshold),
                         "project_bootstrap_95pct": intervals(held_truth, flagged, held_projects),
                         "cwe_positive_recall": {cwe: {"support": len(ids), "recall": float(flagged[ids].mean())}
                                                 for cwe, ids in annotated.items()}}
    return {"calibration_projects": len(set(np.asarray(projects)[calibration])),
            "grouped_validation_projects": len(set(np.asarray(projects)[~calibration])), "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v2-development.json")
    parser.add_argument("--baseline-journal", type=Path, required=True)
    parser.add_argument("--transformer-scores", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    baseline = json.loads(args.baseline_journal.read_bytes())
    scores = json.loads(args.transformer_scores.read_bytes())
    bound = digest(args.index)
    graph_rows = baseline["rows"]
    count = baseline["metadata"]["requested_count"]
    if (scores["index_sha256"] != bound or baseline["metadata"]["index_sha256"] != bound
            or len(scores["scores"]) != count or len(graph_rows) != count
            or not np.isfinite(scores["scores"]).all() or min(scores["scores"]) < 0 or max(scores["scores"]) > 1):
        raise ValueError("The score record and baseline must cover the same development index.")
    projects_labels = align_projects(args.directory, args.index, count)
    cohorts, truth, inputs, categories = [], [], [], []
    for row, score, (project, label, cwes) in zip(graph_rows, scores["scores"], projects_labels, strict=True):
        if label != row["label"]:
            raise ValueError("The comparison labels are misaligned.")
        graph, dependency = row["scores"]["ggnn"], row["scores"]["dependency_ggnn"]
        if graph is None or dependency is None or row["static"]["cppcheck"] is None:
            continue
        cohorts.append(project)
        truth.append(label)
        categories.append(cwes)
        inputs.append((score, graph, dependency, int(any(row["static"].values()))))
    result = compare(cohorts, np.asarray(truth), np.asarray(inputs), categories)
    write_json(args.output, {"partition": "development_only", "index_sha256": bound, "matched": len(truth),
                             "transformer": scores["model"], **result})


if __name__ == "__main__":
    main()
