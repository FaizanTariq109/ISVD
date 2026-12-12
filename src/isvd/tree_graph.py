"""Optional Tree-sitter AST and intraprocedural statement-flow approximation."""

from threading import Event

from isvd.graph import Cancelled, Graph, GraphError, GraphNode, MAX_NODES
from isvd.source import function_nodes, isolated_source, parse


class TreeExtractor:
    schema = "tree-sitter-c-0.24.1-ast-statement-cfg-v1"

    def batch(self, sources: dict[str, str], cancel: Event) -> dict[str, Graph]:
        graphs = {}
        for key, text in sources.items():
            if cancel.is_set():
                raise Cancelled()
            tree = parse(isolated_source(text))
            functions = function_nodes(tree.root_node)
            if len(functions) != 1 or tree.root_node.has_error:
                continue
            try:
                graphs[key] = _Builder(self.schema).build(functions[0])
            except (GraphError, RecursionError):
                continue
        return graphs


class _Builder:
    def __init__(self, schema):
        self.schema = schema
        self.nodes = [GraphNode("entry", "", 0), GraphNode("exit", "", 0)]
        self.edges = set()
        self.indices = {}
        self.labels = {}

    def add(self, root):
        pending = [(root, None)]
        while pending:
            node, parent = pending.pop()
            if node.type == "comment":
                continue
            if len(self.nodes) >= MAX_NODES:
                raise GraphError("The function graph exceeds the node limit.")
            index = len(self.nodes)
            self.indices[node.id] = index
            token = node.text[:96].decode("utf-8", errors="ignore") if not node.child_count else ""
            self.nodes.append(GraphNode(node.type, token, node.start_point.row + 1))
            if parent is not None:
                self.edges.add((parent, index, "AST"))
            if node.type == "labeled_statement":
                label = node.child_by_field_name("label")
                if label:
                    self.labels[label.text] = index
            pending.extend((child, index) for child in reversed(node.children)
                           if child.is_named or child.type not in ("(", ")", "{", "}", ";", ","))
        return self.indices[root.id]

    def link(self, origin, *targets):
        self.edges.update((origin, dest, "CFG") for dest in targets)

    def flow(self, stmt, after, break_to, continue_to):
        if stmt is None or stmt.type == "comment":
            return after
        index = self.indices[stmt.id]
        kind = stmt.type
        if kind in ("compound_statement", "else_clause"):
            return self.sequence(stmt.named_children, after, break_to, continue_to)
        if kind == "if_statement":
            yes = self.flow(stmt.child_by_field_name("consequence"), after, break_to, continue_to)
            no = self.flow(stmt.child_by_field_name("alternative"), after, break_to, continue_to)
            self.link(index, yes, no)
        elif kind in ("while_statement", "for_statement", "do_statement"):
            body = self.flow(stmt.child_by_field_name("body"), index, after, index)
            self.link(index, body, after)
            if kind == "do_statement":
                return body
        elif kind == "switch_statement":
            children = stmt.child_by_field_name("body").named_children
            cases = [child for child in children if child.type == "case_statement"]
            self.sequence(children, after, after, continue_to)
            self.link(index, after, *(self.indices[case.id] for case in cases))
        elif kind in ("case_statement", "labeled_statement"):
            expression = stmt.child_by_field_name("value") or stmt.child_by_field_name("label")
            self.link(index, self.sequence(
                [child for child in stmt.named_children if child != expression],
                after, break_to, continue_to,
            ))
        elif kind == "goto_statement":
            label = stmt.child_by_field_name("label")
            self.link(index, self.labels.get(label.text, after) if label else after)
        else:
            target = {"return_statement": 1, "break_statement": break_to,
                      "continue_statement": continue_to}.get(kind, after)
            self.link(index, target)
        return index

    def sequence(self, statements, after, break_to, continue_to):
        for stmt in reversed(statements):
            after = self.flow(stmt, after, break_to, continue_to)
        return after

    def build(self, function):
        self.add(function)
        self.link(0, self.flow(function.child_by_field_name("body"), 1, 1, 1))
        return Graph(self.schema, self.nodes, sorted(self.edges)).check()
