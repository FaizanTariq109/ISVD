"""Bounded scan lifecycle, cancellation and atomic publication."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import logging
from threading import Event, RLock
from time import perf_counter
from uuid import uuid4

from isvd.explanation import Ollama
from isvd.graph import Cancelled, Extractor, GraphError, extract
from isvd.model import ModelError, Predictor
from isvd.repository import Repository, utcnow
from isvd.source import Source

LOGGER = logging.getLogger(__name__)
STAGES = ("graph", "classification", "explanation", "history")
MESSAGES = {
    "graph": "Graph extraction could not complete.",
    "classification": "The classification could not complete.",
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

    def view(self) -> dict:
        return {"id": self.id, "filename": self.filename, "started": self.started,
                "status": self.status, "stage": self.stage, "stages": self.stages.copy(),
                "stage_seconds": self.seconds.copy(), "message": self.message}


class ScanService:
    def __init__(self, extractor: Extractor, model: Predictor | None, llm: Ollama, repository: Repository):
        self.extractor = extractor
        self.model = model
        self.llm = llm
        self.repository = repository
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="isvd-scan")
        self.jobs: dict[str, Job] = {}
        self.lock = RLock()
        self.active = None

    def start(self, source: Source) -> dict:
        with self.lock:
            if self.active and not self.active.done():
                raise Busy("Another scan is still running or stopping. Try again shortly.")
            while len(self.jobs) >= 24:
                self.jobs.pop(next(iter(self.jobs)))
            job = Job(uuid4().hex, source.filename, utcnow())
            self.jobs[job.id] = job
            self.active = self.executor.submit(self._run, job, source)
            return job.view()

    def get(self, key: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(key)
            return job.view() if job else None

    def cancel(self, key: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(key)
            if job and job.status == "running":
                job.stop.set()
                job.status = "cancelled"
                job.message = "The scan was cancelled. You can retry with the same source."
                if job.stages[job.stage] == "running":
                    job.stages[job.stage] = "cancelled"
            return job.view() if job else None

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
            if self.model is None:
                with self.lock:
                    self._check(job)
                    job.stage = "classification"
                raise ModelError("A compatible GGNN checkpoint is unavailable. Check local setup and retry.")
            graph = self._stage(job, "graph", lambda: extract(self.extractor, source.text, job.stop))
            prediction = self._stage(job, "classification", lambda: self.model.predict(graph))
            if prediction.flagged:
                report = self._stage(job, "explanation", lambda: self.llm.explain(source, prediction, job.stop))
                if report["status"] == "unavailable":
                    with self.lock:
                        self._check(job)
                        job.stages["explanation"] = "unavailable"
            else:
                report = {"status": "not_requested"}
                with self.lock:
                    self._check(job)
                    job.stages["explanation"] = "skipped"
            # Publication and cancellation share one lock. The transaction is
            # committed before any caller observes the completed state.
            with self.lock:
                self._stage(job, "history", lambda: self.repository.save(
                    job.id, job.started, source, prediction, report))
                job.status = "completed"
        except Cancelled:
            return
        except (GraphError, ModelError) as exc:
            self._fail(job, str(exc))
        except Exception as exc:
            LOGGER.warning("Scan %s failed during %s (%s)", job.id, job.stage, type(exc).__name__)
            self._fail(job, MESSAGES[job.stage])

    def _fail(self, job: Job, message: str):
        with self.lock:
            if not job.stop.is_set():
                job.status, job.message, job.stages[job.stage] = "failed", message, "failed"

    def close(self):
        with self.lock:
            for job in self.jobs.values():
                self.cancel(job.id)
        self.executor.shutdown(wait=True, cancel_futures=True)
