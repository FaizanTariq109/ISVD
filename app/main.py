"""Loopback FastAPI application with same-origin scan and history routes."""

from contextlib import asynccontextmanager
import json
import math
import os
from pathlib import Path
import sqlite3
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
import torch

from isvd.explanation import Ollama
from isvd.contracts import ContractAnalyzer
from isvd.joern_graph import JoernExtractor
from isvd.model import ModelError, Predictor
from isvd.repository import Repository
from isvd.service import Busy, ScanService
from isvd.source import InputError, MAX_BYTES, validate
from isvd.static_analysis import configured_tools
from isvd.tree_graph import TreeExtractor

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "app" / "static"
MAX_JSON = MAX_BYTES * 6 + 2048
ASSETS = {name: WEB / name for name in ("app.js", "styles.css")}


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal[True]


def local_service() -> ScanService:
    torch.set_num_threads(int(os.environ.get("ISVD_THREADS", "4")))
    engine = os.environ.get("ISVD_EXTRACTOR", "joern")
    if engine not in ("joern", "tree"):
        raise ValueError("ISVD_EXTRACTOR must be joern or tree.")
    mode = os.environ.get("ISVD_DETECTION_MODE", "hybrid")
    if mode not in ("hybrid", "model"):
        raise ValueError("ISVD_DETECTION_MODE must be hybrid or model.")
    hybrid = mode == "hybrid"
    extractor = JoernExtractor(ROOT, dependencies=hybrid) if engine == "joern" else TreeExtractor()
    checkpoint = Path(os.environ.get("ISVD_CHECKPOINT", ROOT / "artifacts" / "current"))
    try:
        model = Predictor(checkpoint, extractor.schema)
    except ModelError:
        model = None
    if isinstance(extractor, JoernExtractor) and model is not None and model.features.dependencies:
        extractor.dependencies = True
    repository = Repository(Path(os.environ.get("ISVD_HISTORY", ROOT / ".runtime" / "history.sqlite3")))
    analyzers = [*configured_tools(ROOT), ContractAnalyzer()] if hybrid else None
    return ScanService(extractor, model, Ollama(int(os.environ.get("ISVD_OLLAMA_PORT", "11434"))), repository,
                       analyzers=analyzers)


async def bounded_body(request: Request, limit: int) -> bytes:
    length = request.headers.get("content-length")
    if length and (not length.isdecimal() or int(length) > limit):
        raise HTTPException(413, "Use a C function no larger than 64 KiB.")
    output = bytearray()
    async for chunk in request.stream():
        if len(output) + len(chunk) > limit:
            raise HTTPException(413, "Use a C function no larger than 64 KiB.")
        output.extend(chunk)
    return bytes(output)


async def from_json(request: Request, shape, limit: int = 1024):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Expected a JSON request.")
    raw = await bounded_body(request, limit)
    try:
        return shape.model_validate_json(raw)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422, "The request data is missing or invalid.") from exc


def create_app(service: ScanService | None = None, allowed_hosts=("127.0.0.1", "localhost", "[::1]")):
    @asynccontextmanager
    async def lifespan(application):
        application.state.service = service or local_service()
        yield
        await run_in_threadpool(application.state.service.close)

    application = FastAPI(title="ISVD local API", lifespan=lifespan, docs_url=None,
                          redoc_url=None, openapi_url=None)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))

    @application.middleware("http")
    async def local_origin(request: Request, call_next):
        if request.method in ("POST", "DELETE") and request.scope["path"].startswith("/api/"):
            origin = request.headers.get("origin")
            if (request.headers.get("x-isvd-request") != "1"
                    or (origin and origin != "http://" + request.headers.get("host", ""))):
                return JSONResponse({"detail": "Submit this action from the local ISVD workspace."}, 403)
        response = await call_next(request)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        })
        return response

    def svc(request: Request) -> ScanService:
        return request.app.state.service

    def start(request: Request, raw: bytes, filename: str = "snippet.c"):
        try:
            source = validate(raw, filename)
            return svc(request).start(source)
        except InputError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Busy as exc:
            raise HTTPException(409, str(exc)) from exc

    @application.exception_handler(sqlite3.Error)
    def storage_error(_request, _exception):
        return JSONResponse({"detail": "Local history is temporarily unavailable."}, 503)

    @application.get("/api/health")
    def health(request: Request):
        services = svc(request)
        extractor = services.extractor
        graph_ready = extractor.ready() if isinstance(extractor, JoernExtractor) else True
        return {"graph_ready": graph_ready, "graph_schema": extractor.schema,
                "model_ready": services.model is not None,
                "model_version": services.model.version if services.model else None,
                "explanation_ready": services.llm.ready(), "explanation_model": services.llm.model,
                "detection_mode": "hybrid" if services.analyzers is not None else "model",
                "static_tools": {tool.name: tool.ready() for tool in services.analyzers or []}}

    @application.get("/api/model")
    def model_details(request: Request):
        model = svc(request).model
        if model is None:
            return {"ready": False}
        version = model.version
        digest = getattr(model, "digest", "")
        evaluations = []
        paths = (ROOT / "reports" / "evaluation" / "metrics.json",
                 ROOT / "reports" / "model-research" / "independent-candidate.json",
                 ROOT / "reports" / "model-research" / "independent-baseline.json")
        for path in paths:
            try:
                if path.stat().st_size > 256_000:
                    continue
                report = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(report, dict) or (report.get("model_version"), report.get("weights_sha256")) != (version, digest):
                    continue
                metrics = {key: report["ggnn"][key] for key in ("count", "f1", "recall", "fpr", "roc_auc")}
                if all(type(value) in (int, float) and math.isfinite(value) for value in metrics.values()):
                    evaluations.append({"dataset": "Devign held-out" if path == paths[0]
                                        else "PrimeVul independent C subset", **metrics})
            except (OSError, ValueError, TypeError, KeyError):
                continue
        validation = {key: value for key, value in getattr(model, "validation", {}).items()
                      if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1}
        return {"ready": True, "version": version, "weights_sha256": digest,
                "architecture": getattr(model, "architecture", None),
                "feature_version": getattr(model, "feature_version", None),
                "threshold": getattr(model, "threshold", None), "graph_schema": svc(request).extractor.schema,
                "score_kind": "uncalibrated", "validation": validation, "evaluations": evaluations}

    @application.post("/api/scans", status_code=202)
    async def paste(request: Request):
        draft = await from_json(request, Draft, MAX_JSON)
        return await run_in_threadpool(start, request, draft.source.encode("utf-8"))

    @application.post("/api/uploads", status_code=202)
    async def upload(request: Request, filename: str = Query(min_length=1, max_length=255)):
        raw = await bounded_body(request, MAX_BYTES)
        return await run_in_threadpool(start, request, raw, filename)

    @application.get("/api/jobs/{key}")
    def job(request: Request, key: str):
        result = svc(request).get(key)
        if not result:
            raise HTTPException(404, "This scan attempt has expired.")
        return result

    @application.post("/api/jobs/{key}/cancel")
    def cancel(request: Request, key: str):
        result = svc(request).cancel(key)
        if not result:
            raise HTTPException(404, "This scan attempt has expired.")
        return result

    @application.get("/api/history")
    def history(request: Request, q: str = Query(default="", max_length=128),
                label: Literal["all", "flagged", "unflagged"] = "all", offset: int = Query(default=0, ge=0)):
        flagged = None if label == "all" else label == "flagged"
        return svc(request).repository.history(q.strip(), flagged, offset=offset)

    @application.get("/api/history/{key}")
    def result(request: Request, key: str):
        scan = svc(request).result(key)
        if scan is None:
            raise HTTPException(404, "This scan is no longer in local history.")
        return scan

    @application.delete("/api/history/{key}")
    async def delete(request: Request, key: str):
        await from_json(request, Confirmation)
        if not await run_in_threadpool(svc(request).delete, key):
            raise HTTPException(404, "This scan is no longer in local history.")
        return {"deleted": True}

    @application.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB / "index.html")

    @application.get("/static/{asset}", include_in_schema=False)
    def static_asset(asset: str):
        file = ASSETS.get(asset)
        if file is None:
            raise HTTPException(404, "Asset not found.")
        return FileResponse(file)

    return application


app = create_app()
