"""Relation-aware GGNN and read-only inference from safetensors weights."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
from time import perf_counter

import torch
from torch import nn
from torch_geometric.data import Batch
from torch_geometric.nn import global_max_pool, global_mean_pool
from safetensors.torch import load_file

from isvd.features import FEATURE_VERSION, Features
from isvd.graph import EDGE_KINDS, Graph

ARCHITECTURE = "relational-ggnn-v1"


class ModelError(RuntimeError):
    pass


@dataclass(frozen=True)
class Prediction:
    flagged: bool
    score: float
    threshold: float
    model_version: str
    graph_schema: str
    weights_sha256: str
    inference_ms: float


class GGNN(nn.Module):
    def __init__(self, kinds: int, tokens: int, hidden: int = 48, steps: int = 3):
        super().__init__()
        self.steps = steps
        self.kind_embed = nn.Embedding(kinds, hidden)
        self.token_embed = nn.Embedding(tokens, hidden)
        self.messages = nn.ModuleList(nn.Linear(hidden, hidden, bias=False) for _ in EDGE_KINDS)
        self.update = nn.GRUCell(hidden, hidden)
        self.readout = nn.Sequential(nn.LayerNorm(2 * hidden), nn.Linear(2 * hidden, hidden),
                                     nn.GELU(), nn.Dropout(0.2), nn.Linear(hidden, 1))

    def forward(self, data: Batch) -> torch.Tensor:
        h = self.kind_embed(data.x[:, 0]) + self.token_embed(data.x[:, 1])
        source, target = data.edge_index
        masks = [data.edge_type == relation for relation in range(len(self.messages))]
        routes = [(source[mask], target[mask]) for mask in masks]
        degree = torch.bincount(target, minlength=h.shape[0]).clamp_min(1).to(h.dtype).sqrt().unsqueeze(1)
        for _ in range(self.steps):
            aggregate = torch.zeros_like(h)
            for transform, (start, end) in zip(self.messages, routes, strict=True):
                aggregate.index_add_(0, end, transform(h[start]))
            h = self.update(aggregate / degree, h)
        pooled = torch.cat((global_mean_pool(h, data.batch), global_max_pool(h, data.batch)), dim=1)
        return self.readout(pooled).squeeze(1)


class Predictor:
    def __init__(self, checkpoint: Path, schema: str):
        try:
            info = json.loads((checkpoint / "model.json").read_text(encoding="utf-8"))
            weight_path = checkpoint / "model.safetensors"
            if weight_path.stat().st_size > 32 * 1024 * 1024:
                raise ValueError("Unexpected model weight size")
            digest = sha256(weight_path.read_bytes()).hexdigest()
            features = Features(**info["features"])
            if (info["architecture"] != ARCHITECTURE or info["feature_version"] != FEATURE_VERSION
                    or features.schema != schema or info["sha256"] != digest
                    or info["version"] != f"ggnn-{digest[:12]}"
                    or not 0 <= info["threshold"] <= 1 or not 4 <= info["hidden"] <= 256
                    or not 1 <= info["steps"] <= 8):
                raise ValueError("Unsupported checkpoint metadata")
            for vocab in (features.kinds, features.tokens):
                if not 2 <= len(vocab) <= 4096 or set(vocab.values()) != set(range(len(vocab))):
                    raise ValueError("Invalid feature vocabulary")
            self.model = GGNN(len(features.kinds), len(features.tokens), info["hidden"], info["steps"])
            tensors = load_file(weight_path, device="cpu")
            if not all(torch.isfinite(value).all().item() for value in tensors.values()):
                raise ValueError("Model weights contain a nonfinite value")
            self.model.load_state_dict(tensors, strict=True)
            self.model.eval()
        except Exception as exc:
            raise ModelError("The trained GGNN checkpoint is missing, invalid, or incompatible.") from exc
        self.features = features
        self.version = info["version"]
        self.threshold = info["threshold"]
        self.digest = digest

    def predict(self, graph: Graph) -> Prediction:
        started = perf_counter()
        with torch.inference_mode():
            batch = Batch.from_data_list([self.features.encode(graph)])
            score = torch.sigmoid(self.model(batch)[0]).item()
        if not math.isfinite(score):
            raise ModelError("The model did not return a finite score.")
        return Prediction(score >= self.threshold, score, self.threshold, self.version, graph.schema,
                          self.digest, (perf_counter() - started) * 1000)


def checkpoint_metadata(features: Features, hidden: int, steps: int, threshold: float, digest: str) -> dict:
    return {"architecture": ARCHITECTURE, "feature_version": FEATURE_VERSION,
            "features": asdict(features), "hidden": hidden, "steps": steps,
            "threshold": threshold, "sha256": digest, "version": f"ggnn-{digest[:12]}"}
