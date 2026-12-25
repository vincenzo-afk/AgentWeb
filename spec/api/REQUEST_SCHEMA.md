# Request Schema

Request fields as `src/agentweb/api.py` reads them. See [schemas/](../../schemas/) for JSON Schema versions of some of them and [docs/api/requests.md](../../docs/api/requests.md) for the prose version. Bodies are JSON objects of at most 1,000,000 bytes. Unknown fields are ignored.

## Research

| Endpoint | Fields |
|---|---|
| `POST /solve` | `task` (required), `mode`, `skill`, `inputs`, `graph_query`, `output_format`, `include_all_evidence`, `max_chars`, `idempotency_key` |
| `POST /plan` | `task` (required), `mode`, `skill`, `inputs` |
| `POST /execute` | `plan_id` (required), `output_format`, `include_all_evidence`, `max_chars`, `idempotency_key` |

`/solve` answers in the same request; it does not take a `webhook_url`.

## Monitors and workflows

| Endpoint | Fields |
|---|---|
| `POST /observe` | `task` (required, with the URL to watch), `frequency` (`minutely`, `hourly`, `daily`; default `hourly`), `webhook_url`, `change_policy`, `idempotency_key` |
| `POST /workflows` | `name`, `monitor_id`, `task_template` (all required), `event`, `mode`, `idempotency_key` |
| `POST /workflows/pause`, `/workflows/resume` | `workflow_id` (required) |

`change_policy` is described in [../module-specs/MONITOR_SPEC.md](../module-specs/MONITOR_SPEC.md).

## Single steps

| Endpoint | Fields |
|---|---|
| `POST /search` | `query` (required), `limit` (default 10), `freshness` (`day`, `week`, `month`, `year`, `any`), `source`, `sites` |
| `POST /extract` | `url` (required), `schema`, `query`, `offset`, `max_chars`, `include_links` |
| `POST /crawl` | `start_url` (required), `max_pages` (default and maximum 50), `depth` (default 2, maximum 10), `url_pattern`, `idempotency_key` |
| `POST /browser/sessions` | `url` (required), `actions` (at most 20), `credential_id`, `session_state_id` |

`source` is one of `web`, `video`, `news`, `papers`, `code`, `discussion`, `documents`, `books`, `archive`. `sites` holds up to 5 domains and works with `web`, `documents`, `news`, and `discussion`. With either field, `limit` is at most 20 and the response also has `failures`.

## Validation rules

- `task` is required, 1–2000 characters.
- `mode`, if present, is `flash`, `focus`, `dive`, or `monitor`. Any other value returns `400 invalid_request` per [ERROR_CODES.md](ERROR_CODES.md).
- `output_format` is `text`, `comparison`, `timeline`, or `json`.
- `skill`, if present, must name a registered skill ([../module-specs/SKILLS_SPEC.md](../module-specs/SKILLS_SPEC.md)) or the request returns `400`.
- `max_chars` is an integer of at least 1,200; values above 40,000 are lowered to 40,000. Without it the full response is sent. With it, `include_all_evidence` defaults to `false`; otherwise to `true`.
- An idempotency key has at most 128 characters and can also be sent as the `Idempotency-Key` header. `/plan`, `/search`, `/extract`, and `/browser/sessions` ignore it.
