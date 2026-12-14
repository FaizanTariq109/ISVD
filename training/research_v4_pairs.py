"""Audit expanded development pairs with the original reservation's exclusion envelope."""

import argparse
import ast
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

import pyarrow.parquet as parquet

from isvd.source import InputError, function_nodes, parse, validate
from training.acquire_v2 import digest
from training.data import ROOT, tokens, write_json
from training.primevul_pair_audit import Candidate, PUBLIC_SHA256, candidate_records, text_key
from training.research_v2_data import normalized_hash, project_key, raw_rows
from training.research_v3_data import CloneIndex, PROTOCOL

PAIR_PROTOCOL = "isvd-development-pairs-v4"
FOLDS = ("validation", "calibration", "train")
MEGAVUL = {
    "train-00000-of-00002.parquet": "20fc477e9c68c978da2b894324c363f714271a86419c5d22727e850b3b05dd0e",
    "train-00001-of-00002.parquet": "cc2ecfdcfc5fb7befe4b5841aa4513a53545aba9299caf70d35ee4bb29327832",
}


@dataclass(frozen=True)
class ReviewPair:
    before: str
    comparison: str
    cwe: str


def load_review_splits(source, manifest_path, development_index, megavul=None):
    """Resolve audited public source locators for a matched training comparison."""
    manifest = json.loads(manifest_path.read_bytes())
    if (manifest.get("protocol") != PAIR_PROTOCOL or digest(source) != PUBLIC_SHA256
            or manifest.get("development_sha256") != digest(development_index)
            or manifest.get("sources", {}).get("primevul", {}).get("sha256") != PUBLIC_SHA256):
        raise ValueError("The pair source or grouped development digest changed.")
    splits = manifest["splits"]
    selections = {offset for fold in FOLDS for pair in splits[fold] for offset in (pair["before"], pair["after"])
                  if pair["origin"] == "primevul"}
    loaded = {}
    with source.open(encoding="utf-8") as reader:
        for offset, line in enumerate(reader):
            if offset in selections:
                loaded[offset] = json.loads(line)
    extra_selections = defaultdict(set)
    for fold in FOLDS:
        for pair in splits[fold]:
            if pair["origin"] != "primevul":
                extra_selections[pair["origin"]].add(pair["before"])
    extra_loaded = {}
    for name, offsets in extra_selections.items():
        if megavul is None or name not in MEGAVUL or digest(megavul / name) != MEGAVUL[name]:
            raise ValueError("The admitted pairs require their pinned MegaVul shard.")
        position = 0
        for batch in parquet.ParquetFile(megavul / name).iter_batches(batch_size=1024,
                                                                    columns=["vulnerable_code", "fixed_code"]):
            for row in batch.to_pylist():
                if position in offsets:
                    extra_loaded[name, position] = row["vulnerable_code"], row["fixed_code"]
                position += 1
    resolved, used = {}, set()
    for fold in FOLDS:
        pairs = []
        for pair in splits[fold]:
            origin = pair["origin"]
            offsets = (pair["before"], pair["after"])
            keys = {(origin, offset) for offset in offsets}
            if used & keys:
                raise ValueError("A source row appears in more than one admitted pair.")
            used.update(keys)
            if origin == "primevul":
                before, after = (loaded[offset] for offset in offsets)
                provenance = ("project", "commit_id", "file_name", "cve")
                if ((before["target"], after["target"]) != (1, 0)
                        or any(before[key] != after[key] for key in provenance)):
                    raise ValueError("The pair labels or provenance failed validation.")
                first, second = before["func"], after["func"]
            else:
                if offsets[0] != offsets[1]:
                    raise ValueError("Both MegaVul sides must come from one row.")
                first, second = extra_loaded[origin, offsets[0]]
            pairs.append(ReviewPair(validate(first.encode()).text, validate(second.encode()).text,
                                    pair["cwes"][0] if len(pair["cwes"]) == 1 else ""))
        resolved[fold] = pairs
    return resolved


def single_c_file(value):
    try:
        paths = ast.literal_eval(value)
    except (SyntaxError, ValueError, TypeError):
        return False
    return isinstance(paths, list) and len(paths) == 1 and isinstance(paths[0], str) and paths[0].lower().endswith(".c")


def repository_commit(url):
    if not isinstance(url, str):
        return "", ""
    location = urlsplit(url)
    parts = location.path.strip("/").split("/")
    if location.scheme not in ("http", "https") or "commit" not in parts:
        return "", ""
    marker = parts.index("commit")
    reference = parts[marker + 1] if marker + 1 < len(parts) else parse_qs(location.query).get("id", [""])[0]
    commit = reference.lower()
    if not marker or not re.fullmatch(r"[a-f0-9]{40}", commit):
        return "", ""
    return project_key("/".join(parts[:marker]).removesuffix("/-")), commit


def megavul_records(directory):
    records, counts = [], Counter()
    columns = ("cve_id", "language", "file_paths", "vulnerable_code", "fixed_code", "repo_url", "hash", "cwe_id")
    for name, expected in MEGAVUL.items():
        path = directory / name
        if digest(path) != expected:
            raise ValueError("MegaVul does not match the pinned shard digest.")
        offset = 0
        for batch in parquet.ParquetFile(path).iter_batches(batch_size=1024, columns=list(columns)):
            for row in batch.to_pylist():
                count = offset
                offset += 1
                counts["rows"] += 1
                if not row["vulnerable_code"] or not row["fixed_code"]:
                    continue
                counts["two_sided_rows"] += 1
                if row["language"] != "C" or not single_c_file(row["file_paths"]):
                    counts["outside_single_c_file"] += 1
                    continue
                project, commit = repository_commit(row["repo_url"])
                cve = row["cve_id"] or ""
                if not project or not re.fullmatch(r"CVE-\d{4}-\d{4,}", cve):
                    counts["missing_commit_project_or_cve"] += 1
                    continue
                counts["mirror_hash_differs_from_commit_url"] += row["hash"] != commit
                try:
                    before, after = [validate(row[field].encode()) for field in ("vulnerable_code", "fixed_code")]
                except InputError:
                    counts["unsupported_function"] += 1
                    continue
                if before.function != after.function or text_key(before.text) == text_key(after.text):
                    counts["renamed_or_identical_function"] += 1
                    continue
                cwes = tuple(sorted(set(re.findall(r"CWE-\d+", row["cwe_id"] or ""))))
                records.append(((project, commit), text_key(before.text), text_key(after.text),
                                Candidate(count, before.text, cwes, cve, name), Candidate(count, after.text, (), cve, name)))
    return records, counts


def body_tokens(code):
    fn, = function_nodes(parse(code).root_node)
    return tokens(fn.child_by_field_name("body").text.decode())


def admission(directory, index, pairs):
    wanted = {(shard, offset): (fold, label) for fold in FOLDS for shard, offset, label in index[fold]}
    targets = {(project, commit, label, fingerprint) for (project, commit), before, after, _, _ in pairs
               for label, fingerprint in ((1, before), (0, after))}
    projects, references = {}, defaultdict(list)
    confirmed = {}
    shape_labels = defaultdict(set)
    target_shapes = {normalized_hash(side.code) for row in pairs for side in row[-2:]}
    for shard, offset, raw in raw_rows(directory, "diversevul"):
        project = project_key(raw["project"])
        label = raw["target"]
        fold_label = wanted.pop((shard, offset), None)
        if fold_label is not None:
            fold, expected = fold_label
            if expected != label or projects.get(project, fold) != fold:
                raise ValueError("The published development grouping changed.")
            projects[project] = fold
            references[fold].append(raw["func"])
        if label not in (0, 1) or not isinstance(raw["func"], str):
            continue
        shape = normalized_hash(raw["func"])
        if shape not in target_shapes:
            continue
        try:
            scoped = validate(raw["func"].encode()).text
        except InputError:
            continue
        shape_labels[shape].add(label)
        key = (project, str(raw["commit_id"]).lower(), label, text_key(scoped))
        if key in targets:
            confirmed[key] = shape
    if wanted:
        raise ValueError("The published development references are missing.")
    return projects, references, {key for key, shape in confirmed.items() if len(shape_labels[shape]) == 1}


def grouped_audit(directory, index_path, source_path, manifest_path, report, megavul=None):
    if digest(source_path) != PUBLIC_SHA256:
        raise ValueError("Supply the pinned public PrimeVul paired-training file.")
    index = json.loads(index_path.read_bytes())
    if index.get("protocol") != PROTOCOL or index.get("dataset") != "diversevul" or index.get("training_variant"):
        raise ValueError("Supply the original grouped V3 development index.")
    pairs, counts = candidate_records(source_path)
    provider = {"primevul": {"sha256": PUBLIC_SHA256, "candidate_groups": len(pairs)}}
    if megavul is not None:
        extra, mega_counts = megavul_records(megavul)
        pairs.extend(extra)
        provider["megavul"] = {"files_sha256": MEGAVUL, "candidate_groups": len(extra), "input_counts": dict(mega_counts)}
    projects, reference, confirmed = admission(directory, index, pairs)
    excluded = {str(row["commit_id"]).lower() for _, _, row in raw_rows(directory, "bigvul", columns=("commit_id",))}
    candidates = defaultdict(list)
    for group, first, second, before, after in pairs:
        project, commit = group
        counts["candidate_groups"] += 1
        if project not in projects or commit in excluded:
            counts["outside_development_projects_or_public_bigvul_commit"] += 1
        elif not {(*group, 1, first), (*group, 0, second)} <= confirmed:
            counts["unconfirmed_diversevul_side_or_label_conflict"] += 1
        elif not re.fullmatch(r"CVE-\d{4}-\d{4,}", before.cve) or before.cve != after.cve:
            counts["no_shared_cve"] += 1
        elif body_tokens(before.code) == body_tokens(after.code):
            counts["unchanged_function_body"] += 1
        else:
            candidates[projects[project]].append((project, commit, before, after))

    folds, evidence = {}, {}
    seen_cves = set()
    commits_by_fold = defaultdict(set)
    for fold, rows in candidates.items():
        for _, commit, _, _ in rows:
            commits_by_fold[commit].add(fold)
    for fold in FOLDS:
        other_codes = [code for group, values in reference.items() if group != fold for code in values]
        near = CloneIndex(other_codes)
        exact = {normalized_hash(code) for code in other_codes}
        seen_sides = set()
        accepted = []
        for project, commit, before, after in candidates[fold]:
            codes = (before.code, after.code)
            sides = {normalized_hash(code) for code in codes}
            if any(shape in seen_sides or shape in exact for shape in sides):
                counts["exact_other_fold_or_repeated_side"] += 1
            elif len(commits_by_fold[commit]) > 1 or before.cve in seen_cves:
                counts["cross_fold_commit_or_cve"] += 1
            elif any(near.contains(code) for code in codes):
                counts["near_clone_of_other_fold"] += 1
            else:
                seen_sides.update(sides)
                accepted.append((project, commit, before, after))
        folds[fold] = [{"origin": before.origin, "before": before.offset, "after": after.offset, "cwes": before.cwes}
                       for _, _, before, after in accepted]
        seen_cves.update(before.cve for _, _, before, _ in accepted)
        reference[fold].extend(side.code for row in accepted for side in row[-2:])
        evidence[fold] = {"pairs": len(accepted), "projects": len({row[0] for row in accepted}),
                          "commits": len({row[1] for row in accepted}), "cve_groups": len({row[2].cve for row in accepted}),
                          "cwe_support": dict(Counter(cwe for row in accepted for cwe in row[2].cwes)),
                          "source_support": dict(Counter("primevul" if row[2].origin == "primevul" else "megavul" for row in accepted))}

    write_json(manifest_path, {"protocol": PAIR_PROTOCOL, "sources": provider,
                              "development_sha256": digest(index_path), "splits": folds}, newline="\n")
    write_json(report, {"protocol": PAIR_PROTOCOL, "sources": provider, "manifest_sha256": digest(manifest_path),
                        "development_sha256": digest(index_path), "counts": dict(counts), "splits": evidence})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--source", type=Path, default=ROOT / "data/research-v3/primevul-train-paired.jsonl")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/research-v4/real-pairs.json")
    parser.add_argument("--megavul", type=Path, help="Local directory containing the checksum-pinned MegaVul mirror shards.")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    grouped_audit(args.directory, args.index, args.source, args.manifest, args.report, args.megavul)


if __name__ == "__main__":
    main()
