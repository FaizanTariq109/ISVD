"""Unit coverage for research controls without requiring a local CUDA device."""

import ast
from collections import Counter

import numpy as np
import torch

from training.build_gpu_notebooks import build
from training.gpu_finetune_v2 import collate, measures, pool_logits, select_threshold, windows
from training.research_v2_data import Example, deduplicate, project_key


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
