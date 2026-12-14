"""Unit coverage for research controls without requiring a local CUDA device."""

import ast
from collections import Counter
import json
from threading import Event

import numpy as np
import pytest
import torch

from evaluation.research_v2 import comparison, extract
from evaluation.research_v2_final import frozen_spec, intervals, read_reserved
from evaluation.research_v2_fusion import compare
from isvd.graph import GraphError
from training.acquire_v2 import digest
from training.build_gpu_notebooks import build
from training.gpu_finetune_v2 import MODELS, collate, measures, pool_logits, select_threshold, windows
from training.research_v2_data import PROTOCOL, Example, deduplicate, project_key


def test_chunk_coverage_counts_overlap_once_and_reports_gaps():
    ids = list(range(20))
    options = {"context": 10, "prefix": [90], "suffix": [91]}
    prefix = windows(ids, mode="prefix", maximum=3, **options)
    complete = windows(ids, mode="chunks", maximum=5, **options)
    capped = windows(ids, mode="chunks", maximum=2, **options)
    assert prefix.covered == 8 and complete.covered == 20 and capped.covered == 16
    assert capped.parts[0][1] == 0 and capped.parts[-1][-2] == 19
    assert all(len(part) <= 10 for part in complete.parts)


def test_padding_and_pooling_produce_one_logit_pair_per_function():
    ids, mask, sizes, labels = collate([(((1, 2), (3,)), 1), (((4, 5, 6),), 0)], 0)
    output = pool_logits(torch.tensor([[1., 8.], [3., 0.], [5., 2.]]), sizes)
    assert ids.shape == mask.shape == (3, 8)
    assert labels.tolist() == [1, 0] and mask.sum(1).tolist() == [2, 1, 3]
    assert output.tolist() == [[2., 4.], [5., 2.]]


def test_threshold_selects_the_fpr_cap_even_with_saturated_scores():
    labels = np.asarray([0, 0, 0, 0, 1, 1])
    scores = np.asarray([1., 1., .3, .2, .9, .8])
    threshold = select_threshold(labels, scores)
    result = measures(labels, scores, threshold)
    assert threshold > 1.0 and result["fpr"] == 0 and result["confusion_matrix"]["fn"] == 2


def test_normalized_label_conflicts_do_not_cross_splits():
    counts = Counter()
    rows = [Example("a", 0, "p", "c", 0, (), "int x(int a) {return a;}"),
            Example("b", 1, "q", "d", 1, (), "int y(int b) {return b;}")]
    assert deduplicate(rows, counts) == [] and counts["conflicting_normalized_clones"] == 2
    assert project_key("https://github.com/example/Proj-Name.git") == project_key("Proj_Name")


def test_gpu_notebook_code_is_valid_and_never_loads_the_sealed_corpus():
    for platform, path in (("Kaggle", "/kaggle/working/isvd"), ("Colab", "/content/isvd")):
        notebook = build(platform, path)
        for cell in notebook["cells"]:
            if cell["cell_type"] != "code":
                continue
            text = "".join(cell["source"])
            ast.parse(text)
            assert "sealed-bigvul.json" not in text and "drive.mount" not in text


def test_graph_comparison_keeps_supported_rows_when_a_batch_fails():
    class Extractor:
        def batch(self, rows, stop):
            if "unsupported" in rows:
                raise GraphError("Fixture graph unavailable.")
            return rows

    assert extract(Extractor(), {"valid": "int f(void) { return 0; }", "unsupported": ""}, Event()) == {
        "valid": "int f(void) { return 0; }"}
    report = comparison([0, 1, 0, 1], [False, True, False, False])
    assert report["recall"] == .5 and report["roc_auc"] is None


def test_final_protocol_binds_the_checkpoint_threshold_and_manifest(tmp_path):
    index = tmp_path / "index.json"
    index.write_text(json.dumps({"dataset": "diversevul", "protocol": PROTOCOL, "test_commitment": "fixed"}))
    training = tmp_path / "training.json"
    _, revision, weights = MODELS["unixcoder"]
    training.write_text(json.dumps({"experiment": {"encoder": "unixcoder", "fine_tune": "lora", "context": 256,
                                                  "window_policy": "chunks", "max_windows": 6, "batch_size": 2,
                                                  "model_revision": revision, "base_weights_sha256": weights,
                                                  "development_index_sha256": digest(index)},
                                    "epochs": [{"checkpoint": "epoch-001", "threshold": .71,
                                                "validation": {"fpr": .15}}], "best_checkpoint": "epoch-001"}))
    checkpoint = tmp_path / "epoch-001"
    (checkpoint / "model").mkdir(parents=True)
    (checkpoint / "model/adapter_model.safetensors").write_bytes(b"fixture")
    (checkpoint / "model/adapter_config.json").write_text("{}")
    plan = frozen_spec(training, checkpoint, index)
    assert plan["threshold"] == .71 and len(plan["checkpoint_digests"]) == 2
    changed = tmp_path / "manifest.json"
    changed.write_text("{}")
    with pytest.raises(ValueError, match="frozen commitment"):
        read_reserved(tmp_path, changed, plan["sealed_commitment"])
    with pytest.raises(ValueError, match="validation selection"):
        frozen_spec(training, tmp_path / "epoch-002", index)


def test_project_bootstrap_resamples_groups():
    values = intervals(np.array([1, 0, 1, 0]), np.array([1, 0, 1, 0]), ["a", "a", "b", "b"], replicates=12)
    assert values == {"f1": [1., 1.], "fpr": [0., 0.], "replicates_with_both_classes": 12}


def test_fusion_uses_the_same_held_groups_for_every_candidate():
    projects = [f"fixture-{i}" for i in range(20) for _ in range(2)]
    truth = np.tile([0, 1], 20)
    inputs = np.column_stack((.15 + .7 * truth, .75 - .6 * truth, .2 + .4 * truth, truth))
    report = compare(projects, truth, inputs, [("CWE-125",)] * len(truth))
    assert report["calibration_projects"] + report["grouped_validation_projects"] == 20
    for result in report["results"].values():
        assert result["grouped_validation"]["count"] == 2 * report["grouped_validation_projects"]
        assert result["cwe_positive_recall"]["CWE-125"]["support"] == report["grouped_validation_projects"]
