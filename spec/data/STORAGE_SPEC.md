# Storage Spec

See [docs/core/storage.md](../../docs/core/storage.md) for the conceptual overview.

## Implemented

One SQLite file holds everything ([DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)):

| Store | Tables | Key | Notes |
|---|---|---|---|
| Snapshots | `snapshots` | organization, target, SHA-256 of the content | Text of pages, not raw HTML; supports diffing, see [MEMORY_SPEC](../module-specs/MEMORY_SPEC.md) |
| Graph | `graph_entities`, `graph_relations`, `vectors` | `ent_...`, `rel_...` | Paths of 1–3 steps |
| Execution traces | `execution_traces` | `execution_id` | One row per run |
| Relational records | keys, monitors, jobs, usage, crawls, workflows, and others | per table | |
| Caches | none | — | In process memory, see [CACHE_SPEC.md](CACHE_SPEC.md) |

PostgreSQL is optional and holds only jobs, worker rate limits, and metrics at runtime.

## Consistency

A snapshot is never changed after it was written; new content creates a new row. Unchanged content is not stored a second time, and its `captured_at` stays the first time it was seen. Content that returns after a change replaces its older record.

## Target, not implemented

Separate stores for scale: a content-addressed blob store for snapshots, a graph database, an append-only log store for traces, and all relational records in a replicated RDBMS.
