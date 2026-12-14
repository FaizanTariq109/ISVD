"""Measure whether function linkage alone identifies Juliet validation labels."""

import argparse
import json
from pathlib import Path
import re

from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.juliet_pairs import load_split


def validate_linkage(rows):
    tp = fp = tn = fn = ordered = reversed_pairs = 0
    for pair in rows:
        flagged_before = re.match(r"\s*static\b", pair.before) is None
        flagged_after = re.match(r"\s*static\b", pair.comparison) is None
        tp += flagged_before
        fn += not flagged_before
        fp += flagged_after
        tn += not flagged_after
        ordered += flagged_before and not flagged_after
        reversed_pairs += flagged_after and not flagged_before
    denominator = 2 * tp + fp + fn
    return {"pairs": len(rows), "confusion_matrix": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
            "f1": 2 * tp / denominator if denominator else 0.0, "ordered_pairs": ordered,
            "reversed_pairs": reversed_pairs, "tied_pairs": len(rows) - ordered - reversed_pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--manifests", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = []
    for manifest in args.manifests:
        protocol = json.loads(manifest.read_bytes())["protocol"]
        rows = load_split(args.directory, manifest, "validation")
        results.append({"protocol": protocol, "manifest_sha256": digest(manifest), **validate_linkage(rows)})
    write_json(args.output, {"partition": "synthetic_validation_only",
                             "rule": "predict positive when the function does not start with static", "results": results})


if __name__ == "__main__":
    main()
