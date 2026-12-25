# Admin

Key, browser credential, audit, usage, and data endpoints. They require a key with the scope `admin:*`, even on a server that otherwise runs without keys. See [authentication.md](../authentication.md) for how to create the first key.

## `GET /admin/keys`

Lists API keys for the authenticated organization, including scope, prefix, creation date, and revocation state. It never returns full secret values.

## `POST /admin/keys`

```json
{ "scopes": ["search:read", "extract:read"] }
```

Creates an API key for the same organization. `scopes` needs at least one of `search:read`, `extract:read`, `browser:execute`, `solve:execute`, `observe:manage`, `memory:read`, `graph:read`, `graph:write`, `workflow:manage`, `learning:read`, `learning:write`, and `admin:*`; `admin:*` includes all others. The plaintext `sk-live-...` secret is returned only in the first creation response, not when an idempotency key repeats the request; SQLite stores a PBKDF2-derived hash and prefix instead.

## `DELETE /admin/keys/{id}`

Revokes a key only when it belongs to the authenticated organization. Revocation also clears the short-lived authorization cache.

## Browser credentials and session states

| Route | Body or result |
|---|---|
| `POST /admin/browser-credentials` | `label` (up to 100 characters), `username` (320), and `secret` (10,000) |
| `GET /admin/browser-credentials` | `id`, `label`, `username`, `created_at`, and `revoked_at`; never the secret |
| `DELETE /admin/browser-credentials/{id}` | `204` |
| `POST /admin/browser-session-states` | `label`, `origin`, and `state` with `cookies` and `origins` |
| `GET /admin/browser-session-states` | `id`, `label`, `origin`, `created_at`, `last_used_at`, and `revoked_at`; never the state |
| `DELETE /admin/browser-session-states/{id}` | `204` |

Both need the `browser` extra and an encryption key in `AGENTWEB_BROWSER_CREDENTIAL_KEY`; without them, creating one returns `503`. See [browser.md](browser.md) for their use.

## `GET /admin/audit`

Returns immutable organization-scoped security events such as `api_key.created` and `api_key.revoked`. Secrets are never included in event metadata. Optional exact-match filters are available for `action`, `actor`, and `target`; `since` and `until` apply inclusive Unix timestamps or ISO-8601 UTC timestamps. Filters are applied before bounded opaque-cursor pagination, and the server reads only the requested page plus one look-ahead row from the indexed audit table, so the returned cursor must be reused with the same filter set.

For example, `GET /admin/audit?action=api_key.created&since=2026-01-01T00:00:00Z&limit=25` returns matching events only. Invalid timestamps, reversed ranges, empty filters, and filters longer than 200 characters return `400`.

## `GET /admin/usage`

Returns the usage of one month. `period` has the form `YYYY-MM`; without it, the current UTC month is used. One request is counted for each completed solve and one check for each monitor check. `estimated_cost` multiplies these counts by fixed values in the code (flash 0.01, focus 0.05, dive 0.20, monitor check 0.01). It is not a bill and says nothing about what search providers charge you. Solves in `monitor` mode are counted under `monitor_checks`.

```json
{
  "period": "2026-07",
  "requests_by_mode": { "flash": 1200, "focus": 340, "dive": 58, "monitor_checks": 5400 },
  "estimated_cost": 94.60
}
```

## `GET /admin/metrics`

Returns `counters`, `observations`, `gauges`, and `captured_at` for the organization. Names carry their labels, for example `request_count{endpoint=/solve,org_id=env}`. Observations have a `count` and a `sum`; gauges include `queue_*` values for waiting jobs.

## `DELETE /admin/data`

Deletes stored data of the organization at once and returns how many items of each kind were removed.

```json
{ "kind": "snapshots", "target": "https://example.com/product/123" }
```

| Field | Description |
|---|---|
| `kind` | `snapshots` (default), `traces`, `crawls`, `session_states`, `graph`, `vectors`, `learning`, `workflows`, or `all` |
| `target` | Delete only the snapshots of this URL |
| `execution_id` | Delete only this trace |

An empty body deletes all snapshots. With `kind: "all"`, `target` and `execution_id` still limit only snapshots and traces; everything else is deleted. API keys, browser credentials, monitors, audit events, and usage records are kept.

## Lists and retention

List responses include `data`, `next_cursor`, and `has_more`; pass the returned cursor unchanged to request the next page. Local maintenance retains snapshots and crawl history for 90 days by default, traces and metrics for 30 days, and audit events for 730 days. Run `agentweb gc --crawl-days N --audit-days N` for immediate cleanup, or add `--schedule --run-at UNIX_TIMESTAMP` to enqueue one bounded `retention_gc` job for the supervised worker; `--org` limits cleanup to one organization. The optional PostgreSQL coordinator owns retention-job leases in distributed mode, while encrypted browser credentials and session states require explicit revocation or deletion. See [operations/cost-controls.md](../../operations/cost-controls.md) for managing spend, and [security/secrets-management.md](../../security/secrets-management.md) for key handling guidance.
