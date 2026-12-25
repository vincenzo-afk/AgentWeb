# Cache Spec

## Purpose

Short-lived answers kept in the memory of one process, distinct from the durable [Memory](../module-specs/MEMORY_SPEC.md) snapshot store. They reduce latency and avoid sending the same question twice; they do not track change over time. There is no shared cache service.

## What's cached

| Content | Lifetime | Size |
|---|---|---|
| Web search answers, per question, limit, freshness, and sites | 10 minutes | 256 |
| Answers of each specialist source | 10 minutes | 256 |
| Refusals by a search provider (cool-down) | 30 seconds to 1 hour, from the provider's answer | — |
| MCP research results and pages, for paging and larger budgets | 5 minutes | 16 |
| API key lookups | 5 seconds | — |
| `robots.txt` per site | 1 hour; 1 minute when it could not be read | — |
| Platform secrets | 30 seconds by default | — |
| Plans waiting for `/execute` | 15 minutes | 256 |
| Request rate-limit buckets (see [../api/RATE_LIMITS.md](../api/RATE_LIMITS.md)) | until restart | — |

Empty search answers and results with insufficient evidence are not cached.

## What's NOT cached here

Page snapshots — those belong in the durable Memory store since they need hash-based comparison over long time horizons, not just fast repeated reads.

## Eviction

By lifetime and size. A restart clears everything.
