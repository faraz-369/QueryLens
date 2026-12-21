"""LLM SQL planning and bounded self-correction.

Model output is untrusted: every candidate returned here must pass
``validate_sql`` before execution. In ``QUERYLENS_TEST_MODE=1`` the planner uses
exact-match deterministic fixtures instead of a provider.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable
from typing import Any

from dotenv import load_dotenv

from querylens.agent.fixtures import FALLBACK_PLANS

load_dotenv()

# Bump when the prompt text changes; recorded in every evaluation report.
PROMPT_VERSION = "planner-v2"
# Groq retired llama-3.3-70b-versatile (Dec 2026); override with GROQ_MODEL.
DEFAULT_MODEL = "openai/gpt-oss-120b"
# Groq's free tier allows about 100 requests per day *per model*. When the primary
# model is rate limited, the planner falls over to these (GROQ_FALLBACK_MODELS,
# comma-separated; empty disables fallback, as the evaluation runner does).
DEFAULT_FALLBACK_MODELS = "qwen/qwen3.8-27b,openai/gpt-oss-20b"

# Few-shot examples use an unrelated retail schema on purpose. They teach the
# output format and SQL habits without leaking evaluation questions or answers.
_FEW_SHOT = """Example schema (illustrative only, NOT the user's database):
Table product: product_id, name, category, price
Table orders: order_id, customer_name, ordered_at
Table order_item: order_item_id, order_id [FK -> orders.order_id], product_id [FK -> product.product_id], quantity

Q: How many products are in each category?
{"sql": "SELECT category, COUNT(*) AS product_count FROM product GROUP BY category ORDER BY product_count DESC", "assumptions": [], "confidence": 0.9, "clarification_needed": false, "clarifying_questions": []}

Q: Which 3 products sold the most units?
{"sql": "SELECT p.name, SUM(oi.quantity) AS units_sold FROM order_item oi JOIN product p ON p.product_id = oi.product_id GROUP BY p.product_id, p.name ORDER BY units_sold DESC LIMIT 3", "assumptions": ["'sold the most' measured by units, not revenue"], "confidence": 0.8, "clarification_needed": false, "clarifying_questions": []}

Q: Show the best orders.
{"sql": "", "assumptions": [], "confidence": 0.0, "clarification_needed": true, "clarifying_questions": ["Should 'best' mean highest order value or the most items?"]}
"""


def _dialect_label() -> str:
    from querylens.db import get_sql_dialect

    return "SQLite" if get_sql_dialect() == "sqlite" else "PostgreSQL"


def build_planner_prompt(schema_context: str) -> str:
    dialect = _dialect_label()
    return (
        f"You translate business questions into a single read-only {dialect} query.\n"
        "Respond with ONLY a JSON object with keys: sql, assumptions, confidence, "
        "clarification_needed, clarifying_questions.\n"
        "Rules:\n"
        "- sql is exactly one SELECT statement (CTEs and UNION are fine). Never write data.\n"
        "- Use only tables and columns that appear in the schema below, spelled exactly.\n"
        "- Join along the listed foreign keys.\n"
        "- Select only the columns the question needs; include readable names alongside ids.\n"
        "- Every non-aggregated selected column must be in GROUP BY.\n"
        "- Ranking words (top, most, highest, least) need ORDER BY; add LIMIT when a count is given.\n"
        f"- Use {dialect} functions and syntax (for dates and string concatenation in particular).\n"
        "- List any interpretation you made in assumptions.\n"
        "- If the question has two or more materially different readings, do not guess: set "
        "clarification_needed to true, sql to an empty string, and ask concise clarifying_questions.\n"
        "- If the schema does not contain the data needed to answer, do the same and say what is missing.\n"
        "- confidence is your own 0-1 estimate; it is not calibrated.\n\n"
        f"{_FEW_SHOT}\n"
        f"Schema of the user's database:\n{schema_context}\n"
    )


def build_correction_prompt(question: str, schema_context: str, failed_sql: str, error_message: str) -> str:
    dialect = _dialect_label()
    return (
        f"You fix a {dialect} query that failed validation or execution.\n"
        "Respond with ONLY a JSON object with keys: sql, assumptions, confidence. "
        "sql must be a single read-only SELECT, or an empty string if it cannot be fixed.\n"
        "Use only tables and columns from the schema below. Say briefly in assumptions what you changed.\n\n"
        f"Question:\n{question}\n\nFailed SQL:\n{failed_sql}\n\nError:\n{error_message}\n\n"
        f"Schema:\n{schema_context}\n"
    )


def _test_mode() -> bool:
    return os.getenv("QUERYLENS_TEST_MODE", "") == "1"


def model_name() -> str:
    return os.getenv("GROQ_MODEL", DEFAULT_MODEL)


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)]


def _as_confidence(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def _normalise(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "sql": str(payload.get("sql") or "").strip(),
        "assumptions": _as_str_list(payload.get("assumptions")),
        "confidence": _as_confidence(payload.get("confidence", 0.0)),
        "clarification_needed": bool(payload.get("clarification_needed", False)),
        "clarifying_questions": _as_str_list(payload.get("clarifying_questions")),
    }


def model_chain() -> list[str]:
    """Primary model first, then distinct fallbacks."""
    fallbacks = os.getenv("GROQ_FALLBACK_MODELS", DEFAULT_FALLBACK_MODELS)
    chain = [model_name(), *(m.strip() for m in fallbacks.split(","))]
    return [m for i, m in enumerate(chain) if m and m not in chain[:i]]


def _is_rate_limit(exc: Exception) -> bool:
    return type(exc).__name__ == "RateLimitError"


def _chat_json(system_prompt: str, user_message: str) -> tuple[dict[str, Any], str]:
    """Return (parsed JSON object, model that answered)."""
    try:
        from groq import Groq
    except ImportError as exc:
        raise RuntimeError("Groq SDK is not installed. Install the project dependencies.") from exc
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Copy .env.example to .env and add your key.")
    client = Groq(api_key=api_key, timeout=30.0, max_retries=1)
    chain = model_chain()
    for index, model in enumerate(chain):
        try:
            response = client.chat.completions.create(
                model=model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
        except Exception as exc:
            if _is_rate_limit(exc) and index < len(chain) - 1:
                continue
            raise
        content = response.choices[0].message.content or "{}"
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            return {}, model
        return (payload if isinstance(payload, dict) else {}), model
    raise RuntimeError("no model configured")  # pragma: no cover - chain is never empty


def plan_sql(question: str, schema_context: str) -> dict[str, Any]:
    """Return a candidate plan: {sql, assumptions, confidence, clarification_needed, clarifying_questions}."""
    if _test_mode():
        hit = FALLBACK_PLANS.get(question.strip().lower())
        if hit:
            return _normalise(hit)
        raise RuntimeError(
            "Question is not in the deterministic demo fixtures. Configure GROQ_API_KEY "
            "and set QUERYLENS_TEST_MODE=0 to use live model planning."
        )
    payload, model = _chat_json(build_planner_prompt(schema_context), f"Q: {question}")
    return {**_normalise(payload), "model": model}


def correct_sql(question: str, schema_context: str, failed_sql: str, error_message: str) -> dict[str, Any]:
    """Ask the model to repair a failed candidate. Returns the plan_sql shape."""
    if _test_mode():
        hit = FALLBACK_PLANS.get(question.strip().lower())
        if hit:
            return _normalise(hit)
        raise RuntimeError("No deterministic fixture available for correction.")
    prompt = build_correction_prompt(question, schema_context, failed_sql, error_message)
    payload, model = _chat_json(prompt, f"Return the corrected query for: {question}")
    return {**_normalise(payload), "model": model}


def attempt_self_correction(
    question: str,
    schema_context: str,
    failed_sql: str,
    error_message: str,
    validator: Callable[[str], Any],
    max_attempts: int = 2,
) -> tuple[str, dict[str, Any], int, str | None]:
    """Try up to max_attempts corrections, validating each candidate.

    Returns (validated_sql, payload, attempts_used, error). On failure the
    validated SQL is empty and error explains the last problem.
    """
    last_error = error_message
    attempts = 0

    for _ in range(max_attempts):
        try:
            corrected_payload = correct_sql(question, schema_context, failed_sql, last_error)
        except Exception as corr_exc:  # provider or network failure
            last_error = str(corr_exc)
            continue

        new_sql = corrected_payload.get("sql", "")
        if not new_sql:
            return "", {}, attempts, "correction_failed"

        attempts += 1
        try:
            validated_sql = validator(new_sql)
        except Exception as exc:
            failed_sql = new_sql
            last_error = str(exc)
            continue
        return validated_sql, corrected_payload, attempts, None

    return "", {}, attempts, last_error
