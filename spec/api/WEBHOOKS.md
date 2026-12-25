# Webhooks

See [docs/api/webhooks.md](../../docs/api/webhooks.md) for the full usage guide.

## Contract

- One event is sent: `monitor.change_detected`. Its body has `event`, `monitor_id`, `timestamp`, and `diff` (`target`, `from_hash`, `to_hash`).
- Headers: `X-AgentWeb-Signature: t=<unix time>,v1=<hex>` and `X-AgentWeb-Timestamp: <unix time>`.
- `v1` is the HMAC-SHA256 of `<unix time>` + `.` + the raw body, so the signature covers the timestamp and the body.
- The key is the platform secret `WEBHOOK_SIGNING_KEY` (or `AGENTWEB_WEBHOOK_SIGNING_KEY`). It is one key for the whole server; there are no keys per organization. Without it nothing is sent and the monitor reports the delivery as `blocked`.
- Receivers must recompute the signature over the raw bytes, compare in constant time, and refuse old timestamps. Every attempt is signed with a new timestamp.
- Delivery is at least once and needs a running worker. A failed delivery is retried after 5 minutes, 30 minutes, 2 hours, and 12 hours, then marked `dead_letter`. See [../resilience/RETRY_POLICY.md](../resilience/RETRY_POLICY.md) and [../module-specs/ALERTING_SPEC.md](../module-specs/ALERTING_SPEC.md).
