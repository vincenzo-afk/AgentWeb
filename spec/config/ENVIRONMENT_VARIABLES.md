# Environment Variables

Everything the code reads. Nothing is required for local development (`AGENTWEB_ENV=development`, the default).

## Server and data

| Variable | Required | Default | Description |
|---|---|---|---|
| `AGENTWEB_ENV` | No | `development` | `development`, `staging`, or `production`. The last two need a PostgreSQL `DATABASE_URL` and a secret provider other than `env` |
| `AGENTWEB_DATA_PATH` | No | `agentweb.sqlite3` | Database path for a key store created in Python code without a path. The commands use `--data` instead; `render.yaml` passes this variable to `--data` |
| `AGENTWEB_ALLOWED_ORIGINS` | No | empty | Comma-separated origins allowed by CORS. When empty, `*` is sent only while no API key exists |
| `AGENTWEB_API_KEY_ORG` | No | `env` | Organization of keys that come from the environment and do not name one |
| `AGENTWEB_DB_POOL_SIZE` | No | `4` | PostgreSQL connections, 1–32 |
| `AGENTWEB_DISTRIBUTED_QUEUE` | No | off | `1`, `true`, or `yes` coordinates scheduler leases, worker rate limits, and metrics through PostgreSQL; requires a PostgreSQL `DATABASE_URL` |
| `AGENTWEB_MEMORY_REUSE_ENABLED` | No | on | `0`, `false`, or `off` always fetches pages again |
| `AGENTWEB_QUIET` | No | off | `1` turns off the HTTP access log |
| `LOG_LEVEL` | No | `info` | `debug`, `info`, `warn`, or `error`; any other value stops the server at startup. See [../observability/LOGGING.md](../observability/LOGGING.md) |

## Fetching and crawling

| Variable | Required | Default | Description |
|---|---|---|---|
| `AGENTWEB_ALLOW_PRIVATE_TARGETS` | No | off | `1` permits loopback, private, and link-local addresses. Use it only for local tests |
| `AGENTWEB_BLOCKED_DOMAINS` | No | empty | Comma-separated domains that are never fetched, subdomains included |
| `AGENTWEB_CRAWL_MIN_INTERVAL_SECONDS` | No | `0.1` | Minimum delay between crawler requests to the same host |
| `AGENTWEB_ARCHIVE_FALLBACK` | No | on | `0` turns off reading an Internet Archive copy when a page is gone or its server fails |

## Search

| Variable | Required | Default | Description |
|---|---|---|---|
| `AGENTWEB_SEARCH_PROVIDER` | No | `duckduckgo` | `json` puts your own endpoint first. The default value is an old name and means the normal provider chain; DuckDuckGo pages are not scraped |
| `AGENTWEB_SEARCH_ENDPOINT` | With `json` | none | HTTP(S) address of the JSON endpoint |
| `AGENTWEB_SEARCH_TIMEOUT_SECONDS` | No | `10` | Timeout of the JSON endpoint, 1–30 |
| `AGENTWEB_SEARXNG_URL` | No | none | Address of your SearXNG server with the `json` format enabled |
| `AGENTWEB_KEYLESS_SEARCH` | No | on | `0` turns off the shared keyless Tavily search |
| `STACKEXCHANGE_API_KEY` | No | none | Raises the Stack Exchange quota; read directly from the environment |

## Browser

| Variable | Required | Default | Description |
|---|---|---|---|
| `AGENTWEB_OBSCURA` | No | on | `0` turns off Obscura |
| `AGENTWEB_OBSCURA_PATH` | No | none | Path of an Obscura executable to use instead of the installed one |
| `AGENTWEB_OBSCURA_AUTOINSTALL` | No | on only when `RENDER=true` | `1` lets the MCP HTTP server install Obscura in the background |
| `RENDER` | No | set by Render | `true` turns the background installation on |
| `AGENTWEB_CHROMIUM_PATH` | No | found automatically | Chromium executable for Playwright |
| `AGENTWEB_BROWSER_WORKERS` | No | `2` | Concurrent browser sessions in one process, 1–16 |
| `AGENTWEB_BROWSER_PROCESS_WORKERS` | No | `1` | Worker processes for Chromium, 0–8; `0` runs it in the server process |

## Optional query suggestions by a model

Used only in later research rounds, and only when the first three are set. They are read directly from the environment.

| Variable | Required | Default | Description |
|---|---|---|---|
| `AGENTWEB_REASONING_ENDPOINT` | No | none | Base address of an API with `/chat/completions` |
| `AGENTWEB_REASONING_API_KEY` | No | none | Its key |
| `AGENTWEB_REASONING_MODEL` | No | none | Model name |
| `AGENTWEB_REASONING_TIMEOUT_SECONDS` | No | `12` | 2–30 |

## Secret provider

| Variable | Required | Default | Description |
|---|---|---|---|
| `AGENTWEB_SECRET_PROVIDER` | In staging and production | `env` in development | `env`, `command`, or `mapping`. `env` is refused outside development; `mapping` works only from Python code |
| `AGENTWEB_SECRET_COMMAND` | With `command` | none | Program that is called with the secret's name and prints its value; 5-second limit |
| `AGENTWEB_SECRET_TTL_SECONDS` | No | `30` | How long a value is cached, 0–300 |

## Platform secrets

These names are resolved through the secret provider. With the `env` provider they are ordinary environment variables.

| Secret | Required | Description |
|---|---|---|
| `DATABASE_URL` | In staging and production | `postgresql://...`. In development it can be left out |
| `AGENTWEB_API_KEY` | No | One API key with all scopes |
| `AGENTWEB_API_KEYS` | No | JSON object from key to scopes, or to `{"org_id": "...", "scopes": [...]}` |
| `WEBHOOK_SIGNING_KEY` | For webhooks | Signs webhook deliveries; `AGENTWEB_WEBHOOK_SIGNING_KEY` is read when it is missing |
| `AGENTWEB_BROWSER_CREDENTIAL_KEY` | For stored browser credentials and sessions | Fernet key that encrypts them |
| `AGENTWEB_SEARCH_API_KEY` | No | Bearer token for the JSON search endpoint |
| `BRAVE_SEARCH_API_KEY`, `TAVILY_API_KEY`, `EXA_API_KEY`, `TINYFISH_API_KEY` | No | Keys of the search providers |
| `YOUTUBE_API_KEY` | No | YouTube Data API for video search |

`SNAPSHOT_STORE_URL` and `GRAPH_STORE_URL` appeared in earlier versions of this page. No code reads them: snapshots and the graph are stored in SQLite.

## Distributed queue

When `AGENTWEB_DISTRIBUTED_QUEUE` is enabled, every API/worker instance must use the same PostgreSQL `DATABASE_URL`; PostgreSQL performs atomic `SKIP LOCKED` job claims and stores organization-scoped token buckets. Local SQLite remains the default when the switch is absent. Stale workers cannot acknowledge or fail a reclaimed job because every lease carries an ownership token. Monitors, snapshots, and all other records stay in SQLite in every environment, so instances must also share the database file.

Secrets must never be committed — see [../../docs/security/secrets-management.md](../../docs/security/secrets-management.md).
