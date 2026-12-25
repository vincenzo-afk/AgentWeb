# Indexing

## SQLite indexes

| Table | Index columns |
|---|---|
| `snapshots` | `(org_id, target, captured_at)`; unique `(org_id, target, content_hash)` |
| `monitors` | `(org_id, status)` |
| `scheduler_jobs` | `(org_id, status, run_at, priority)`; unique `(job_type, org_id, monitor_id)` |
| `webhook_deliveries` | `(org_id, status, updated_at)` |
| `webhook_delivery_attempts` | `(job_id, attempted_at)` |
| `idempotency_records` | `(expires_at)` |
| `usage_records` | `(org_id, period)` |
| `crawl_runs` | `(org_id, created_at)` |
| `crawl_pages` | `(org_id, crawl_id, id)` |
| `api_keys` | `(org_id, revoked_at)` |
| `audit_events` | organization and time, alone and with action, actor, or target |
| `execution_traces` | `(org_id, created_at)` |
| `metric_points` | `(org_id, updated_at)` |
| `learning_outcomes` | `(org_id, strategy, mode, created_at)` |
| `workflows` | `(org_id, monitor_id, event, status)` |
| `workflow_runs` | `(org_id, created_at)` |
| `browser_credentials` | `(org_id, revoked_at)` |
| `browser_session_states` | `(org_id, revoked_at, created_at)` |
| `graph_entities` | `(org_id, entity_type, name_normalized)` |
| `graph_relations` | `(org_id, from_id, relation)`, `(org_id, to_id, relation)` |

The PostgreSQL schema in `src/agentweb/rdbms.py` adds its own indexes for the tables it holds, including `runs(org_id, created_at)`.

## Limits to know

- A graph query loads all relations of the organization and filters them in Python, so the relation indexes help writes more than reads. This is fine for small graphs only.
- Snapshots are looked up by target. Identical content of two targets is stored twice; there is no lookup by hash across targets.

## Vector index

See [VECTOR_STORE.md](VECTOR_STORE.md). Vectors have no similarity index; the search compares every vector of a namespace, up to 1,000.
