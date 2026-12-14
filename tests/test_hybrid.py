"""Small standalone fixtures are parsed only and carry no executable harness."""

from pathlib import Path
import json
import sqlite3
from threading import Event

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from conftest import FixtureOllama, PREDICTION
from isvd.contracts import ContractAnalyzer
from isvd.explanation import Ollama
from isvd.graph import Cancelled
from isvd.hybrid import decide
from isvd.joern_graph import JoernExtractor
from isvd.repository import Repository, SCHEMA, utcnow
from isvd.service import ScanService
from isvd.source import validate
from isvd import static_analysis
from isvd.static_analysis import NativeAnalyzer, StaticResult, configured_tools
from isvd.tree_graph import TreeExtractor
from test_workflow import HEADERS, terminal

ROOT = Path(__file__).resolve().parents[1]
PAIRS = (
    ("string-capacity", "void take(const char *word){char slot[12]; strcpy(slot,word);}",
     'void take(const char *word){char slot[12]; snprintf(slot,sizeof slot,"%s",word);}'),
    ("index-range", "int get(int i){int stock[3]={4,5,6}; return stock[i];}",
     "int get(int i){int stock[3]={4,5,6}; if(i < 0 || i >= 3) return 0; return stock[i];}"),
    ("nonzero-divisor", "int ratio(int count){return 10/count;}",
     "int ratio(int count){return count != 0 ? 10/count : 0;}"),
)
LIFETIME_PAIR = (
    "void measure(void){\nint *value=malloc(sizeof(int));\nif(!value)return;\n*value=5;\n"
    'free(value);\nprintf("%d",*value);\n}',
    "void measure(void){\nint *value=malloc(sizeof(int));\nif(!value)return;\n*value=5;\n"
    'printf("%d",*value);\nfree(value);\n}',
)


@pytest.mark.parametrize("rule,review,guarded", PAIRS)
def test_semantic_contract_pairs(rule, review, guarded):
    analyzer = ContractAnalyzer()
    result = analyzer.analyze(validate(review.encode()), Event())
    assert [(item.rule, item.confidence) for item in result.findings] == [(rule, "potential")]
    assert not analyzer.analyze(validate(guarded.encode()), Event()).findings


def test_capacity_guarded_use_of_same_copy_api():
    source = validate(b"void put(const char *word){char slot[12]; if(strlen(word) >= 12) return; strcpy(slot,word);}")
    assert not ContractAnalyzer().analyze(source, Event()).findings


@pytest.mark.integration
def test_real_cppcheck_lifetime_pair_and_other_categories():
    tool = configured_tools(ROOT)[0]
    if not tool.ready():
        pytest.skip("Requires the local Cppcheck build")
    review, safe = (tool.analyze(validate(src.encode()), Event()) for src in LIFETIME_PAIR)
    assert review.status == safe.status == "complete"
    assert [result.cwe for result in review.findings] == ["CWE-416"]
    assert not safe.findings
    cases = (
        ("CWE-369", "int ratio(void){int divisor=0; return 9/divisor;}"),
        ("CWE-476", "int take(void){int *ptr=0; return *ptr;}"),
        ("CWE-415", "void release(void){int *ptr=malloc(sizeof(int)); if(ptr){free(ptr); free(ptr);}}"),
        ("CWE-401", "void allocate(void){int *ptr=malloc(sizeof(int)); if(ptr) *ptr=1;}"),
    )
    for cwe, snippet in cases:
        assert cwe in {row.cwe for row in tool.analyze(validate(snippet.encode()), Event()).findings}


@pytest.mark.integration
def test_joern_dependencies_preserve_original_graph_input():
    original = JoernExtractor(ROOT)
    extended = JoernExtractor(ROOT, dependencies=True)
    if not original.ready():
        pytest.skip("Requires the local Joern build")
    sources = {"guarded": PAIRS[1][2]}
    baseline = original.batch(sources, Event())["guarded"]
    augmented = extended.batch(sources, Event())["guarded"]
    assert baseline.nodes == augmented.nodes and baseline.edges == augmented.edges
    assert augmented.dependencies_ready and {row[2] for row in augmented.dependencies} == {"CDG", "REACHING_DEF"}


@pytest.mark.integration
def test_real_clang_reports_return_after_release(tmp_path):
    tool = configured_tools(ROOT)[1]
    if not tool.ready():
        pytest.skip("Requires the local Clang build")
    tool.workspace = tmp_path / "clang"
    source = validate(b"int totals(void){int *p=malloc(sizeof(int)); if(!p)return 0; *p=8; free(p); return *p;}")
    result = tool.analyze(source, Event())
    assert result.status == "complete" and {finding.cwe for finding in result.findings} == {"CWE-416"}
    assert not list(tool.workspace.iterdir())
    partial = validate(b"int count_records(ProjectRecord *record) { return record ? 1 : 0; }")
    unavailable = tool.analyze(partial, Event())
    assert unavailable.status == "failed" and not unavailable.findings
    assert "surrounding project" in unavailable.limitation and "ProjectRecord" not in unavailable.limitation
    mismatch = validate(b"int transform(int count) { return count.field; }")
    rejected = tool.analyze(mismatch, Event())
    assert rejected.status == "failed" and "parse or type-check" in rejected.limitation
    assert "field" not in rejected.limitation and not rejected.findings
    assert not list(tool.workspace.iterdir())


def test_static_evidence_publishes_without_model_and_preserves_split_status(tmp_path):
    class MissingCppcheck:
        name = "cppcheck"

        def ready(self):
            return False

        def analyze(self, _source, _stop):
            return StaticResult(self.name, "failed", limitation="Test deadline.")

    class NoLLM(FixtureOllama):
        def explain_findings(self, _source, findings, _cancel):
            assert findings[0]["cwe"] == "CWE-369"
            return {"status": "unavailable", "reason": "Test guidance fallback."}

    service = ScanService(TreeExtractor(), None, NoLLM(), Repository(tmp_path / "hybrid.sqlite3"),
                          [MissingCppcheck(), ContractAnalyzer()])
    with TestClient(create_app(service, ("testserver",))) as client:
        for source, decision in zip(PAIRS[-1][1:], ("static_potential", "partial"), strict=True):
            key = client.post("/api/scans", json={"source": source}, headers=HEADERS).json()["id"]
            assert terminal(client, key)["status"] == "completed"
            row = client.get("/api/history/" + key).json()
            assert row["decision"] == decision and row["model_flagged"] is None
            assert row["flagged"] == (decision == "static_potential")
            assert row["score"] is None and row["detection"]["analyzers"][0]["status"] == "failed"
        assert client.get("/api/history?label=flagged").json()["matching"] == 1


def test_history_v1_migrates_and_static_rows_cascade(tmp_path):
    file = tmp_path / "v1.sqlite3"
    with sqlite3.connect(file) as connection:
        connection.executescript(SCHEMA)
        connection.execute("INSERT INTO model VALUES (?,?,?)", ("legacy", "schema", "sha"))
        connection.execute("INSERT INTO scan VALUES (?,?,?,?,?)", ("before", "fixture.c", "f", "int f(void){return 0;}", utcnow()))
        connection.execute("INSERT INTO prediction VALUES (?,?,?,?,?,?)", ("before", 0, .2, .5, .1, "legacy"))
        connection.execute("INSERT INTO report VALUES (?,?)", ("before", '{"status":"unavailable"}'))
    repo = Repository(file)
    assert repo.get("before")["explanation"]["status"] == "unavailable"
    new = validate(PAIRS[-1][1].encode())
    evidence = ContractAnalyzer().analyze(new, Event())
    detection = decide(None, "unavailable", [evidence])
    repo.save("after", utcnow(), new, None, {"status": "pending"}, detection)
    assert repo.get("after")["detection"]["findings"]
    assert repo.delete("after")
    with repo.connection() as connection:
        assert connection.execute("SELECT count(*) FROM detection").fetchone()[0] == 0
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_native_analyzer_unavailable_and_cancelled(tmp_path):
    tool = NativeAnalyzer("cppcheck", None, tmp_path / "workspace")
    valid = validate(PAIRS[1][2].encode())
    assert tool.analyze(valid, Event()).status == "unavailable"
    stop = Event()
    stop.set()
    with pytest.raises(Cancelled):
        tool.analyze(valid, stop)
    assert not (tmp_path / "workspace").exists()


def test_native_deadline_kills_the_child_and_cleans_workspace(tmp_path, monkeypatch):
    class WaitingChild:
        pid = 88
        returncode = None

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            pass

        def poll(self):
            return self.returncode

        def kill(self):
            self.returncode = -1

        def wait(self):
            return self.returncode

    child = WaitingChild()
    monkeypatch.setattr(static_analysis, "elevated_process", lambda: False)
    monkeypatch.setattr(static_analysis.subprocess, "Popen", lambda *_args, **_kwargs: child)
    monkeypatch.setattr(static_analysis.psutil, "Process", lambda _pid: None)
    tool = NativeAnalyzer("cppcheck", tmp_path / "cppcheck.exe", tmp_path / "work", timeout=0)
    tool.executable.touch()
    result = tool.analyze(validate(PAIRS[1][2].encode()), Event())
    assert child.returncode == -1 and result.status == "failed" and "resource limit" in result.limitation
    assert not list(tool.workspace.iterdir())


def test_confirmed_static_report_overrides_neural_negative():
    from dataclasses import replace

    report = ContractAnalyzer().analyze(validate(PAIRS[0][1].encode()), Event())
    report = replace(report, findings=(replace(report.findings[0], confidence="confirmed"),))
    decision = decide(replace(PREDICTION, flagged=False, score=.1), "complete", [report])
    assert decision["flagged"] and decision["decision"] == "static_confirmed"
    assert decision["disagreement"] == "static_above_model" and decision["model"]["flagged"] is False


def test_guidance_keeps_the_static_summary_and_matching_source_line(monkeypatch):
    source = validate(b"int ratio(int count) {\n    return 10/count;\n}")
    findings = decide(None, "unavailable", [ContractAnalyzer().analyze(source, Event())])["findings"]

    async def generate(_self, payload, _cancel):
        request = json.loads(payload["messages"][-1]["content"])
        assert request["static_findings"][0]["rule"] == "nonzero-divisor"
        assert len(request["remediation_checks"]) == 1
        assert "divisor" in str(request["remediation_checks"]).lower()
        return {"message": {"content": json.dumps({"summary": "An unrelated unsupported claim.",
                                                     "evidence": ["return 10/count;"],
                                                     "remediation": "Validate the divisor before dividing."})}}

    monkeypatch.setattr(Ollama, "_generate", generate)
    report = Ollama().explain_findings(source, findings, Event())
    assert report["status"] == "available" and report["lines"] == [2]
    assert report["summary"].startswith("Unproved nonzero divisor.")
    assert report["remediation"] == "Validate the divisor before dividing."
