# Authentication

AgentWeb uses bearer API keys. You run the server yourself, so you also create the keys.

```
Authorization: Bearer sk-live-...
```

## When a key is required

A new server has no key. It then accepts every request without authentication and stores the data under the organization `development`. The `/admin/*` routes are the exception: they always need an authenticated key and otherwise return `403`.

The server requires a key on every route except `/health` as soon as one of these is true:

- `AGENTWEB_API_KEY` or `AGENTWEB_API_KEYS` is set.
- A key was ever created through `POST /admin/keys`. This stays so after every key is revoked.

## Create the first key

Start the server with a key of your choice in `AGENTWEB_API_KEY`. It has every scope and belongs to the organization named in `AGENTWEB_API_KEY_ORG` (default `env`). Then use it to create keys with fewer scopes:

```bash
curl http://127.0.0.1:8000/v1/admin/keys \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scopes": ["search:read", "extract:read"]}'
```

The response contains the new key in `secret`. It starts with `sk-live-` and is shown only once.

`AGENTWEB_API_KEYS` sets several keys at once. It is a JSON object that maps each key to its scopes, or to `{"scopes": [...], "org_id": "..."}`. The server does not start when this value is malformed.

## Scopes

| Scope | Allows |
|---|---|
| `solve:execute` | `/solve`, `/plan`, `/execute` |
| `search:read` | `/search`, `/crawl` |
| `extract:read` | `/extract` |
| `browser:execute` | `/browser/sessions` |
| `observe:manage` | `/observe` |
| `memory:read` | `/memory`, `/report` |
| `graph:read`, `graph:write` | Reading the graph; adding entities and relations |
| `workflow:manage` | `/workflows` |
| `learning:read`, `learning:write` | Reading summaries; recording outcomes |
| `admin:*` | Every route, including `/admin` |

A key belongs to one organization and reaches only that organization's data. Created keys are stored as PBKDF2-derived hashes and are never returned again. See [reference/admin.md](reference/admin.md).

## Rotation

Rotate keys periodically and immediately after any suspected exposure. An organization can have several active keys, so rotation needs no downtime. Revoking a created key takes effect immediately in the process that handles the request; other server processes can accept it for up to five more seconds. Keys set through environment variables change only when you change the variable and restart.

## Handling recommendations

Never embed keys in client-side code. See [security/secrets-management.md](../security/secrets-management.md) for production handling guidance.
