# QueryPilot Security and Access Control

Status: proposed design; no remote role, policy, or Supabase object is active.

## 1. Security boundaries

QueryPilot uses defense in depth:

1. User/question validation
2. Typed planner intent
3. Approved organization/database context
4. Schema metadata allowlist
5. SQLGlot structural policy
6. Read-only database role
7. PostgreSQL RLS
8. Statement timeout and row limit
9. Non-sensitive audit logs

No one layer is treated as a complete security boundary.

## 2. Developer MCP connection

The initial MCP setup should:

- Be scoped to one approved Supabase project
- Use read-only developer permissions
- Inspect schema and migrations
- Be unable to mutate data or apply migrations
- Never expose service-role or database-owner credentials

The MCP configuration is a developer tool and must not be reused by FastAPI.

Before migration application, the developer should inspect:

- Generated SQL migrations
- Table ownership
- RLS status
- Role grants
- Indexes and constraints
- Seed data

No MCP connection is currently verified.

## 3. Runtime database connection

The existing FastAPI process should use a dedicated Supabase PostgreSQL connection string or equivalent
environment variables:

```text
DATABASE_URL=postgresql://sqlsense-runtime:<secret>@host:5432/postgres
SQLSENSE_DATABASE_SSLMODE=require
SQLSENSE_DATABASE_TIMEOUT_MS=5000
SQLSENSE_STATEMENT_TIMEOUT_MS=5000
SQLSENSE_MAX_ROWS=200
SQLSENSE_DEMO_ORGANIZATION_ID=<approved-uuid>
```

Use separate runtime credentials and pools:

- `SQLSENSE_QUERY_DATABASE_URL` -> `sqlsense_query`
- `SQLSENSE_METADATA_DATABASE_URL` -> `sqlsense_metadata`

Do not grant `sqlsense_query` access to `sqlsense.*`. Do not grant `sqlsense_metadata` access to public
business tables.

A proposed connection pool:

- Minimum connections: 1
- Maximum connections: 5 for a single laptop/demo deployment
- Connection timeout: 5 seconds
- Idle lifetime: bounded
- Statement timeout: database-side and application-side

Supabase pooling mode should be chosen after migration and deployment decisions. Prefer direct psycopg
for the initial laptop demo unless persistent pooled performance requires Supabase pooler.

## 4. Runtime role

Minimum proposed privileges are split as follows:

`sqlsense_query`:

- `CONNECT`
- `USAGE` on `public`
- `SELECT` on approved synthetic business tables
- No access to `sqlsense`
- No writes, DDL or `BYPASSRLS`

`sqlsense_metadata`:

- `CONNECT`
- `USAGE` on `sqlsense`
- `INSERT` and narrowly approved `SELECT` on operation tables
- No access to public business tables
- No DDL or `BYPASSRLS`

Neither role may have `CREATEROLE`, `CREATEDB`, `SUPERUSER`, `OWNER`, or migration privileges.
A separate migration owner owns schema changes.

## 5. Supabase service role

The Supabase service role:

- Must not be placed in browser JavaScript.
- Must not be used as the normal QueryPilot runtime credential.
- Must not be stored in `.env.example`.
- Should be absent from application containers unless an explicitly reviewed admin operation needs it.

## 6. Organization isolation

All synthetic business tables require `organization_id`.

Application policy:

1. Validate the resolved organization ID.
2. Add a parameterized organization filter or RLS context.
3. Restrict schema discovery to approved organization and public tables.
4. Reject SQL that references disallowed tables or schemas.
5. Execute under RLS and the read-only role.

No organization isolation may rely only on prompt instructions.

### Direct psycopg and Supabase Auth

A direct psycopg connection does not automatically carry Supabase Auth JWT claims. It authenticates as
a PostgreSQL login role, so `auth.uid()` does not represent the browser user unless the Supabase API
stack explicitly establishes that context. The direct runtime must not assume that a JWT is present.

For the no-auth MVP:

- Use one fixed synthetic organization.
- Resolve that UUID from server configuration.
- Do not accept organization ID from browser input.
- Keep RLS secondary to application allowlists and role grants.

For authenticated organization isolation later:

- Verify membership server-side.
- Use an organization-specific role or protected transaction context.
- Never trust browser-provided organization IDs.
- Test cross-organization reads and writes explicitly.

## 7. RLS recommendations

For every organization-owned table:

```sql
alter table public.products enable row level security;
alter table public.products force row level security;
```

Force RLS also applies to table owners, which can complicate migrations. Use it only after migration
owner behavior is reviewed.

Policy:

- `SELECT` for authenticated members or an approved server role.
- `INSERT/UPDATE/DELETE` denied for the runtime role.
- Server admin operations use a migration or service process that is not exposed by FastAPI.

Until auth exists, the demo may use a fixed synthetic organization and an application-only role.

## 8. SQL execution policy

The existing guard should retain:

- Exactly one SQL statement
- Outer `SELECT`
- No mutating AST nodes
- No `SELECT INTO`
- No row locks
- Maximum row limit
- No approved-dangerous functions

Future additions:

- Approved table allowlist
- Approved column allowlist
- Approved schema allowlist
- CTE alias handling
- Subquery alias handling
- Restricted function allowlist
- Optional read-only views
- Query timeout
- Cost limit where supported

## 9. Data access

The runtime should not expose:

- Supabase service-role keys
- Database owner credentials
- API keys
- Passwords
- Raw PostgreSQL exception text
- Provider authorization details

The browser receives stable error codes and request IDs.

## 10. Secret handling

Local development:

- `.env`
- `.env` excluded from source control
- `.env.example` contains placeholders only

Deployment:

- Secret manager or platform-provided environment variables
- Rotation process
- Separate Groq and Supabase credentials

## 11. Data retention

- Query text: 30–90 days
- Generated SQL: 30–90 days
- Execution metadata: 365 days
- Evaluation records: retain per benchmark version
- Audit events: 365 days
- Feedback: no MVP retention until approved
- Result values: not persisted by default

## 12. MCP read-only boundary

MCP setup must be separate from runtime:

| Concern | MCP developer connection | FastAPI runtime |
| --- | --- | --- |
| Credential | Developer-scoped | Server secret |
| Permission | Read-only inspection | Restricted SELECT/runtime writes |
| Migrations | Review only initially | Migration owner externally |
| App role | None | Dedicated runtime role |
| RLS bypass | No | No |
| Browser | No | API only |
