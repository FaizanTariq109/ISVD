"""Measure frozen GGNN and hybrid pair behavior on the expanded development audit."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from evaluation.research_v2 import inspect
from evaluation.research_v3_pair_baselines import paired_outcomes
from training.acquire_v2 import digest
from training.data import ROOT, tokens, write_json
from training.research_v4_pairs import load_review_splits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v3-development.json")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/research-v4/real-pairs.json")
    parser.add_argument("--audit", type=Path, default=ROOT / "reports/research-v4/real-pairs-audit.json")
    parser.add_argument("--primevul", type=Path, default=ROOT / "data/research-v3/primevul-train-paired.jsonl")
    parser.add_argument("--megavul", type=Path, default=ROOT / "data/research-v4/megavul")
    parser.add_argument("--stable", type=Path, default=ROOT / "artifacts/full")
    parser.add_argument("--dependency", type=Path, default=ROOT / "artifacts/hybrid/dependency-ablation/ast-cfg-dependencies")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit = json.loads(args.audit.read_bytes())
    if audit.get("manifest_sha256") != digest(args.manifest):
        raise ValueError("The development pair manifest must match its aggregate audit.")
    torch.set_num_threads(4)
    pairs = load_review_splits(args.primevul, args.manifest, args.index, args.megavul)["validation"]
    rows = [(code, label) for pair in pairs for code, label in ((pair.before, 1), (pair.comparison, 0))]
    with TemporaryDirectory(prefix="isvd-v4-pair-baselines-") as scratch:
        output = Path(scratch) / "pair-evaluation.json"
        inspect(rows, args.stable, args.dependency, output, args.index, resume=False)
        metadata = json.loads(output.read_bytes())
        scored = json.loads(output.with_suffix(".local-checkpoint.json").read_bytes())["rows"]
    strata = {"fixed_shorter": [], "fixed_equal_length": [], "fixed_longer": []}
    length_counts = Counter()
    for i, pair in enumerate(pairs):
        delta = len(tokens(pair.comparison)) - len(tokens(pair.before))
        bucket = "fixed_shorter" if delta < 0 else "fixed_longer" if delta > 0 else "fixed_equal_length"
        length_counts[bucket] += 1
        strata[bucket].extend(scored[2 * i:2 * i + 2])
    outcomes = {name: {"all": paired_outcomes(scored, lambda row: row["scores"][name], model["threshold"]),
                       "by_length_change": {key: paired_outcomes(group, lambda row: row["scores"][name], model["threshold"])
                                            for key, group in strata.items()}} for name, model in metadata["models"].items()}
    for tool in scored[0]["static"]:
        outcomes[tool] = {"all": paired_outcomes(scored, lambda row: row["static"][tool], .5)}
    outcomes["hybrid"] = {"all": paired_outcomes(scored, lambda row: row["hybrid"], .5)}
    write_json(args.output, {"partition": "v4_real_development_pairs", "manifest_sha256": audit["manifest_sha256"],
                             "paired_outcomes": outcomes, "function_coverage": metadata["coverage"],
                             "checkpoints": metadata["models"], "pair_support": audit["splits"]["validation"],
                             "length_change_support": dict(length_counts)})


if __name__ == "__main__":
    main()
