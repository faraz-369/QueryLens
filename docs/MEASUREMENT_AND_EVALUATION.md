# Measurement and Evaluation

Status: proposed evaluation plan; no live Supabase or Groq evaluation is claimed.

## 1. Evaluation principles

Successful execution is not the same as a correct business answer.

Each evaluation result must record:

- Dataset version and checksum
- Database engine and schema version
- Provider and model
- Prompt version
- UTC timestamp
- Per-case category
- SQL validity
- Execution success
- Result correctness
- Semantic correctness
- Ambiguity handling
- Unsafe rejection
- Latency
- Token usage if available

## 2. Database benchmark modes

### Local SQLite

- Fast and deterministic
- No network dependency
- Appropriate for unit tests and regression fixtures
- Does not verify Supabase RLS or PostgreSQL behavior

### Supabase PostgreSQL

- Persistent target fixture
- Appropriate for integration and live-model evaluation
- Requires an approved synthetic organization
- Must use a read-only runtime role

Supabase evaluation must verify that `sqlsense_query` cannot access `sqlsense.*`,
`sqlsense_metadata` cannot access public business tables, and generated SQL cannot cross the fixed
synthetic organization boundary. When RLS is enabled, tests must also deny cross-organization reads
and writes.

### Live Groq

- Optional provider evaluation
- Network and model behavior vary
- Must not be compared as identical to deterministic fixture coverage

## 3. Case categories

Minimum categories:

- Straightforward lookup
- Filtering
- Aggregation
- Join
- Date/month filtering
- Ambiguity
- Unsupported operation
- Unsafe SQL
- Incorrect schema assumption
- Empty result
- Database error
- Provider error

## 4. Metrics

For answerable cases:

- SQL validity rate
- SQL execution success rate
- Exact result correctness
- Semantic answer correctness
- Schema grounding success

For non-answerable cases:

- Clarification precision
- Clarification recall
- Unsupported precision
- Unsupported recall
- Unsafe rejection rate

For operations:

- Planner latency
- Validation latency
- Execution latency
- Total latency
- Retry count
- Provider token usage
- Provider error rate

Do not invent production accuracy or latency values.

## 5. Semantic traps

The synthetic benchmark must distinguish:

- Revenue and quantity
- Recognized revenue and gross orders
- Overdue balance and invoice total
- Delayed and late-shipped orders
- Stock quantity and stock threshold
- Customer and region sales
- Monthly and shipped-date periods
- Order count and line count

## 6. Scoring design

For each answerable case:

1. Validate reference and predicted SQL syntax independently.
2. Check table and column grounding.
3. Execute in read-only mode.
4. Compare exact values and order where specified.
5. Apply a semantic result definition.
6. Record separate execution and semantic booleans.

The existing `execution_match` helper is not sufficient by itself because aliases and result value
comparison do not prove business meaning.

## 7. Reproducible reports

Reports should include a dataset SHA-256, schema version, migration version, provider, model,
prompt version, category breakdown, per-case records, and an explicit warning for fixture-only runs.

No report should publish live accuracy until the provider and dataset are both verified.

## 8. CI policy

Local CI:

- Run deterministic SQLite fixture tests.
- Run evaluation against fixed synthetic SQLite fixtures.
- Label all fixture reports clearly.

Optional provider CI:

- Run only with explicitly provisioned test credentials.
- Pin model/provider and prompt versions.
- Never fail a general code-quality job solely on external live-model availability.

## 9. Manual verification

Before each release candidate:

- Verify the browser on synthetic revenue questions.
- Verify overdue, delayed, stock, ambiguity, unsupported, and unsafe cases.
- Verify empty-result copy.
- Verify request IDs and no secret leakage.
- Verify Supabase read-only role and RLS.
