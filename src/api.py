import logging
import os
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.extract import EXTRACTOR_VERSION, BillReadError, ExtractionProvider
from src.llm import configured_extractor
from src.models import ClaimInput, Decision
from src.retrieval import grounded_answer
from src.rules import LATEST_POLICY_VERSION
from src.store import ClaimExists, Store, database_url

log = logging.getLogger("uvicorn.error")
STATIC_DIR = Path(__file__).resolve().parent / "static"


class ClaimBodyLimit:
    def __init__(self, app, limit: int = 30 * 1024 * 1024):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != "/claims":
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.limit:
                response = JSONResponse({"detail": "Claim payload exceeds 30 MiB."}, status_code=413)
                return await response(scope, receive, send)
            body.extend(chunk)
            if not message.get("more_body"):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            message = {"type": "http.request", "body": bytes(body), "more_body": False}
            body = None
            return message

        return await self.app(scope, replay, send)


def create_app(store: Store | None = None, provider: ExtractionProvider | None = None) -> FastAPI:
    if store is None:
        policy_version = int(os.getenv("POLICY_VERSION") or LATEST_POLICY_VERSION)
        store = Store(database_url(), policy_version=policy_version)
        provider = configured_extractor()
    application = FastAPI(title="Expense Claim Checker", version="0.1.0")
    application.add_middleware(ClaimBodyLimit)

    @application.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        detail = [{key: err[key] for key in ("loc", "msg", "type")} for err in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})

    @application.exception_handler(psycopg.OperationalError)
    @application.exception_handler(psycopg.errors.UndefinedTable)
    @application.exception_handler(psycopg.errors.InvalidSchemaName)
    @application.exception_handler(psycopg.errors.InvalidCatalogName)
    async def unavailable(_request: Request, exc: Exception):
        log.warning("database_unavailable error=%s", type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "Database is unavailable or uninitialized."})

    @application.get("/health")
    def health():
        if not store.health():
            raise HTTPException(503, "Database is missing policy data.")
        return {"status": "ok"}

    @application.get("/version")
    def version():
        return {"commit_sha": os.getenv("GIT_SHA", "unknown"), "policy_version": store.policy_version,
                "model_version": provider.model_version if provider else EXTRACTOR_VERSION}

    @application.post("/claims", response_model=Decision, status_code=201)
    def submit(claim: ClaimInput):
        try:
            result = store.submit(claim, provider)
        except BillReadError as exc:
            raise HTTPException(422, str(exc)) from exc
        except ClaimExists as exc:
            raise HTTPException(409, "A claim with this ID already exists.") from exc
        log.info("claim_decided claim_id=%s decision=%s rule=%s policy=%s",
                 result.claim_id, result.decision, result.rule_id, result.policy_version)
        return result

    @application.get("/claims/{claim_id}", response_model=Decision)
    def decision(claim_id: str):
        result = store.get_decision(claim_id)
        if result is None:
            raise HTTPException(404, "Claim not found.")
        return result

    @application.get("/claims/{claim_id}/audit")
    def audit(claim_id: str):
        result = store.get_audit(claim_id)
        if result is None:
            raise HTTPException(404, "Claim not found.")
        return result

    @application.get("/claims/{claim_id}/explanation")
    def explanation(claim_id: str):
        result = store.get_decision(claim_id)
        if result is None:
            raise HTTPException(404, "Claim not found.")
        return grounded_answer(result, provider)

    if STATIC_DIR.is_dir():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @application.get("/", include_in_schema=False)
        def dashboard():
            return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()
