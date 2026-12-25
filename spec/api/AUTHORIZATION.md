# Authorization

## Model
Scope-based access control per API key. Scopes gate access to endpoint categories, not individual records.

## Scopes

| Scope | Grants |
|---|---|
| `search:read` | `POST /search`, `POST /crawl`, `GET /crawl`, `GET /crawl/{id}` |
| `extract:read` | `POST /extract` |
| `browser:execute` | `POST /browser/sessions` |
| `solve:execute` | `POST /solve`, `POST /plan`, `POST /execute` |
| `observe:manage` | `/observe` create, list, check, delete |
| `memory:read` | `GET /memory/*`, `GET /report/*` |
| `graph:read` | `GET /graph/query` |
| `graph:write` | `POST /graph/entities`, `POST /graph/relations` |
| `workflow:manage` | `/workflows*` |
| `learning:read` | `GET /learning/summary` |
| `learning:write` | `POST /learning/outcomes` |
| `admin:*` | `/admin/*`, and every other scope |

## Enforcement
Every request's key scopes are checked against the required scope for the called endpoint before any orchestration begins; a missing scope returns `403 permission_error` per [ERROR_CODES.md](ERROR_CODES.md) without partial execution. Admin endpoints also require an authenticated key, even when the server runs without configured keys. The MCP server does not check scopes; see [AUTHENTICATION.md](AUTHENTICATION.md).

## Least privilege guidance
See [docs/security/secrets-management.md](../../docs/security/secrets-management.md) for recommended scoping per use case (e.g., a CI key should have `search:read` only, never `admin:*`).
