# REST API

Default base URL of a server you run: `http://127.0.0.1:8000/v1`. There is no hosted API. Full endpoint table: [docs/api/endpoints.md](../../docs/api/endpoints.md).

## Requirements

- All endpoints answer in the same request, including `dive` research, which can take a few minutes. Only monitor checks, webhook deliveries, workflow runs, and scheduled cleanup run in the background, in the separate `agentweb --worker` process.
- [Idempotency keys](../../docs/api/idempotency.md) work on `POST /solve`, `/execute`, `/observe`, `/crawl`, `/graph/*`, `/workflows*`, `/learning/outcomes`, and `/admin/*`, and on `DELETE`. The other `POST` endpoints ignore them.
- These lists use cursor pagination ([docs/api/pagination.md](../../docs/api/pagination.md)), with `limit` 1–100 and default 50: `/observe`, `/crawl`, `/memory/{target}`, `/graph/query`, `/workflows`, `/admin/keys`, `/admin/audit`, `/admin/browser-credentials`, `/admin/browser-session-states`. `/learning/summary` and `/workflows/runs` take only `limit`.
- `GET /observe/{id}` runs a check of the monitor now; it is not a passive read. `GET /observe` lists monitors without checking them.
- Successful JSON object responses share additive response metadata in a reserved `_meta` object and the `X-AgentWeb-API-Version` header; endpoint-specific fields remain at their documented top-level locations. `204 No Content` responses remain bodyless. Error shape is consistent across all endpoints — see [RESPONSE_SCHEMA.md](RESPONSE_SCHEMA.md) and [ERROR_CODES.md](ERROR_CODES.md).
