"""Compare frozen defensive detectors on the V2 development validation partition."""

import argparse
from collections import Counter
import json
from pathlib import Path
from threading import Event

import numpy as np
import torch

from isvd.contracts import ContractAnalyzer
from isvd.graph import GraphError
from isvd.hybrid import decide
from isvd.joern_graph import JoernExtractor
from isvd.model import Predictor
from isvd.source import validate
from isvd.static_analysis import configured_tools
from training.acquire_v2 import digest
from training.data import ROOT, write_json
from training.gpu_finetune_v2 import load_development, measures


def comparison(truth, flagged, scores=None, threshold=.5):
    if len(set(truth)) < 2:
        return {"status": "insufficient_support", "count": len(truth)}
    values = np.asarray(scores if scores is not None else flagged, dtype=np.float64)
    report = measures(np.asarray(truth), values, threshold)
    if scores is None:
        report["roc_auc"] = report["average_precision"] = None
    return report


def extract(engine, sources, stop):
    try:
        return engine.batch(sources, stop)
    except GraphError:
        if len(sources) == 1:
            return {}
        pairs = list(sources.items())
        middle = len(pairs) // 2
        return extract(engine, dict(pairs[:middle]), stop) | extract(engine, dict(pairs[middle:]), stop)


def inspect(rows, stable, dependency, output, manifest, resume):
    engine = JoernExtractor(ROOT, timeout=100, dependencies=True)
    tools = [*configured_tools(ROOT), ContractAnalyzer()]
    if not engine.ready() or not all(tool.ready() for tool in tools):
        raise RuntimeError("The local graph and static analyzers are required.")
    graph_models = {"ggnn": Predictor(stable, engine.schema), "dependency_ggnn": Predictor(dependency, engine.schema)}
    if graph_models["ggnn"].features.dependencies or not graph_models["dependency_ggnn"].features.dependencies:
        raise ValueError("Both an original and a dependency-aware GGNN checkpoint are required.")
    metadata = {"partition": "validation", "index_sha256": digest(manifest), "requested_count": len(rows),
                "models": {key: {"weights_sha256": model.digest, "threshold": model.threshold}
                           for key, model in graph_models.items()}}
    results, coverage = [], Counter()
    journal = output.with_suffix(".local-checkpoint.json")
    if resume:
        saved = json.loads(journal.read_bytes())
        if saved["metadata"] != metadata:
            raise ValueError("The supplied data and models differ from the checkpoint.")
        results, coverage = saved["rows"], Counter(saved["coverage"])
    elif journal.exists():
        raise ValueError("Choose a fresh output path or resume the local validation run.")

    stop = Event()
    for start in range(len(results), len(rows), 32):
        batch = rows[start:start + 32]
        graphs = extract(engine, {str(index): code for index, (code, _) in enumerate(batch)}, stop)
        for index, (code, label) in enumerate(batch):
            source = validate(code.encode())
            graph = graphs.get(str(index))
            static = [tool.analyze(source, stop) for tool in tools]
            outcomes = {item.detector: bool(item.findings) if item.status == "complete" else None for item in static}
            for item in static:
                observation = item.status
                if item.status == "failed" and "surrounding project" in item.limitation:
                    observation = "missing_project_context"
                elif item.status == "failed" and "parse or type-check" in item.limitation:
                    observation = "isolated_input_diagnostic"
                elif item.status == "failed" and "resource limit" in item.limitation:
                    observation = "resource_limit"
                coverage[f"{item.detector}:{observation}"] += 1
            preds = {name: model.predict(graph) if graph and (name == "ggnn" or graph.dependencies_ready) else None
                     for name, model in graph_models.items()}
            for name, value in preds.items():
                coverage[f"{name}:{'complete' if value else 'no_graph'}"] += 1
            prediction = preds["ggnn"]
            decision = decide(prediction, "complete" if prediction else "unavailable", static, graph)
            coverage[f"hybrid:{'partial' if decision['partial'] else 'complete'}"] += 1
            results.append({"label": label, "static": outcomes, "hybrid": decision["flagged"],
                            "scores": {name: value.score if value else None for name, value in preds.items()}})
        write_json(journal, {"metadata": metadata, "coverage": dict(coverage), "rows": results})
        print(f"Validation coverage {len(results)}/{len(rows)}", flush=True)
    matched = [row for row in results if all(value is not None for value in row["scores"].values())
               and row["static"]["cppcheck"] is not None and row["static"]["source-contracts"] is not None]
    truth = [row["label"] for row in matched]
    reports = {name: comparison(truth, None, [row["scores"][name] for row in matched], model.threshold)
               for name, model in graph_models.items()}
    reports["hybrid"] = comparison(truth, [row["hybrid"] for row in matched])
    reports["static_union"] = comparison(truth, [any(row["static"].values()) for row in matched])
    for name in (tool.name for tool in tools):
        supported = [row for row in matched if row["static"][name] is not None]
        reports[name] = comparison([row["label"] for row in supported], [row["static"][name] for row in supported])
    write_json(output, {**metadata, "matched": len(matched), "coverage": dict(coverage), "results": reports})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/research-v2")
    parser.add_argument("--index", type=Path, default=ROOT / "configs/research-v2-development.json")
    parser.add_argument("--stable", type=Path, default=ROOT / "artifacts/full")
    parser.add_argument("--dependency", type=Path, default=ROOT / "artifacts/hybrid/dependency-ablation/ast-cfg-dependencies")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--validation-limit", type=int, default=1024)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.validation_limit < 1:
        parser.error("Use a positive validation limit.")
    torch.set_num_threads(4)
    rows = load_development(args.directory, args.index, 0, args.validation_limit, 2026)["validation"]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    inspect(rows, args.stable, args.dependency, args.output, args.index, args.resume)


if __name__ == "__main__":
    main()
