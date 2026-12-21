"""FastAPI application for QueryLens."""
from __future__ import annotations

import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from querylens.agent.planner import PROMPT_VERSION, attempt_self_correction, model_name, plan_sql
from querylens.agent.schema import format_schema_context
from querylens.api import rate_limit
from querylens.db import get_schema_rows, get_sql_dialect, get_table_names, run_readonly_query
from querylens.safety.sql_guard import UnsafeSQLError, validate_sql

logger = logging.getLogger("querylens.api")
app = FastAPI(title="QueryLens", version="0.5.0", description="A safety-first natural-language-to-SQL assistant")

# The UI lives in frontend/ and is deployed separately (Vercel). For local
# development the API also serves it when the folder is present.
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def _cors_origins() -> list[str]:
    raw = os.getenv("QUERYLENS_CORS_ORIGINS", "")
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=["Retry-After"],
    max_age=600,
)
limiter = rate_limit.from_env()
MAX_CORRECTION_ATTEMPTS = 2


class QueryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=2_000)


class QueryResponse(BaseModel):
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    assumptions: list[str]
    confidence: float = Field(ge=0, le=1)
    self_corrections: int
    safety_passed: bool
    execution_mode: str
    model: str | None
    prompt_version: str
    request_id: str
    duration_ms: int


def _bounded_confidence(value: Any, default: float = 0.0) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default


@app.get("/", response_model=None)
def index() -> FileResponse | dict[str, str]:
    page = FRONTEND_DIR / "index.html"
    if page.exists():
        return FileResponse(page)
    return {"service": "querylens-api", "docs": "/docs", "health": "/healthz"}


@app.get("/config.js", include_in_schema=False, response_model=None)
def frontend_config() -> FileResponse | JSONResponse:
    config = FRONTEND_DIR / "config.js"
    if config.exists():
        return FileResponse(config, media_type="application/javascript")
    return JSONResponse(status_code=404, content={"detail": "not found"})


def _test_mode() -> bool:
    return os.getenv("QUERYLENS_TEST_MODE") == "1"


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "querylens"}


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    """Readiness: confirms the database answers a trivial read-only query."""
    started = time.perf_counter()
    try:
        run_readonly_query("SELECT 1 AS ok", timeout_ms=3_000, row_limit=1)
    except Exception as exc:
        logger.warning("readiness_failed error_type=%s", type(exc).__name__)
        raise HTTPException(status_code=503, detail={"code": "database_unavailable"}) from exc
    return {"status": "ready", "database": get_sql_dialect(),
            "db_latency_ms": int((time.perf_counter() - started) * 1000)}


@app.get("/v1/schema")
def schema() -> dict[str, Any]:
    """Tables and columns the assistant can query, for the UI's schema panel."""
    try:
        columns, foreign_keys = get_schema_rows()
    except Exception as exc:
        logger.exception("schema_discovery_failed")
        raise HTTPException(status_code=503, detail={"code": "schema_unavailable"}) from exc
    tables: dict[str, list[str]] = {}
    for column in columns:
        tables.setdefault(column["table_name"], []).append(column["column_name"])
    return {
        "dialect": get_sql_dialect(),
        "tables": [{"name": name, "columns": cols} for name, cols in sorted(tables.items())],
        "relationships": [
            f"{fk['table_name']}.{fk['column_name']} -> {fk['referenced_table_name']}.{fk['referenced_column_name']}"
            for fk in foreign_keys
        ],
        "execution_mode": "deterministic_fallback" if _test_mode() else "llm",
    }


@app.post("/v1/query", response_model=QueryResponse)
def query(payload: QueryRequest, request: Request) -> QueryResponse | JSONResponse:
    started = time.perf_counter()
    request_id = str(uuid.uuid4())

    allowed, retry_after, reason = limiter.check(rate_limit.client_id(request))
    if not allowed:
        logger.warning("request_rejected request_id=%s reason=%s", request_id, reason)
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(retry_after)},
            content={"detail": {"code": reason, "retry_after_seconds": retry_after, "request_id": request_id}},
        )

    try:
        columns, foreign_keys = get_schema_rows()
        schema_context = format_schema_context(columns, foreign_keys)
        allowed_tables = get_table_names(columns)
    except Exception as exc:
        logger.exception("schema_discovery_failed request_id=%s", request_id)
        raise HTTPException(status_code=503, detail={"code": "schema_unavailable", "request_id": request_id}) from exc

    try:
        plan = plan_sql(payload.question, schema_context)
    except Exception as exc:
        if type(exc).__name__ == "RateLimitError":
            # The free model quota is per minute: tell the user when to retry
            # instead of reporting a generic failure.
            logger.warning("model_rate_limited request_id=%s", request_id)
            return JSONResponse(status_code=503, headers={"Retry-After": "20"}, content={"detail": {
                "code": "model_busy", "retry_after_seconds": 20, "request_id": request_id}})
        logger.exception("planning_failed request_id=%s", request_id)
        raise HTTPException(status_code=502, detail={"code": "planning_failed", "request_id": request_id}) from exc

    if plan.get("clarification_needed"):
        raise HTTPException(status_code=422, detail={
            "code": "clarification_required",
            "clarifying_questions": plan.get("clarifying_questions", []),
            "request_id": request_id,
        })

    assumptions = plan.get("assumptions", [])
    confidence = _bounded_confidence(plan.get("confidence", 0.0))
    sql_dialect = get_sql_dialect()

    def validator(candidate: str) -> str:
        return validate_sql(candidate, dialect=sql_dialect, allowed_tables=allowed_tables)

    def correct(failed_sql: str, error: Exception) -> tuple[str, dict[str, Any], int, str | None]:
        return attempt_self_correction(
            payload.question, schema_context, failed_sql, str(error),
            validator=validator, max_attempts=MAX_CORRECTION_ATTEMPTS,
        )

    corrections = 0
    try:
        # Critical: execute the canonical SQL returned by validation, not the original.
        safe_sql = validator(plan.get("sql", ""))
    except UnsafeSQLError as validation_error:
        corrected_sql, corrected_payload, attempts, correction_error = correct(plan.get("sql", ""), validation_error)
        corrections += attempts
        if correction_error or not corrected_sql:
            logger.warning("validation_failed request_id=%s reason=%s", request_id, validation_error)
            raise HTTPException(status_code=422, detail={"code": "unsafe_or_invalid_sql", "request_id": request_id}) from validation_error
        safe_sql = corrected_sql
        assumptions = corrected_payload.get("assumptions") or assumptions
        confidence = _bounded_confidence(corrected_payload.get("confidence", confidence), confidence)

    try:
        rows = run_readonly_query(safe_sql, allowed_tables=allowed_tables)
    except Exception as execution_error:
        corrected_sql, corrected_payload, attempts, correction_error = correct(safe_sql, execution_error)
        corrections += attempts
        if correction_error or not corrected_sql:
            logger.warning("query_execution_failed request_id=%s error_type=%s", request_id, type(execution_error).__name__)
            raise HTTPException(status_code=422, detail={"code": "query_execution_failed", "request_id": request_id}) from execution_error
        safe_sql = corrected_sql
        try:
            rows = run_readonly_query(safe_sql, allowed_tables=allowed_tables)
        except Exception as retry_error:
            logger.warning("query_retry_failed request_id=%s error_type=%s", request_id, type(retry_error).__name__)
            raise HTTPException(status_code=422, detail={"code": "query_execution_failed_after_correction", "request_id": request_id}) from retry_error
        assumptions = corrected_payload.get("assumptions") or assumptions
        confidence = _bounded_confidence(corrected_payload.get("confidence", confidence), confidence)

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info("query_completed request_id=%s duration_ms=%s rows=%s corrections=%s",
                request_id, duration_ms, len(rows), corrections)
    test_mode = _test_mode()
    return QueryResponse(
        sql=safe_sql, columns=list(rows[0].keys()) if rows else [], rows=rows, assumptions=assumptions,
        confidence=confidence, self_corrections=corrections, safety_passed=True,
        execution_mode="deterministic_fallback" if test_mode else "llm",
        model=None if test_mode else (plan.get("model") or model_name()), prompt_version=PROMPT_VERSION,
        request_id=request_id, duration_ms=duration_ms,
    )
