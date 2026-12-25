# Endpoints Overview

Base URL: `http://127.0.0.1:8000/v1`, the default address of a server you start with `agentweb`. There is no hosted API.

The last column shows whether the route accepts an [idempotency key](idempotency.md).

| Method | Path | Scope | Description | Idempotency |
|---|---|---|---|---|
| GET | `/health` | none | Check the server and its local stores; `503` when a check fails | no |
| POST | `/plan` | `solve:execute` | Create an expiring plan without executing it | no |
| POST | `/execute` | `solve:execute` | Execute a previously inspected plan | yes |
| POST | `/solve` | `solve:execute` | Run a one-shot grounded research task | yes |
| GET | `/observe` | `observe:manage` | List monitors | |
| POST | `/observe` | `observe:manage` | Create a recurring monitor | yes |
| GET | `/observe/{id}` | `observe:manage` | Check a monitor now and return its state | |
| DELETE | `/observe/{id}` | `observe:manage` | Delete a monitor | yes |
| POST | `/search` | `search:read` | Search the web or one kind of source | no |
| POST | `/crawl` | `search:read` | Crawl one site within limits | yes |
| GET | `/crawl` | `search:read` | List crawl runs | |
| GET | `/crawl/{crawl_id}` | `search:read` | Retrieve one crawl run and its page metadata | |
| POST | `/browser/sessions` | `browser:execute` | Render a page and run browser actions | no |
| POST | `/extract` | `extract:read` | Read a page or document | no |
| GET | `/memory/{target}` | `memory:read` | List stored snapshots of a URL | |
| GET | `/memory/{target}/diff` | `memory:read` | Compare two snapshots | |
| GET | `/graph/query` | `graph:read` | Query graph nodes and edges | |
| POST | `/graph/entities` | `graph:write` | Create or merge a graph entity | yes |
| POST | `/graph/relations` | `graph:write` | Create or corroborate a graph relation | yes |
| GET | `/workflows` | `workflow:manage` | List workflow definitions | |
| POST | `/workflows` | `workflow:manage` | Register a workflow for a monitor event | yes |
| POST | `/workflows/pause` | `workflow:manage` | Pause a workflow | yes |
| POST | `/workflows/resume` | `workflow:manage` | Resume a workflow | yes |
| GET | `/workflows/runs` | `workflow:manage` | List workflow runs | |
| GET | `/learning/summary` | `learning:read` | Read outcomes grouped by strategy and mode | |
| POST | `/learning/outcomes` | `learning:write` | Record evaluator feedback | yes |
| GET | `/report/{execution_id}` | `memory:read` | Retrieve an execution trace | |
| GET | `/report/{execution_id}/replay` | `memory:read` | Show a trace as ordered steps, without running it again | |
| GET | `/admin/keys` | `admin:*` | List redacted API keys | |
| POST | `/admin/keys` | `admin:*` | Create an API key | yes |
| DELETE | `/admin/keys/{id}` | `admin:*` | Revoke an API key | yes |
| GET | `/admin/browser-credentials` | `admin:*` | List browser credential metadata | |
| POST | `/admin/browser-credentials` | `admin:*` | Store an encrypted browser credential | yes |
| DELETE | `/admin/browser-credentials/{id}` | `admin:*` | Revoke a browser credential | yes |
| GET | `/admin/browser-session-states` | `admin:*` | List browser session-state metadata | |
| POST | `/admin/browser-session-states` | `admin:*` | Store encrypted browser storage state for one origin | yes |
| DELETE | `/admin/browser-session-states/{id}` | `admin:*` | Revoke browser session state | yes |
| GET | `/admin/audit` | `admin:*` | List security events, with filters | |
| GET | `/admin/usage` | `admin:*` | View monthly usage and a local cost estimate | |
| GET | `/admin/metrics` | `admin:*` | Read operational metrics | |
| DELETE | `/admin/data` | `admin:*` | Delete stored data of the organization | yes |

A key with `admin:*` may use every route. A server without any key accepts all routes except `/admin/*`; see [authentication.md](authentication.md).

Most list endpoints use the `cursor` and `limit` query parameters described in [pagination.md](pagination.md). Request and response fields are in [reference/](reference/search.md) and in [openapi.yaml](../../openapi/openapi.yaml).

Every route works only on the data of the key's organization. A comparison of snapshots is at `/memory/{target}/diff`; there is no separate `/diff` route.
