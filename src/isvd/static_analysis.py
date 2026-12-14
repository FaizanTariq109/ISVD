"""Run local static analyzers and normalize source-grounded diagnostics."""

import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import plistlib
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from xml.etree import ElementTree

import psutil

from isvd.graph import Cancelled
from isvd.source import Source, isolated_source

MAX_DIAGNOSTICS = 512 * 1024
MAX_RSS = 512 * 1024 * 1024
CLANG_MISSING_CONTEXT = re.compile(
    rb"error: (?:unknown type name|use of undeclared identifier|.*?\bincomplete type|"
    rb".*?\bundefined (?:struct|union)|incomplete definition)", re.IGNORECASE,
)
CLANG_INPUT_DIAGNOSTIC = re.compile(rb"^.*submission\.c:\d+:\d+: (?:fatal )?error:", re.MULTILINE)


@dataclass(frozen=True)
class Finding:
    detector: str
    rule: str
    category: str
    cwe: str
    severity: str
    confidence: str
    line: int
    column: int | None
    evidence: str
    limitation: str


@dataclass(frozen=True)
class StaticResult:
    detector: str
    status: str
    findings: tuple[Finding, ...] = ()
    limitation: str = ""

    def view(self):
        return {"detector": self.detector, "status": self.status,
                "finding_count": len(self.findings), "limitation": self.limitation}


CPP_RULES = {
    "bufferAccessOutOfBounds": ("Buffer bounds", "CWE-119", "high"),
    "bufferAccessOutOfBoundsCond": ("Buffer bounds", "CWE-119", "high"),
    "arrayIndexOutOfBounds": ("Out-of-bounds array access", "CWE-129", "high"),
    "arrayIndexOutOfBoundsCond": ("Out-of-bounds array access", "CWE-129", "high"),
    "negativeIndex": ("Out-of-bounds array access", "CWE-129", "high"),
    "deallocuse": ("Use after free", "CWE-416", "high"),
    "doubleFree": ("Double free", "CWE-415", "high"),
    "nullPointer": ("Null pointer dereference", "CWE-476", "high"),
    "nullPointerRedundantCheck": ("Null pointer dereference", "CWE-476", "high"),
    "zerodiv": ("Division by zero", "CWE-369", "medium"),
    "zerodivcond": ("Division by zero", "CWE-369", "medium"),
    "memleak": ("Memory leak", "CWE-401", "medium"),
    "uninitvar": ("Uninitialized read", "CWE-457", "medium"),
}
CLANG_RULES = {
    "core.DivideZero": ("Division by zero", "CWE-369", "medium"),
    "core.NullDereference": ("Null pointer dereference", "CWE-476", "high"),
    "security.ArrayBound": ("Out-of-bounds array access", "CWE-129", "high"),
    "alpha.security.ArrayBoundV2": ("Out-of-bounds array access", "CWE-129", "high"),
}
CLANG_MALLOC = {
    "Use-after-free": CPP_RULES["deallocuse"],
    "Double free": CPP_RULES["doubleFree"],
    "Memory leak": CPP_RULES["memleak"],
}
CLANG_HEADER = """typedef __SIZE_TYPE__ size_t;
#ifndef NULL
#define NULL ((void *)0)
#endif
void *malloc(size_t);
void *calloc(size_t, size_t);
void *realloc(void *, size_t);
void free(void *);
char *strcpy(char *, const char *);
size_t strlen(const char *);
int snprintf(char *, size_t, const char *, ...);
"""


def finding(source, detector, rule, details, line, column, confidence):
    lines = source.text.splitlines()
    if not details or not 0 < line <= len(lines) or not lines[line - 1].strip():
        return None
    category, cwe, severity = details
    return Finding(detector, rule, category, cwe, severity, confidence, line, column,
                   lines[line - 1].strip()[:240], "Standalone function and modeled library behavior.")


def parse_cppcheck(raw, source):
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("Unexpected XML document type.")
    root = ElementTree.fromstring(raw)
    if root.tag != "results" or root.find("errors") is None:
        raise ValueError("Unexpected Cppcheck report.")
    errors = root.findall("./errors/error")
    if any(error.get("id") in ("syntaxError", "internalError", "cppcheckError") for error in errors):
        raise ValueError("Cppcheck could not analyze the translation unit.")
    results = []
    for error in errors:
        rule = error.get("id", "")
        loc = next((loc for loc in error.findall("location") if Path(loc.get("file", "")).name == "submission.c"), None)
        if rule not in CPP_RULES or loc is None:
            continue
        confidence = ("potential" if error.get("inconclusive") == "true" or rule.endswith("Cond")
                      or rule in ("nullPointerRedundantCheck", "zerodivcond") else "confirmed")
        item = finding(source, "cppcheck", rule, CPP_RULES[rule], int(loc.get("line", "0")),
                       int(loc.get("column", "0")) or None, confidence)
        if item:
            results.append(item)
    return tuple(dict.fromkeys(results))


def parse_clang(raw, source):
    report = plistlib.loads(raw)
    files = report["files"]
    results = []
    for diagnostic in report["diagnostics"]:
        name = diagnostic["check_name"]
        loc = diagnostic["location"]
        if Path(files[loc["file"]]).name != "submission.c":
            continue
        details = CLANG_MALLOC.get(diagnostic.get("type")) if name == "unix.Malloc" else CLANG_RULES.get(name)
        item = finding(source, "clang", name, details, loc["line"], loc.get("col"), "confirmed")
        if item:
            results.append(item)
    return tuple(dict.fromkeys(results))


def fixed_environment():
    keep = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP"}
    return {key: value for key, value in os.environ.items() if key.upper() in keep}


def elevated_process():
    if os.name == "nt":
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    return os.geteuid() == 0


class NativeAnalyzer:
    def __init__(self, name: str, executable: Path | None, workspace: Path, timeout: float = 8):
        self.name = name
        self.executable = executable
        self.workspace = workspace
        self.timeout = timeout

    def ready(self):
        return self.executable is not None and self.executable.is_file()

    def analyze(self, source: Source, cancel: Event) -> StaticResult:
        if cancel.is_set():
            raise Cancelled()
        if not self.ready():
            return StaticResult(self.name, "unavailable", limitation="The local analyzer is not installed.")
        if elevated_process():
            return StaticResult(self.name, "unavailable", limitation="Run ISVD from an unelevated user account.")
        self.workspace.mkdir(parents=True, exist_ok=True)
        try:
            with TemporaryDirectory(prefix=self.name + "-", dir=self.workspace) as temp:
                work = Path(temp)
                private_source = work / "submission.c"
                private_source.write_text(isolated_source(source.text), encoding="utf-8", newline="")
                return self._run(source, work, cancel)
        except (OSError, ValueError, KeyError, IndexError, TypeError, ElementTree.ParseError):
            return StaticResult(self.name, "failed", limitation="The analyzer could not produce a valid local report.")

    def _run(self, source, work, cancel):
        diagnostic = work / "diagnostic"
        if self.name == "cppcheck":
            flags = ["--xml", "--xml-version=2", "--enable=warning", "--inconclusive", "--library=std",
                     "--max-configs=1", "--language=c", "--std=c11", "--platform=unix64", "submission.c"]
            output, parser = diagnostic, parse_cppcheck
        else:
            output, parser = work / "analysis.plist", parse_clang
            (work / "library.h").write_text(CLANG_HEADER, encoding="ascii")
            flags = ["-cc1", "-triple", "x86_64-unknown-linux-gnu", "-analyze", "-analyzer-output=plist",
                     "-analyzer-checker=core,unix.Malloc,security.ArrayBound", "-Wno-implicit-function-declaration",
                     "-include", "library.h", "-std=c11", "-x", "c", "-o", output.name, "submission.c"]
        extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        with diagnostic.open("wb") as stream, subprocess.Popen(
            [str(self.executable.resolve()), *flags], cwd=work, env=fixed_environment(), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=stream, **extra,
        ) as process:
            try:
                child = psutil.Process(process.pid)
            except psutil.NoSuchProcess:
                child = None
            deadline = monotonic() + self.timeout
            while process.poll() is None:
                stopped = cancel.wait(.03)
                oversized = any(path.exists() and path.stat().st_size > MAX_DIAGNOSTICS for path in (output, diagnostic))
                try:
                    oversized = oversized or (child is not None and child.memory_info().rss > MAX_RSS)
                except psutil.NoSuchProcess:
                    pass
                except psutil.AccessDenied:
                    oversized = True
                if stopped or oversized or monotonic() >= deadline:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
                    if stopped:
                        raise Cancelled()
                    return StaticResult(self.name, "failed", limitation="The analyzer reached a local resource limit.")
            if self.name == "clang" and process.returncode and diagnostic.stat().st_size <= MAX_DIAGNOSTICS:
                errors = diagnostic.read_bytes()
                if CLANG_MISSING_CONTEXT.search(errors):
                    return StaticResult(self.name, "failed", limitation="Clang needs declarations or types from the surrounding project.")
                if CLANG_INPUT_DIAGNOSTIC.search(errors):
                    return StaticResult(self.name, "failed", limitation="Clang could not parse or type-check the isolated translation unit.")
            if process.returncode or not output.is_file() or output.stat().st_size > MAX_DIAGNOSTICS:
                raise ValueError("Invalid analyzer result.")
        return StaticResult(self.name, "complete", parser(output.read_bytes(), source),
                            "Analysis models one C function and does not resolve project headers or callers.")


def configured_tools(root: Path):
    workspace = root / ".runtime" / "static"
    tools = []
    for name, setting, pattern in (
        ("cppcheck", "ISVD_CPPCHECK", ".tools/cppcheck-2.22.0/**/cppcheck.exe"),
        ("clang", "ISVD_CLANG", ".tools/clang-21.1.8/Library/bin/clang.exe"),
    ):
        configured = os.environ.get(setting)
        path = Path(configured) if configured else next(iter(sorted(root.glob(pattern))), None)
        tools.append(NativeAnalyzer(name, path, workspace))
    return tools
