"""Replay the eight authorized manual cases from local history without emitting source or record IDs."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3
from threading import Event

import torch

from isvd.contracts import ContractAnalyzer
from isvd.hybrid import decide
from isvd.joern_graph import JoernExtractor
from isvd.model import Predictor
from isvd.source import validate
from isvd.static_analysis import configured_tools
from training.data import ROOT, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=ROOT / ".runtime/history.sqlite3")
    parser.add_argument("--until", required=True, help="ISO UTC end time of the eight-case manual sequence")
    parser.add_argument("--output", type=Path, default=ROOT / ".runtime/manual-hybrid-audit.json")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(args.history.resolve().as_uri() + "?mode=ro", uri=True) as database:
        rows = database.execute("""SELECT s.source,p.score,p.threshold,p.flagged,p.model_version
            FROM scan s JOIN prediction p ON s.id=p.scan_id WHERE s.started <= ? ORDER BY s.started DESC LIMIT 8""",
                                (args.until,)).fetchall()[::-1]
    if len(rows) != 8:
        raise RuntimeError("The manual sequence requires eight saved predictions.")
    torch.set_num_threads(4)
    engine, stop = JoernExtractor(ROOT, dependencies=True), Event()
    model = Predictor(ROOT / "artifacts/full", engine.schema)
    if any(row[4] != model.version for row in rows):
        raise RuntimeError("The stored sequence does not use the preserved baseline.")
    source_map = {str(i): row[0] for i, row in enumerate(rows, 1)}
    graphs = engine.batch(source_map, stop)
    baseline = JoernExtractor(ROOT).batch(source_map, stop)
    analyzers = [*configured_tools(ROOT), ContractAnalyzer()]
    results = []
    for i, (row, expected) in enumerate(zip(rows, (1, 0, 1, 0, 1, 0, 1, 0), strict=True), 1):
        graph = graphs[str(i)]
        source = validate(row[0].encode())
        original = baseline[str(i)]
        prediction = model.predict(graph)
        static = [tool.analyze(source, stop) for tool in analyzers]
        verdict = decide(prediction, "complete", static, graph)
        results.append({"case": i, "expected": expected, "saved_score": round(row[1], 9), "threshold": row[2],
                        "original_flagged": bool(row[3]), "score_delta": prediction.score - row[1],
                        "same_ast_cfg": graph.edges == original.edges and graph.nodes == original.nodes,
                        "nodes": len(graph.nodes), "edges": dict(Counter(edge[2] for edge in graph.edges)),
                        "dependencies": dict(Counter(edge[2] for edge in graph.dependencies)),
                        "hybrid_flagged": verdict["flagged"], "decision": verdict["decision"],
                        "detectors": {item.detector: {"status": item.status, "rules": [finding.rule for finding in item.findings]}
                                      for item in static}})
    report = {"model_version": model.version, "threshold": model.threshold, "cases": results}
    write_json(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
