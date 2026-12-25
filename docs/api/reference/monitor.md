# `POST /observe`

Creates a recurring monitor. The worker (`agentweb --worker`, with the same `--data` file as the server) periodically fetches a target, parses the response, stores an immutable tenant-scoped snapshot, and evaluates an optional deterministic change policy. Changes can be delivered through an explicitly configured webhook or observed by polling monitor status.

## Request

```json
{
  "task": "Track the price at https://example.com/product/123",
  "webhook_url": "https://myapp.example.com/webhooks/agentweb",
  "frequency": "hourly",
  "change_policy": {
    "kind": "structured_field",
    "field_path": "tables.0.1.1",
    "expected_type": "price",
    "absolute_delta": 5,
    "relative_delta_percent": 10,
    "ignore_whitespace": true
  }
}
```

| Field | Type | Required | Description |
|---|---|---:|---|
| `task` | string | yes | What to watch and what counts as a meaningful change. The first URL in the task is fetched. A task without a URL is accepted, but every check then ends in `check_failed`. |
| `webhook_url` | string | no | Delivery target for change alerts; see [webhooks.md](../webhooks.md). |
| `frequency` | string | no | `minutely`, `hourly` (default), or `daily`. |
| `change_policy` | object | no | Optional deterministic policy using the fields below. |
| `idempotency_key` | string | no | See [idempotency.md](../idempotency.md). |

The response is the new monitor with status `200`. `GET /observe` lists all monitors with [pagination](../pagination.md) and without checking them.

## Change policies

The policy kinds are `full_content`, `price`, `availability`, and `structured_field`. Without a `kind`, words in the task decide: price words such as "price" or "cost" select `price`, stock words select `availability`, and anything else selects `full_content`. The first check only stores a snapshot and never reports a change. A structured policy adds field-level comparison over the parser projection:

```json
{
  "kind": "structured_field",
  "field_path": "data.price",
  "expected_type": "price",
  "absolute_delta": 5
}
```

`field_path` is a bounded dotted object/list path, not arbitrary JSONPath. It may traverse the fixed projection roots `title`, `text`, `links`, `tables`, `entities`, and `data`; object segments use names such as `data.price`, while list segments use decimal indexes such as `tables.0.1.1`. The path grammar accepts identifiers with letters, digits, underscores, and hyphens, plus numeric list indexes. Out-of-range indexes and absent object keys are treated as missing fields.

| Policy field | Type | Applies to | Behavior |
|---|---|---|---|
| `kind` | string | all policies | `structured_field` enables parsed field comparison. |
| `field_path` | string | `structured_field` | Required bounded dotted path into the parsed projection. |
| `expected_type` | string | `structured_field` | `string`, `entity`, `price`, or `date`; defaults to `string`. |
| `absolute_delta` | number, ≥ 0 | price policies | Reports a change when the absolute numeric delta is at least this value. |
| `relative_delta_percent` | number, 0–10000 | price policies | Reports a change when the relative delta is at least this percentage. If both deltas are set, one is enough. |
| `required_state` | string | `availability` | Supported states are `in stock`, `out of stock`, `available`, `unavailable`, and `sold out`; it is not valid for structured fields. |
| `ignore_whitespace` | boolean | content/string policies | Collapses runs of whitespace and trims string values before comparison. |

Structured `price` values use the locale-aware deterministic normalizer and compare numeric values when parsing succeeds. `date` values are canonicalized to an ISO date when recognized, and `entity` values use normalized whitespace and case-insensitive comparison behavior from the normalizer. Unparseable values remain raw and are compared deterministically. Numeric thresholds are accepted only with `expected_type: "price"`; a threshold of zero still requires a non-zero delta. If the field is absent in both snapshots, the result is `no_change`. A missing-to-present or present-to-missing transition is a meaningful `change_detected` event.

The parsed projection is stored with the immutable snapshot for monitor comparison. The existing snapshot list and diff response continue to expose their established content/hash fields; structured projection data is an internal comparison input and is not an unrestricted API data-export surface.

## `GET /observe/{id}`

Checks the page now and returns the monitor. The check stores a snapshot, counts as usage, and can trigger a webhook or workflow; it waits until the page has been read. Use `GET /observe` to read the stored state without a new check.

When a change webhook is configured, delivery is queued as a tenant-owned `webhook_delivery` job. Polling exposes the latest delivery state without exposing the signing secret. States include `pending`, `retrying`, `rate_limited`, `delivered`, `dead_letter`, and `blocked`.

```json
{
  "id": "mon_6449ec7fc1684e65",
  "org_id": "env",
  "task": "Track the price at https://example.com/product/123",
  "status": "active",
  "frequency": "hourly",
  "target_url": "https://example.com/product/123",
  "webhook_url": "https://myapp.example.com/webhooks/agentweb",
  "change_policy": {
    "kind": "structured_field",
    "field_path": "data.price",
    "expected_type": "price"
  },
  "last_checked_at": "2026-07-31T12:00:00Z",
  "last_change_at": "2026-07-29T08:00:00Z",
  "last_event": "no_change",
  "last_delivery_id": "job_5d0c9a7be2f14836",
  "last_delivery_status": "delivered",
  "last_delivery_attempts": 1
}
```

`last_event` is `change_detected`, `no_change`, or `check_failed`. A page that cannot be fetched or is not allowed records `check_failed` with the reason in `last_error`; it is never treated as `no_change`. Fields without a value are left out here and are `null` in the list. The response does not say what changed: compare the snapshots with [`/memory/{target}/diff`](memory.md).

Each monitor compares the page with the version that this monitor saw last. The first check only records the page.

## `DELETE /observe/{id}`

Deletes the monitor together with its waiting checks and webhook deliveries. Stored snapshots are kept. The response is `204`; the monitor then returns `404`.

See [core/monitoring.md](../../core/monitoring.md) and [guides/building-monitors.md](../../guides/building-monitors.md).
