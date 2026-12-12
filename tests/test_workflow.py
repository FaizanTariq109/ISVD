from dataclasses import replace
import sqlite3
from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from conftest import BENIGN, PREDICTION, REVIEW, FixtureOllama
from isvd.graph import GraphError
from isvd.repository import Repository, utcnow
from isvd.service import ScanService
from isvd.source import validate
from isvd.tree_graph import TreeExtractor

HEADERS = {"x-isvd-request": "1"}


def terminal(client, key):
    deadline = monotonic() + 8
    while monotonic() < deadline:
        state = client.get("/api/jobs/" + key).json()
        if state["status"] != "running":
            return state
        sleep(.03)
    raise AssertionError("Job did not reach a terminal state")


def test_repository_rollback_search_and_cascade(tmp_path):
    repo = Repository(tmp_path / "history.db")
    repo.save("first", utcnow(), validate(REVIEW.encode(), "x_100%.c"), PREDICTION, {"status": "unavailable"})
    with pytest.raises(sqlite3.IntegrityError):
        repo.save("first", utcnow(), validate(REVIEW.encode()), replace(PREDICTION, model_version="different"),
                  {"status": "unavailable"})
    reopened = Repository(repo.path)
    assert reopened.history("_100%", True)["matching"] == 1
    assert reopened.history("%", False)["matching"] == 0
    assert reopened.history("first", True)["items"][0]["id"] == "first"
    assert reopened.get("first")["source"] == REVIEW
    assert reopened.delete("first")
    assert not reopened.delete("first")
    with reopened.connection() as connection:
        assert connection.execute("SELECT count(*) FROM prediction").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM report").fetchone()[0] == 0
        assert connection.execute("SELECT version FROM model").fetchone()[0] == PREDICTION.model_version
        assert connection.execute("SELECT count(*) FROM model").fetchone()[0] == 1


def test_scan_rest_history_upload_validation_and_confirmed_delete(tmp_path, base_model):
    repo = Repository(tmp_path / "history.db")
    service = ScanService(TreeExtractor(), base_model, FixtureOllama(), repo)
    with TestClient(create_app(service, ("testserver",))) as client:
        assert client.get("/api/history").json()["total"] == 0
        assert client.get("/api/history", headers={"host": "example.org"}).status_code == 400
        assert client.get("/static/styles.css").status_code == 200
        assert client.get("/static/missing.css").status_code == 404
        assert client.post("/api/scans", json={"source": BENIGN}).status_code == 403
        assert client.post("/api/scans", json={"source": BENIGN},
                           headers={**HEADERS, "origin": "https://example.org"}).status_code == 403
        assert client.post("/api/scans", json={"source": ""}, headers=HEADERS).status_code == 422
        assert client.post("/api/uploads?filename=code.c", content=b"x" * 65537, headers=HEADERS).status_code == 413
        assert client.post("/api/uploads?filename=code.c", content=b"\x80", headers=HEADERS).status_code == 422
        response = client.post("/api/uploads?filename=review.c", content=REVIEW.encode(), headers=HEADERS)
        assert response.status_code == 202
        key = response.json()["id"]
        assert terminal(client, key)["status"] == "completed"
        result = client.get("/api/history/" + key).json()
        assert result["flagged"] is True and result["filename"] == "review.c"
        assert result["explanation"]["status"] == "unavailable"
        next_attempt = client.post("/api/scans", json={"source": BENIGN}, headers=HEADERS).json()
        assert terminal(client, next_attempt["id"])["status"] == "completed"
        assert client.get("/api/history?label=flagged&q=review").json()["matching"] == 1
        assert client.request("DELETE", "/api/history/" + key, json={"confirm": False}, headers=HEADERS).status_code == 422
        assert client.get("/api/history/" + key).status_code == 200
        assert client.request("DELETE", "/api/history/" + key, json={"confirm": True}, headers=HEADERS).status_code == 200
        assert client.get("/api/history/" + key).status_code == 404
    assert Repository(repo.path).history()["total"] == 1


def test_cancellation_prevents_late_publication_and_retry(tmp_path, base_model):
    entered, release = Event(), Event()

    class SlowGraph(TreeExtractor):
        def batch(self, sources, cancel):
            entered.set()
            assert release.wait(5)
            return super().batch(sources, Event())

    repo = Repository(tmp_path / "history.db")
    service = ScanService(SlowGraph(), base_model, FixtureOllama(), repo)
    with TestClient(create_app(service, ("testserver",))) as client:
        key = client.post("/api/scans", json={"source": BENIGN}, headers=HEADERS).json()["id"]
        assert entered.wait(2)
        assert client.post("/api/jobs/" + key + "/cancel", headers=HEADERS).json()["status"] == "cancelled"
        assert client.post("/api/scans", json={"source": BENIGN}, headers=HEADERS).status_code == 409
        release.set()
        service.active.result(timeout=3)
        assert repo.get(key) is None
        again = client.post("/api/scans", json={"source": BENIGN}, headers=HEADERS).json()["id"]
        assert again != key
        assert terminal(client, again)["status"] == "completed"


@pytest.mark.parametrize("present", [False, True])
def test_failure_leaves_no_scan_history(tmp_path, base_model, present):
    class TimedOut(TreeExtractor):
        def batch(self, sources, cancel):
            raise GraphError("Graph extraction timed out.")

    repo = Repository(tmp_path / "history.db")
    service = ScanService(TimedOut(), base_model if present else None, FixtureOllama(), repo)
    with TestClient(create_app(service, ("testserver",))) as client:
        assert client.get("/api/health").json()["model_ready"] is present
        key = client.post("/api/scans", json={"source": BENIGN}, headers=HEADERS).json()["id"]
        job = terminal(client, key)
        assert job["status"] == "failed" and job["stage"] == ("graph" if present else "classification")
        assert ("timed out" if present else "checkpoint") in job["message"]
        assert repo.history()["total"] == 0
