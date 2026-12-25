# Secrets Management

## API keys

- Store keys in environment variables or a secrets manager — never in source control or client-side code.
- Set the first key as `AGENTWEB_API_KEY` before others can reach the server. It has all scopes. Without any key the HTTP API accepts everyone, except on the `/admin` routes. Once a key was created with `POST /v1/admin/keys`, the API always asks for one, even after you revoke the last key. A mistake in `AGENTWEB_API_KEYS` stops the server at startup.
- Use scoped keys (see [api/authentication.md](../api/authentication.md)) so a compromised key has limited blast radius.
- Keys created with `POST /v1/admin/keys` are stored as salted PBKDF2 hashes in the SQLite file. The key is shown once, when it is created, and is not written to traces or logs. With an idempotency key, the stored response leaves the key out, so a repeated request does not show it again.
- Rotate keys periodically and immediately after any suspected exposure; several keys can be active at once, so you can create the new one before you revoke the old one. A revoked key can work for up to 5 more seconds in other processes. Keys set in the environment change only with a restart.
- These keys protect the HTTP API only. **The MCP server over `streamable-http` checks no key.** Protect it with a proxy or keep it local; see [index.md](index.md).

## Platform secret providers

In development, the `env` provider is available for local compatibility. In staging and production, `AGENTWEB_SECRET_PROVIDER=env` is rejected. Use the command provider: set `AGENTWEB_SECRET_PROVIDER=command` and `AGENTWEB_SECRET_COMMAND` to a program that can reach your secret store. (`mapping` works only when your own Python code passes in the values.) The program receives a validated secret name such as `DATABASE_URL` and returns only that value. Provider output is kept in an in-process cache for 30 seconds (`AGENTWEB_SECRET_TTL_SECONDS`, at most 300) and is never serialized or included in error messages. Staging and production also need a PostgreSQL `DATABASE_URL` for the HTTP server and the worker.

These names are read through the provider:

| Name | Purpose |
|---|---|
| `AGENTWEB_API_KEY`, `AGENTWEB_API_KEYS` | API keys; the second is a JSON object with scopes and organizations |
| `DATABASE_URL` | PostgreSQL address |
| `WEBHOOK_SIGNING_KEY` | Signs webhooks (`AGENTWEB_WEBHOOK_SIGNING_KEY` also works) |
| `AGENTWEB_BROWSER_CREDENTIAL_KEY` | Encrypts browser credentials and session states |
| `BRAVE_SEARCH_API_KEY`, `TAVILY_API_KEY`, `EXA_API_KEY`, `TINYFISH_API_KEY`, `YOUTUBE_API_KEY` | Optional search services |
| `AGENTWEB_SEARCH_API_KEY` | Key for your own JSON search service (`AGENTWEB_SEARCH_PROVIDER=json`) |

`AGENTWEB_REASONING_API_KEY` and `STACKEXCHANGE_API_KEY` are optional and always read from the environment. All other settings, such as `AGENTWEB_ENV`, are normal environment variables.

## Webhook signing secrets

- Treat the webhook signing secret with the same care as an API key.
- Verify the `X-AgentWeb-Signature` header on every incoming webhook before processing; see [api/webhooks.md](../api/webhooks.md).

## Credentials passed to browser workflows

If a [browser workflow](../guides/using-browser-workflows.md) needs to authenticate against a target site on your behalf, create a credential through `POST /admin/browser-credentials` and pass only its opaque `credential_id` to the browser session. The secret is encrypted at rest with `AGENTWEB_BROWSER_CREDENTIAL_KEY`, a Fernet key that you create with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. If you lose or change the key, stored credentials cannot be read. The user name is stored unencrypted; `GET /admin/browser-credentials` returns metadata only and `DELETE /admin/browser-credentials/{id}` revokes access. Do not type a password with a `type` action; use `fill_credential`, which keeps it out of responses, logs, and execution graphs. The MCP tools do not support credentials.
