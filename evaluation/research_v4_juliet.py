"""Audit Juliet metadata and input views on grouped synthetic development only."""

import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation.research_v4_shortcuts import fit_view, grouped_results, source_views
from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.juliet_pairs import SOURCE_PRESERVED, load_split, rank
from training.research_v3_data import PROTOCOL


def view_rows(pairs):
    return [(label, pair.family, source_views(code, pair.family)) for pair in pairs
            for label, code in ((1, pair.before), (0, pair.comparison))]


def dataset_control(index_path, synthetic):
    index = json.loads(index_path.read_bytes())
    if index.get("protocol") != PROTOCOL or index.get("dataset") != "diversevul":
        raise ValueError("Use the grouped real development index.")
    folds = {}
    prevalence = {}
    for name in ("train", "calibration", "validation"):
        real_labels = [label for _, _, label in index[name]]
        synthetic_labels = [row[0] for row in synthetic[name]]
        prevalence[name] = {source: {"functions": len(labels), "positives": sum(labels)} for source, labels in
                            (("diversevul", real_labels), ("juliet", synthetic_labels))}
        folds[name] = [(label, f"diversevul-{i}", {"dataset": {"diversevul": 1}}) for i, label in enumerate(real_labels)]
        folds[name].extend((label, family, {"dataset": {"juliet": 1}}) for label, family, _ in synthetic[name])
    # This mixed-origin control diagnoses prevalence leakage. Its cohort does not estimate real-world performance.
    result = fit_view(folds["train"], folds["calibration"], folds["validation"], "dataset")
    result.pop("variation_interval_95pct")  # The real component uses offsets and has no project identities here.
    return {"source_prevalence": prevalence, "mixed_origin_diagnostic": result}


def audit(directory, manifest, real_index):
    if json.loads(manifest.read_bytes()).get("protocol") != SOURCE_PRESERVED:
        raise ValueError("The source-preserved Juliet protocol is required.")
    training = load_split(directory, manifest, "train")
    validation = load_split(directory, manifest, "validation")
    fitting, calibration = [], []
    for pair in training:
        (calibration if int(rank(f"calibration-v4:{pair.family}")[:8], 16) % 5 == 0 else fitting).append(pair)
    cases = {"train": fitting, "calibration": calibration, "validation": validation}
    rows = {name: view_rows(pairs) for name, pairs in cases.items()}
    views = rows["train"][0][2]
    report = grouped_results(rows, views, paired=True)
    return {"protocol": SOURCE_PRESERVED, "manifest_sha256": digest(manifest), "models": report,
            "grouping": "Original training families allocated to train and calibration. Original synthetic validation families reused.",
            "folds": {name: {"families": len({pair.family for pair in pairs}), "pairs": len(pairs),
                             "cwe_support": dict(Counter(pair.cwe for pair in pairs))} for name, pairs in cases.items()},
            "dataset_origin_control": dataset_control(real_index, rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/research-v4/juliet-source.json")
    parser.add_argument("--real-index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_json(args.output, audit(args.directory, args.manifest, args.real_index))


if __name__ == "__main__":
    main()
