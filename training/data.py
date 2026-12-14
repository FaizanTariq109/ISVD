"""Audit, group and graph the pinned Devign distribution."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import lru_cache
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re
from threading import Event
from urllib.request import urlopen

import pyarrow.parquet as parquet
from sklearn.model_selection import StratifiedGroupKFold

from isvd.graph import Graph, GraphError, GraphNode
from isvd.joern_graph import JoernExtractor
from isvd.source import InputError, MAX_BYTES, validate
from isvd.tree_graph import TreeExtractor

ROOT = Path(__file__).resolve().parents[1]
REVISION = "69bd48c03223c2104342acd9a807caf61ac3efb8"
DATASET = f"https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection/resolve/{REVISION}/data"
PARTS = ("train", "validation", "test")
INPUT_HASHES = {
    "train.parquet": "e319c83e2e816a10aeeebe78668aa95b757b04e555700bf5f826766b0e80bb06",
    "validation.parquet": "a17a76ed040d7f8657d1ff741f967b44704c008101ac958e2990ad468203cfa4",
    "test.parquet": "259c944eb4f8689e83895de476a00fe4cadf4839636769e725d3744fc36cfcd5",
}
SEED = 2026
TOKEN = re.compile(r"//[^\r\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|\w+|[^\s\w]")
IDENTIFIER = re.compile(r"^[a-zA-Z_]\w*$")
KEYWORDS = set("if else do while for switch case break default goto return continue sizeof struct union "
               "enum int char long short void unsigned signed float double const volatile static".split())


@dataclass(frozen=True)
class Example:
    id: int
    code: str
    target: int
    project: str
    commit: str


def write_json(path: Path, payload: dict, *, newline: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline=newline)
    tmp.replace(path)


def download(data: Path) -> None:
    data.mkdir(parents=True, exist_ok=True)
    for part in PARTS:
        path = data / f"{part}.parquet"
        if path.is_file() and sha256(path.read_bytes()).hexdigest() == INPUT_HASHES[path.name]:
            continue
        tmp = path.with_suffix(".part")
        with urlopen(f"{DATASET}/{part}-00000-of-00001.parquet", timeout=90) as response, tmp.open("wb") as out:
            while block := response.read(1024 * 1024):
                out.write(block)
        if sha256(tmp.read_bytes()).hexdigest() != INPUT_HASHES[path.name]:
            raise ValueError(f"SHA-256 mismatch for {path.name}.")
        tmp.replace(path)


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def tokens(text: str) -> list[str]:
    return [token for token in TOKEN.findall(text) if not token.startswith(("//", "/*"))]


def shape(token: str) -> str:
    if IDENTIFIER.match(token):
        return token if token in KEYWORDS else "<id>"
    if token[0].isdigit():
        return "<num>"
    if token[0] in "'\"":
        return "<str>"
    return token


class Groups:
    def __init__(self):
        self.parent = {}

    def root(self, key):
        self.parent.setdefault(key, key)
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, a, b):
        a, b = sorted((self.root(a), self.root(b)))
        self.parent[b] = a


def load_records(data: Path) -> tuple[list[Example], Counter, dict]:
    output = []
    exclusions = Counter()
    hashes = {}
    seen = set()
    for part in PARTS:
        path = data / f"{part}.parquet"
        hashes[path.name] = sha256(path.read_bytes()).hexdigest()
        if hashes[path.name] != INPUT_HASHES[path.name]:
            raise ValueError(f"SHA-256 mismatch for {path.name}. Run the dataset download again.")
        table = parquet.read_table(path, columns=["id", "func", "target", "project", "commit_id"])
        for row in table.to_pylist():
            key, label, text = row["id"], row["target"], row["func"]
            project, commit = row["project"], row["commit_id"]
            if (type(key) is not int or type(label) is not bool or not isinstance(text, str) or not text.strip()
                    or not project or not re.fullmatch(r"[0-9a-f]{40}", commit or "") or key in seen):
                exclusions["malformed_or_duplicate_id"] += 1
                continue
            seen.add(key)
            output.append(Example(key, text, int(label), project, commit))
    return sorted(output, key=lambda row: row.id), exclusions, hashes


def stratified(rows: list[Example], groups: dict[int, int]) -> dict[int, str]:
    folds = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=SEED)
    strata = [f"{row.project}:{row.target}" for row in rows]
    assignments = {}
    for fold, (_, indices) in enumerate(folds.split(rows, strata, [groups[row.id] for row in rows])):
        name = ("test", "validation")[fold] if fold < 2 else "train"
        assignments.update((rows[i].id, name) for i in indices)
    return assignments


@lru_cache(maxsize=100_000)
def shingle_hash(shingle: tuple[str, ...]) -> int:
    return int(digest("\x1f".join(shingle))[:16], 16)


def shingle_set(structure: list[str]) -> set[int]:
    return {shingle_hash(tuple(structure[i:i + 5])) for i in range(len(structure) - 4)}


def near_matches(rows: list[Example], groups: Groups) -> tuple[int, int]:
    # Bottom-k locality-sensitive candidate search. Verify candidates with exact
    # Jaccard, cap ubiquitous buckets, and report the incomplete recall of the search.
    buckets = defaultdict(list)
    signatures = {}
    matches = 0
    capped = 0
    for row in rows:
        structure = [shape(token) for token in tokens(row.code)]
        shingles = shingle_set(structure)
        if len(shingles) < 10:
            continue
        anchors = sorted(shingles)[:8]
        candidates = {key for anchor in anchors for key in buckets[anchor] if key >= 0}
        for key in sorted(candidates):
            if groups.root(key) == groups.root(row.id):
                continue
            prior = signatures[key]
            if min(len(prior), len(shingles)) / max(len(prior), len(shingles)) < 0.88:
                continue
            overlap = len(prior & shingles)
            if overlap / (len(prior) + len(shingles) - overlap) >= 0.88:
                groups.join(key, row.id)
                matches += 1
        added = False
        for anchor in anchors:
            bucket = buckets[anchor]
            if len(bucket) < 48:
                bucket.append(row.id)
                added = True
            elif len(bucket) == 48:
                bucket.append(-1)
                capped += 1
        if added:
            signatures[row.id] = shingles
    return matches, capped


def audit(data: Path, manifest: Path) -> None:
    records, exclusions, hashes = load_records(data)
    raw_counts = Counter(f"{row.project}:{row.target}" for row in records)
    exact = defaultdict(list)
    accepted = []
    groups = Groups()
    commits = {}
    for row in records:
        if len(row.code.encode("utf-8")) > MAX_BYTES:
            exclusions["oversized"] += 1
            continue
        try:
            validate(row.code.encode("utf-8"))
        except InputError:
            exclusions["unsupported_syntax_or_scope"] += 1
            continue
        exact[digest("\x1f".join(tokens(row.code)))].append(row)
        accepted.append(row)
        key = (row.project, row.commit)
        groups.join(commits.setdefault(key, row.id), row.id)
    unique = []
    for copies in exact.values():
        for copy in copies[1:]:
            groups.join(copies[0].id, copy.id)
        if len({row.target for row in copies}) > 1:
            exclusions["exact_duplicate_conflicting_label"] += len(copies)
            continue
        unique.append(copies[0])
        exclusions["exact_duplicate_removed"] += len(copies) - 1
    normalized = {}
    for row in unique:
        key = digest("\x1f".join(shape(token) for token in tokens(row.code)))
        groups.join(normalized.setdefault(key, row.id), row.id)
    near, capped = near_matches(unique, groups)
    assigned_groups = {row.id: groups.root(row.id) for row in unique}
    splits = stratified(unique, assigned_groups)
    counts = Counter(f"{splits[row.id]}:{row.project}:{row.target}" for row in unique)
    groupsizes = Counter(assigned_groups.values())
    payload = {"revision": REVISION, "input_hashes": hashes, "seed": SEED, "raw_counts": raw_counts,
               "exclusions": exclusions, "validated": len(accepted), "retained": len(unique),
               "near_duplicate_unions": near, "capped_candidate_buckets": capped,
               "group_count": len(groupsizes), "largest_group": max(groupsizes.values()), "counts": counts,
               "rows": {str(row.id): {"split": splits[row.id], "group": assigned_groups[row.id],
                                       "target": row.target, "project": row.project}
                        for row in unique}}
    write_json(manifest, payload)
    print(json.dumps({k: v for k, v in payload.items() if k != "rows"}, indent=2), flush=True)


def choose(rows: dict, limit: int) -> list[int]:
    if not limit:
        return sorted(map(int, rows))
    by_stratum = defaultdict(list)
    for key, item in rows.items():
        by_stratum[(item["split"], item["project"], item["target"])].append(int(key))
    selected = []
    for _, keys in sorted(by_stratum.items()):
        take = max(1, round(len(keys) / len(rows) * limit))
        selected.extend(sorted(keys, key=lambda key: digest(f"{SEED}|{key}"))[:take])
    return sorted(selected)


def graph_path(cache: Path, key: int) -> Path:
    return cache / f"{key:05d}.json.gz"


def read_graph(path: Path) -> Graph | None:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        item = json.load(stream)
    if item is None:
        return None
    return Graph(item["schema"], [GraphNode(**node) for node in item["nodes"]],
                 [tuple(edge) for edge in item["edges"]],
                 [tuple(edge) for edge in item.get("dependencies", [])],
                 item.get("dependencies_ready") is True).check()


def cache_graph(path: Path, graph: Graph | None) -> None:
    temp = path.with_suffix(".tmp")
    with gzip.open(temp, "wt", encoding="utf-8", compresslevel=3) as stream:
        json.dump(asdict(graph) if graph else None, stream, separators=(",", ":"))
    temp.replace(path)


def build_graphs(data: Path, manifest: Path, engine: str, limit: int, output: Path):
    inputs = json.loads(manifest.read_text(encoding="utf-8"))
    if inputs["revision"] != REVISION:
        raise ValueError("Dataset revision does not match manifest.")
    rows = inputs["rows"]
    records, _, hashes = load_records(data)
    if inputs["input_hashes"] != hashes:
        raise ValueError("Dataset files differ from the audited manifest.")
    by_id = {record.id: record for record in records}
    extractor = JoernExtractor(ROOT, timeout=95) if engine == "joern" else TreeExtractor()
    if engine == "joern" and not extractor.ready():
        raise RuntimeError("Joern bridge is unavailable. Build it before graph extraction.")
    fingerprint = sha256(manifest.read_bytes()).hexdigest()
    cache = data / "graphs" / extractor.schema / fingerprint[:12]
    cache.mkdir(parents=True, exist_ok=True)
    selected = choose(rows, limit)
    pending = [key for key in selected if not graph_path(cache, key).exists()]
    batch_errors = 0
    batch_size = 88
    for offset in range(0, len(pending), batch_size):
        batch = pending[offset:offset + batch_size]
        try:
            graphs = extractor.batch({str(key): by_id[key].code for key in batch}, Event())
        except GraphError as error:
            batch_errors += 1
            print(f"batch offset {offset} failed: {error}", flush=True)
            continue
        for key in batch:
            cache_graph(graph_path(cache, key), graphs.get(str(key)))
        print(f"{engine}: {offset + len(batch)}/{len(pending)} new attempts ({len(graphs)} graphs this batch)",
              flush=True)
    counts = Counter()
    available = []
    for key in selected:
        path = graph_path(cache, key)
        row = rows[str(key)]
        graph = read_graph(path) if path.exists() else None
        status = "available" if graph else ("unsupported" if path.exists() else "batch_failure")
        counts[f"{row['split']}:{row['project']}:{row['target']}:{status}"] += 1
        if graph:
            available.append(key)
    selection = {"cache": str(cache), "manifest_sha256": fingerprint, "schema": extractor.schema,
                 "selected": len(selected), "available": available, "counts": counts, "batch_errors": batch_errors}
    write_json(output, selection)
    print(json.dumps({k: v for k, v in selection.items() if k != "available"}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("download", "audit", "graphs"))
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "split.json")
    parser.add_argument("--engine", choices=("joern", "tree"), default="joern")
    parser.add_argument("--limit", type=int, default=0, help="0 selects all audited functions")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "selection.json")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    if args.action == "download":
        download(args.data)
    elif args.action == "audit":
        audit(args.data, args.manifest)
    else:
        build_graphs(args.data, args.manifest, args.engine, args.limit, args.output)


if __name__ == "__main__":
    main()
