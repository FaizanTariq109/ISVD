"""Shared deterministic graph feature fitting and encoding."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import blake2b
import math
import re

import torch
from torch_geometric.data import Data

from isvd.graph import EDGE_KINDS, Graph, GraphError, GraphNode

FEATURE_VERSION = "isvd-node-kind-token-v1"
CONTEXT_FEATURE_VERSION = "isvd-structural-context-v2"
DEPENDENCY_FEATURE_VERSION = "isvd-dependency-relations-v3"
DEPENDENCY_RELATIONS = ("REACHING_DEF", "REACHING_DEF_REVERSE", "CDG", "CDG_REVERSE")
NODE_NUMERIC_WIDTH = 4
_LIBRARY_NAMES = frozenset({
    "memcpy", "memmove", "memset", "strlen", "strcpy", "strncpy", "strcat", "strncat",
    "strcmp", "snprintf", "sprintf", "printf", "scanf", "fgets", "malloc", "calloc", "realloc",
    "free", "getchar", "read", "write", "fread", "fwrite", "open", "close", "assert", "sizeof",
})
_SPECIAL = ("<unknown>", "<none>")
_OPERATORS = re.compile(r"^[+*/%<>=!~&|^?:.\-\[\]]{1,4}$")


def node_token(node: GraphNode) -> str:
    token = node.token
    if not token:
        return "<none>"
    if node.kind in ("CALL", "CONTROL_STRUCTURE") or token in _LIBRARY_NAMES or _OPERATORS.match(token):
        return token
    if node.kind in ("LITERAL", "number_literal", "char_literal", "string_content", "string_literal"):
        if token.startswith(('"', "'")) or node.kind in ("char_literal", "string_content", "string_literal"):
            return "<text>"
        if token in ("0", "1", "-1"):
            return token
        return "<number>"
    return "<none>"


@lru_cache(maxsize=65536)
def _hash(signature: tuple[str, ...]) -> int:
    return int.from_bytes(blake2b("\x1f".join(signature).encode(), digest_size=8).digest(), "little")


def structural_context(graph: Graph, width: int, include_dependencies: bool = False) -> tuple[torch.Tensor, torch.Tensor]:
    """Hash typed node and edge motifs and encode local degree and position."""
    bins = [0.0] * width
    incoming = [0] * len(graph.nodes)
    outgoing = [0] * len(graph.nodes)
    flow = [0] * len(graph.nodes)
    tokens = [node_token(node) for node in graph.nodes]
    for node, token in zip(graph.nodes, tokens, strict=True):
        bins[_hash(("node", node.kind, token)) % width] += 1
    for source, target, kind in graph.edges + (graph.dependencies if include_dependencies else []):
        a, b = graph.nodes[source], graph.nodes[target]
        bins[_hash((kind, a.kind, tokens[source], b.kind, tokens[target])) % width] += 1
        outgoing[source] += 1
        incoming[target] += 1
        if kind == "CFG":
            flow[source] += 1
            flow[target] += 1
    last_line = max(1, max(node.line for node in graph.nodes))
    node_values = [[node.line / last_line, math.log1p(incoming[i]), math.log1p(outgoing[i]), math.log1p(flow[i])]
                   for i, node in enumerate(graph.nodes)]
    context = torch.tensor([bins], dtype=torch.float32).log1p()
    return torch.tensor(node_values, dtype=torch.float32), torch.nn.functional.normalize(context)


def source_order_edges(graph: Graph) -> list[tuple[int, int]]:
    first_by_line = {}
    for index, node in enumerate(graph.nodes):
        if node.line > 0:
            key = (node.kind, node_token(node), index)
            first_by_line[node.line] = min(first_by_line.get(node.line, key), key)
    anchors = [key[-1] for _, key in sorted(first_by_line.items())]
    return list(zip(anchors, anchors[1:]))


@dataclass(frozen=True)
class Features:
    schema: str
    kinds: dict[str, int]
    tokens: dict[str, int]
    context_width: int = 0
    source_order: bool = False
    dependencies: bool = False

    @property
    def version(self) -> str:
        if self.dependencies:
            return DEPENDENCY_FEATURE_VERSION
        return CONTEXT_FEATURE_VERSION if self.context_width or self.source_order else FEATURE_VERSION

    @property
    def relations(self) -> int:
        return len(EDGE_KINDS) + len(DEPENDENCY_RELATIONS) * self.dependencies + 2 * self.source_order

    @classmethod
    def fit(cls, graphs: list[Graph], context_width: int = 0, source_order: bool = False,
            *, dependencies: bool = False) -> "Features":
        if not graphs or len({graph.schema for graph in graphs}) != 1:
            raise GraphError("Feature fitting requires training graphs with one common schema.")
        if dependencies and not all(graph.dependencies_ready for graph in graphs):
            raise GraphError("Training requires a complete Joern dependency overlay.")
        kinds = sorted({node.kind for graph in graphs for node in graph.nodes} - set(_SPECIAL))
        counts = Counter(node_token(node) for graph in graphs for node in graph.nodes)
        eligible = [(token, count) for token, count in counts.items() if count >= 2 and token not in _SPECIAL]
        tokens = [word for word, _ in sorted(eligible, key=lambda row: (-row[1], row[0]))[:2046]]
        return cls(graphs[0].schema, {key: index for index, key in enumerate((*_SPECIAL, *kinds))},
                   {key: index for index, key in enumerate((*_SPECIAL, *tokens))}, context_width, source_order,
                   dependencies)

    def encode(self, graph: Graph, label: int | None = None) -> Data:
        graph.check()
        if graph.schema != self.schema:
            raise GraphError("The graph schema does not match the model checkpoint.")
        if self.dependencies and not graph.dependencies_ready:
            raise GraphError("This model requires the Joern dependency overlay.")
        x = [(self.kinds.get(node.kind, 0), self.tokens.get(node_token(node), 0)) for node in graph.nodes]
        edge_index = []
        edge_type = []
        kinds = EDGE_KINDS + (DEPENDENCY_RELATIONS if self.dependencies else ())
        edges = graph.edges + (graph.dependencies if self.dependencies else [])
        for source, target, kind in edges:
            relation = kinds.index(kind)
            edge_index.extend(((source, target), (target, source)))
            edge_type.extend((relation, relation + 1))
        if self.source_order:
            for source, target in source_order_edges(graph):
                edge_index.extend(((source, target), (target, source)))
                edge_type.extend((len(kinds), len(kinds) + 1))
        data = Data(x=torch.tensor(x, dtype=torch.long),
                    edge_index=torch.tensor(edge_index, dtype=torch.long).t().contiguous(),
                    edge_type=torch.tensor(edge_type, dtype=torch.long), num_nodes=len(x))
        if self.context_width:
            data.numeric, data.context = structural_context(graph, self.context_width, self.dependencies)
        if label is not None:
            data.y = torch.tensor([label], dtype=torch.float32)
        return data
