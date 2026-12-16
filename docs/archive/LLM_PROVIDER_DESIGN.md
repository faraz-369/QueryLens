# LLM Provider Design

Status: proposed design; Groq integration is existing and no live provider verification is claimed.

## 1. Existing implementation

Groq is integrated directly in [sqlsense/agent/planner.py](/C:/Users/hp/Downloads/SQLSense_Engineering_Edition/SQLSense/sqlsense/agent/planner.py:177):

- Reads `GROQ_API_KEY` and `GROQ_MODEL`.
- Uses `Groq.chat.completions.create`.
- Requests JSON object mode.
- Parses JSON manually.
- Converts confidence to a float.
- Uses provider-specific logic for initial planning and correction.

Fixture mode is a separate branch in `plan_sql()` and `correct_sql()`.

## 2. Proposed provider abstraction

Introduce a provider-neutral interface later:

```text
PlannerProvider
  plan(question, schema_context, policy_context) -> PlannerResponse
  correct(question, failed_sql, error_code, schema_context, policy_context) -> PlannerResponse
  health() -> ProviderHealth
```

Keep provider-specific SDK imports in a provider implementation, for example:

```text
sqlsense/providers/base.py
sqlsense/providers/groq.py
sqlsense/providers/fixture.py
```

Preserve `SQLSENSE_TEST_MODE=1` for deterministic fixture and offline tests.

## 3. Configuration

Environment variables:

- `LLM_PROVIDER=groq`
- `LLM_MODEL=llama-3.3-70b-versatile`
- `LLM_TIMEOUT_SECONDS=20`
- `LLM_MAX_RETRIES=1`
- `LLM_TEMPERATURE=0`
- `GROQ_API_KEY` only in server environment

Existing `GROQ_MODEL` can remain for compatibility, but provider-neutral configuration should be preferred
once implementation starts.

Never log API keys, provider authorization headers, or raw secrets.

## 4. Structured responses

Introduce Pydantic-validated output types:

```text
PlannerResponse
  intent: answerable | clarification_required | unsupported
  sql: string | null
  assumptions: array
  confidence: number
  clarifying_questions: array
  error: string | null
```

Enforce:

- `answerable` requires SQL.
- `clarification_required` requires no SQL and at least one question.
- `unsupported` requires no SQL and an explanation.
- Confidence is in `[0,1]`.
- Unknown intent rejects the response.

Provider structured output is a format control, not SQL validation.

## 5. Timeouts

Use a finite HTTP/provider timeout for both planning and correction.

Recommended initial limits:

- Planning: 20 seconds
- Correction: 15 seconds
- Maximum correction attempts: 1 or 2
- Total request budget: enough to enforce a fixed endpoint deadline

The exact limits should be configurable and measured in tests.

## 6. Retry policy

Retry only retryable provider failures:

- Timeout
- HTTP 429
- Transient 5xx
- Transient connection errors

Do not retry:

- Missing key
- Authentication failure
- Validation/JSON contract failure
- HTTP 400
- Unsafe or unsupported questions

Use at most one bounded backoff retry and preserve the original request ID.

## 7. Provider failure handling

Stable API categories:

- `llm_not_configured`
- `llm_timeout`
- `llm_rate_limited`
- `llm_provider_unavailable`
- `llm_malformed_response`
- `llm_response_rejected`

Browser responses must be provider-neutral where possible and must not include provider exception text.

## 8. Usage and latency

Log server-side:

- Provider name
- Model name
- Request phase
- Duration
- Token usage if supplied
- Retry count
- Outcome
- Request ID

Do not log prompt text or database data unless an explicit privacy-approved audit policy is implemented.

## 9. Provider alternatives

Groq is appropriate now because the existing SDK and JSON mode are already installed.

Alternatives:

- Ollama local model
- OpenAI-compatible gateway
- Azure/OpenAI provider
- Direct OpenAI provider

A local provider would reduce hosted dependency and may suit the laptop constraint, but it should be
evaluated on the benchmark before adoption. Switching providers must not change safety or SQL execution
code.
