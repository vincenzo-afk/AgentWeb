# Data Retention

**AgentWeb deletes nothing by itself.** Data is removed when you run the cleanup, so plan it, for example once a day.

```bash
agentweb gc --data agentweb.sqlite3                    # clean up now
agentweb gc --data agentweb.sqlite3 --schedule         # let the worker do it once
agentweb gc --data agentweb.sqlite3 --snapshot-days 30 # another period
```

`--org` limits it to one organization, and `--run-at` sets a Unix time for a scheduled cleanup. A scheduled cleanup runs once; schedule it again for the next one.

## What the cleanup deletes

| Data | Default | Option |
|---|---|---|
| Page snapshots | 90 days | `--snapshot-days` |
| Crawl runs and their pages | 90 days | `--crawl-days` |
| Execution traces | 30 days | `--trace-days` |
| Metrics | 30 days without an update | `--metric-days` |
| Audit events | 730 days | `--audit-days` |

The age of a snapshot counts from the first time that text was seen; see [Memory](../core/memory.md).

## What stays

- **Idempotency records** expire after 24 hours and are deleted when the next idempotency key is used.
- **Monitors** stay until you delete them; their webhook deliveries are deleted with them.
- **Graph, vectors, learning outcomes, and workflows** stay until you delete them.
- **Usage counts, API key records, and finished jobs** stay. There is no route that deletes usage counts.
- **Browser credentials and session states** stay until revoked. Revoking keeps the encrypted record.

## Delete an organization's data

`DELETE /v1/admin/data` needs a key with the `admin:*` scope:

```bash
curl -s -X DELETE http://127.0.0.1:8000/v1/admin/data \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"kind": "all"}'
```

`kind` is `snapshots` (the default), `traces`, `crawls`, `session_states`, `graph`, `vectors`, `learning`, `workflows`, or `all`. With `target` you delete the snapshots of one page, with `execution_id` one trace.

`all` does not include monitors, browser credentials, API keys, audit events, usage counts, or metrics. To remove everything of a single-user installation, stop AgentWeb and delete the database file.

Your backups keep deleted data until you delete them too. See [disaster-recovery.md](disaster-recovery.md) and [security/data-privacy.md](../security/data-privacy.md).
