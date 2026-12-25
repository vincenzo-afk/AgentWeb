# Performance Guide

## Levers for improving latency
- Increase memory reuse rate (biggest lever for recurring targets) — see [../module-specs/MEMORY_SPEC.md](../module-specs/MEMORY_SPEC.md).
- Prefer static fetch over Browser wherever the escalation criteria allow — Browser sessions dominate p95 latency for the primitives that use them.
- Parallelize independent plan steps (e.g., searching multiple sources concurrently) rather than sequential execution. Page reads and search sources already run in parallel — see [../architecture/REQUEST_FLOW.md](../architecture/REQUEST_FLOW.md).
- Cache short-lived, frequently-repeated calls (identical search queries). Search answers are kept for 10 minutes — see [../data/CACHE_SPEC.md](../data/CACHE_SPEC.md).

- Set your own search provider key. The shared keyless search is slower and often refused.
- Use `max_chars` when an AI model reads the result; it shortens the response, not the research.

## Levers for reducing cost
See [../../docs/operations/cost-controls.md](../../docs/operations/cost-controls.md) (customer-facing) and [COST_MODEL.md](COST_MODEL.md) (internal cost structure).
