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
from torch_geometric.nn import global_add_pool, global_max_pool, global_mean_pool
from torch_geometric.utils import softmax
from safetensors.torch import load_file

from isvd.features import FEATURE_VERSION, NODE_NUMERIC_WIDTH, Features
from isvd.graph import EDGE_KINDS, Graph

ARCHITECTURE = "relational-ggnn-v1"
EXPERIMENT_ARCHITECTURE = "relational-ggnn-v2"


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
    def __init__(self, kinds: int, tokens: int, hidden: int = 48, steps: int = 3, *,
                 relations: int = len(EDGE_KINDS), context_width: int = 0,
                 pooling: str = "mean-max", dropout: float = 0.2):
        super().__init__()
        self.steps = steps
        self.kind_embed = nn.Embedding(kinds, hidden)
        self.token_embed = nn.Embedding(tokens, hidden)
        self.messages = nn.ModuleList(nn.Linear(hidden, hidden, bias=False) for _ in range(relations))
        self.update = nn.GRUCell(hidden, hidden)
        self.attention = nn.Linear(hidden, 1) if pooling == "attention-max" else None
        self.numeric = nn.Linear(NODE_NUMERIC_WIDTH, hidden) if context_width else None
        self.context = nn.Sequential(nn.Linear(context_width, hidden), nn.GELU()) if context_width else None
        width = (3 if context_width else 2) * hidden
        self.readout = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, hidden),
                                     nn.GELU(), nn.Dropout(dropout), nn.Linear(hidden, 1))

    def forward(self, data: Batch) -> torch.Tensor:
        h = self.kind_embed(data.x[:, 0]) + self.token_embed(data.x[:, 1])
        if self.numeric is not None:
            h = h + self.numeric(data.numeric)
        source, target = data.edge_index
        masks = [data.edge_type == relation for relation in range(len(self.messages))]
        routes = [(source[mask], target[mask]) for mask in masks]
        degree = torch.bincount(target, minlength=h.shape[0]).clamp_min(1).to(h.dtype).sqrt().unsqueeze(1)
        for _ in range(self.steps):
            aggregate = torch.zeros_like(h)
            for transform, (start, end) in zip(self.messages, routes, strict=True):
                aggregate.index_add_(0, end, transform(h[start]))
            h = self.update(aggregate / degree, h)
        if self.attention is None:
            first = global_mean_pool(h, data.batch)
        else:
            weights = softmax(self.attention(h), data.batch)
            first = global_add_pool(h * weights, data.batch)
        parts = [first, global_max_pool(h, data.batch)]
        if self.context is not None:
            parts.append(self.context(data.context))
        return self.readout(torch.cat(parts, dim=1)).squeeze(1)


class Predictor:
    def __init__(self, checkpoint: Path, schema: str):
        try:
            info = json.loads((checkpoint / "model.json").read_text(encoding="utf-8"))
            weight_path = checkpoint / "model.safetensors"
            if weight_path.stat().st_size > 32 * 1024 * 1024:
                raise ValueError("Unexpected model weight size")
            digest = sha256(weight_path.read_bytes()).hexdigest()
            features = Features(**info["features"])
            options = info.get("options", {})
            pooling, dropout = options.get("pooling", "mean-max"), options.get("dropout", 0.2)
            if (info["architecture"] not in (ARCHITECTURE, EXPERIMENT_ARCHITECTURE)
                    or info["feature_version"] != features.version
                    or features.schema != schema or info["sha256"] != digest
                    or info["version"] != f"ggnn-{digest[:12]}"
                    or not 0 <= info["threshold"] <= 1 or not 4 <= info["hidden"] <= 256
                    or not 1 <= info["steps"] <= 8 or pooling not in ("mean-max", "attention-max")
                    or not 0 <= dropout < 1 or features.context_width not in (0, 128, 256, 512)
                    or type(features.source_order) is not bool
                    or type(features.dependencies) is not bool
                    or (info["architecture"] == ARCHITECTURE and (options or features.version != FEATURE_VERSION))):
                raise ValueError("Unsupported checkpoint metadata")
            for vocab in (features.kinds, features.tokens):
                if not 2 <= len(vocab) <= 4096 or set(vocab.values()) != set(range(len(vocab))):
                    raise ValueError("Invalid feature vocabulary")
            self.model = GGNN(len(features.kinds), len(features.tokens), info["hidden"], info["steps"],
                              relations=features.relations, context_width=features.context_width,
                              pooling=pooling, dropout=dropout)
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
        self.architecture = info["architecture"]
        self.feature_version = features.version
        self.validation = {key: info[key] for key in ("validation_f1", "validation_fpr") if key in info}

    def predict(self, graph: Graph) -> Prediction:
        started = perf_counter()
        with torch.inference_mode():
            batch = Batch.from_data_list([self.features.encode(graph)])
            score = torch.sigmoid(self.model(batch)[0]).item()
        if not math.isfinite(score):
            raise ModelError("The model did not return a finite score.")
        return Prediction(score >= self.threshold, score, self.threshold, self.version, graph.schema,
                          self.digest, (perf_counter() - started) * 1000)


def checkpoint_metadata(features: Features, hidden: int, steps: int, threshold: float, digest: str,
                        pooling: str = "mean-max", dropout: float = .2) -> dict:
    experimental = (features.context_width or features.source_order or features.dependencies
                    or pooling != "mean-max" or dropout != .2)
    return {"architecture": EXPERIMENT_ARCHITECTURE if experimental else ARCHITECTURE,
            "feature_version": features.version,
            "features": asdict(features), "hidden": hidden, "steps": steps,
            **({"options": {"pooling": pooling, "dropout": dropout}} if experimental else {}),
            "threshold": threshold, "sha256": digest, "version": f"ggnn-{digest[:12]}"}
