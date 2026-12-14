"""Replay the frozen local detectors on audited V3 development pairs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from evaluation.research_v2 import inspect
from evaluation.research_v3_diagnostics import rows_for
from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.research_v3_data import PROTOCOL


def paired_outcomes(rows, value, threshold):
    results = {"covered": 0, "correct_order": 0, "reversed_order": 0, "ties": 0, "both_correct": 0}
    for i in range(0, len(rows), 2):
        before, after = value(rows[i]), value(rows[i + 1])
        if before is None or after is None:
            continue
        results["covered"] += 1
        results["correct_order"] += before > after
        results["reversed_order"] += before < after
        results["ties"] += before == after
        results["both_correct"] += before >= threshold > after
    return results


def evaluate(directory, index_path, anchors_path, stable, dependency, output):
    index_hash = digest(index_path)
    index = json.loads(index_path.read_bytes())
    anchors = json.loads(anchors_path.read_bytes())
    if (index.get("protocol") != PROTOCOL or index.get("dataset") != "diversevul"
            or anchors.get("protocol") != "primevul-paired-training-intersection-v1"
            or anchors.get("development_sha256") != index_hash):
        raise ValueError("Supply the grouped development index and its audited pair intersection.")
    choices = {key: (text, label, project) for key, text, label, project, _ in rows_for(directory, index)}
    pairs = []
    projects = set()
    devign_overlap = 0
    for anchor in anchors["splits"]["validation"]:
        before, positive, project = choices[tuple(anchor["before"])]
        after, negative, other_project = choices[tuple(anchor["after"])]
        if (positive, negative) != (1, 0) or project != other_project:
            raise ValueError("An audited pair must have opposite labels and belong to one project.")
        projects.add(project)
        devign_overlap += project in {"ffmpeg", "qemu"}
        pairs.extend(((before, positive), (after, negative)))
    if not pairs:
        raise ValueError("The intersection has no validation pairs.")
    with TemporaryDirectory(prefix="isvd-pair-baselines-") as directory:
        summary_path = Path(directory) / "baselines.json"
        inspect(pairs, stable, dependency, summary_path, index_path, resume=False)
        summary = json.loads(summary_path.read_bytes())
        rows = json.loads(summary_path.with_suffix(".local-checkpoint.json").read_bytes())["rows"]
    outcomes = {name: paired_outcomes(rows, lambda row: row["scores"][name], info["threshold"])
                for name, info in summary["models"].items()}
    for tool in rows[0]["static"]:
        outcomes[tool] = paired_outcomes(rows, lambda row: row["static"][tool], .5)
    outcomes["hybrid"] = paired_outcomes(rows, lambda row: row["hybrid"], .5)
    write_json(output, {"partition": "v3_development_validation_pairs", "development_sha256": index_hash,
                        "pairs": len(pairs) // 2, "projects": len(projects), "devign_project_overlap_pairs": devign_overlap,
                        "models": summary["models"], "function_coverage": summary["coverage"], "paired_outcomes": outcomes})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--anchors", type=Path, default=ROOT / "data/research-v3/primevul-anchor-pairs.json")
    parser.add_argument("--stable", type=Path, default=ROOT / "artifacts/full")
    parser.add_argument("--dependency", type=Path, default=ROOT / "artifacts/hybrid/dependency-ablation/ast-cfg-dependencies")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(4)
    evaluate(args.directory, args.index, args.anchors, args.stable, args.dependency, args.output)


if __name__ == "__main__":
    main()
