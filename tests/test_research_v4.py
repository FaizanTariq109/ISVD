import ast
import json
from pathlib import Path

import torch

from evaluation.research_v4_robustness import transformations
from evaluation.research_v4_shortcuts import source_views
from training.build_v3_notebook import build
from training.juliet_pairs import SOURCE_PRESERVED, candidate
from training.juliet_pretrain import paired_loss
from training.research_v4_pairs import repository_commit, single_c_file


def test_conservative_views_preserve_linkage_and_storage_duration():
    text = 'static int total(int count) {\n static int saved = 3; /* running value */\n return saved + count;\n}\n'
    variants = transformations(text)
    assert set(variants) == {"indentation", "comment_removal", "parameter_rename"}
    for item in variants.values():
        assert "static int total" in item and "static int saved" in item and "return saved +" in item
    assert "running value" not in variants["comment_removal"]
    assert variants["parameter_rename"].count("isvd_parameter_control") == 2
    assert "parameter_rename" not in transformations("int f(int count) { return read_value(count); }")
    assert not transformations("int f(void) { return \\\n+        2; }")


def test_megavul_mirror_links_use_repository_name_and_fixing_commit():
    commit = "a" * 40
    assert repository_commit(f"https://github.com/org/example/commit/{commit}") == ("example", commit)
    assert repository_commit(f"https://gitlab.com/team/example/-/commit/{commit}") == ("example", commit)
    assert repository_commit(f"https://git.kernel.org/path/example.git/commit/?id={commit}") == ("example", commit)
    assert repository_commit("https://github.com/org/example/commit/HEAD") == ("", "")
    assert single_c_file("['source.c']") and not single_c_file("['source.c', 'header.h']")


def test_shortcut_views_and_source_preserved_juliet_do_not_edit_c():
    filename = "CWE369_example_01.c"
    text = "int bad(int count) {\n return count + 2; /* marker label */\n}\n"
    text += "static int goodG2B(int count) { return count + 1; }"
    pair = candidate(filename, text, {2}, SOURCE_PRESERVED)
    assert "marker label" in pair.before and pair.comparison.startswith("static int goodG2B")
    views = source_views(pair.comparison, "family")
    assert views["storage"]["outer::static"] == 1 and "good" in views["function_name"]
    assert "static" not in views["body_lexical"]


def test_paired_contrastive_and_missing_cwe_losses_are_finite():
    for size in (2, 4):
        logits = torch.randn(size, 2, requires_grad=True)
        hidden = torch.randn(size, 6, requires_grad=True)
        loss = paired_loss(logits, "contrastive", hidden=hidden)
        loss.backward()
        assert torch.isfinite(loss) and torch.isfinite(hidden.grad).all()
    loss = paired_loss(torch.randn(2, 2), "pairwise-cwe", torch.randn(1, 2), torch.tensor([-100]))
    assert torch.isfinite(loss)


def test_notebook_export_uses_standard_library_and_pins_archive_hash():
    path = Path(__file__).resolve().parents[1] / "training/ISVD_GPU_Research_V3.ipynb"
    notebook = json.loads(path.read_bytes())
    assert notebook == build()
    cell = next("".join(row["source"]) for row in notebook["cells"] if "archive_digest" in "".join(row["source"]))
    assert "hashlib.file_digest" in cell
    assert all(not isinstance(node, ast.ImportFrom) or not node.module.startswith("training") for node in ast.walk(ast.parse(cell)))
