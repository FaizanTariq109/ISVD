"""Measure isolated local scan stages on supported held-out functions."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import numpy as np
import torch
from torch_geometric.loader import DataLoader

from isvd.explanation import Ollama
from isvd.joern_graph import JoernExtractor
from isvd.model import Predictor
from isvd.repository import Repository
from isvd.service import ScanService
from isvd.source import validate
from training.data import ROOT, digest, graph_path, load_records, read_graph, write_json
from training.train import load_selection


def summarize(values):
    return {"n": len(values), "median": float(np.median(values)) if values else None,
            "p95": float(np.percentile(values, 95)) if values else None}


def measurement(dataset_id, saved, job, elapsed):
    explanation = saved["explanation"]
    return {"dataset_id": dataset_id, "flagged": saved["flagged"],
            "explanation": explanation["status"], "reason": explanation.get("reason"),
            "elapsed": round(elapsed, 4), "stage_seconds": job["stage_seconds"]}


def summarize_measurements(measurements, explanations_enabled):
    available = [row for row in measurements if row["explanation"] == "available"]
    return {
        "detection_seconds": summarize([
            row["stage_seconds"]["graph"] + row["stage_seconds"]["classification"] for row in measurements
        ]),
        "flagged_e2e_seconds": summarize([
            row["elapsed"] for row in measurements if row["flagged"] and explanations_enabled
        ]),
        "flagged_available_e2e_seconds": summarize([
            row["elapsed"] for row in available if row["flagged"] and explanations_enabled
        ]),
        "explanation_available": len(available),
        "unavailable_reasons": Counter(row["reason"] for row in measurements if row["reason"]),
    }


def wait_for(service, key):
    deadline = monotonic() + 105
    while monotonic() < deadline:
        job = service.get(key)
        if job["status"] != "running":
            return job
        sleep(.03)
    service.cancel(key)
    raise RuntimeError("Latency scan did not reach a terminal state")


def flagged_examples(keys, cache: Path, model: Predictor, count: int) -> list[int]:
    flagged = []
    with torch.inference_mode():
        for offset in range(0, len(keys), 24):
            subset = keys[offset:offset + 24]
            items = [model.features.encode(read_graph(graph_path(cache, key))) for key in subset]
            if not items:
                continue
            scores = model.model(next(iter(DataLoader(items, batch_size=24)))).sigmoid().tolist()
            flagged.extend(key for key, score in zip(subset, scores, strict=True) if score >= model.threshold)
            if len(flagged) >= count:
                break
    return flagged[:count]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "artifacts" / "current")
    parser.add_argument("--selection", type=Path, default=ROOT / "data" / "selection.json")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "evaluation" / "latency.json")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--explain", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(4)
    split, selection = load_selection(ROOT / "data" / "split.json", args.selection)
    records, _, _ = load_records(ROOT / "data")
    by_id = {row.id: row for row in records}
    ids = [key for key in selection["available"] if split["rows"][str(key)]["split"] == "test"]
    order = sorted(ids, key=lambda key: digest(f"latency-v1|{key}"))
    engine = JoernExtractor(ROOT)
    model = Predictor(args.checkpoint, engine.schema)
    llm = Ollama()
    if args.explain and not llm.ready():
        raise SystemExit("Ollama with local phi3:mini is required for flagged latency.")
    chosen = (flagged_examples(order, Path(selection["cache"]), model, args.count + 1)
              if args.explain else order[:args.count + 1])

    class DetectionOnly:
        def explain(self, *_args):
            return {"status": "unavailable", "reason": "Explanation disabled for the detection benchmark."}

    measurements, statuses = [], Counter()
    with TemporaryDirectory(prefix="latency-", dir=ROOT / ".runtime") as temp:
        repository = Repository(Path(temp) / "bench.sqlite3")
        service = ScanService(engine, model, llm if args.explain else DetectionOnly(), repository)
        try:
            for i, dataset_id in enumerate(chosen):
                source = validate(by_id[dataset_id].code.encode(), "benchmark.c")
                started = monotonic()
                job = wait_for(service, service.start(source)["id"])
                if i == 0:
                    continue
                statuses[job["status"]] += 1
                if job["status"] != "completed":
                    continue
                saved = repository.get(job["id"])
                measurements.append(measurement(dataset_id, saved, job, monotonic() - started))
                explanation_status = saved["explanation"]["status"]
                reason = saved["explanation"].get("reason", "")
                print(f"Measured {i}/{len(chosen) - 1}: {job['stage_seconds']}, "
                      f"explanation {explanation_status}. {reason}", flush=True)
        finally:
            service.close()
    result = {"requested": args.count, "completed": len(measurements), "statuses": statuses,
              "model_version": model.version, "local_explanation_enabled": args.explain,
              **summarize_measurements(measurements, args.explain),
              "samples": measurements}
    write_json(args.output, result)
    print(json.dumps({key: value for key, value in result.items() if key != "samples"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
