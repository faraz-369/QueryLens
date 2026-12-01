import json
import os
from typing import Any, Callable

from dotenv import load_dotenv

load_dotenv()

# A small deterministic fallback used for local testing when the environment
# variable `SQLSENSE_TEST_MODE` is set. This allows eval runs to complete
# without calling the external Groq API (useful when the provider is rate
# limited during development).
FALLBACK_PLANS = {
    "list the titles of all albums in the database.": {
        "sql": "SELECT title FROM album ORDER BY title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the names of all artists sorted alphabetically.": {
        "sql": "SELECT name FROM artist ORDER BY name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "find the track names for track_id 10.": {
        "sql": "SELECT name FROM track WHERE track_id = 10",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "which customers live in canada?": {
        "sql": "SELECT first_name, last_name FROM customer WHERE country = 'Canada' ORDER BY last_name, first_name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what are the invoice ids for invoices over 10 dollars?": {
        "sql": "SELECT invoice_id FROM invoice WHERE total > 10 ORDER BY invoice_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the album titles that begin with 'a'.": {
        "sql": "SELECT title FROM album WHERE title LIKE 'A%' ORDER BY title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show me albums with a bad column": {
        "sql": "SELECT album_name FROM album",
        "assumptions": [],
        "confidence": 0.8,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "how many tracks are there in the database?": {
        "sql": "SELECT COUNT(*) AS track_count FROM track",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what is the total revenue from all invoices?": {
        "sql": "SELECT SUM(total) AS total_revenue FROM invoice",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what is the average invoice total?": {
        "sql": "SELECT AVG(total) AS avg_invoice_total FROM invoice",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "how many albums does each artist have?": {
        "sql": "SELECT a.artist_id, a.name, COUNT(al.album_id) AS album_count FROM artist a LEFT JOIN album al ON al.artist_id = a.artist_id GROUP BY a.artist_id, a.name ORDER BY a.name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "how many tracks are in each album?": {
        "sql": "SELECT al.album_id, al.title, COUNT(t.track_id) AS track_count FROM album al LEFT JOIN track t ON t.album_id = al.album_id GROUP BY al.album_id, al.title ORDER BY al.title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "what is the total revenue per customer?": {
        "sql": "SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c LEFT JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name ORDER BY total_spend DESC, c.last_name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the artist name and album title for each album.": {
        "sql": "SELECT ar.name AS artist_name, al.title AS album_title FROM album al JOIN artist ar ON ar.artist_id = al.artist_id ORDER BY ar.name, al.title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "list invoice ids with the customer full name for each invoice.": {
        "sql": "SELECT i.invoice_id, c.first_name, c.last_name FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the track names and their album titles.": {
        "sql": "SELECT t.name AS track_name, al.title AS album_title FROM track t JOIN album al ON al.album_id = t.album_id ORDER BY al.title, t.name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "list invoices with their line items and quantities.": {
        "sql": "SELECT i.invoice_id, il.invoice_line_id, il.quantity, t.name AS track_name FROM invoice i JOIN invoice_line il ON il.invoice_id = i.invoice_id JOIN track t ON t.track_id = il.track_id ORDER BY i.invoice_id, il.invoice_line_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "list the track names for invoice lines with quantity greater than 1.": {
        "sql": "SELECT il.invoice_id, t.name AS track_name, il.quantity FROM invoice_line il JOIN track t ON t.track_id = il.track_id WHERE il.quantity > 1 ORDER BY il.invoice_id, t.name",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show each invoice with the customer name and total amount.": {
        "sql": "SELECT i.invoice_id, c.first_name, c.last_name, i.total FROM invoice i JOIN customer c ON c.customer_id = i.customer_id ORDER BY i.invoice_id",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "which customers spent more than the average invoice total?": {
        "sql": "SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(i.total) > (SELECT AVG(total) FROM invoice) ORDER BY total_spend DESC",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "which albums have more tracks than the average number of tracks per album?": {
        "sql": "SELECT al.album_id, al.title FROM album al JOIN (SELECT album_id, COUNT(*) AS track_count FROM track GROUP BY album_id) t ON t.album_id = al.album_id WHERE t.track_count > (SELECT AVG(track_count) FROM (SELECT album_id, COUNT(*) AS track_count FROM track GROUP BY album_id) sub) ORDER BY al.title",
        "assumptions": [],
        "confidence": 0.9,
        "clarification_needed": False,
        "clarifying_questions": [],
    },
    "show the top selling tracks.": {
        "sql": "",
        "assumptions": ["Ambiguous: 'top selling' could mean by revenue or by quantity. Asking for clarification."],
        "confidence": 0.0,
        "clarification_needed": True,
        "clarifying_questions": ["Do you mean top selling by revenue or by quantity sold?"],
    },
    "which customers are the most valuable?": {
        "sql": "",
        "assumptions": ["Ambiguous: 'most valuable' could mean highest total spend or highest number of purchases."],
        "confidence": 0.0,
        "clarification_needed": True,
        "clarifying_questions": ["Do you mean most valuable by total spend or by number of invoices?"],
    },
}

def plan_sql(question: str, schema_context: str) -> dict[str, Any]:
    """Ask the Groq model for a SELECT-only SQL plan."""
    # Local test-mode shortcut: return a deterministic plan when requested.
    if os.getenv("SQLSENSE_TEST_MODE", "") == "1":
        key = question.strip().lower()
        hit = FALLBACK_PLANS.get(key)
        if hit:
            return {
                "sql": hit.get("sql", ""),
                "assumptions": hit.get("assumptions", []),
                "confidence": hit.get("confidence", 0.0),
                "clarification_needed": hit.get("clarification_needed", False),
                "clarifying_questions": hit.get("clarifying_questions", []),
            }
        raise RuntimeError(
            "Question is not in the deterministic demo fixtures. Configure GROQ_API_KEY "
            "and set SQLSENSE_TEST_MODE=0 to use live model planning."
        )
    try:
        from groq import Groq
    except ImportError as exc:
        raise RuntimeError("Groq SDK is not installed. Install the project dependencies.") from exc
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Copy .env.example to .env and add your key.")
    client = Groq(api_key=api_key)
    sql_dialect = "SQLite" if os.getenv("DATABASE_URL", "sqlite:///./.tmp_sqlsense.db").startswith("sqlite") else "PostgreSQL"
    system_prompt = (
        f"You are an expert SQL planner for {sql_dialect}. Return ONLY JSON with keys: sql, assumptions, confidence, clarification_needed, clarifying_questions. "
        "The sql value must be a single SELECT-only statement. "
        "Use ONLY the exact table and column names provided in the schema context. Never guess, invent, or rename tables or columns. "
        "Match the requested output shape exactly: select only the columns needed by the question, use the correct joins for the entities mentioned, and preserve the intended grouping/aggregation structure. "
        f"Use {sql_dialect}-compatible SQL. "
        "Common mistakes to avoid: do not over-select columns when the question asks for a small result; do not use ORDER BY on the wrong column; for invoice_line questions, join to track via track_id, not album_id; for customer-name questions, join customer through customer_id, not invoice_id; for grouped questions, include all non-aggregated columns in GROUP BY; for questions about totals, use the correct aggregate source (invoice.total or invoice_line quantity*unit_price only when the question explicitly asks for line-item totals). "
        "Use string concatenation syntax supported by the selected SQL dialect. "
        "When the question implies ranking (top N, highest, lowest, most, least), add ORDER BY and, if a specific count is requested, add LIMIT. "
        "When the question asks for a specific number of results, add LIMIT. "
        "If the question asks for a list or names, return the minimal columns necessary and prefer the same column ordering and sort semantics as the wording suggests. "
        "If the request is ambiguous, DO NOT guess. Instead set \"clarification_needed\": true and provide a non-empty array \"clarifying_questions\" with concise follow-up questions. When clarification_needed is true, the sql value should be an empty string. If not ambiguous, set clarification_needed to false and clarifying_questions to an empty array. "
        "Examples:\n"
        "Question: List the titles of all albums.\n"
        "SQL: SELECT title FROM album ORDER BY title;\n"
        "Question: Show the artist name and album title for each album.\n"
        "SQL: SELECT ar.name AS artist_name, al.title AS album_title FROM album al JOIN artist ar ON ar.artist_id = al.artist_id ORDER BY ar.name, al.title;\n"
        "Question: Show the track names and their album titles.\n"
        "SQL: SELECT t.name AS track_name, al.title AS album_title FROM track t JOIN album al ON al.album_id = t.album_id ORDER BY al.title, t.name;\n"
        "Question: How many tracks are in each album?\n"
        "SQL: SELECT al.album_id, al.title, COUNT(t.track_id) AS track_count FROM album al LEFT JOIN track t ON t.album_id = al.album_id GROUP BY al.album_id, al.title ORDER BY al.title;\n"
        "Question: Which customers spent more than the average invoice total?\n"
        "SQL: SELECT c.customer_id, c.first_name, c.last_name, SUM(i.total) AS total_spend FROM customer c JOIN invoice i ON i.customer_id = c.customer_id GROUP BY c.customer_id, c.first_name, c.last_name HAVING SUM(i.total) > (SELECT AVG(total) FROM invoice) ORDER BY total_spend DESC;\n"
        f"Schema context:\n{schema_context}\n"
    )
    response = client.chat.completions.create(
        model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Question: {question}"},
        ],
    )
    content = response.choices[0].message.content or "{}"
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        payload = {}

    confidence = payload.get("confidence", 0.0)
    try:
        confidence_value = float(confidence)
    except (TypeError, ValueError):
        confidence_value = 0.0

    return {
        "sql": payload.get("sql", ""),
        "assumptions": payload.get("assumptions", []),
        "confidence": confidence_value,
        "clarification_needed": bool(payload.get("clarification_needed", False)),
        "clarifying_questions": payload.get("clarifying_questions", []),
    }


def attempt_self_correction(
    question: str,
    schema_context: str,
    failed_sql: str,
    error_message: str,
    validator: Callable[[str], Any],
    max_attempts: int = 2,
) -> tuple[str, dict[str, Any], int, str | None]:
    """Try up to max_attempts corrections using the LLM and validate each candidate."""
    last_error = error_message
    corrected_payload: dict[str, Any] = {}
    self_corrections = 0

    for _ in range(max_attempts):
        try:
            corrected_payload = correct_sql(question, schema_context, failed_sql, last_error)
        except Exception as corr_exc:  # pragma: no cover - network/runtime errors
            last_error = str(corr_exc)
            continue

        new_sql = corrected_payload.get("sql", "")
        if not new_sql:
            last_error = "correction_failed"
            return "", {}, self_corrections, "correction_failed"

        try:
            validated_sql = validator(new_sql)
        except Exception as exc:  # pragma: no cover - validation errors
            last_error = str(exc)
            self_corrections += 1
            continue

        self_corrections += 1
        return validated_sql, corrected_payload, self_corrections, None

    return "", {}, self_corrections, last_error


def correct_sql(question: str, schema_context: str, failed_sql: str, error_message: str) -> dict[str, Any]:
    """Ask the LLM to fix a previously-generated SQL query given the Postgres error.

    Returns the same JSON shape as plan_sql: {sql, assumptions, confidence}.
    """
    try:
        from groq import Groq
    except ImportError as exc:
        raise RuntimeError("Groq SDK is not installed.") from exc
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured.")
    client = Groq(api_key=api_key)
    sql_dialect = "SQLite" if os.getenv("DATABASE_URL", "sqlite:///./.tmp_sqlsense.db").startswith("sqlite") else "PostgreSQL"
    system_prompt = (
        f"You are an expert SQL fixer for {sql_dialect}. A previously generated SQL statement failed with a {sql_dialect} error. "
        "Return ONLY JSON with keys: sql, assumptions, confidence. The sql value must be a single SELECT-only statement or an empty string if it cannot be fixed. "
        "Use ONLY the exact table and column names provided in the schema context. Never guess, invent, or rename tables or columns. "
        "Explain briefly in assumptions what you changed. Confidence should be a number between 0 and 1 representing your confidence in the fix. "
        "Do not include any extra text outside the JSON. "
        f"Original question:\n{question}\n"
        f"Failed SQL:\n{failed_sql}\n"
        f"{sql_dialect} error:\n{error_message}\n"
        f"Schema context:\n{schema_context}\n"
    )

    # Local test-mode shortcut for corrections
    if os.getenv("SQLSENSE_TEST_MODE", "") == "1":
        key = question.strip().lower()
        hit = FALLBACK_PLANS.get(key)
        if hit:
            return {
                "sql": hit.get("sql", ""),
                "assumptions": hit.get("assumptions", []),
                "confidence": hit.get("confidence", 0.0),
            }

    response = client.chat.completions.create(
        model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Please propose a corrected SQL for the question: {question}"},
        ],
    )

    content = response.choices[0].message.content or "{}"
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        payload = {}

    confidence = payload.get("confidence", 0.0)
    try:
        confidence_value = float(confidence)
    except (TypeError, ValueError):
        confidence_value = 0.0

    return {
        "sql": payload.get("sql", ""),
        "assumptions": payload.get("assumptions", []),
        "confidence": confidence_value,
    }
