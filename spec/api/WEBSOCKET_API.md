# WebSocket API

> **Design only, not implemented.** The server has no `/stream` route. Results of `/solve` arrive in the HTTP response.

## Purpose
Optional real-time channel for streaming partial synthesis output and live execution-graph events during a `dive`-mode run, as an alternative to polling or waiting for a webhook.

## Connection
```
ws://127.0.0.1:8000/v1/stream?execution_id={id}
```

## Message types
```json
{ "type": "plan_ready", "plan": {...} }
{ "type": "source_found", "source": {...} }
{ "type": "partial_answer", "text_delta": "..." }
{ "type": "complete", "result": {...} }
{ "type": "error", "error": {...} }
```

## Status
Not implemented. The REST + webhook model ([REST_API.md](REST_API.md), [WEBHOOKS.md](WEBHOOKS.md)) covers Phase 0/1 needs. To be considered alongside [docs/roadmap.md](../../docs/roadmap.md) Phase 1 depth improvements, for clients that want live progress rather than a final result only.
