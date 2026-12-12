"""Validate UTF-8 submissions and bound the C parser's input."""

from dataclasses import dataclass
from pathlib import PurePosixPath
import re

from tree_sitter import Language, Node, Parser
import tree_sitter_c

MAX_BYTES = 64 * 1024
C_LANGUAGE = Language(tree_sitter_c.language())


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    text: str
    filename: str
    function: str


def parse(text: str):
    return Parser(C_LANGUAGE).parse(text.encode("utf-8"))


def function_nodes(root: Node) -> list[Node]:
    pending = [root]
    functions = []
    while pending:
        node = pending.pop()
        if node.type == "function_definition":
            functions.append(node)
        pending.extend(reversed(node.named_children))
    return functions


def function_name(node: Node) -> str:
    while child := node.child_by_field_name("declarator"):
        node = child
    for candidate in node.named_children:
        if candidate.type == "identifier":
            node = candidate
            break
    return node.text.decode("utf-8") if node.type == "identifier" else "function"


def validate(raw: bytes, filename: str = "snippet.c") -> Source:
    if len(raw) > MAX_BYTES:
        raise InputError("Use a C function no larger than 64 KiB.")
    name = PurePosixPath(filename.replace("\\", "/")).name
    if not name.lower().endswith(".c") or len(name) < 3:
        raise InputError("Select a C source file ending in .c.")
    name = re.sub(r"[^\w.() +%\-]", "_", name)
    if len(name) > 120:
        name = name[:118] + ".c"
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError("Save the C source file as UTF-8 and try again.") from exc
    if not text.strip():
        raise InputError("Paste a C function or choose a .c file to continue.")
    if any(ord(char) < 32 and char not in "\n\r\t\f\v" for char in text):
        raise InputError("The source contains unsupported control characters.")
    tree = parse(text)
    functions = function_nodes(tree.root_node)
    if len(functions) != 1:
        raise InputError("Submit exactly one complete C function. Headers and declarations may accompany it.")
    if tree.root_node.has_error:
        raise InputError("The C source could not be parsed. Check its syntax and any project-specific macros.")
    return Source(text, name, function_name(functions[0]))


_SPLICE = re.compile(r"(?:\\|\?\?/)(?:\r\n|\r|\n)")
_COMMENTS_AND_LITERALS = re.compile(r'//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|'
                                    r"'(?:\\.|[^'\\\n])*'")
_DIRECTIVE = re.compile(r"(?m)(?:^|(?<=\r))[ \t\f\v]*(?:#|%:|\?\?=)[^\r\n]*")


def _blank(match: re.Match) -> str:
    return "".join(ch if ch in "\r\n" else " " for ch in match[0])


def isolated_source(text: str) -> str:
    # Identify logical directives after C line splicing and comment removal,
    # then mask their spans in the physical source to preserve line numbers.
    spans = []
    start = 0
    for match in _SPLICE.finditer(text):
        spans.append(range(start, match.start()))
        start = match.end()
    spans.append(range(start, len(text)))
    indices = [index for span in spans for index in span]
    logical = "".join(text[index] for index in indices)
    probe = _COMMENTS_AND_LITERALS.sub(lambda match: _blank(match) if match[0].startswith("/") else match[0],
                                       logical)
    out = list(text)
    for match in _DIRECTIVE.finditer(probe):
        # Start at the marker so a preceding comment's delimiters stay intact,
        # and mask continuations through the physical end of the directive.
        marker = match.start() + len(match[0]) - len(match[0].lstrip(" \t\f\v"))
        first, end = indices[marker], indices[match.end() - 1] + 1
        out[first:end] = [ch if ch in "\r\n" else " " for ch in text[first:end]]
    return "".join(out)
