"""Measure how much V3 performance can come from function length alone."""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluation.research_v2_final import intervals
from training.acquire_v2 import digest
from training.data import ROOT, tokens, write_json
from training.gpu_finetune_v2 import measures
from training.research_v2_data import project_key, raw_rows
from training.research_v3_data import PROTOCOL
from training.research_v3_objectives import calculate, calibration_metrics, fit_calibration, operating_point


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    index = json.loads(args.index.read_bytes())
    if index.get("protocol") != PROTOCOL or index.get("dataset") != "diversevul":
        raise ValueError("The V3 development index is required.")
    splits = {name: [] for name in ("train", "calibration", "validation")}
    wanted = {(shard, offset): (fold, label) for fold in splits for shard, offset, label in index[fold]}
    for shard, offset, raw in raw_rows(args.directory, "diversevul"):
        match = wanted.pop((shard, offset), None)
        if match is None:
            continue
        fold, label = match
        if label != raw["target"]:
            raise ValueError("A known development label changed.")
        text = raw["func"]
        splits[fold].append((label, len(tokens(text)), len(text.splitlines()), project_key(raw["project"])))
    if wanted:
        raise ValueError("Development source locators are missing.")

    def make_arrays(rows):
        return (np.asarray([label for label, *_ in rows]),
                np.log1p(np.asarray([(count, lines) for _, count, lines, _ in rows])))

    train_y, train_x = make_arrays(splits["train"])
    cal_y, cal_x = make_arrays(splits["calibration"])
    y, x = make_arrays(splits["validation"])
    model = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", random_state=2026))
    model.fit(train_x, train_y)
    cal = model.predict_proba(cal_x)[:, 1]
    raw = model.predict_proba(x)[:, 1]
    scale = fit_calibration(cal_y, cal)
    threshold = operating_point(cal_y, calculate(cal, scale))
    scores = calculate(raw, scale)
    write_json(args.output, {"protocol": PROTOCOL, "index_sha256": digest(args.index), "features": ["log C tokens", "log lines"],
                             "threshold": threshold, "calibration_transform": scale,
                             "validation": measures(y, scores, threshold), "calibration": measures(cal_y, calculate(cal, scale), threshold),
                             "validation_calibration": calibration_metrics(y, raw, scores),
                             "project_bootstrap_95pct": intervals(y, scores >= threshold, [row[3] for row in splits["validation"]]),
                             "median_lexical_tokens": {name: {label: float(np.median([row[1] for row in rows if row[0] == label]))
                                                              for label in (0, 1)} for name, rows in splits.items()}})


if __name__ == "__main__":
    main()
