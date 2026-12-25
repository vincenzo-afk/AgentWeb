# Performance Targets

These are goals. Nothing measures them automatically, and `request_latency` stores no percentiles ([../observability/METRICS.md](../observability/METRICS.md)). The limits that the code enforces are the research budgets in [../resilience/TIMEOUT_POLICY.md](../resilience/TIMEOUT_POLICY.md), which are much longer.

| Mode | p95 latency target | Notes |
|---|---|---|
| `flash` | < 2s | Search-only, minimal browsing |
| `focus` | < 8s | Search + selective browsing/extraction |
| `dive` | < 60s | Asynchronous delivery is not implemented; use a client timeout of several minutes |
| `monitor` check | Within configured frequency ± grace window | See [../module-specs/MONITOR_SPEC.md](../module-specs/MONITOR_SPEC.md) |

These match the SLOs in [../../docs/operations/sla-slo.md](../../docs/operations/sla-slo.md); this document is the build-time target set that operational SLOs are derived from and validated against in [BENCHMARKS.md](BENCHMARKS.md).
