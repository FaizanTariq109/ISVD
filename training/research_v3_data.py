"""Expand the proven DiverseVul development groups without loading the sealed cohort."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from isvd.source import InputError, validate
from training.acquire_v2 import digest
from training.data import ROOT, shingle_set, write_json
from training.research_v2_data import (Example, cwe_ids, history, normalized_hash, project_key, raw_rows,
                                      signature, summarize, write_development_index)

PROTOCOL = "isvd-real-c-v3"
V2_INDEX_SHA256 = "4119183e06e43a1989d40a392e0596f87dcba3d0053bb863681d6bb4a6ae6ddb"
GROUP_NAMESPACE = "isvd-v3-calibration"
JACCARD_PERCENT = 88


class CloneIndex:
    """Exact prefix-filter search for shingle Jaccard >= .88 between development folds."""

    def __init__(self, codes):
        self.shingles = [shingle_set(signature(code)) for code in codes]
        self.frequency = Counter(token for row in self.shingles for token in row)
        self.postings = defaultdict(list)
        for index, row in enumerate(self.shingles):
            for token in self.prefix(row):
                self.postings[token].append(index)

    def prefix(self, row):
        required = (JACCARD_PERCENT * len(row) + 99) // 100
        return sorted(row, key=lambda token: (self.frequency[token], token))[:len(row) - required + 1]

    def contains(self, code):
        row = shingle_set(signature(code))
        candidates = {index for token in self.prefix(row) for index in self.postings.get(token, ())}
        for index in candidates:
            other = self.shingles[index]
            if min(len(row), len(other)) * 100 < JACCARD_PERCENT * max(len(row), len(other)):
                continue
            shared = len(row & other)
            if 100 * shared >= JACCARD_PERCENT * (len(row) + len(other) - shared):
                return True
        return False


def fold(project):
    return "calibration" if int(sha256(f"{GROUP_NAMESPACE}:{project}".encode()).hexdigest()[:8], 16) % 3 == 0 else "validation"


def anchors(directory, index):
    wanted = {(shard, offset): (name, target) for name in ("train", "validation")
              for shard, offset, target in index[name]}
    result = {"train": [], "calibration": [], "validation": []}
    for shard, offset, raw in raw_rows(directory, "diversevul"):
        pick = wanted.pop((shard, offset), None)
        if pick is None:
            continue
        name, target = pick
        if raw["target"] != target:
            raise ValueError("V2 labels no longer match the pinned corpus.")
        row = make_example(shard, offset, raw)
        result[name if name == "train" else fold(row.project)].append(row)
    if wanted:
        raise ValueError("V2 development locators are missing.")
    return result


def make_example(shard, offset, row):
    source = validate(row["func"].encode())
    return Example(shard, offset, project_key(row["project"]), str(row["commit_id"]).lower(),
                   int(row["target"]), cwe_ids(row["cwe"]), source.text)


def overlap_index(rows):
    return ({normalized_hash(row.code) for row in rows}, {row.commit for row in rows},
            CloneIndex(row.code for row in rows))


def exclude_overlap(references, candidates):
    shapes, commits, near = overlap_index(references)
    return [row for row in candidates if row.commit not in commits and normalized_hash(row.code) not in shapes
            and not near.contains(row.code)]


def grow(directory, baseline, evaluation, excluded_commits):
    projects = {row.project for row in baseline}
    held_projects = {row.project for row in evaluation}
    if projects & held_projects:
        raise ValueError("Training and evaluation project anchors overlap.")
    held_shapes, held_commits, held_near = overlap_index(evaluation)
    if any(row.commit in held_commits or normalized_hash(row.code) in held_shapes for row in baseline):
        raise ValueError("V2 training anchors overlap V3 evaluation anchors.")
    baseline_shapes = {normalized_hash(row.code) for row in baseline}
    # A new negative is excluded if any positive in the source corpus shares its normalized shape.
    all_positive_shapes = set()
    additions = {}
    counts = Counter()
    for shard, offset, raw in raw_rows(directory, "diversevul"):
        label = raw["target"]
        if label != 1 and (label != 0 or project_key(raw["project"]) not in projects):
            continue
        if not isinstance(raw["func"], str):
            continue
        try:
            row = make_example(shard, offset, raw)
        except InputError:
            counts["unsupported"] += 1
            continue
        code_shape = normalized_hash(row.code)
        if label == 1:
            all_positive_shapes.add(code_shape)
            continue
        if code_shape in baseline_shapes:
            counts["original_or_exact_clone"] += 1
            continue
        if row.commit in held_commits or row.commit in excluded_commits or not re.fullmatch(r"[a-f0-9]{40}", row.commit):
            counts["excluded_commit"] += 1
            continue
        if code_shape in held_shapes or held_near.contains(row.code):
            counts["evaluation_clone"] += 1
            continue
        if code_shape in additions:
            counts["additional_exact_duplicate"] += 1
            continue
        additions[code_shape] = row
    counts["conflicting_positive_shape"] = len(additions.keys() & all_positive_shapes)
    return [row for shape, row in additions.items() if shape not in all_positive_shapes], counts


def prepare(directory, historical_data, original, output, report):
    if digest(original) != V2_INDEX_SHA256:
        raise ValueError("The checked-in V2 development index is required.")
    base = json.loads(original.read_bytes())
    rows = anchors(directory, base)
    rows["calibration"] = exclude_overlap(rows["train"], rows["calibration"])
    rows["validation"] = exclude_overlap(rows["train"] + rows["calibration"], rows["validation"])
    _, old_commits, _ = history(historical_data)
    # Use the complete public commit column as an exclusion envelope. No Big-Vul code or labels enter V3.
    excluded = old_commits | {str(row["commit_id"]).lower() for _, _, row in
                              raw_rows(directory, "bigvul", columns=("commit_id",))}
    print("Development anchors resolved. Screening additional training negatives.", flush=True)
    extra, counts = grow(directory, rows["train"], rows["calibration"] + rows["validation"], excluded)
    for partition in rows.values():
        if {row.label for row in partition} != {0, 1}:
            raise ValueError("Each development partition needs both classes.")
    def locators(partition):
        return [[row.shard, row.offset, row.label] for row in partition]

    index = {"dataset": "diversevul", "protocol": PROTOCOL, "parent_index_sha256": V2_INDEX_SHA256,
             "test_commitment": base["test_commitment"], "baseline_train": locators(rows["train"]),
             "train": locators(rows["train"] + extra), "calibration": locators(rows["calibration"]),
             "validation": locators(rows["validation"])}
    write_development_index(output, index)
    summary = {"protocol": PROTOCOL, "development_index_sha256": digest(output), "baseline_train": summarize(rows["train"]),
               "train": summarize(rows["train"] + extra), "new_negatives": len(extra), "screening_counts": dict(counts),
               "validation_removed_from_v2": len(base["validation"]) - len(rows["validation"]) - len(rows["calibration"]),
               "cross_development_clone_jaccard_percent": JACCARD_PERCENT, "calibration": summarize(rows["calibration"]),
               "validation": summarize(rows["validation"])}
    write_json(report, summary)
    print(json.dumps({name: summary[name]["count"] for name in ("baseline_train", "train", "validation", "calibration")}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--historical-data", type=Path, default=ROOT / "data")
    parser.add_argument("--original", type=Path, default=ROOT / "configs/research-v2-development.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/research-v2/manifests/development-v3.json")
    parser.add_argument("--report", type=Path, default=ROOT / "data/research-v2/manifests/dataset-audit-v3.json")
    args = parser.parse_args()
    prepare(args.directory, args.historical_data, args.original, args.output, args.report)


if __name__ == "__main__":
    main()
