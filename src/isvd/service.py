"""Bounded scan lifecycle, cancellation and atomic publication."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import logging
import sqlite3
from threading import Event, RLock
from time import perf_counter
from uuid import uuid4

from isvd.explanation import Ollama
from isvd.graph import Cancelled, Extractor, GraphError, extract
from isvd.hybrid import decide
from isvd.model import ModelError, Predictor
from isvd.repository import Repository, utcnow
from isvd.source import Source
from isvd.static_analysis import StaticResult

LOGGER = logging.getLogger(__name__)
STAGES = ("graph", "classification", "static", "history", "explanation")
MAX_PENDING_EXPLANATIONS = 2
MESSAGES = {
    "graph": "Graph extraction could not complete.",
    "classification": "The classification could not complete.",
    "static": "Static analysis could not complete.",
    "explanation": "The explanation stage could not complete.",
    "history": "The scan could not be saved to history.",
}


class Busy(RuntimeError):
    pass


@dataclass
class Job:
    id: str
    filename: str
    started: str
    status: str = "running"
    stage: str = "graph"
    stages: dict = field(default_factory=lambda: dict.fromkeys(STAGES, "pending"))
    seconds: dict = field(default_factory=dict)
    message: str = ""
    stop: Event = field(default_factory=Event)
    prediction_ready: bool = False

    def view(self) -> dict:
        return {"id": self.id, "filename": self.filename, "started": self.started,
                "status": self.status, "stage": self.stage, "stages": self.stages.copy(),
                "stage_seconds": self.seconds.copy(), "message": self.message,
                "prediction_ready": self.prediction_ready}


class ScanService:
    def __init__(self, extractor: Extractor, model: Predictor | None, llm: Ollama, repository: Repository,
                 analyzers=None):
        self.extractor = extractor
        self.model = model
        self.llm = llm
        self.repository = repository
        self.analyzers = analyzers
        self.repository.recover_pending_reports()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="isvd-scan")
        self.explanation_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="isvd-explain")
        self.explanations = {}
        self.jobs: dict[str, Job] = {}
        self.lock = RLock()
        self.active = None

    def start(self, source: Source) -> dict:
        with self.lock:
            if self.active and not self.active.done():
                raise Busy("Another scan is still running or stopping. Try again shortly.")
            while len(self.jobs) >= 24:
                key = next(key for key, job in self.jobs.items() if job.status != "running")
                self.jobs.pop(key)
            job = Job(uuid4().hex, source.filename, utcnow())
            self.jobs[job.id] = job
            self.active = self.executor.submit(self._run, job, source)
            return job.view()

    def get(self, key: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(key)
            return job.view() if job else None

    def result(self, key: str) -> dict | None:
        with self.lock:
            result = self.repository.get(key)
            job = self.jobs.get(key)
            if result and result["explanation"]["status"] == "pending" and job and job.status == "completed":
                report = {"status": "unavailable", "reason": "Guidance could not be saved. The classification is available."}
                self._save_report(key, report)
                result["explanation"] = report
            return result

    def _save_report(self, key: str, report: dict) -> bool:
        try:
            return self.repository.finish_report(key, report)
        except sqlite3.Error as exc:
            LOGGER.warning("Guidance state for scan %s could not be saved (%s)", key, type(exc).__name__)
            return False

    def cancel(self, key: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(key)
            if job and job.status == "running":
                if job.prediction_ready:
                    job.stop.set()
                    self._save_report(key, {"status": "cancelled", "reason": "Guidance was stopped."})
                    job.status = "completed"
                    job.stages["explanation"] = "cancelled"
                    future = self.explanations.get(key)
                    if future is not None and future.cancel():
                        self.explanations.pop(key)
                    return job.view()
                job.stop.set()
                job.status = "cancelled"
                job.message = "The scan was cancelled. You can retry with the same source."
                if job.stages[job.stage] == "running":
                    job.stages[job.stage] = "cancelled"
            return job.view() if job else None

    def delete(self, key: str) -> bool:
        with self.lock:
            removed = self.repository.delete(key)
            job = self.jobs.get(key)
            if removed and job and job.status == "running" and job.prediction_ready:
                self.cancel(key)
            return removed

    def _stage(self, job: Job, stage: str, operation):
        with self.lock:
            self._check(job)
            job.stage, job.stages[stage] = stage, "running"
        started = perf_counter()
        result = operation()
        with self.lock:
            self._check(job)
            job.seconds[stage] = round(perf_counter() - started, 4)
            job.stages[stage] = "complete"
        return result

    @staticmethod
    def _check(job: Job):
        if job.stop.is_set():
            raise Cancelled()

    def _run(self, job: Job, source: Source):
        try:
            prediction, detection = self._detect(job, source)
            flagged = detection["flagged"] if detection is not None else prediction.flagged
            findings = detection["findings"] if detection is not None else []
            with self.lock:
                self._check(job)
                self.explanations = {key: future for key, future in self.explanations.items() if not future.done()}
                if not flagged:
                    report = {"status": "not_requested"}
                    job.stages["explanation"] = "skipped"
                elif len(self.explanations) >= MAX_PENDING_EXPLANATIONS:
                    report = {"status": "unavailable", "reason": "The local guidance queue is full."}
                    job.stages["explanation"] = "unavailable"
                else:
                    report = {"status": "pending"}
                self._stage(job, "history", lambda: self.repository.save(
                    job.id, job.started, source, prediction, report, detection))
                job.prediction_ready = True
                if report["status"] == "pending":
                    job.stage = "explanation"
                    self.explanations[job.id] = self.explanation_executor.submit(
                        self._run_explanation, job, source, prediction, findings)
                else:
                    job.status = "completed"
        except Cancelled:
            return
        except (GraphError, ModelError) as exc:
            self._fail(job, str(exc))
        except Exception as exc:
            LOGGER.warning("Scan %s failed during %s (%s)", job.id, job.stage, type(exc).__name__)
            self._fail(job, MESSAGES[job.stage])

    def _detect(self, job, source):
        graph, prediction = None, None
        state = "unavailable" if self.model is None else "complete"
        if self.model is None and self.analyzers is None:
            job.stage = "classification"
            raise ModelError("A compatible GGNN checkpoint is unavailable. Check local setup and retry.")
        try:
            graph = self._stage(job, "graph", lambda: extract(self.extractor, source.text, job.stop))
            if self.model is not None:
                prediction = self._stage(job, "classification", lambda: self.model.predict(graph))
            else:
                job.stages["classification"] = "unavailable"
        except (GraphError, ModelError):
            if self.analyzers is None:
                raise
            with self.lock:
                job.stages[job.stage] = "unavailable"
                job.stages["classification"] = "unavailable"
            state = "failed" if self.model is not None else "unavailable"
        if self.analyzers is None:
            job.stages["static"] = "skipped"
            return prediction, None

        def run_analyzers():
            results = []
            for analyzer in self.analyzers:
                self._check(job)
                try:
                    results.append(analyzer.analyze(source, job.stop))
                except Cancelled:
                    raise
                except Exception as exc:
                    LOGGER.warning("Analyzer %s failed (%s)", analyzer.name, type(exc).__name__)
                    results.append(StaticResult(analyzer.name, "failed", limitation="Local analysis failed."))
            return results

        results = self._stage(job, "static", run_analyzers)
        return prediction, decide(prediction, state, results, graph)

    def _run_explanation(self, job, source, prediction, findings):
        try:
            operation = (lambda: self.llm.explain_findings(source, findings, job.stop)) if findings else (
                lambda: self.llm.explain(source, prediction, job.stop))
            report = self._stage(job, "explanation", operation)
        except Cancelled:
            return
        except Exception as exc:
            LOGGER.warning("Explanation %s failed (%s)", job.id, type(exc).__name__)
            report = {"status": "unavailable", "reason": MESSAGES["explanation"]}
        with self.lock:
            if job.stop.is_set():
                return
            saved = self._save_report(job.id, report)
            job.stages["explanation"] = "complete" if saved and report["status"] == "available" else "unavailable"
            job.status = "completed"

    def _fail(self, job: Job, message: str):
        with self.lock:
            if not job.stop.is_set():
                job.status, job.message, job.stages[job.stage] = "failed", message, "failed"

    def close(self):
        with self.lock:
            for job in self.jobs.values():
                self.cancel(job.id)
        self.executor.shutdown(wait=True, cancel_futures=True)
        self.explanation_executor.shutdown(wait=True, cancel_futures=True)
