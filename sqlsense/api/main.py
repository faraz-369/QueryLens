"""FastAPI application for QueryPilot."""
from __future__ import annotations

import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from sqlsense.agent.planner import attempt_self_correction, plan_sql
from sqlsense.agent.schema import get_schema_context
from sqlsense.db import get_sql_dialect, run_readonly_query
from sqlsense.safety.sql_guard import UnsafeSQLError, validate_sql

logger = logging.getLogger("sqlsense.api")
app = FastAPI(title="QueryPilot", version="0.2.0", description="A safety-first natural-language-to-SQL assistant")

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PACKAGE_ROOT / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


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
    request_id: str
    duration_ms: int


def _bounded_confidence(value: Any, default: float = 0.0) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "querypilot"}


@app.post("/v1/query", response_model=QueryResponse)
def query(request: QueryRequest) -> QueryResponse:
    started = time.perf_counter()
    request_id = str(uuid.uuid4())
    try:
        schema_context = get_schema_context()
    except Exception as exc:
        logger.exception("schema_discovery_failed request_id=%s", request_id)
        raise HTTPException(status_code=503, detail={"code": "schema_unavailable", "request_id": request_id}) from exc

    try:
        plan = plan_sql(request.question, schema_context)
    except Exception as exc:
        logger.exception("planning_failed request_id=%s", request_id)
        raise HTTPException(status_code=502, detail={"code": "planning_failed", "request_id": request_id}) from exc

    if plan.get("clarification_needed"):
        raise HTTPException(status_code=422, detail={
            "code": "clarification_required",
            "clarifying_questions": plan.get("clarifying_questions", []),
            "request_id": request_id,
        })

    sql = plan.get("sql", "")
    assumptions = plan.get("assumptions", [])
    confidence = _bounded_confidence(plan.get("confidence", 0.0))

    corrections = 0
    sql_dialect = get_sql_dialect()
    def validator(candidate: str) -> str:
        return validate_sql(candidate, dialect=sql_dialect)
    try:
        # Critical: execute the canonical SQL returned by validation, not the original.
        safe_sql = validator(sql)
    except UnsafeSQLError as validation_error:
        corrected_sql, corrected_payload, attempts, correction_error = attempt_self_correction(
            request.question, schema_context, sql, str(validation_error),
            validator=validator, max_attempts=2,
        )
        corrections += attempts
        if correction_error or not corrected_sql:
            raise HTTPException(status_code=422, detail={"code": "unsafe_or_invalid_sql", "request_id": request_id})
        safe_sql = validator(corrected_sql)
        assumptions = corrected_payload.get("assumptions", assumptions)
        confidence = _bounded_confidence(corrected_payload.get("confidence", confidence), confidence)

    try:
        rows = run_readonly_query(safe_sql)
    except Exception as execution_error:
        corrected_sql, corrected_payload, attempts, correction_error = attempt_self_correction(
            request.question, schema_context, safe_sql, str(execution_error),
            validator=validator, max_attempts=2,
        )
        corrections += attempts
        if correction_error or not corrected_sql:
            logger.warning("query_execution_failed request_id=%s error_type=%s", request_id, type(execution_error).__name__)
            raise HTTPException(status_code=422, detail={"code": "query_execution_failed", "request_id": request_id}) from execution_error
        safe_sql = validator(corrected_sql)
        try:
            rows = run_readonly_query(safe_sql)
        except Exception as retry_error:
            logger.warning("query_retry_failed request_id=%s error_type=%s", request_id, type(retry_error).__name__)
            raise HTTPException(status_code=422, detail={"code": "query_execution_failed_after_correction", "request_id": request_id}) from retry_error
        assumptions = corrected_payload.get("assumptions", assumptions)
        confidence = _bounded_confidence(corrected_payload.get("confidence", confidence), confidence)

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info("query_completed request_id=%s duration_ms=%s rows=%s corrections=%s",
                request_id, duration_ms, len(rows), corrections)
    columns = list(rows[0].keys()) if rows else []
    return QueryResponse(
        sql=safe_sql, columns=columns, rows=rows, assumptions=assumptions,
        confidence=confidence, self_corrections=corrections, safety_passed=True,
        execution_mode="deterministic_fallback" if os.getenv("SQLSENSE_TEST_MODE") == "1" else "llm",
        request_id=request_id, duration_ms=duration_ms,
    )
