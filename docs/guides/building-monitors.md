# Building Monitors

A deeper walkthrough of `POST /v1/observe`. Read [Your First Monitor](../getting-started/first-monitor.md) first: it shows how to create a monitor and run the worker.

The task must contain the address of the page to watch. Without one, every check ends in `check_failed`.

## Choosing a frequency

Match check frequency to how time-sensitive the target is:

| Frequency | Suitable use |
|---|---|
| `minutely` | Slot or availability tracking where timing matters, such as the [visa slot tracker](../../examples/visa-slot-tracker). |
| `hourly` | Price or stock tracking. |
| `daily` | Documentation, release notes, or policy page changes. |

The worker runs at most about 100 scheduled checks an hour for each organization, after an initial allowance of 100. Later checks are delayed.

## Defining “change that matters”

AgentWeb does not interpret conditions written in the task, such as “alert only below ₹40,000.” Use `change_policy` to say what counts:

| `kind` | A change counts when | Options |
|---|---|---|
| `full_content` | The page text differs. | `ignore_whitespace` |
| `price` | A price with the sign ₹, $, €, or £ differs, or the number of prices does. | `absolute_delta`, `relative_delta_percent` |
| `availability` | The availability words on the page differ. | `required_state`: alert only when `in stock`, `out of stock`, `available`, `unavailable`, or `sold out` newly appears |
| `structured_field` | One field of a table or JSON document differs. | See below |

If no price or availability word is found, `price` and `availability` compare the full text instead. Without a policy, words in the task choose the kind: “price”, “cost”, or “sale” mean `price`; “available”, “availability”, “stock”, or “sold out” mean `availability`; anything else means `full_content`. Thresholds apply in both directions, to rises as well as drops. For a rule such as “below ₹40,000”, check the price in your webhook receiver.

Several monitors can watch the same page, for example with different policies. Each one compares the page with the version that it saw last.

Snapshots and comparison are described in [core/memory.md](../core/memory.md).

For a parsed table or JSON response, use a structured-field policy when unrelated page changes should not trigger an alert:

```json
{
  "task": "Watch the first product price in the table on https://example.com/catalog",
  "frequency": "hourly",
  "change_policy": {
    "kind": "structured_field",
    "field_path": "tables.0.1.1",
    "expected_type": "price",
    "absolute_delta": 100,
    "relative_delta_percent": 5
  }
}
```

For JSON, the decoded document is under `data`, so a price property is addressed as `data.price`. Paths are intentionally bounded dotted paths over the parser projection, not arbitrary JSONPath expressions. Dictionary keys and numeric list indexes are supported; missing keys and out-of-range indexes are treated as missing. Missing on both checks is stable, while a missing-to-present or present-to-missing transition is meaningful.

The `expected_type` can be `string`, `entity`, `price`, or `date`. Prices and dates use deterministic locale-aware normalization, and strings can set `ignore_whitespace` to collapse spacing differences. Absolute and relative thresholds are valid only for `price`. If a value cannot be normalized, AgentWeb retains the raw value and compares it deterministically rather than guessing.

Structured projections are stored alongside immutable snapshots for monitor comparison. They are not exposed as an unrestricted snapshot export. A failed fetch, trust decision, or parsing boundary produces `check_failed`; it must never be interpreted as `no_change`.

## Handling alerts

AgentWeb sends a webhook only when all of these are true:

- the monitor has a `webhook_url` with a public address;
- `WEBHOOK_SIGNING_KEY` is set for the server and the worker;
- the worker is running.

The body names the page and the hashes of both versions. It does not contain the changed text:

```json
{
  "event": "monitor.change_detected",
  "monitor_id": "mon_abc123",
  "timestamp": "2026-12-25T12:00:00Z",
  "diff": {
    "target": "https://example.com/catalog",
    "from_hash": "<hash of the previous version>",
    "to_hash": "<hash of the new version>"
  }
}
```

Failed checks send no webhook. To react to them, create a [workflow](../api/reference/workflows.md) for `monitor.check_failed`, or read `last_event` from `GET /v1/observe`.

This receiver uses only the Python standard library. It verifies the signature before it trusts the message:

```python
import hashlib
import hmac
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

KEY = os.environ["WEBHOOK_SIGNING_KEY"].encode()


def verified(header, body):
    parts = dict(part.split("=", 1) for part in (header or "").split(",") if "=" in part)
    timestamp = parts.get("t", "")
    if not timestamp.isdecimal() or abs(time.time() - int(timestamp)) > 300:
        return False
    expected = hmac.new(KEY, timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), parts.get("v1", "").encode())


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        accepted = verified(self.headers.get("X-AgentWeb-Signature"), body)
        self.send_response(200 if accepted else 401)
        self.end_headers()
        if accepted:
            message = json.loads(body)
            print(message["event"], message["diff"]["target"], flush=True)  # notify a user here


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 3000), Receiver).serve_forever()
```

Answer quickly with a `2xx` status; AgentWeb makes at most five attempts. See [api/webhooks.md](../api/webhooks.md) for delivery details, and the [monitoring agent example](../../examples/monitoring-agent/) for a receiver in JavaScript.

To see what changed, call `GET /v1/memory/{target}/diff?from={from_hash}&to={to_hash}` with the URL-encoded page address as `{target}`.
