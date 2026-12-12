import os
import json
from pathlib import Path
from threading import Event

import pytest
import torch

from conftest import BENIGN, PREDICTION, REVIEW
from isvd.explanation import Ollama
from isvd.features import Features
from isvd.graph import extract
from isvd.joern_graph import JoernExtractor
from isvd.model import ModelError, Predictor
from isvd.source import validate
from training.data import ROOT, load_records


@pytest.mark.integration
def test_real_joern_pyg_graph_and_workspace_cleanup(tmp_path):
    engine = JoernExtractor(ROOT)
    if not engine.ready():
        pytest.skip("Joern bridge has not been built")
    engine.temp_root = tmp_path / "graph-workspace"
    result = extract(engine, BENIGN, Event())
    assert len(result.nodes) >= 10
    assert {kind for _, _, kind in result.edges} == {"AST", "CFG"}
    assert any(node.line == 6 for node in result.nodes)
    assert Features.fit([result]).encode(result).num_nodes == len(result.nodes)
    assert not list(engine.temp_root.iterdir())


@pytest.mark.integration
def test_checkpoint_real_inference_repeats(tmp_path):
    engine = JoernExtractor(ROOT)
    checkpoint = Path(os.environ.get("ISVD_CHECKPOINT", ROOT / "artifacts" / "current"))
    if not engine.ready() or not (checkpoint / "model.json").is_file():
        pytest.skip("Joern bridge and a trained checkpoint are required")
    torch.set_num_threads(4)
    model = Predictor(checkpoint, engine.schema)
    graph = extract(engine, BENIGN, Event())
    first, second = model.predict(graph), model.predict(graph)
    assert first.model_version.startswith("ggnn-")
    assert first.flagged == (first.score >= first.threshold)
    assert first.score == second.score and first.flagged == second.flagged
    together = engine.batch({"left": BENIGN, "right": REVIEW}, Event())["left"]
    assert model.predict(together).score == pytest.approx(first.score, abs=2e-6)
    with pytest.raises(ModelError):
        Predictor(tmp_path, engine.schema)


@pytest.mark.integration
def test_audited_manifest_groups_do_not_cross_splits():
    path = ROOT / "data" / "split.json"
    if not path.is_file():
        pytest.skip("Devign audit output is required")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    records, _, hashes = load_records(ROOT / "data")
    assert hashes == manifest["input_hashes"]
    groups, commits = {}, {}
    for record in records:
        split = manifest["rows"].get(str(record.id))
        if split is None:
            continue
        partition = split["split"]
        assert groups.setdefault(split["group"], partition) == partition
        assert commits.setdefault((record.project, record.commit), partition) == partition
    assert set(groups.values()) == {"train", "validation", "test"}


@pytest.mark.integration
def test_real_phi3_schema_grounding():
    llm = Ollama(timeout=80)
    if not llm.ready():
        pytest.skip("Ollama with local phi3:mini is required")
    result = llm.explain(validate(REVIEW.encode()), PREDICTION, Event())
    assert result["status"] == "available", result
    assert result["model"] == "phi3:mini" and result["lines"] == [2]
