"""Audit a pinned public paired training release without importing new source into V3."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from isvd.source import InputError, validate
from training.acquire_v2 import digest
from training.data import ROOT, tokens, write_json
from training.research_v2_data import cwe_ids, project_key, raw_rows
from training.research_v3_data import PROTOCOL

PUBLIC_SHA256 = "1b2853c09ac10b5b60d8e995cbf4461b65414dcf90e0cc5086b788caeae1aaaa"


@dataclass(frozen=True)
class Candidate:
    offset: int
    code: str
    cwes: tuple
    cve: str
    origin: str = "primevul"


def text_key(text):
    return sha256("\x1f".join(tokens(text)).encode()).digest()


def anchor_map(directory, index):
    contents = json.loads(index.read_bytes())
    if contents.get("protocol") != PROTOCOL or contents.get("dataset") != "diversevul":
        raise ValueError("The V3 development index is required.")
    selection = {(shard, offset): (fold, label) for fold in ("train", "validation", "calibration")
                 for shard, offset, label in contents[fold]}
    members = {}
    for shard, offset, row in raw_rows(directory, "diversevul"):
        present = selection.pop((shard, offset), None)
        if present:
            fold, label = present
            if label != row["target"]:
                raise ValueError("The anchor label changed.")
            key = (project_key(row["project"]), str(row["commit_id"]).lower(), label, text_key(row["func"]))
            if key in members and members[key][0] != fold:
                raise ValueError("A content/commit anchor crosses V3 folds.")
            members[key] = (fold, shard, offset)
    if selection:
        raise ValueError("Some V3 locators are missing.")
    return members


def candidate_records(path):
    summary = Counter()
    groups = defaultdict(lambda: {0: {}, 1: {}})
    with path.open(encoding="utf-8") as reader:
        for offset, line in enumerate(reader):
            row = json.loads(line)
            summary["raw_rows"] += 1
            name = str(row.get("file_name") or "").replace("\\", "/")
            if not name.lower().endswith(".c"):
                summary["other_or_missing_language"] += 1
                continue
            label = row.get("target")
            project = project_key(row.get("project"))
            commit = str(row.get("commit_id")).lower()
            if label not in (0, 1) or not project or not re.fullmatch(r"[a-f0-9]{40}", commit):
                summary["missing_group_metadata_or_label"] += 1
                continue
            try:
                source = validate(row["func"].encode())
            except (InputError, KeyError, AttributeError):
                summary["unsupported_single_function"] += 1
                continue
            summary[f"scoped_label_{label}"] += 1
            group_key = (project, commit, name, source.function)
            fingerprint = text_key(source.text)
            choices = groups[group_key][label]
            if fingerprint in choices:
                summary["duplicate_same_label_candidate"] += 1
            choices.setdefault(fingerprint, Candidate(offset, source.text, cwe_ids(row.get("cwe")), str(row.get("cve", ""))))
    pairs = []
    for group, pair in groups.items():
        if not pair[0] or not pair[1]:
            summary["one_label_only"] += 1
            continue
        if len(pair[0]) != 1 or len(pair[1]) != 1:
            summary["ambiguous_group"] += 1
            continue
        before, after = next(iter(pair[1])), next(iter(pair[0]))
        if before == after:
            summary["identical_cross_label"] += 1
            continue
        pairs.append((group[:2], before, after, pair[1][before], pair[0][after]))
    return pairs, summary


def candidate_pairs(path):
    rows, counts = candidate_records(path)
    return [(group, before, after, positive.cwes) for group, before, after, positive, _ in rows], counts


def audit(directory, source, index, output, report):
    if digest(source) != PUBLIC_SHA256:
        raise ValueError("The PrimeVul paired training file differs from the pinned artifact.")
    anchors = anchor_map(directory, index)
    pairs, counts = candidate_pairs(source)
    artifacts = {"train": [], "validation": [], "calibration": []}
    for keys, before, after, cwes in pairs:
        first = anchors.get((*keys, 1, before))
        second = anchors.get((*keys, 0, after))
        if first is None or second is None or first[0] != second[0]:
            counts["unable_to_prove_existing_group_for_both_sides"] += 1
            continue
        artifacts[first[0]].append({"before": first[1:], "after": second[1:], "cwes": cwes})
    write_json(output, {"protocol": "primevul-paired-training-intersection-v1", "development_sha256": digest(index),
                        "splits": artifacts})
    result = {"scope": "public_primevul_paired_train_only", "source_sha256": PUBLIC_SHA256,
              "compatible_pairs": len(pairs), "compatible_projects": len({keys[0] for keys, *_ in pairs}),
              "compatible_cwe_support": dict(Counter(cwe for _, _, _, cwes in pairs for cwe in cwes)),
              "counts": dict(counts), "admitted_pairs": {name: len(members) for name, members in artifacts.items()}}
    write_json(report, result)
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--source", type=Path, default=ROOT / "data/research-v3/primevul-train-paired.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "data/research-v3/primevul-anchor-pairs.json")
    parser.add_argument("--report", type=Path, default=ROOT / "data/research-v3/primevul-pair-audit.json")
    args = parser.parse_args()
    audit(args.directory, args.source, args.index, args.output, args.report)


if __name__ == "__main__":
    main()
