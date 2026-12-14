"""Measure isolated versus genuine cJSON build context with static analysis only."""

import argparse
from pathlib import Path
import plistlib
import shutil
import subprocess
from tempfile import TemporaryDirectory

from isvd.source import InputError, function_name, function_nodes, parse, validate
from isvd.static_analysis import CLANG_INPUT_DIAGNOSTIC, CLANG_MISSING_CONTEXT
from training.acquire_v2 import digest
from training.data import write_json

COMMIT = "c859b25da02955fef659d658b8f324b5cde87be3"
FUNCTIONS = ("cJSON_New_Item", "compare_double", "get_decimal_point", "buffer_skip_whitespace", "cast_away_const")


def analyze(clang, source, result):
    args = [str(clang), "--analyze", "-std=c11", "-Xanalyzer", "-analyzer-checker=core,unix.Malloc,security.ArrayBound",
            "-Xanalyzer", "-analyzer-output=plist", "-o", str(result), str(source)]
    try:
        completed = subprocess.run(args, cwd=source.parent, capture_output=True, timeout=25, check=False)
    except subprocess.TimeoutExpired:
        return {"status": "deadline"}
    if completed.returncode == 0 and result.is_file():
        return {"status": "complete", "diagnostics": len(plistlib.loads(result.read_bytes())["diagnostics"])}
    if b"file not found" in completed.stderr:
        return {"status": "toolchain_or_header_missing"}
    if CLANG_MISSING_CONTEXT.search(completed.stderr):
        return {"status": "project_declaration_missing"}
    if CLANG_INPUT_DIAGNOSTIC.search(completed.stderr):
        return {"status": "isolated_input_diagnostic"}
    return {"status": "unclassified_failure", "exit_code": completed.returncode}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--clang", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    host_clang = shutil.which("clang")
    clang = args.clang or (Path(host_clang) if host_clang else None)
    if clang is None:
        parser.error("An installed Clang with the host C headers is required.")
    clang = clang.resolve(strict=True)
    root = args.checkout.resolve(strict=True)
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True, timeout=10).strip()
    if head != COMMIT or subprocess.run(["git", "-C", str(root), "diff", "--quiet", "HEAD", "--", "cJSON.c", "cJSON.h"],
                                        timeout=10, check=False).returncode:
        raise ValueError("Supply the unmodified pinned cJSON release.")
    source = root / "cJSON.c"
    tree = parse(source.read_text(encoding="utf-8"))
    functions = {function_name(node): node.text for node in function_nodes(tree.root_node)}
    isolated = {}
    with TemporaryDirectory(prefix="isvd-cjson-analysis-") as scratch:
        work = Path(scratch)
        context = analyze(clang, source, work / "with-context.plist")
        for name in FUNCTIONS:
            try:
                checked = validate(functions.get(name, b""))
            except InputError:
                isolated[name] = {"status": "outside_submission_scope"}
                continue
            input_file = work / "submission.c"
            input_file.write_text(checked.text, encoding="utf-8")
            isolated[name] = analyze(clang, input_file, work / f"{name}.plist")
    version = subprocess.check_output([str(clang), "--version"], text=True, timeout=10).splitlines()[0]
    write_json(args.output, {"project": "cJSON", "commit": COMMIT, "clang": version,
                             "source_sha256": digest(source), "header_sha256": digest(root / "cJSON.h"),
                             "translation_unit": context, "single_functions": isolated})


if __name__ == "__main__":
    main()
