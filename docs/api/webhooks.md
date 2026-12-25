# Webhooks

A webhook tells your application that a monitor found a change. Only `/observe` supports webhooks; `/solve` always returns its result directly.

## Setup

```json
{
  "task": "Track changes at https://example.com/appointments",
  "webhook_url": "https://myapp.example.com/webhooks/agentweb"
}
```

Set the signing secret in `WEBHOOK_SIGNING_KEY` for both the server and the worker. Without it nothing is sent, and the monitor shows `last_delivery_status: "blocked"`. Deliveries are sent by the worker, so `agentweb --worker` must be running. The address must be public unless `AGENTWEB_ALLOW_PRIVATE_TARGETS=1` is set.

## Payload

```json
{
  "event": "monitor.change_detected",
  "monitor_id": "mon_6449ec7fc1684e65",
  "timestamp": "2026-07-31T12:00:00Z",
  "diff": {
    "target": "https://example.com/appointments",
    "from_hash": "f4fc5f0b...",
    "to_hash": "4beb8f3f..."
  }
}
```

The payload does not contain the changed text. Request it with `GET /v1/memory/{target}/diff?from=...&to=...`; see [reference/memory.md](reference/memory.md). `monitor.change_detected` is the only event that is sent.

## Verification

Each request has two headers:

```
X-AgentWeb-Timestamp: 1785499200
X-AgentWeb-Signature: t=1785499200,v1=<hex>
```

`v1` is the HMAC-SHA256 of the timestamp, a dot, and the raw request body, made with your signing secret. Check it before you parse the body, and refuse old timestamps to guard against replay:

```python
import hashlib
import hmac
import time


def is_valid(raw_body: bytes, header: str, secret: str, max_age: int = 300) -> bool:
    parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
    timestamp = parts.get("t", "")
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > max_age:
        return False
    expected = hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts.get("v1", ""))
```

Every attempt is signed again with a new timestamp.

## Delivery

A change adds a `webhook_delivery` job to the queue, so the monitor check does not wait for your server. Answer with a `2xx` status within 10 seconds. Any other result is retried after 5 minutes, 30 minutes, 2 hours, and 12 hours. After five failed attempts the delivery becomes `dead_letter` and is not tried again.

An organization can send 20 deliveries per minute; a `rate_limited` delivery is retried later. Your endpoint can receive the same event twice, for example when its answer is lost, so make its handling repeatable.

Read `last_delivery_status`, `last_delivery_attempts`, and `last_delivery_error` in `GET /observe` to see how the latest delivery went. `GET /observe/{id}` shows them too, but also checks the page again.

See [security/data-privacy.md](../security/data-privacy.md) for handling considerations if delivered content includes third-party page data.
