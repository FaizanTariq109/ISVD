"""Measure superficial signals in project-disjoint development data without editing C."""

import argparse
from collections import Counter
import json
from math import log1p
from pathlib import Path
import re

import numpy as np
from sklearn.feature_extraction import FeatureHasher
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

from evaluation.research_v2_final import intervals
from isvd.source import function_name, function_nodes, parse
from training.acquire_v2 import digest
from training.data import ROOT, TOKEN, write_json
from training.gpu_finetune_v2 import measures
from training.research_v2_data import project_key, raw_rows
from training.research_v3_data import PROTOCOL
from training.research_v3_objectives import calculate, fit_calibration, operating_point

WORDS = re.compile(r"[A-Za-z][a-z]*|[0-9]+")
STORAGE = {"static", "extern", "register", "auto", "_Thread_local", "thread_local", "typedef"}


def walk(node):
    yield node
    for child in node.named_children:
        yield from walk(child)


def log_counts(items):
    return {key: log1p(value) for key, value in Counter(items).items()}


def words(text):
    return [value.lower() for value in WORDS.findall(text)]


def source_views(text, group):
    tree = parse(text)
    fn, = function_nodes(tree.root_node)
    nodes = list(walk(fn))
    name = function_name(fn)
    comments = [node.text.decode() for node in nodes if node.type == "comment"]
    raw = TOKEN.findall(text)
    lexemes = [token for token in raw if not token.startswith(("//", "/*"))]
    body = fn.child_by_field_name("body")
    body_lexemes = [token for token in TOKEN.findall(body.text.decode()) if not token.startswith(("//", "/*"))]
    calls = [node.child_by_field_name("function") for node in nodes if node.type == "call_expression"]
    direct_calls = [node.text.decode() for node in calls if node is not None and node.type == "identifier"]
    identifiers = [node.text.decode() for node in nodes if node.type == "identifier" and node.text.decode() != name]
    spaces = [len(line) - len(line.lstrip(" \t")) for line in text.splitlines() if line.strip()]
    return {
        "length": {"tokens": log1p(len(lexemes)), "lines": log1p(len(text.splitlines()))},
        "formatting": {"tab_fraction": text.count("\t") / max(1, len(text)),
                       "space_fraction": text.count(" ") / max(1, len(text)),
                       "blank_line_fraction": sum(not line.strip() for line in text.splitlines()) / max(1, len(text.splitlines())),
                       "mean_indent": log1p(float(np.mean(spaces)) if spaces else 0),
                       "mean_line_width": log1p(len(text) / max(1, len(text.splitlines()))),
                       "trailing_space_fraction": sum(line.endswith((" ", "\t")) for line in text.splitlines()) / max(1, len(text.splitlines()))},
        "function_name": log_counts(words(name)),
        "other_identifiers": log_counts(word for name in identifiers for word in words(name)),
        "comments": log_counts(word for comment in comments for word in words(comment)),
        "storage": {**log_counts(node.text.decode() for node in nodes if node.type == "storage_class_specifier"),
                    **{f"outer::{node.text.decode()}": 1 for node in fn.named_children
                       if node.type == "storage_class_specifier" and node.text.decode() in STORAGE}},
        "direct_calls": {**log_counts(direct_calls), "!call_count": log1p(len(calls))},
        "group_identity": {group: 1},
        "raw_lexical": log_counts(word for token in raw for word in (words(token) if token.startswith(("//", "/*")) else [token])),
        "comment_free_lexical": log_counts(lexemes),
        "body_lexical": log_counts(body_lexemes),
    }


def fold_rows(directory, indexes):
    wanted = {}
    for name, values in indexes.items():
        for shard, offset, label in values:
            wanted.setdefault((shard, offset), []).append((name, label))
    splits = {name: [] for name in indexes}
    for shard, offset, raw in raw_rows(directory, "diversevul"):
        memberships = wanted.pop((shard, offset), ())
        if not memberships:
            continue
        project = project_key(raw["project"])
        views = source_views(raw["func"], project)
        for split, label in memberships:
            if label != raw["target"]:
                raise ValueError("A frozen development label changed.")
            splits[split].append((label, project, views))
    if wanted:
        raise ValueError("Frozen development rows are missing.")
    return splits


def fit_view(train, calibration, validation, view, *, paired=False):
    hasher = FeatureHasher(n_features=2**17, input_type="dict", alternate_sign=False)

    def features(rows):
        return np.array([row[0] for row in rows]), hasher.transform(row[2][view] for row in rows)

    y_train, x_train = features(train)
    y_cal, x_cal = features(calibration)
    y, x = features(validation)
    if any(len(set(labels)) != 2 for labels in (y_train, y_cal, y)):
        raise ValueError("Each development fold requires both labels.")
    model = LogisticRegression(class_weight="balanced", random_state=2026, solver="liblinear", max_iter=400)
    model.fit(x_train, y_train)
    cal = model.predict_proba(x_cal)[:, 1]
    scores = model.predict_proba(x)[:, 1]
    scaling = fit_calibration(y_cal, cal)
    threshold = operating_point(y_cal, calculate(cal, scaling))
    calibrated = calculate(scores, scaling)
    result = {"threshold": threshold, "metrics": measures(y, calibrated, threshold),
              "variation_interval_95pct": intervals(y, calibrated >= threshold, [row[1] for row in validation]),
              "raw_ranking": {"roc_auc": float(roc_auc_score(y, scores)),
                              "average_precision": float(average_precision_score(y, scores))},
              "distinct_raw_validation_scores": len(np.unique(scores)), "calibration_slope": scaling["slope"]}
    if paired:
        if not np.all(y[::2] == 1) or not np.all(y[1::2] == 0):
            raise ValueError("Expected original and comparison pair order.")
        before, after = calibrated[::2], calibrated[1::2]
        result["paired"] = {"pairs": len(before), "ordered": int((before > after).sum()), "ties": int((before == after).sum()),
                            "raw_ordered": int((scores[::2] > scores[1::2]).sum()),
                            "both_correct": int(((before >= threshold) & (after < threshold)).sum()),
                            "median_margin": float(np.median(before - after))}
    return result


def grouped_results(rows, views, *, paired=False):
    folds = [rows[name] for name in ("train", "calibration", "validation")]
    groups = [{row[1] for row in fold} for fold in folds]
    if any(groups[a] & groups[b] for a, b in ((0, 1), (0, 2), (1, 2))):
        raise ValueError("Development folds share an evaluation group.")
    return {view: fit_view(*folds, view, paired=paired) for view in views}


def real_audit(directory, index_path, matched_path):
    index = json.loads(index_path.read_bytes())
    matched = json.loads(matched_path.read_bytes())
    if (any(header.get("protocol") != PROTOCOL or header.get("dataset") != "diversevul" for header in (index, matched))
            or any(index[name] != matched[name] for name in ("calibration", "validation"))
            or not set(map(tuple, matched["train"])) <= set(map(tuple, index["train"]))):
        raise ValueError("The V3 development index and its matched subset are required.")
    rows = fold_rows(directory, {**{name: index[name] for name in ("train", "calibration", "validation")},
                                 "length_matched": matched["train"]})
    views = rows["train"][0][2]
    fit, remainder = train_test_split(rows["train"], test_size=.4, random_state=2026,
                                      stratify=[row[0] for row in rows["train"]])
    calibration, validation = train_test_split(remainder, test_size=.5, random_state=2026,
                                                stratify=[row[0] for row in remainder])
    return {"development_sha256": digest(index_path), "matched_development_sha256": digest(matched_path),
            "grouped": grouped_results(rows, views),
            "length_matched_training": grouped_results({**rows, "train": rows["length_matched"]},
                                                       ("length", "raw_lexical", "comment_free_lexical", "body_lexical")),
            "row_shuffled_training_only_project_control": fit_view(fit, calibration, validation, "group_identity"),
            "folds": {name: {"rows": len(fold), "positives": sum(row[0] for row in fold),
                             "projects": len({row[1] for row in fold})} for name, fold in rows.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--matched", type=Path, default=ROOT / "data/research-v3/length-matched-index.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    write_json(args.output, real_audit(args.directory, args.index, args.matched))


if __name__ == "__main__":
    main()
