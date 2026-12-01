# ADR 0005: Discover schema from database metadata

- Status: Accepted
- Date: 2026-12-01

## Context

The previous implementation enumerated a fixed Chinook table list and hardcoded foreign-key relationships. That made the planner context inaccurate for unfamiliar databases.

## Decision

Discover tables, columns and foreign-key relationships from SQLite PRAGMA metadata or PostgreSQL information_schema metadata.

## Consequences

- The planner can receive schema context for databases beyond the demo schema.
- Metadata is fetched on each request, avoiding stale import-time snapshots.
- Metadata permissions and schema filtering still need deployment-specific policy.
- Large schemas may require caching, ranking and context-budget controls in a future iteration.
