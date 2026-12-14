import json
import ast

import numpy as np
import pytest
import torch

from training.checkpoint_store import mirror, seal, verify
from training.build_v3_notebook import build
from training.data import shingle_set
from training.gpu_finetune_v2 import pool_logits
from training.juliet_pairs import candidate
from training.juliet_pretrain import paired_loss, paired_metrics
from training.research_v2_data import signature
from training.research_v3_data import CloneIndex, fold
from training.research_v3_objectives import calculate, fit_calibration, objective, operating_point


def test_exact_clone_index_matches_brute_force():
    codes = [f"int read(int n) {{ int next=n+{i}; if (next<2) return 2; return next; }}" for i in range(10)]
    codes.extend(["int reset(int *value) { *value = 0; return 0; }", "int f(void) { return 2; }"])
    candidates = codes + ["int add(int total) { int next=total+12; if (next<5) return 8; return next; }",
                          "void f(int x) { while (x > 0) --x; }"]
    observed = CloneIndex(codes)
    reference = [shingle_set(signature(code)) for code in codes]
    for code in candidates:
        value = shingle_set(signature(code))
        expected = any((value | rhs) and 100 * len(value & rhs) >= 88 * len(value | rhs) for rhs in reference)
        assert observed.contains(code) == expected
    assert fold("same-project") == fold("same-project")


def test_focal_and_window_pooling_are_finite_for_single_class_batches():
    logits = torch.tensor([[0., 2.], [2., 0.], [0., 1.]], requires_grad=True)
    pooled = pool_logits(logits, [2, 1], "max-margin")
    assert (pooled[:, 1] - pooled[:, 0]).tolist() == [2., 1.]
    loss = objective("focal", 10, 100, "cpu")(pooled, torch.tensor([1, 1]))
    loss.backward()
    assert torch.isfinite(loss) and torch.isfinite(logits.grad).all()


def test_calibration_selects_exact_small_threshold_and_respects_cap():
    labels = np.array([0, 0, 0, 0, 1, 1])
    probabilities = np.array([.001, .003, .009, .011, .013, .012])
    assert operating_point(labels, probabilities) == .012
    inverted = fit_calibration(labels, 1 - probabilities)
    assert inverted["slope"] == 0 and np.allclose(calculate(probabilities, inverted), labels.mean())
    assert operating_point(labels, np.ones(6)) > 1


def test_verified_checkpoint_mirror_is_idempotent_and_detects_corruption(tmp_path):
    epoch = tmp_path / "local" / "epoch-001"
    (epoch / "model").mkdir(parents=True)
    (epoch / "model/adapter_model.safetensors").write_bytes(b"shape fixture")
    (epoch / "training-state.pt").write_bytes(b"state fixture")
    seal(epoch)
    private = tmp_path / "private" / epoch.name
    mirror(epoch, private)
    mirror(epoch, private)
    assert verify(epoch) == verify(private)
    assert "sha256" in json.loads((private / "checkpoint-sha256.json").read_bytes())
    (private / "training-state.pt").write_bytes(b"corrupt fixture")
    with pytest.raises(ValueError, match="SHA-256"):
        verify(private)


def test_synthetic_pair_requires_a_matching_annotation_and_masks_labels():
    filename = "CWE369_Divide_by_Zero__example_01.c"
    source = "int bad(int count) {\n    return 10/count; /* label marker */\n}\n"
    source += "int goodG2B(int count) { return count ? 10/count : 0; }\n"
    pair = candidate(filename, source, {2})
    assert pair is not None and pair.cwe == 369 and pair.family.endswith("example")
    assert "goodG2B" not in pair.comparison and "label marker" not in pair.before
    assert candidate(filename, source, {4}) is None


def test_paired_objective_penalizes_fix_reversal():
    directed = torch.tensor([[0., 3.], [3., 0.]])
    assert paired_loss(directed, "pairwise") < paired_loss(directed.flip(0), "pairwise")
    result = paired_metrics(np.array([.7, .2, .8, .9]), [369, 369])
    assert result["correct_order"] == result["both_correct"] == 1
    assert result["per_cwe"]["369"] == {"support": 2, "ordered": 1, "both_correct": 1}


def test_v3_notebook_only_acquires_the_public_training_corpus():
    for cell in build()["cells"]:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"])
            ast.parse(source)
            assert "sealed-bigvul" not in source and "drive.mount" not in source
