"""Build a same-size V3 training control with negatives matched on lexical length."""

import argparse
from bisect import bisect_left
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.stats import ks_2samp

from training.acquire_v2 import digest
from training.data import ROOT, tokens, write_json
from training.research_v2_data import project_key, raw_rows
from training.research_v3_data import PROTOCOL


def match_lengths(positive_lengths, negative_lengths, ratio):
    """Greedily pick the closest available length for each positive, without replacement."""
    if not positive_lengths or ratio < 1 or len(negative_lengths) < ratio * len(positive_lengths):
        raise ValueError("Insufficient candidate lengths for the requested match.")
    remaining = sorted(range(len(negative_lengths)), key=negative_lengths.__getitem__)
    lengths = [negative_lengths[index] for index in remaining]
    selected = []
    for target in sorted(positive_lengths):
        for _ in range(ratio):
            after = bisect_left(lengths, target)
            adjacent = range(max(0, after - 1), min(len(lengths), after + 1))
            match = min(adjacent, key=lambda index: (abs(lengths[index] - target), index))
            lengths.pop(match)
            selected.append(remaining.pop(match))
    return selected


def summary(positive, negative):
    return {"positive": len(positive), "negative": len(negative),
            "positive_quantiles": np.quantile(positive, [0, .25, .5, .75, .9, 1]).tolist(),
            "negative_quantiles": np.quantile(negative, [0, .25, .5, .75, .9, 1]).tolist(),
            "ks_distance": float(ks_2samp(positive, negative, method="asymp").statistic)}


def build(directory, source, output, report):
    index = json.loads(source.read_bytes())
    if index.get("protocol") != PROTOCOL or index.get("dataset") != "diversevul":
        raise ValueError("Supply the grouped V3 development index.")
    expanded, baseline = (set(map(tuple, index[name])) for name in ("train", "baseline_train"))
    positives = {row for row in expanded if row[2] == 1}
    if not baseline <= expanded or positives != {row for row in baseline if row[2] == 1}:
        raise ValueError("The baseline and expanded cohorts must share all positives.")
    if len(baseline) != 5 * len(positives) or any(row[2] not in (0, 1) for row in expanded):
        raise ValueError("Expected four baseline negatives per positive with binary labels.")
    wanted = {(shard, offset): label for shard, offset, label in expanded}
    lengths, projects = {}, {}
    for shard, offset, raw in raw_rows(directory, "diversevul"):
        label = wanted.pop((shard, offset), None)
        if label is None:
            continue
        if raw["target"] != label:
            raise ValueError("A known training label changed.")
        key = (shard, offset, label)
        lengths[key] = len(tokens(raw["func"]))
        projects[key] = project_key(raw["project"])
    if wanted:
        raise ValueError("V3 training locators are missing.")
    negatives = sorted(expanded - positives, key=lambda row: sha256(f"length-match-2026:{row}".encode()).hexdigest())
    positive_lengths = [lengths[row] for row in positives]
    negative_lengths = [lengths[row] for row in negatives]
    selected = match_lengths(positive_lengths, negative_lengths, 4)
    matched = positives | {negatives[i] for i in selected}
    index["train"] = [row for row in index["train"] if tuple(row) in matched]
    index["training_variant"] = "length-matched-4-to-1"
    write_json(output, index, newline="\n")
    write_json(report, {
        "protocol": PROTOCOL, "source_index_sha256": digest(source), "index_sha256": digest(output),
        "algorithm": "nearest lexical token count without replacement, four per positive, shortest targets first",
        "quantiles": [0, .25, .5, .75, .9, 1], "baseline_negative_overlap": len((matched & baseline) - positives),
        "baseline": {**summary(positive_lengths, [lengths[row] for row in baseline - positives]),
                     "projects": len({projects[row] for row in baseline})},
        "expanded": {**summary(positive_lengths, negative_lengths), "projects": len({projects[row] for row in expanded})},
        "matched": {**summary(positive_lengths, [negative_lengths[i] for i in selected]),
                    "projects": len({projects[row] for row in matched})},
        "evaluation_folds": {name: len(index[name]) for name in ("calibration", "validation")},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    build(args.directory, args.index, args.output, args.report)


if __name__ == "__main__":
    main()
