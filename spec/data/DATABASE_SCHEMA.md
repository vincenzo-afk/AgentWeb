# Database Schema

The runtime keeps all its records in one SQLite file (`--data`, default `agentweb.sqlite3`). The modules create their tables at startup; the `CREATE TABLE` statements in `src/agentweb/` are the authority for types and constraints.

## SQLite tables

```text
auth.py             organizations(id, name, created_at)
                    api_keys(id, org_id, scope, prefix, hashed_secret, created_at, revoked_at)
                    audit_events(id, org_id, actor, action, target, timestamp, metadata)
memory.py           snapshots(id, org_id, target, content_hash, content, captured_at, structured_data_json)
                    monitors(id, org_id, task, status, frequency, target_url, webhook_url, last_checked_at,
                             last_change_at, last_event, last_error, last_delivery_id, last_delivery_status,
                             last_delivery_attempts, last_delivery_error, change_policy_json, last_content_hash)
                    scheduler_jobs(id, org_id, job_type, monitor_id, priority, status, run_at, lease_until,
                                   lease_token, attempts, max_attempts, last_error, created_at, updated_at, payload_json)
                    webhook_deliveries(job_id, org_id, monitor_id, url, payload_json, status, attempts, max_attempts,
                                       last_status_code, last_error, created_at, updated_at, delivered_at)
                    webhook_delivery_attempts(id, job_id, org_id, attempt, delivered, status_code, error, attempted_at)
                    idempotency_records(org_id, idempotency_key, request_hash, status, response_status,
                                        response_body, created_at, expires_at)
                    usage_records(org_id, period, mode, count, cost)
                    crawl_runs(id, org_id, start_url, max_pages, depth, url_pattern, status, pages_crawled,
                               truncated, created_at, completed_at)
                    crawl_pages(id, crawl_id, org_id, url, status, extracted, depth, error, content_hash,
                                content_type, title, parse_warnings_json)
trace.py            execution_traces(execution_id, org_id, created_at, status, spans)
metrics.py          metric_points(org_id, metric_key, kind, counter, sample_count, sample_sum, gauge_value, updated_at)
graph.py            graph_entities(...), graph_relations(...)      see ER_DIAGRAM.md
vector_store.py     vectors(namespace, item_id, vector_json, metadata_json)
learning.py         learning_outcomes(id, org_id, strategy, mode, execution_id, success, evidence_score,
                                      latency_ms, created_at)
workflows.py        workflows(id, org_id, name, monitor_id, event, task_template, mode, status, created_at, updated_at)
                    workflow_runs(id, workflow_id, org_id, monitor_id, event, status, execution_id, error,
                                  created_at, completed_at)
credentials.py      browser_credentials(id, org_id, label, username, encrypted_secret, created_at, revoked_at)
browser_sessions.py browser_session_states(id, org_id, label, origin, encrypted_state, created_at,
                                           last_used_at, revoked_at)
```

`api_keys.scope` is a JSON list. `usage_records.cost` is a fixed estimate per run (`flash` 0.01, `focus` 0.05, `dive` 0.20, monitor check 0.01), not a bill.

## PostgreSQL

`src/agentweb/rdbms.py` defines the relational tables for PostgreSQL: `schema_migrations`, `organizations`, `api_keys`, `runs`, `monitors`, `scheduler_jobs`, `webhook_deliveries`, `webhook_delivery_attempts`, `audit_events`, `usage_records`, `queue_rate_limits`, and `metric_points`. They serve two purposes:

- `agentweb migrate-export` and `agentweb migrate-import` copy relational data from SQLite.
- With `AGENTWEB_DISTRIBUTED_QUEUE=1`, jobs, worker rate limits, and metrics are used from PostgreSQL.

Everything else is still read from and written to SQLite, also in production. No code writes `runs`: a finished run is recorded as an execution trace, a usage count, and a learning outcome. Running all records on PostgreSQL is a target, not implemented.

## Related

See [STORAGE_SPEC.md](STORAGE_SPEC.md), [ER_DIAGRAM.md](ER_DIAGRAM.md) (for the graph's entity model), [OBJECT_MODEL.md](OBJECT_MODEL.md), and [INDEXING.md](INDEXING.md).
