"""Audit separate corpora and freeze an external test set before GPU model selection."""

import argparse
from array import array
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree
import zipfile

import pyarrow.parquet as pq

from isvd.source import InputError, validate
from training.acquire_v2 import CONFIG, digest as file_digest
from training.data import ROOT, load_records, shape, shingle_set, tokens, write_json

PROTOCOL = "isvd-real-c-v2"
MAX_NEGATIVES_PER_POSITIVE = 4
TEST_LIMIT = 10_000
TEST_MIN_POSITIVES = 100
BUCKET_LIMIT = 24


@dataclass(frozen=True)
class Example:
    shard: str
    offset: int
    project: str
    commit: str
    label: int
    cwes: tuple[str, ...]
    code: str
    fixed: str | None = None

    @property
    def locator(self):
        return f"{self.shard}:{self.offset}"


def rank(value):
    return sha256(f"{PROTOCOL}:{value}".encode()).hexdigest()


def project_key(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"[^a-z0-9]", "", value.strip().lower().rstrip("/").removesuffix(".git").rsplit("/", 1)[-1])


def cwe_ids(values):
    text = " ".join(str(x) for x in values) if isinstance(values, (tuple, list)) else str(values)
    return tuple(sorted({"CWE-" + number for number in re.findall(r"(?:CWE[- _]?)\s*([0-9]+)", text, re.I)}))


def signature(code):
    return [shape(token) for token in tokens(code)]


def normalized_hash(code):
    return sha256("\x1f".join(signature(code)).encode()).hexdigest()


def raw_rows(directory, corpus, *, columns=None):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))[corpus]
    if columns is None:
        columns = ("func", "commit_id", "project", "target", "cwe") if corpus == "diversevul" else (
            "func_before", "func_after", "commit_id", "project", "vul", "CWE ID", "lang")
    for name, _, expected in config["files"]:
        path = directory / corpus / Path(name).name
        if file_digest(path) != expected:
            raise ValueError(f"Input digest mismatch for {path.name}")
        offset = 0
        for batch in pq.ParquetFile(path).iter_batches(batch_size=1024, columns=list(columns)):
            for row in batch.to_pylist():
                yield path.name, offset, row
                offset += 1


def history(data):
    devign, _, _ = load_records(data)
    projects = {project_key(row.project) for row in devign}
    commits = {row.commit for row in devign}
    references = [row.code for row in devign]
    prior = data / "primevul"
    manifests = ("cohort.json", "hybrid-reserved.json", "hybrid-commit-reserved.json")
    ids = {str(row["id"]) for name in manifests for row in json.loads((prior / name).read_bytes())["rows"]}
    from evaluation.independent import DATA_HASH

    if file_digest(prior / "test.jsonl") != DATA_HASH:
        raise ValueError("The previously evaluated PrimeVul archive changed.")
    with (prior / "test.jsonl").open(encoding="utf-8") as reader:
        for text in reader:
            row = json.loads(text)
            if str(row.get("idx")) in ids:
                projects.add(project_key(row["project"]))
                commits.add(str(row["commit_id"]).lower())
                references.append(row["func"])
    return projects, commits, references


def collect(directory, corpus, excludes, excluded_commits):
    counts = Counter()
    examples = []
    for shard, offset, raw in raw_rows(directory, corpus):
        counts["raw"] += 1
        big = corpus == "bigvul"
        if big and str(raw["lang"]).strip().upper() != "C":
            counts["outside_annotated_c"] += 1
            continue
        label = raw["vul" if big else "target"]
        project = project_key(raw["project"])
        commit = str(raw["commit_id"]).lower()
        if label not in (0, 1) or not project or not re.fullmatch(r"[a-f0-9]{40}", commit):
            counts["invalid_metadata"] += 1
            continue
        counts[f"input_label_{label}"] += 1
        if project in excludes or commit in excluded_commits:
            counts["excluded_project_or_commit"] += 1
            continue
        code = raw["func_before" if big else "func"]
        if not isinstance(code, str):
            counts["invalid_code"] += 1
            continue
        try:
            source = validate(code.encode())
        except InputError:
            counts["unsupported_or_oversize_function"] += 1
            continue
        fixed = raw.get("func_after") if big and label == 1 else None
        if isinstance(fixed, str) and tokens(code) != tokens(fixed):
            try:
                fixed = validate(fixed.encode()).text
            except InputError:
                fixed = None
        else:
            fixed = None
        counts["changed_scoped_fixed_pairs"] += bool(fixed)
        examples.append(Example(shard, offset, project, commit, int(label),
                                cwe_ids(raw["CWE ID" if big else "cwe"]), source.text, fixed))
    return examples, counts


def deduplicate(rows, counts):
    groups = defaultdict(list)
    for row in rows:
        groups[normalized_hash(row.code)].append(row)
    picked = []
    for group in groups.values():
        if len({row.label for row in group}) != 1:
            counts["conflicting_normalized_clones"] += len(group)
            continue
        counts["same_label_normalized_duplicates"] += len(group) - 1
        picked.append(min(group, key=lambda row: rank(row.locator)))
    return picked


class NearIndex:
    """Bounded bottom-k candidates with exact Jaccard on shortlisted shingles."""

    def __init__(self):
        self.entries = []
        self.buckets = defaultdict(list)
        self.capped = 0

    def add(self, code):
        shingles = shingle_set(signature(code))
        if len(shingles) >= 10:
            key = len(self.entries)
            anchors = sorted(shingles)[:6]
            if not any(len(self.buckets[x]) < BUCKET_LIMIT for x in anchors):
                self.capped += 1
                return
            self.entries.append(array("Q", shingles))
            for anchor in anchors:
                if len(self.buckets[anchor]) < BUCKET_LIMIT:
                    self.buckets[anchor].append(key)
                else:
                    self.capped += 1

    def contains(self, code):
        shingles = shingle_set(signature(code))
        if len(shingles) < 10:
            return False
        possible = {i for anchor in sorted(shingles)[:6] for i in self.buckets.get(anchor, ())}
        for index in possible:
            ref = self.entries[index]
            if min(len(shingles), len(ref)) < .88 * max(len(shingles), len(ref)):
                continue
            shared = sum(value in shingles for value in ref)
            if shared >= .88 * (len(shingles) + len(ref) - shared):
                return True
        return False


def summarize(rows):
    return {"count": len(rows), "positive": sum(row.label for row in rows),
            "negative": sum(1 - row.label for row in rows), "projects": len({row.project for row in rows}),
            "commits": len({row.commit for row in rows}), "paired_scoped_fixed": sum(row.fixed is not None for row in rows),
            "cwe_positive_support": dict(Counter(cwe for row in rows if row.label for cwe in row.cwes))}


def write_development_index(path, index):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    pending.replace(path)


def reserve(directory, data, output, manifest_file):
    old_projects, old_commits, historical = history(data)
    test, test_counts = collect(directory, "bigvul", old_projects, old_commits)
    test = deduplicate(test, test_counts)
    test.sort(key=lambda row: rank(f"test:{row.locator}"))
    test = test[:TEST_LIMIT]
    # Reserve test projects and commits before selecting any development rows.
    test_projects = {row.project for row in test}
    test_commits = {row.commit for row in test}
    print(f"Reserved candidate projects: {len(test_projects)}. Auditing DiverseVul.", flush=True)
    development, dev_counts = collect(directory, "diversevul", old_projects | test_projects, old_commits | test_commits)
    development = deduplicate(development, dev_counts)
    val_projects = {row.project for row in development if int(rank(f"validation:{row.project}")[:8], 16) % 5 == 0}
    train = [row for row in development if row.project not in val_projects]
    train.sort(key=lambda row: rank(f"train:{row.locator}"))
    positives = [row for row in train if row.label]
    negatives = [row for row in train if not row.label][:len(positives) * MAX_NEGATIVES_PER_POSITIVE]
    kept = {row.locator for row in positives + negatives}
    train = [row for row in train if row.locator in kept]
    assert not test_projects & {row.project for row in train}
    validation = sorted((row for row in development if row.project in val_projects),
                        key=lambda row: rank(f"valid:{row.locator}"))[:8_000]
    train_index = NearIndex()
    train_commits = {row.commit for row in train}
    for row in train:
        train_index.add(row.code)
    validation_clean = [row for row in validation if row.commit not in train_commits and not train_index.contains(row.code)]
    dev_counts["validation_cross_commit_or_near_clone"] = len(validation) - len(validation_clean)
    # Index both the full development corpus and the previously evaluated sources for test exclusion.
    exact = {normalized_hash(row.code) for row in development}
    exact.update(normalized_hash(code) for code in historical)
    test_index = NearIndex()
    for code in historical:
        test_index.add(code)
    for row in development:
        test_index.add(row.code)
    test_clean = []
    for row in test:
        if normalized_hash(row.code) in exact or test_index.contains(row.code):
            test_counts["test_historical_or_development_clone"] += 1
        elif row.fixed and (normalized_hash(row.fixed) in exact or test_index.contains(row.fixed)):
            test_counts["test_fixed_side_historical_or_development_clone"] += 1
        else:
            test_clean.append(row)
    test_manifest = {"protocol": PROTOCOL, "status": "sealed", "rows": [
        {"shard": row.shard, "offset": row.offset, "label": row.label, "project": row.project,
         "commit": row.commit, "cwes": row.cwes, "fixed": row.fixed is not None} for row in test_clean]}
    test_file = output / "sealed-bigvul.json"
    # Preserve the byte representation of the already sealed reference Windows manifest.
    write_json(test_file, test_manifest, newline="\r\n")
    usable = summarize(test_clean)
    status = "reserved" if usable["positive"] >= TEST_MIN_POSITIVES else "insufficient_positive_support"
    report = {"protocol": PROTOCOL, "test_status": status, "minimum_positive_support": TEST_MIN_POSITIVES,
              "train": summarize(train), "validation": summarize(validation_clean), "test": usable,
              "counts": {"diversevul": dict(dev_counts), "bigvul": dict(test_counts)},
              "test_manifest_sha256": file_digest(test_file), "near_bucket_cap_events": train_index.capped + test_index.capped}
    write_json(output / "dataset-audit.json", report)
    # This public-data index contains offsets only, with no source or holdout rows.
    if min(sum(row.label for row in partition) for partition in (train, validation_clean)) < 2:
        raise RuntimeError("There is insufficient grouped development support.")
    write_development_index(manifest_file, {
        "protocol": PROTOCOL, "dataset": "diversevul", "test_commitment": report["test_manifest_sha256"],
        "train": [[row.shard, row.offset, row.label] for row in train],
        "validation": [[row.shard, row.offset, row.label] for row in validation_clean],
    })
    print(json.dumps(report, indent=2), flush=True)


def audit_juliet(directory, output):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))["juliet"]["files"][0]
    path = directory / "juliet" / config[0]
    if file_digest(path) != config[2]:
        raise ValueError("Juliet archive checksum mismatch.")
    cwe_files = {"c": Counter(), "cpp": Counter()}
    families = defaultdict(set)
    annotations = Counter()
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            member = Path(name).name
            match = re.fullmatch(r"(CWE\d+)_.+\.(c|cpp)", member)
            if match:
                cwe = match[1].replace("CWE", "CWE-")
                cwe_files[match[2]][cwe] += 1
                families[cwe].add(re.sub(r"(?:_\d{2}[a-z]*)?\.(?:c|cpp)$", "", member))
        manifest = next(name for name in archive.namelist() if Path(name).name == "manifest.xml")
        with archive.open(manifest) as reader:
            for _, element in ElementTree.iterparse(reader, events=("end",)):
                if element.tag == "file":
                    extension = Path(element.get("path", "")).suffix.lstrip(".")
                    if extension in cwe_files:
                        annotations[f"{extension}_file_entries"] += 1
                        annotations[f"{extension}_entries_with_flaw"] += element.find("flaw") is not None
                    element.clear()
                elif element.tag == "testcase":
                    annotations["testcases"] += 1
                    element.clear()
    report = {"scope": "separate_synthetic_archive_audit", "sha256": config[2], "c_files": dict(cwe_files["c"]),
              "cpp_files": dict(cwe_files["cpp"]), "manifest_annotations": dict(annotations),
              "synthetic_families": {key: len(value) for key, value in families.items()}}
    write_json(output / "juliet-audit.json", report)
    print(f"Audited {sum(cwe_files['c'].values())} C and {sum(cwe_files['cpp'].values())} C++ files "
          f"across {len(families)} CWE categories.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("reserve", "juliet"))
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--historical-data", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "data/research-v2/manifests")
    parser.add_argument("--development-index", type=Path, default=ROOT / "data/research-v2/development-index.json")
    args = parser.parse_args()
    if args.action == "juliet":
        audit_juliet(args.directory, args.output)
    else:
        reserve(args.directory, args.historical_data, args.output, args.development_index)


if __name__ == "__main__":
    main()
