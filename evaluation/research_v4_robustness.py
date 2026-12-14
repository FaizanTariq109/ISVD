"""Check frozen detector consistency on conservative C surface transformations."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from threading import Event

import numpy as np
import torch

from evaluation.research_v2 import extract
from evaluation.research_v3_diagnostics import rows_for
from evaluation.research_v4_shortcuts import walk
from isvd.joern_graph import JoernExtractor
from isvd.model import Predictor
from isvd.source import InputError, _SPLICE, function_name, function_nodes, parse, validate
from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.research_v3_data import PROTOCOL


def edit_bytes(text, replacements):
    result = text.encode()
    for start, end, new in sorted(replacements, reverse=True):
        result = result[:start] + new + result[end:]
    return result.decode()


def token_fingerprint(root, substitutions=None):
    substitutions = substitutions or {}
    pending = [root]
    signal = []
    while pending:
        node = pending.pop()
        if node.type == "comment":
            continue
        if node.child_count:
            children = [child for child in node.children if child.type != "comment"]
            signal.append((node.type, len(children)))
            pending.extend(reversed(children))
        else:
            content = substitutions.get(node.text, node.text) if node.type == "identifier" else node.text
            signal.append((node.type, 0, content))
    return signal


def declaration_name(node):
    while node is not None and node.type != "identifier":
        node = node.child_by_field_name("declarator")
    return node.text if node is not None else None


def parameter_rename(text, root):
    fn, = function_nodes(root)
    nodes = list(walk(fn))
    if len([node for node in root.named_children if node.type != "comment"]) != 1 or any(
            node.type.startswith("preproc") or "attribute" in node.type or "asm" in node.type
            or node.type in {"call_expression", "type_identifier", "generic_expression", "type_descriptor"} for node in nodes):
        return None
    parameters = [declaration_name(node.child_by_field_name("declarator"))
                  for node in nodes if node.type == "parameter_declaration"]
    bindings = list(parameters)
    for declaration in (node for node in nodes if node.type == "declaration"):
        bindings.extend(declaration_name(child) for child in declaration.children_by_field_name("declarator"))
    names = [name for name in bindings if name is not None]
    name = next((name for name in parameters if name is not None), None)
    if name is None or len(set(names)) != len(names):
        return None
    function = function_name(fn).encode()
    known = set(names) | {function}
    identifiers = [node for node in nodes if node.type == "identifier"]
    if any(node.text not in known for node in identifiers):
        return None
    alias = b"isvd_parameter_control"
    if name == function or re.search(rb"\b" + alias + rb"\b", text.encode()):
        return None
    changes = [(node.start_byte, node.end_byte, alias) for node in identifiers if node.text == name]
    return edit_bytes(text, changes), {alias: name}


def transformations(text):
    if _SPLICE.search(text):
        return {}
    root = parse(text).root_node
    references = token_fingerprint(root)
    comments = [(node.start_byte, node.end_byte, bytes(c if c in (10, 13) else 32 for c in node.text))
                for node in walk(root) if node.type == "comment"]
    proposals = {"indentation": ("".join("  " + line if line.strip() else line for line in text.splitlines(keepends=True)), {})}
    if comments:
        proposals["comment_removal"] = (edit_bytes(text, comments), {})
    renamed = parameter_rename(text, root)
    if renamed:
        proposals["parameter_rename"] = renamed
    accepted = {}
    for name, (candidate, reverse) in proposals.items():
        try:
            checked = validate(candidate.encode()).text
        except InputError:
            continue
        if text != checked and len(checked.splitlines()) == len(text.splitlines()) and token_fingerprint(
                parse(checked).root_node, reverse) == references:
            accepted[name] = checked
    return accepted


def evaluate(directory, index_path, checkpoint, count):
    index = json.loads(index_path.read_bytes())
    if index.get("protocol") != PROTOCOL or index.get("dataset") != "diversevul":
        raise ValueError("The grouped DiverseVul development index is required.")
    rows = rows_for(directory, index)
    ranked = sorted(rows, key=lambda row: sha256(f"robustness-2026:{row[0]}".encode()).hexdigest())
    chosen = [row for label in (0, 1) for row in [record for record in ranked if record[2] == label][:count]]
    engine = JoernExtractor(ROOT, timeout=100)
    model = Predictor(checkpoint, engine.schema)
    if not engine.ready():
        raise RuntimeError("Joern must be available for the robustness benchmark.")
    sources, keys = {}, []
    for position, (_, text, label, project, _) in enumerate(chosen):
        sources[f"{position}-original"] = text
        for method, variant in transformations(text).items():
            sources[f"{position}-{method}"] = variant
            keys.append((position, method, label, project))
    predictions = {}
    entries, stop = list(sources.items()), Event()
    for start in range(0, len(entries), 40):
        graphs = extract(engine, dict(entries[start:start + 40]), stop)
        predictions.update({key: model.predict(graph) for key, graph in graphs.items()})
    outcomes = defaultdict(list)
    for position, method, label, project in keys:
        original = predictions.get(f"{position}-original")
        variant = predictions.get(f"{position}-{method}")
        outcomes[method].append((original, variant, label, project))
    results = {}
    for method, cases in outcomes.items():
        covered = [(a, b, y, p) for a, b, y, p in cases if a is not None and b is not None]
        shifts = [abs(a.score - b.score) for a, b, _, _ in covered]
        results[method] = {"eligible": len(cases), "fully_scored": len(covered),
                           "positive_support": sum(y for _, _, y, _ in covered),
                           "projects": len({p for _, _, _, p in covered}),
                           "decisions_changed": sum(a.flagged != b.flagged for a, b, _, _ in covered),
                           "median_absolute_score_change": float(np.median(shifts)) if shifts else None,
                           "max_absolute_score_change": max(shifts, default=None)}
    return {"partition": "stratified_v3_development_validation_robustness", "development_sha256": digest(index_path),
            "original_functions": len(chosen), "original_positives": sum(row[2] for row in chosen),
            "model_sha256": model.digest, "threshold": model.threshold, "transformations": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "artifacts/full")
    parser.add_argument("--per-class", type=int, default=48)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.per_class < 1:
        parser.error("The per-class sample must be positive.")
    torch.set_num_threads(4)
    write_json(args.output, evaluate(args.directory, args.index, args.checkpoint, args.per_class))


if __name__ == "__main__":
    main()
