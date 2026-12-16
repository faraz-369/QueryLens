# QueryPilot System Architecture

Status: proposed architecture; no Supabase or MCP connection is active.

## 1. Logical components

```mermaid
flowchart TD
    UI[Existing browser frontend] --> API[FastAPI]
    API --> POLICY[Application access policy]
    POLICY --> META[Schema discovery]
    META --> PROVIDER[Provider abstraction]
    PROVIDER --> GROQ[Groq initially]
    GROQ --> STRUCT[Typed planner response]
    STRUCT --> GROUND[Schema-grounded SQL validation]
    GROUND --> GUARD[SQLGlot safety guard]
    GUARD --> DB[Restricted PostgreSQL/SQLite connection]
    DB --> RESULT[Result normalization]
    RESULT --> OBS[Audit and execution metadata]
    RESULT --> UI
    DEV[VS Code Copilot] --> MCP[Supabase MCP]
    MCP --> SUPA[Approved Supabase project read-only]
```

The Supabase MCP arrow is for developer inspection only. It is not an application runtime dependency.

## 2. Runtime request flow

1. The browser sends a question to FastAPI.
2. FastAPI creates a request ID and validates question size.
3. The organization/database context is resolved.
4. The access policy determines allowed schemas and tables.
5. Live schema metadata is discovered.
6. The provider abstraction calls Groq or another implementation.
7. Provider response JSON is parsed into a typed planner result.
8. Ambiguous or unsupported intents stop before SQL generation.
9. Generated SQL is parsed and grounded against the approved schema.
10. SQLGlot applies structural SELECT-only policy.
11. Canonical SQL executes through a restricted database role.
12. SQLite or PostgreSQL resource controls enforce limits and timeout.
13. The API stores non-sensitive operation metadata and returns:
    - Canonical SQL
    - Result rows
    - Assumptions
    - Empty/result status
    - Validation status
    - Execution status
    - Corrections
    - Request ID
    - Duration

## 3. Trust boundaries

- Browser input is untrusted.
- Provider output is untrusted.
- SQL is untrusted until parsed and grounded.
- Database rows are untrusted display data.
- Supabase MCP credentials are developer credentials.
- Runtime PostgreSQL credentials are server credentials.
- Browser and runtime never receive Supabase service-role credentials.

## 4. SQLite/PostgreSQL dual-backend design

Database-specific behavior should remain behind the existing database module abstraction.

Shared behavior:

- Schema discovery contract
- Row limit
- Timeout contract
- SQL validation contract
- Organization filtering
- Stable error codes

SQLite-specific behavior:

- `PRAGMA query_only`
- Progress-handler timeout
- SQLite fixture seeding

PostgreSQL/Supabase-specific behavior:

- Read-only transaction
- Statement timeout
- RLS context
- Connection pooling

## 5. Database views

The runtime may use a small set of read-only views for AI-safe access, for example:

- `sqlsense_business.monthly_revenue`
- `sqlsense_business.overdue_payments`
- `sqlsense_business.delayed_orders`
- `sqlsense_business.low_stock_products`

Views are optional and do not remove the need for SQL validation or database grants.

## 6. Supabase components

- PostgreSQL: persistent synthetic business and operation metadata
- Supabase Auth: optional future identity provider
- Supabase MCP: developer-side inspection
- Supabase dashboard: human-reviewed migration/management only
- Supabase REST/API: not required for the MVP runtime

The existing FastAPI process should connect directly through psycopg to PostgreSQL.
