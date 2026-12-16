# QueryPilot Architecture Review

Status: technical design review; documentation only.

No Supabase project, MCP server, migration, remote role, or application code was changed.

## 1. Database design

The complete proposed column and key definitions are in
[SUPABASE_DATABASE_DESIGN.md](/C:/Users/hp/Downloads/SQLSense_Engineering_Edition/SQLSense/docs/SUPABASE_DATABASE_DESIGN.md).

### MVP table purpose

| Table | Purpose | Recommendation |
| --- | --- | --- |
| `public.organizations` | Fixed isolation key and future organization boundary | Essential |
| `public.regions` | Region names and customer/order grouping | Essential |
| `public.categories` | Product grouping | Essential |
| `public.customers` | Synthetic customer and region records | Essential |
| `public.products` | Product price, category and stock state | Essential |
| `public.orders` | Order date, required date, shipping date and status | Essential |
| `public.order_items` | Quantity and price for recognized revenue | Essential |
| `public.payments` | Due, paid and outstanding balances | Essential |
| `public.inventory_movements` | Historical inventory audit | Defer for MVP |
| `public.sales_targets` | Regional monthly target comparison | Defer unless benchmarked |
| `sqlsense.query_sessions` | Provider/model and session context | Essential |
| `sqlsense.query_requests` | Question, intent and request status | Essential |
| `sqlsense.generated_sql` | Draft/canonical SQL and validation metadata | Essential |
| `sqlsense.query_executions` | Execution status, rows and latency | Essential |
| `sqlsense.evaluation_runs` | Benchmark and provider provenance | Essential |
| `sqlsense.evaluation_results` | Per-case correctness and failure metrics | Essential |
| `sqlsense.audit_events` | Non-sensitive accountability | Essential |
| `public.profiles` | Future identity/profile record | Defer |
| `public.organization_memberships` | Future user-to-organization membership | Defer |
| `sqlsense.evaluation_cases` | SQL/code-owned benchmark metadata | Optional |
| `sqlsense.user_feedback` | Future answer feedback | Defer |
| `sqlsense_security` | Unspecified security support schema | Remove until concrete |

The MVP needs one fixed synthetic organization, but it does not need users or roles in the application
domain. The core synthetic tables and AI-operation tables are enough for an end-to-end demonstration.

### Key constraints

Core relationships:

- `customers.region_id -> regions.id`
- `products.category_id -> categories.id`
- `orders.customer_id -> customers.id`
- `order_items.order_id -> orders.id`
- `order_items.product_id -> products.id`
- `payments.order_id -> orders.id`
- `inventory_movements.product_id -> products.id`
- `sales_targets.region_id -> regions.id`
- Query operations reference one organization and, where applicable, parent sessions/requests/SQL

Important proposed constraints:

- Region codes, category names and product SKUs are unique within an organization.
- Product quantities, prices and thresholds are non-negative.
- Order item quantity is positive.
- Payment amounts are non-negative; `amount_paid <= amount_due` needs a final refund/adjustment decision.
- Order status and inventory movement types use explicit checks.
- Sales target month values are the first day of the month.
- Organization-owned rows use a `NOT NULL organization_id`.

### ER diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ REGIONS : owns
    ORGANIZATIONS ||--o{ CUSTOMERS : owns
    ORGANIZATIONS ||--o{ CATEGORIES : owns
    ORGANIZATIONS ||--o{ PRODUCTS : owns
    ORGANIZATIONS ||--o{ ORDERS : owns
    ORGANIZATIONS ||--o{ INVENTORY_MOVEMENTS : owns
    ORGANIZATIONS ||--o{ SALES_TARGETS : owns
    REGIONS ||--o{ CUSTOMERS : contains
    CATEGORIES ||--o{ PRODUCTS : classifies
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ PAYMENTS : has
    PRODUCTS ||--o{ INVENTORY_MOVEMENTS : moves
    REGIONS ||--o{ SALES_TARGETS : targets
    ORGANIZATIONS ||--o{ QUERY_SESSIONS : owns
    QUERY_SESSIONS ||--o{ QUERY_REQUESTS : contains
    QUERY_REQUESTS ||--o{ GENERATED_SQL : produces
    GENERATED_SQL ||--o{ QUERY_EXECUTIONS : records
    ORGANIZATIONS ||--o{ EVALUATION_RUNS : owns
    EVALUATION_RUNS ||--o{ EVALUATION_RESULTS : contains
    QUERY_REQUESTS ||--o{ USER_FEEDBACK : receives
```

## 2. Permission boundaries

The design requires separate PostgreSQL roles and separate connection URLs.

### `sqlsense_query`

- `CONNECT`
- `USAGE ON SCHEMA public`
- `SELECT` on explicitly approved business tables and any approved read-only views
- No access to `sqlsense`
- No business writes
- No DDL
- No `BYPASSRLS`

### `sqlsense_metadata`

- `CONNECT`
- `USAGE ON SCHEMA sqlsense`
- `INSERT` and narrowly approved `SELECT` on operation tables
- No grants on public business tables
- No DDL
- No `BYPASSRLS`

### `sqlsense_evaluator`

- Read-only synthetic business access
- Write access limited to evaluation tables
- No runtime secret or application-admin access

### `sqlsense_migration`

- Elevated only for migration application
- Creates and alters objects
- Creates RLS and grants
- Seeds synthetic data
- Never used by FastAPI or MCP

MCP developer access is neither a runtime role nor a migration role.

## 3. RLS technical review

A direct psycopg connection:

- Authenticates as a PostgreSQL login role.
- Does not automatically receive Supabase Auth JWT claims.
- Does not automatically set `auth.uid()` or `auth.jwt()`.
- Must establish and verify organization context server-side.

`auth.uid()` should not be used in this direct-psycopg MVP. Supabase Auth middleware plus PostgREST
is not the same execution path as the FastAPI psycopg connection.

### No-auth MVP recommendation

- Use one fixed synthetic organization UUID.
- Resolve it from server environment or server configuration.
- Reject browser-supplied organization values.
- Keep RLS optional until authenticated design is approved.
- Use role grants and the SQL allowlist as the initial isolation model.

This is not multi-tenant isolation, and the documentation must continue to state that clearly.

### Later authenticated evolution

1. Authenticate through Supabase Auth or another approved identity provider.
2. Verify membership in `organization_memberships`.
3. Use an organization-specific role or protected transaction context.
4. Never trust an organization ID supplied by the browser.
5. Enable RLS on every organization-owned table.
6. Revoke `anon` and `authenticated` grants on internal tables.
7. Run explicit allow/deny tests for another organization's rows.

Missing organization context must fail closed. Cross-organization testing should cover direct SQL,
RLS-enabled SQL, and application-level SQL allowlists.

## 4. SQL execution safety

The existing AST guard in `sqlsense/safety/sql_guard.py` is the correct base but must evolve in stages:

1. Parse in PostgreSQL dialect and verify exactly one statement.
2. Require a `SELECT` outer node.
3. Reject mutation nodes, `SELECT INTO`, locks and mutating CTEs.
4. Restrict functions to an allowlist or deny database-sensitive system functions.
5. Reject system catalog and disallowed schema references.
6. Parse all table and column references.
7. Distinguish CTE and subquery aliases from real database objects.
8. Compare real names with the approved table and column policy.
9. Add/clamp a literal integer LIMIT.
10. Execute with a read-only transaction and statement timeout.
11. Fetch no more than the maximum row count.

Application validation is independent of:

- PostgreSQL role grants
- RLS
- read-only transactions
- organization/table ownership

The query role cannot receive grants on `sqlsense` or `sqlsense_security`. This is the strongest
prevention against generated SQL accessing metadata or administrative tables.

## 5. Supabase MCP

Official hosted MCP configuration is:

```text
https://mcp.supabase.com/mcp?project_ref=<PROJECT_REF>&read_only=true&features=database,docs
```

Recommended initial feature groups:

- `database`
- optionally `docs`

Do not enable account management, Storage, Edge Functions, branching or notebooks.

Official documentation states:

- `project_ref` scopes and disables account tools.
- `read_only=true` executes database queries as a read-only PostgreSQL user.
- Browser/interactive tool approval should remain enabled.
- MCP is not a migration authority.
- MCP OAuth or PAT configuration must not include service-role or owner credentials.

Later reviewed migrations should run through a migration role and migration tooling. MCP should remain
read-only unless a separately approved write phase is introduced.

## 6. Evaluation strategy

### SQLite

- Fixed seed and fixed dates
- Deterministic fixtures
- Fast unit/integration tests
- SQL correctness and SQLGuard regression
- No Supabase RLS evidence

### PostgreSQL/Supabase

- Generate the same logical row values using a shared canonical fixture.
- Apply PostgreSQL-specific types and constraints.
- Verify role grants, RLS and statement timeout.
- Compare result values and business definitions, not SQL text.
- Store migration and schema versions in reports.

### Live Groq

- Pin model and prompt version.
- Measure provider availability, latency and malformed-output rate.
- Measure schema grounding separately.
- Measure SQL validity, execution success and semantic correctness separately.
- Report live accuracy only with live-provider metadata and dataset hash.

Fixture pass rates must always be labeled fixture coverage.

## 7. Design contradictions

### High

1. **Runtime role mixing**
   - A prior role combined public `SELECT` with `sqlsense` writes.
   - Correction: separate `sqlsense_query` and `sqlsense_metadata`.

2. **RLS claims beyond direct psycopg**
   - JWT/RLS examples appeared while FastAPI authenticates directly.
   - Correction: no-auth fixed-workspace MVP; authenticated RLS later.

3. **Application service role language**
   - The database design mentions a service role while other docs prohibit it.
   - Correction: never use Supabase `service_role` in FastAPI.

### Medium

4. **Benchmark versus migration dependency**
   - The implementation order could start benchmark code before final PostgreSQL entities exist.
   - Correction: approve schema, roles and business definitions before seed implementation.

5. **Inventory and sales-target necessity**
   - Inventory movements and sales targets are not required for the core questions.
   - Correction: defer them unless the benchmark explicitly uses history or targets.

6. **Retention policies**
   - Retention durations are proposed without purge implementation.
   - Correction: make retention an approved future policy, not a current acceptance claim.

### Low

7. **Payment constraint**
   - The `amount_paid <= amount_due` rule conflicts with refund or overpayment policies.
   - Correction: decide partial/refund semantics before migration.

8. **Undefined security schema**
   - `sqlsense_security` has no required MVP entity.
   - Correction: remove it until concrete policy tables exist.

## 8. Final recommendation

### MVP database architecture

- Fixed synthetic organization
- Public synthetic business tables
- Dedicated `sqlsense` operation tables
- SQLite for local CI and Supabase PostgreSQL for persistent deployment
- RLS deferred until identity is implemented

### Final MVP table list

Essential:

- `organizations`
- `regions`
- `categories`
- `customers`
- `products`
- `orders`
- `order_items`
- `payments`
- `query_sessions`
- `query_requests`
- `generated_sql`
- `query_executions`
- `evaluation_runs`
- `evaluation_results`
- `audit_events`

Defer:

- `profiles`
- `organization_memberships`
- `inventory_movements`
- `sales_targets`
- `evaluation_cases`
- `user_feedback`
- `sqlsense_security`

### Revised implementation sequence

1. Approve final schema and fixed-workspace/no-auth decision.
2. Approve table, role and migration boundary.
3. Build local PostgreSQL-compatible fixture and seed.
4. Build benchmark and deterministic seed.
5. Create and review migrations.
6. Configure read-only MCP.
7. Apply migrations to Supabase.
8. Verify roles, grants and cross-schema denial.
9. Integrate FastAPI and Supabase.
10. Add typed provider response and provider abstraction.
11. Add schema grounding and SQLGuard PostgreSQL policy.
12. Integrate and verify Groq.
13. Run SQLite and Supabase evaluation.
14. Deployment and documentation.

## 9. Decisions requiring approval

1. Fixed synthetic organization versus later RLS/authentication.
2. Defer inventory movements and sales targets.
3. Defer profiles, memberships and user feedback.
4. Final payment/refund constraint.
5. Exact result/SQL retention periods.
6. Supabase project and project reference.
7. Read-only MCP feature groups and OAuth access.
8. Migration owner and migration application workflow.
