# Authentication

See [docs/api/authentication.md](../../docs/api/authentication.md) for usage.

## Contract

- Send `Authorization: Bearer <key>`. The HTTP API checks the key and its scope before it reads the request body.
- Keys come from two places: the platform secrets `AGENTWEB_API_KEY` (one key with all scopes) and `AGENTWEB_API_KEYS` (a JSON object, see [../config/ENVIRONMENT_VARIABLES.md](../config/ENVIRONMENT_VARIABLES.md)), or `POST /admin/keys`, which returns a new `sk-live-...` secret once. There are no test keys.
- Stored keys are kept as salted PBKDF2-SHA256 hashes (120,000 iterations) in `api_keys` ([../data/DATABASE_SCHEMA.md](../data/DATABASE_SCHEMA.md)).
- A successful lookup is cached for 5 seconds. Revoking a key clears the cache of that process; another process can accept the key for up to 5 seconds more.

## Without keys

If no key is configured and none was ever created, every request is accepted as the organization `development` with all scopes, except `/admin/*`, which always needs a real key. Revoking the last key does not open the server again. If `AGENTWEB_API_KEYS` is not valid, the server does not start. Configure a key before the server can be reached by others. `GET /health` never needs a key.

## MCP server

`agentweb-mcp` has no authentication. Over `streamable-http`, anyone who can reach the `/mcp` endpoint can use all its tools; everything belongs to the organization `development`. Keep it on `127.0.0.1` or put it behind a proxy that authenticates.

See [AUTHORIZATION.md](AUTHORIZATION.md) for what scopes control.
