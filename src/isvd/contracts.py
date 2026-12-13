"""Conservative intraprocedural checks for unproved C input contracts."""

import ast
from threading import Event

from isvd.graph import Cancelled
from isvd.source import function_nodes, parse
from isvd.static_analysis import StaticResult, finding

CHECKER = "source-contracts"
CHECKS = {
    "index-range": ("Unproved index bounds", "CWE-129", "high"),
    "nonzero-divisor": ("Unproved nonzero divisor", "CWE-369", "medium"),
    "string-capacity": ("Unproved string copy capacity", "CWE-120", "high"),
}
INVERSE = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}
SWAP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}


def unwrap(node):
    while node and node.type in ("parenthesized_expression", "condition_clause") and node.named_child_count == 1:
        node = node.named_children[0]
    return node


def identifier(node):
    node = unwrap(node)
    return node.text if node and node.type == "identifier" else None


def walk(node):
    pending = [node]
    while pending:
        current = pending.pop()
        yield current
        pending.extend(reversed(current.named_children))


def integer(node):
    node = unwrap(node)
    if node is None:
        return None
    if node.type == "unary_expression" and node.children[0].type == "-":
        value = integer(node.child_by_field_name("argument"))
        return -value if value is not None else None
    if node.type != "number_literal":
        return None
    token = node.text.rstrip(b"uUlL")
    try:
        return int(token, 8 if len(token) > 1 and token[0:1] == b"0" and token[1:2].isdigit() else 0)
    except ValueError:
        return None


def call(node):
    args = node.child_by_field_name("arguments")
    return identifier(node.child_by_field_name("function")), args.named_children if args else []


def condition_key(node):
    node = unwrap(node)
    if node and node.type == "call_expression":
        name, arguments = call(node)
        if name == b"strlen" and len(arguments) == 1 and identifier(arguments[0]):
            return b"strlen:" + identifier(arguments[0])
    return identifier(node)


def facts_from(node, truth):
    node = unwrap(node)
    if not node:
        return set()
    if node.type == "unary_expression" and node.children[0].type == "!":
        return facts_from(node.child_by_field_name("argument"), not truth)
    if node.type == "binary_expression":
        operator = node.child_by_field_name("operator")
        op = operator.type if operator else None
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        if (op == "&&" and truth) or (op == "||" and not truth):
            return facts_from(left, truth) | facts_from(right, truth)
        if op in INVERSE:
            name, value = condition_key(left), integer(right)
            if name is None or value is None:
                name, value, op = condition_key(right), integer(left), SWAP[op]
            if name is not None and value is not None:
                return {(name, op if truth else INVERSE[op], value)}
    name = identifier(node)
    return {(name, "!=" if truth else "==", 0)} if name else set()


def interval(name, facts, unsigned=False):
    low, high, excluded = (0 if unsigned else float("-inf")), float("inf"), set()
    for key, op, value in facts:
        if key != name:
            continue
        if op in (">", ">=", "=="):
            low = max(low, value + (op == ">"))
        if op in ("<", "<=", "=="):
            high = min(high, value - (op == "<"))
        if op == "!=":
            excluded.add(value)
    return low, high, excluded


def inputs(function):
    parameters, symbols, unsigned = {}, set(), set()
    declarator = function.child_by_field_name("declarator")
    arguments = next((node for node in walk(declarator) if node.type == "parameter_list"), None)
    if not arguments:
        return parameters, unsigned
    for param in arguments.named_children:
        decl = param.child_by_field_name("declarator")
        if not decl:
            continue
        symbol = next((node for node in walk(decl) if node.type == "identifier"), None)
        kind = param.child_by_field_name("type")
        if not symbol or not kind:
            continue
        name = symbol.text
        integral = kind.type in ("primitive_type", "sized_type_specifier") and not (
            {b"float", b"double", b"void"} & set(kind.text.split()))
        if decl.type == "identifier" and integral:
            parameters[name] = "scalar"
            if b"unsigned" in kind.text:
                unsigned.add(name)
        elif decl.type == "pointer_declarator" and kind.text == b"char":
            parameters[name] = "string"
        symbols.add(name)
    # Skip inputs modified, shadowed, or passed by address anywhere in the body.
    for node in walk(function.child_by_field_name("body")):
        if node.type in ("assignment_expression", "update_expression", "pointer_expression", "declaration"):
            suspect = node.child_by_field_name("left") or node.child_by_field_name("argument")
            if node.type == "declaration":
                decl = node.child_by_field_name("declarator")
                suspect = decl.child_by_field_name("declarator") or decl if decl else None
            if (name := identifier(suspect)) in symbols:
                parameters.pop(name, None)
    return parameters, unsigned


class ContractAnalyzer:
    name = CHECKER

    def ready(self):
        return True

    def analyze(self, source, cancel: Event):
        root = parse(source.text).root_node
        function = function_nodes(root)[0]
        parameters, unsigned = inputs(function)
        arrays, results = {}, []
        macros = {identifier(node.child_by_field_name("name")) for node in root.named_children
                  if node.type in ("preproc_def", "preproc_function_def")}

        def report(rule, node):
            row, column = node.start_point
            item = finding(source, CHECKER, rule, CHECKS[rule], row + 1, column + 1, "potential")
            if item:
                results.append(item)

        def inspect(node, facts):
            pending = [(node, facts)]
            while pending:
                if cancel.is_set():
                    raise Cancelled()
                child, known = pending.pop()
                if child.type == "conditional_expression":
                    condition = child.child_by_field_name("condition")
                    for part, truth in (("consequence", True), ("alternative", False)):
                        branch = child.child_by_field_name(part)
                        if branch:
                            pending.append((branch, known | facts_from(condition, truth)))
                    pending.append((condition, known))
                    continue
                operator = child.child_by_field_name("operator")
                if child.type == "binary_expression" and operator and operator.type in ("&&", "||"):
                    left = child.child_by_field_name("left")
                    right = child.child_by_field_name("right")
                    pending.extend(((right, known | facts_from(left, operator.type == "&&")), (left, known)))
                    continue
                pending.extend((descendant, known) for descendant in child.named_children)
                if child.type == "subscript_expression":
                    name = identifier(child.child_by_field_name("argument"))
                    index = identifier(child.child_by_field_name("index"))
                    if name in arrays and parameters.get(index) == "scalar":
                        low, high, _ = interval(index, known, index in unsigned)
                        if low <= high and (low < 0 or high >= arrays[name][0]):
                            report("index-range", child)
                elif child.type == "binary_expression":
                    name = identifier(child.child_by_field_name("right"))
                    if operator and operator.type in ("/", "%") and parameters.get(name) == "scalar":
                        low, high, excluded = interval(name, known, name in unsigned)
                        if low <= 0 <= high and 0 not in excluded:
                            report("nonzero-divisor", child)
                elif child.type == "call_expression":
                    name, arguments = call(child)
                    if name != b"strcpy" or name in macros or len(arguments) != 2:
                        continue
                    dest, value = identifier(arguments[0]), unwrap(arguments[1])
                    if dest not in arrays or arrays[dest][1] != b"char":
                        continue
                    if parameters.get(identifier(value)) == "string":
                        low, high, _ = interval(b"strlen:" + identifier(value), known, True)
                        if low <= high and high >= arrays[dest][0]:
                            report("string-capacity", child)
                    elif value.type == "string_literal" and b"\\" not in value.text:
                        try:
                            length = len(ast.literal_eval(value.text.decode()).encode())
                        except (ValueError, SyntaxError, AttributeError):
                            continue
                        if length >= arrays[dest][0]:
                            report("string-capacity", child)

        def analyze(node, facts, depth=0):
            if cancel.is_set():
                raise Cancelled()
            if depth > 50:
                return False
            if node.type == "compound_statement":
                previous = arrays.copy()
                for statement in node.named_children:
                    if not analyze(statement, facts, depth + 1):
                        arrays.clear()
                        arrays.update(previous)
                        return False
                arrays.clear()
                arrays.update(previous)
            elif node.type == "if_statement":
                condition = node.child_by_field_name("condition")
                true_facts = facts | facts_from(condition, True)
                false_facts = facts | facts_from(condition, False)
                consequence = node.child_by_field_name("consequence")
                alternative = node.child_by_field_name("alternative")
                if alternative and alternative.type == "else_clause":
                    alternative = alternative.named_children[-1]
                yes = analyze(consequence, true_facts, depth + 1)
                no = not alternative or analyze(alternative, false_facts, depth + 1)
                if not (yes or no):
                    return False
                facts.update(true_facts & false_facts if yes and no else true_facts if yes else false_facts)
            elif node.type == "declaration":
                for decl in node.children_by_field_name("declarator"):
                    d = decl.child_by_field_name("declarator") if decl.type == "init_declarator" else decl
                    name = identifier(d.child_by_field_name("declarator")) if d else None
                    count = integer(d.child_by_field_name("size")) if d else None
                    kind = node.child_by_field_name("type")
                    if name and count and count > 0 and kind:
                        arrays[name] = (count, kind.text)
            elif node.type in ("expression_statement", "return_statement"):
                inspect(node, facts)
                return node.type != "return_statement"
            elif node.type not in ("comment", ";"):
                # A branch, loop or preprocessing construct outside the model can change reachability.
                return False
            return True

        analyze(function.child_by_field_name("body"), set())
        return StaticResult(CHECKER, "complete", tuple(dict.fromkeys(results)),
                            "Potential findings use fixed local arrays, direct inputs and simple guards. Caller bounds are unknown.")
