# Supabase Database Design

Status: proposed architecture; no Supabase project or migration is created by this document.

## 1. Goals

- Persist synthetic business data and product operations.
- Isolate organizations and memberships.
- Keep query, execution, evaluation, feedback, and audit information accountable.
- Support PostgreSQL RLS and read-only application query execution.
- Keep SQLite as the portable local development and test backend.

This design does not imply an active Supabase connection or MCP configuration.

## 2. Schema separation

Use three PostgreSQL schema areas:

```text
public
  MVP application and synthetic business tables

sqlsense
  Query sessions, requests, generated SQL, executions, evaluations, and audit metadata

sqlsense_security
  Optional policy/support tables if they are needed later
```

For an initial migration, prefer `public` for business tables and a dedicated `sqlsense` schema for AI
operations. RLS applies at the table level, not only by granting schema access.

Supabase Auth's `auth.users` table can be referenced by profile foreign keys. Profiles should not copy
passwords or authentication provider secrets.

## 3. Organization isolation

Every organization-owned row has `organization_id uuid NOT NULL`.

Helper function for RLS:

```sql
create or replace function sqlsense.current_organization_id()
returns uuid
language sql
stable
set search_path = ''
as $$
  select nullif(current_setting('request.jwt.claim.organization_id', true), '')::uuid
$$;
```

JWT organization claims must be carefully controlled. Since authentication is outside this MVP,
authorization is best implemented after sign-in and membership tables are activated. The runtime
should use a server-side role and organization-filtered SQL rather than trusting an end-user claim until
organization membership is designed and tested.

## 4. Mermaid ER diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERSHIPS : contains
    PROFILES ||--o{ ORGANIZATION_MEMBERSHIPS : joins
    ORGANIZATIONS ||--o{ CUSTOMERS : owns
    ORGANIZATIONS ||--o{ REGIONS : owns
    REGIONS ||--o{ CUSTOMERS : contains
    ORGANIZATIONS ||--o{ CATEGORIES : owns
    CATEGORIES ||--o{ PRODUCTS : classifies
    ORGANIZATIONS ||--o{ PRODUCTS : owns
    ORGANIZATIONS ||--o{ ORDERS : owns
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : appears_in
    ORDERS ||--o{ PAYMENTS : receives
    PRODUCTS ||--o{ INVENTORY_MOVEMENTS : moves
    REGIONS ||--o{ SALES_TARGETS : targets
    ORGANIZATIONS ||--o{ INVENTORY_MOVEMENTS : owns
    ORGANIZATIONS ||--o{ SALES_TARGETS : owns
    ORGANIZATIONS ||--o{ QUERY_SESSIONS : owns
    PROFILES ||--o{ QUERY_SESSIONS : creates
    QUERY_SESSIONS ||--o{ QUERY_REQUESTS : contains
    QUERY_REQUESTS ||--o{ GENERATED_SQL : produces
    GENERATED_SQL ||--o{ QUERY_EXECUTIONS : executed_as
    ORGANIZATIONS ||--o{ EVALUATION_RUNS : owns
    EVALUATION_RUNS ||--o{ EVALUATION_RESULTS : contains
    QUERY_REQUESTS ||--o{ USER_FEEDBACK : receives
```

## 5. Proposed application tables

### `public.profiles`

Owner: Supabase Auth profile extension.

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key; reference `auth.users(id)` |
| `display_name` | text | Not null |
| `created_at` | timestamptz | Not null, default `now()` |
| `updated_at` | timestamptz | Not null, default `now()` |

Indexes: primary key on `id`.

RLS: a user may read and update only their own profile. Service migrations and a server service role
may manage profile creation.

MVP need: optional. It becomes necessary only once identity is introduced. It is still useful in the
schema so operational records can be attributed.

### `public.organizations`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key, default `gen_random_uuid()` |
| `name` | text | Not null |
| `slug` | text | Not null, unique |
| `is_demo` | boolean | Not null, default true |
| `created_at` | timestamptz | Not null, default `now()` |

Indexes: unique `slug`, primary key `id`.

RLS: members may read their organization. Creation and administration remain server-controlled until
the MVP introduces sign-in.

MVP need: essential because it is the isolation key for all synthetic business data.

### `public.organization_memberships`

| Column | Type | Constraints |
| --- | --- | --- |
| `organization_id` | uuid | Foreign key to organizations |
| `user_id` | uuid | Foreign key to auth users or profiles |
| `role` | text | Check `owner`, `analyst`, `viewer` |
| `created_at` | timestamptz | Not null, default `now()` |

Primary key: `(organization_id, user_id)`.

Indexes: `user_id`, `organization_id`.

RLS: a user may read memberships for organizations they belong to. Writes require a server role.

MVP need: optional for no-auth deployment, essential for future organization isolation. Do not add
complex role management before it is needed.

## 6. Synthetic business tables

All synthetic tables include `organization_id uuid` and an organization RLS policy. Every record must be
clearly synthetic.

### `public.regions`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `name` | text | Not null |
| `code` | text | Not null |
| `created_at` | timestamptz | Not null |

Unique `(organization_id, code)`.

### `public.customers`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `region_id` | uuid | Foreign key regions |
| `name` | text | Not null |
| `status` | text | Check active/inactive/on_hold |
| `created_at` | timestamptz | Not null |

Foreign key `(organization_id, region_id)` should be used when a composite key is available.

### `public.categories`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `name` | text | Not null |

Unique `(organization_id, name)`.

### `public.products`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `category_id` | uuid | Foreign key categories |
| `name` | text | Not null |
| `sku` | text | Not null |
| `unit_price` | numeric(12,2) | Check >= 0 |
| `cost_price` | numeric(12,2) | Check >= 0 |
| `stock_quantity` | integer | Check >= 0 |
| `stock_threshold` | integer | Check >= 0 |
| `active` | boolean | Not null |
| `created_at` | timestamptz | Not null |

Unique `(organization_id, sku)`.

### `public.orders`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `customer_id` | uuid | Foreign key customers |
| `order_date` | date | Not null |
| `required_date` | date | Not null |
| `shipped_date` | date | Nullable |
| `status` | text | Check pending/processing/shipped/delivered/cancelled |
| `created_at` | timestamptz | Not null |

Indexes:

- `(organization_id, order_date)`
- `(organization_id, status)`
- `(organization_id, customer_id)`

### `public.order_items`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `order_id` | uuid | Foreign key orders |
| `product_id` | uuid | Foreign key products |
| `quantity` | integer | Check > 0 |
| `unit_price` | numeric(12,2) | Check >= 0 |

Indexes:

- `(organization_id, order_id)`
- `(organization_id, product_id)`

### `public.payments`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `order_id` | uuid | Foreign key orders |
| `payment_date` | date | Nullable |
| `due_date` | date | Not null |
| `amount_due` | numeric(12,2) | Check >= 0 |
| `amount_paid` | numeric(12,2) | Check >= 0 and <= amount_due or payment adjustment policy |

Indexes:

- `(organization_id, due_date)`
- `(organization_id, order_id)`

### `public.inventory_movements`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `product_id` | uuid | Foreign key products |
| `movement_date` | date | Not null |
| `movement_type` | text | Check receipt/sale/adjustment/return |
| `quantity_delta` | integer | Not null |
| `reference_order_id` | uuid | Nullable foreign key orders |
| `created_at` | timestamptz | Not null |

Index: `(organization_id, product_id, movement_date)`.

The MVP may derive current inventory from `products.stock_quantity`. Movements are included for a
defensible history model and can be optional until queried.

### `public.sales_targets`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `region_id` | uuid | Foreign key regions |
| `month_start` | date | Check first day of month |
| `target_amount` | numeric(12,2) | Check >= 0 |

Unique `(organization_id, region_id, month_start)`.

## 7. AI operation tables

### `sqlsense.query_sessions`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `organization_id` | uuid | Foreign key organizations |
| `user_id` | uuid | Nullable profile reference |
| `provider_name` | text | Nullable |
| `model_name` | text | Nullable |
| `started_at` | timestamptz | Not null |
| `ended_at` | timestamptz | Nullable |

Index: `(organization_id, started_at)`.

### `sqlsense.query_requests`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `session_id` | uuid | Foreign key query_sessions |
| `organization_id` | uuid | Foreign key organizations |
| `question_text` | text | Not null; store no secrets |
| `intent_type` | text | Nullable |
| `status` | text | Check pending/success/clarification/unsupported/error |
| `request_id` | text | Not null, unique |
| `created_at` | timestamptz | Not null |

Index: `(organization_id, created_at)`.

### `sqlsense.generated_sql`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `request_id` | uuid | Foreign key query_requests |
| `organization_id` | uuid | Foreign key organizations |
| `draft_sql` | text | Nullable |
| `canonical_sql` | text | Nullable |
| `validation_status` | text | Check passed/rejected/corrected |
| `self_correction_count` | integer | Check >= 0 |
| `created_at` | timestamptz | Not null |

### `sqlsense.query_executions`

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `generated_sql_id` | uuid | Foreign key generated_sql |
| `organization_id` | uuid | Foreign key organizations |
| `execution_status` | text | Check success/timeout/permission_error/provider_error/invalid_sql |
| `row_count` | integer | Nullable; check >= 0 |
| `duration_ms` | integer | Nullable; check >= 0 |
| `error_code` | text | Nullable |
| `executed_at` | timestamptz | Not null |

Do not store result row values unless a later privacy-approved feature explicitly requires them.

## 8. Reliability and accountability tables

### `sqlsense.evaluation_runs`

Owner: development/CI service role only.

Fields: id, organization_id, dataset_version, prompt_version, provider_name, model_name,
started_at, completed_at, total_cases, passed_cases, metrics JSONB, status.

### `sqlsense.evaluation_cases`

Owner: development/CI service role only.

Fields: id, run_id, case_key, category, question_text, expected_result JSONB, expected_failure_code,
dataset_version.

### `sqlsense.evaluation_results`

Fields: id, run_id, case_id, validity_passed, execution_passed, result_correct,
semantic_correct, ambiguity_passed, unsafe_rejected, duration_ms, predicted_sql, failure_code.

Predicted SQL may contain synthetic benchmark SQL only. Live customer SQL storage requires a retention
and sensitivity decision.

### `sqlsense.audit_events`

Fields: id, organization_id, actor_id nullable, event_type, request_id, outcome, metadata JSONB,
created_at. Metadata must use allowlisted keys and must never contain credentials or raw row values.

### `sqlsense.user_feedback`

Fields: id, organization_id, request_id, feedback_type, comment, created_at.
Comments require a moderation and retention policy; no feedback is needed for the initial no-auth demo.

## 9. MVP necessity

Necessary:

- organizations
- regions, categories, customers, products, orders, order_items, payments
- inventory_movements, sales_targets
- query_sessions, query_requests, generated_sql, query_executions
- evaluation_runs and evaluation_results
- audit_events

Optional for the MVP:

- profiles and organization_memberships
- user_feedback
- evaluation_cases if the benchmark remains a code-owned fixture

Do not implement authentication or complex role management unless a later approved milestone adds it.

## 10. RLS policy outline
For the MVP, RLS is not the primary isolation mechanism because FastAPI does not receive Supabase Auth
JWT claims and the scope excludes authentication and multi-tenancy.

Recommended MVP isolation:

- Use one fixed synthetic organization.
- Use separate application metadata and business query roles.
- Store `organization_id` on organization-owned tables for future compatibility.
- Keep Supabase Data API exposure disabled or irrelevant.
- Do not use the Supabase `service_role` key in the runtime.
- Filter server operations and generated SQL by the fixed organization.

RLS should be introduced with a concrete identity implementation later. If RLS is enabled for
development before authentication exists, use a fixed server context and no public or authenticated
policies that claim user isolation:

```sql
alter table public.products enable row level security;

create policy products_org_select
on public.products for select
to authenticated
using (organization_id = sqlsense.current_organization_id());
```

The runtime role must not have `BYPASSRLS`. Generated SQL must not be allowed to change organization
context or access tables outside the fixed synthetic organization.

## 11. Ownership and access roles

Migration owner:

- Applies migrations.
- Creates tables and policies.
- Not used by the runtime application.

`sqlsense_query`:

- `CONNECT`
- `USAGE` on `public`
- `SELECT` on approved public business tables
- No grants on `sqlsense`
- No business writes or DDL
- No `BYPASSRLS`

`sqlsense_metadata`:

- `CONNECT`
- `USAGE` on `sqlsense`
- `INSERT` and narrowly approved `SELECT` on operation tables
- No grants on public business tables
- No DDL or `BYPASSRLS`

`sqlsense_evaluator`:

- Read-only access to synthetic business data
- Insert/select access only for evaluation metadata
- No runtime secret or administrative access

`sqlsense_migration`:

- Elevated only in the migration environment
- Create, alter and seed reviewed objects
- Not used by FastAPI or MCP

Supabase MCP developer role:

- Read-only inspection only for initial setup
- No data mutations, migrations, SQL generation, or service-role credentials

## 12. Migration strategy

- Store migrations in `supabase/migrations/`.
- Name migrations sequentially with UTC timestamps.
- Review a generated diff before applying.
- Use reversible or explicitly documented data migrations.
- Seed synthetic data through a versioned seed SQL or migration, with a separate seed marker.
- Never mix secrets or PII in migrations.
- Test migrations on a disposable local PostgreSQL/Supabase-compatible database before remote apply.

## 13. Data retention

Recommended initial values:

- Query text: 30–90 days
- Generated SQL: 30–90 days
- Execution metadata: 365 days
- Evaluation records: retain with benchmark versions
- Audit events: 365 days
- Feedback: no retention until implemented
- Result values: do not persist in the MVP

Deletion should be organization-scoped and preserve aggregate evaluation statistics.

## 14. SQLite coexistence

SQLite remains useful for:

- Unit and integration tests
- Deterministic fixture evaluation
- Fast local startup
- Offline development
- PostgreSQL-independent SQL policy tests

PostgreSQL migration parity requires shared domain entities and dialect-neutral business definitions.
SQLite-specific DDL should remain in fixtures or test setup, while PostgreSQL is the persistent target.
