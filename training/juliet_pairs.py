"""Build grouped synthetic Juliet C review pairs without compiling the archive."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from isvd.source import _COMMENTS_AND_LITERALS, InputError, function_name, function_nodes, parse, validate
from training.acquire_v2 import CONFIG, digest
from training.data import ROOT, shingle_set, write_json
from training.research_v2_data import normalized_hash, signature
from training.research_v3_data import CloneIndex

SCOPE = {119, 120, 121, 122, 124, 125, 126, 127, 129, 190, 191, 369, 401, 415, 416, 457, 476, 787, 788}
LEGACY_SYNTHETIC = "juliet-1.3-c-statement-pairs-v1"
SYNTHETIC = "juliet-1.3-c-statement-pairs-v2"
SOURCE_PRESERVED = "juliet-1.3-c-source-preserved-v4"
PROTOCOLS = (SOURCE_PRESERVED, SYNTHETIC, LEGACY_SYNTHETIC)
COMMENT = re.compile(r"(?i)\b(?:CWE\d+\w*|\w*(?:goodG2B|goodB2G|_bad|_good)\w*|good\d+|bad)\b")


@dataclass(frozen=True)
class Pair:
    member: str
    family: str
    cwe: int
    before: str
    comparison: str


def rank(value):
    return sha256(f"{LEGACY_SYNTHETIC}:{value}".encode()).hexdigest()


def annotations(archive):
    manifest = next(name for name in archive.namelist() if Path(name).name == "manifest.xml")
    marked = defaultdict(set)
    with archive.open(manifest) as reader:
        for _, node in ElementTree.iterparse(reader, events=("end",)):
            if node.tag == "file":
                name = Path(node.get("path", "")).name
                prefix = re.match(r"CWE(\d+)_.+_(\d{2})\.c$", name)
                if prefix and int(prefix[1]) in SCOPE and all(notary.get("line", "").isdigit() for notary in node.findall("flaw")):
                    marked[name].update(int(notary.get("line")) for notary in node.findall("flaw"))
                node.clear()
            elif node.tag == "testcase":
                node.clear()
    return {name: lines for name, lines in marked.items() if lines}


def mask_labels(text):
    without_comments = _COMMENTS_AND_LITERALS.sub(lambda m: " " if m[0].startswith(("//", "/*")) else m[0], text)
    return COMMENT.sub("example", without_comments)


def function_text(node, protocol):
    code = node.text
    if protocol == SOURCE_PRESERVED:
        return code.decode()
    if protocol == SYNTHETIC:
        for child in reversed(node.named_children):
            if child.type == "storage_class_specifier" and child.text == b"static":
                start = child.start_byte - node.start_byte
                end = child.end_byte - node.start_byte
                code = code[:start] + code[end:].lstrip(b" \t")
    return mask_labels(code.decode())


def candidate(member, text, lines, protocol=SYNTHETIC):
    functions = function_nodes(parse(text).root_node)
    marked = [node for node in functions if any(node.start_point.row + 1 <= line <= node.end_point.row + 1 for line in lines)]
    if len(marked) != 1 or not function_name(marked[0]).endswith("bad"):
        return None
    before = function_text(marked[0], protocol)
    try:
        before = validate(before.encode()).text
    except InputError:
        return None
    truth = shingle_set(signature(before))
    choices = []
    for node in functions:
        name = function_name(node)
        if not re.fullmatch(r"(?:\w+_)?good(?:G2B|B2G)\d*|good\d+", name):
            continue
        if any(node.start_point.row + 1 <= line <= node.end_point.row + 1 for line in lines):
            continue
        try:
            code = validate(function_text(node, protocol).encode()).text
        except InputError:
            continue
        if before == code:
            continue
        features = shingle_set(signature(code))
        similarity = len(truth & features) / max(1, len(truth | features))
        choices.append((-similarity, rank(name), code))
    if choices:
        basename = Path(member).name
        family = re.sub(r"_\d{2}\.c$", "", basename)
        return Pair(member, family, int(re.match(r"CWE(\d+)_", basename)[1]), before, min(choices)[2])
    return None


def partition(pairs):
    rows = {"train": [], "validation": [], "synthetic_test": []}
    for pair in pairs:
        bucket = int(rank(pair.family)[:8], 16) % 5
        rows[("synthetic_test", "validation")[bucket] if bucket < 2 else "train"].append(pair)
    removed = {}
    seen_fingerprints = set()
    reference = []
    for split in ("train", "validation", "synthetic_test"):
        near = CloneIndex(reference)
        clean = []
        for pair in sorted(rows[split], key=lambda row: rank(row.member)):
            texts = (pair.before, pair.comparison)
            if any(normalized_hash(code) in seen_fingerprints or near.contains(code) for code in texts):
                continue
            clean.append(pair)
        for pair in clean:
            for code in (pair.before, pair.comparison):
                seen_fingerprints.add(normalized_hash(code))
                reference.append(code)
        removed[split] = len(rows[split]) - len(clean)
        rows[split] = clean
    return rows, removed


def audit(directory, examples, report, protocol=SYNTHETIC):
    name, _, expected = json.loads(CONFIG.read_bytes())["juliet"]["files"][0]
    path = directory / "juliet" / name
    if digest(path) != expected:
        raise ValueError("The Juliet archive does not match the pinned digest.")
    counts = Counter()
    pairs = []
    with ZipFile(path) as archive:
        annotated = annotations(archive)
        for member in archive.namelist():
            lines = annotated.get(Path(member).name)
            if lines is None or archive.getinfo(member).file_size > 64 * 1024:
                continue
            counts["annotated_scoped_c_files"] += 1
            pair = candidate(member, archive.read(member).decode("utf-8", errors="replace"), lines, protocol)
            if pair is not None:
                pairs.append(pair)
            else:
                counts["no_eligible_single_function_comparison"] += 1
    rows, excluded = partition(pairs)
    manifest = {"protocol": protocol, "archive_sha256": expected,
                "splits": {key: [pair.member for pair in values] for key, values in rows.items()}}
    write_json(examples, manifest, newline="\n")
    result = {"protocol": protocol, "scope": "synthetic_only", "input_counts": dict(counts),
              "cross_split_clone_exclusions": excluded, "splits": {
                  name: {"pairs": len(values), "template_families": len({pair.family for pair in values}),
                         "cwe_support": dict(Counter(pair.cwe for pair in values))} for name, values in rows.items()}}
    write_json(report, result)
    print(json.dumps(result, indent=2), flush=True)


def load_split(directory, manifest, split):
    index = json.loads(manifest.read_bytes())
    protocol = index.get("protocol")
    name, _, expected = json.loads(CONFIG.read_bytes())["juliet"]["files"][0]
    path = directory / "juliet" / name
    if protocol not in PROTOCOLS or index.get("archive_sha256") != expected or digest(path) != expected:
        raise ValueError("The Juliet split does not match the pinned archive.")
    members = index["splits"][split]
    if len(set(members)) != len(members):
        raise ValueError("Duplicate Juliet source locator.")
    with ZipFile(path) as archive:
        marked = annotations(archive)
        rows = [candidate(member, archive.read(member).decode("utf-8", errors="replace"), marked[Path(member).name], protocol)
                for member in members]
    if any(pair is None for pair in rows):
        raise ValueError("An audited Juliet pair could not be reconstructed.")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--protocol", choices=PROTOCOLS, default=SYNTHETIC)
    parser.add_argument("--examples", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    suffix = {SOURCE_PRESERVED: "-source-v4", SYNTHETIC: "-v2", LEGACY_SYNTHETIC: ""}[args.protocol]
    manifest_root = args.directory / "manifests"
    audit(args.directory, args.examples or manifest_root / f"juliet-v3-pairs{suffix}.json",
          args.report or manifest_root / f"juliet-v3-pair-audit{suffix}.json", args.protocol)


if __name__ == "__main__":
    main()
