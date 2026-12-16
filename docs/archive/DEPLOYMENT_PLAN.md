# QueryPilot Deployment Plan

Status: proposed; no deployment or remote provisioning is active.

## 1. Deployment scope

Initial demonstration deployment is a single FastAPI process and browser, with Supabase PostgreSQL as
persistent storage.

This plan intentionally excludes Kubernetes, microservices, complex auth, forecasting, and paid
infrastructure.

For Vercel, `pyproject.toml` explicitly sets `tool.vercel.entrypoint` to
`sqlsense.api.main:app`. This points its Python runtime at the FastAPI application in the nested
package instead of relying on default root-level entrypoint discovery.

## 2. Environment layers

### Local development

- SQLite by default
- Optional Supabase PostgreSQL read-only/runtime connection
- Groq or fixture mode
- VS Code

### Demo deployment

- FastAPI backend
- Static frontend from the existing FastAPI app
- Supabase PostgreSQL
- Synthetic organization
- Groq API

### Future production-like environment

Not part of this MVP. It would require authentication, monitoring, migrations, secret rotation,
backup and disaster recovery, per-user authorization, and formal cost controls.

## 3. Supabase setup sequence

1. Create or select an approved project.
2. Create migration owner and runtime roles.
3. Store migration SQL in source control.
4. Review migration and RLS diff.
5. Apply migration in the approved project.
6. Insert versioned synthetic data.
7. Verify read-only runtime role and RLS.
8. Run the SQLite and Supabase evaluation fixture suites.
9. Configure Groq only after database verification.

These steps require explicit user approval.

## 4. Supabase MCP sequence

Before MCP setup:

- Approve the database design.
- Create or select the target project.
- Approve read-only developer access.
- Record the project identifier outside source control.
- Confirm no service-role credential will be shared with MCP.

MCP setup itself is an interactive developer configuration step and is not performed by this design phase.

## 5. Runtime environment variables

Required or optional placeholders:

```text
DATABASE_URL=postgresql://sqlsense-runtime:...@host:5432/postgres
SQLSENSE_DATABASE_SSLMODE=require
SQLSENSE_DATABASE_TIMEOUT_MS=5000
SQLSENSE_STATEMENT_TIMEOUT_MS=5000
SQLSENSE_MAX_ROWS=200
SQLSENSE_DEMO_ORGANIZATION_ID=<approved-uuid>
LLM_PROVIDER=groq
LLM_MODEL=llama-3.3-70b-versatile
LLM_TIMEOUT_SECONDS=20
GROQ_API_KEY=<secret>
SQLSENSE_TEST_MODE=0
```

Do not commit real values or secrets.

## 6. Deployment checks

- `GET /healthz` should remain process-level or be explicitly upgraded to dependency-aware health.
- Check PostgreSQL connection.
- Check read-only role and RLS.
- Check allowed schema discovery.
- Check Groq configuration separately.
- Run a synthetic fixture query.
- Run an unsafe SQL rejection test.
- Run ambiguity and unsupported tests.
- Verify browser errors do not expose internal text.

## 7. Operational logging

Log:

- Request ID
- Duration
- Validation outcome
- Execution outcome
- Row count
- Corrections
- Provider name/model
- Retry count

Do not log:

- API keys
- Database passwords
- Raw provider authorization data
- Sensitive result rows
- Unnecessary question text when retention is not approved

## 8. Backup and migration

- Supabase/PostgreSQL backups follow project configuration.
- Synthetic data is reproducible from migrations or seed scripts.
- Store schema migrations in source control.
- Never recreate or reset the remote database automatically.
- Test migration and rollback procedures on a disposable environment.

## 9. Known limitations

- No authentication or multi-tenancy.
- No formal user authorization.
- No production SLA.
- No high-availability deployment.
- No measured business ROI.
- No live model accuracy claim until benchmarked.
