# Auditing

## Distinct from Tracing
[Tracing](TRACING.md) records what a *run* did (search/browse/extract/synthesize). Auditing records security/administration-relevant *account-level* actions: key creation/revocation, data-deletion requests, and changes to stored browser credentials and sessions.

## Audit log schema
```
AuditEvent { id, org_id, actor, action, target, timestamp, metadata }
```

Recorded actions: `api_key.created`, `api_key.revoked`, `data.deletion_requested`, `browser_credential.created`, `browser_credential.revoked`, `browser_session_state.created`, `browser_session_state.updated`, `browser_session_state.revoked`.

Configuration comes from environment variables and is not recorded. Neither are failed sign-ins.

`actor` is the short ID of the key. For a key from the environment it is `env_` and a part of the key's hash.

## Retention
Audit logs are retained longer than standard operational logs, aligned with compliance-relevant retention needs (see [../security/COMPLIANCE.md](../security/COMPLIANCE.md)) and [data retention](../../docs/operations/data-retention.md). The local-first default is 730 days; operators can set an explicit window with `agentweb gc --audit-days N`, optionally limited to one organization with `--org`. Cleanup reports the exact number of deleted events and does not mutate newer records.

## Access
Audit logs are readable by organization admins via `/admin` endpoints ([../api/AUTHORIZATION.md](../api/AUTHORIZATION.md) `admin:*` scope) but are not themselves mutable by any API caller. `GET /admin/audit` supports exact `action`, `actor`, and `target` filters plus inclusive `since`/`until` UTC time bounds before opaque-cursor pagination; cross-organization rows are never returned. Local SQLite and the PostgreSQL relational schema maintain organization/time, action, actor, and target indexes, and the API fetches only one bounded page plus a look-ahead row instead of materializing the complete organization audit history.
