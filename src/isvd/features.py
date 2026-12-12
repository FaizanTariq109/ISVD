"""Shared deterministic graph feature fitting and encoding."""

from collections import Counter
from dataclasses import dataclass
import re

import torch
from torch_geometric.data import Data

from isvd.graph import EDGE_KINDS, Graph, GraphError, GraphNode

FEATURE_VERSION = "isvd-node-kind-token-v1"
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


@dataclass(frozen=True)
class Features:
    schema: str
    kinds: dict[str, int]
    tokens: dict[str, int]

    @classmethod
    def fit(cls, graphs: list[Graph]) -> "Features":
        if not graphs or len({graph.schema for graph in graphs}) != 1:
            raise GraphError("Feature fitting requires training graphs with one common schema.")
        kinds = sorted({node.kind for graph in graphs for node in graph.nodes} - set(_SPECIAL))
        counts = Counter(node_token(node) for graph in graphs for node in graph.nodes)
        eligible = [(token, count) for token, count in counts.items() if count >= 2 and token not in _SPECIAL]
        tokens = [word for word, _ in sorted(eligible, key=lambda row: (-row[1], row[0]))[:2046]]
        return cls(graphs[0].schema, {key: index for index, key in enumerate((*_SPECIAL, *kinds))},
                   {key: index for index, key in enumerate((*_SPECIAL, *tokens))})

    def encode(self, graph: Graph, label: int | None = None) -> Data:
        graph.check()
        if graph.schema != self.schema:
            raise GraphError("The graph schema does not match the model checkpoint.")
        x = [(self.kinds.get(node.kind, 0), self.tokens.get(node_token(node), 0)) for node in graph.nodes]
        edge_index = []
        edge_type = []
        for source, target, kind in graph.edges:
            relation = EDGE_KINDS.index(kind)
            edge_index.extend(((source, target), (target, source)))
            edge_type.extend((relation, relation + 1))
        data = Data(x=torch.tensor(x, dtype=torch.long),
                    edge_index=torch.tensor(edge_index, dtype=torch.long).t().contiguous(),
                    edge_type=torch.tensor(edge_type, dtype=torch.long), num_nodes=len(x))
        if label is not None:
            data.y = torch.tensor([label], dtype=torch.float32)
        return data
