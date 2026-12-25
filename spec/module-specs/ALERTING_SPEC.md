# Alerting Spec

## Purpose
Deliver monitor change alerts. See [docs/api/webhooks.md](../../docs/api/webhooks.md). Notifications when a `solve` run finishes are not implemented.

## Interface
```
send_webhook(url: string, payload: object, signing_secret: string,
             max_attempts: int = 5, timeout: float = 10, backoff_seconds: float = 0.5, trust_engine?) -> DeliveryResult
```
The scheduler calls it with one attempt per queue lease and does the waiting itself.

## Behavior
- Only a detected change creates a delivery. `no_change` and `check_failed` do not; [workflows](../../docs/api/endpoints.md) can react to them.
- Signs the payload with HMAC-SHA256 using the platform secret `WEBHOOK_SIGNING_KEY`. There is one key for all organizations.
- Includes a timestamp in the signature to guard against replay.
- Any 2xx answer is a success. Other answers and network errors are retried (see [../resilience/RETRY_POLICY.md](../resilience/RETRY_POLICY.md)).
- The last status, number of attempts, and error are shown in the monitor's `last_delivery_*` fields. After the last attempt the status is `dead_letter`; without a signing key it is `blocked`.

## Rate limiting
At most 20 deliveries, refilled at 20 per minute, per organization.

## Address checks
Private and loopback addresses are refused when the connection is opened, also behind public names and redirects, as for page fetches ([TRUST_ENGINE_SPEC.md](TRUST_ENGINE_SPEC.md)). `AGENTWEB_ALLOW_PRIVATE_TARGETS=1` allows them.
