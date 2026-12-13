"""Transparent policy for static evidence and a separate neural prediction."""

from collections import Counter
from dataclasses import asdict

POLICY = "hybrid-v1"


def decide(prediction, model_status, static_results, graph=None):
    findings = [item for result in static_results for item in result.findings]
    findings.sort(key=lambda row: (row.confidence != "confirmed", row.line, row.detector, row.rule))
    confirmed = any(item.confidence == "confirmed" for item in findings)
    required = {result.detector: result.status for result in static_results}
    partial = model_status != "complete" or required.get("cppcheck") != "complete"
    if findings:
        decision = "static_confirmed" if confirmed else "static_potential"
    elif prediction and prediction.flagged:
        decision = "model_only"
    else:
        decision = "partial" if partial else "no_detection"
    flagged = decision in ("static_confirmed", "static_potential", "model_only")
    disagreement = None
    if findings and prediction and not prediction.flagged:
        disagreement = "static_above_model"
    elif decision == "model_only" and required.get("cppcheck") == "complete":
        disagreement = "model_only"
    dependencies = Counter(kind for _, _, kind in graph.dependencies) if graph else {}
    return {"policy": POLICY, "decision": decision, "flagged": flagged, "partial": partial,
            "disagreement": disagreement, "model_status": model_status,
            "model": asdict(prediction) if prediction else None,
            "analyzers": [result.view() for result in static_results],
            "findings": [asdict(item) for item in findings[:40]],
            "joern": {"dependency_status": "complete" if graph and graph.dependencies_ready else "unavailable",
                      "node_count": len(graph.nodes) if graph else None, "dependencies": dict(dependencies)}}
