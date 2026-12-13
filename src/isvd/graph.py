"""Versioned static graph interchange and extraction interface."""

from dataclasses import dataclass, field
from threading import Event
from typing import Protocol

EDGE_KINDS = ("AST", "AST_REVERSE", "CFG", "CFG_REVERSE")
MAX_NODES = 12_000
MAX_EDGES = 70_000


class GraphError(RuntimeError):
    pass


class Cancelled(RuntimeError):
    pass


@dataclass(frozen=True)
class GraphNode:
    kind: str
    token: str
    line: int


@dataclass(frozen=True)
class Graph:
    schema: str
    nodes: list[GraphNode]
    edges: list[tuple[int, int, str]]
    dependencies: list[tuple[int, int, str]] = field(default_factory=list)
    dependencies_ready: bool = False

    def check(self) -> "Graph":
        if not 0 < len(self.nodes) <= MAX_NODES or len(self.edges) > MAX_EDGES:
            raise GraphError("The function graph is empty or exceeds the scan limits.")
        if not all(0 <= a < len(self.nodes) and 0 <= b < len(self.nodes) and kind in ("AST", "CFG")
                   for a, b, kind in self.edges):
            raise GraphError("The extractor returned an invalid graph edge.")
        if {kind for _, _, kind in self.edges} != {"AST", "CFG"}:
            raise GraphError("The extractor did not produce both syntax and control-flow edges.")
        if len(self.dependencies) > 20_000 or not all(
            0 <= a < len(self.nodes) and 0 <= b < len(self.nodes) and kind in ("REACHING_DEF", "CDG")
            for a, b, kind in self.dependencies
        ):
            raise GraphError("The extractor returned an invalid dependency layer.")
        return self


class Extractor(Protocol):
    schema: str

    def batch(self, sources: dict[str, str], cancel: Event) -> dict[str, Graph]:
        """Extract graphs for a bounded batch, omitting unsupported functions."""


def extract(extractor: Extractor, text: str, cancel: Event) -> Graph:
    results = extractor.batch({"snippet": text}, cancel)
    if "snippet" not in results:
        raise GraphError("No supported AST and control-flow graph was produced for the function.")
    return results["snippet"]
