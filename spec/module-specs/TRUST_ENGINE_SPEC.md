# Trust Engine Spec

## Purpose
Platform-level safety gating — distinct from per-source ranking. See [docs/core/trust-and-safety.md](../../docs/core/trust-and-safety.md).

## Interface
```
should_fetch(url: string) -> GateDecision { allowed: bool, reason?: string }
should_surface(content: string) -> GateDecision { allowed: bool, reason?: string }
```

## Gating rules
- Only `http` and `https`; no user name or password in the address; a valid port.
- No loopback, private, link-local, or reserved addresses. The address is checked again when the connection is opened and after each redirect, so a name that changes its address is refused too. `AGENTWEB_ALLOW_PRIVATE_TARGETS=1` turns this off for tests.
- No domain of `AGENTWEB_BLOCKED_DOMAINS`.
- `should_surface` refuses empty content only.

If the process uses an HTTP proxy, the proxy resolves names, and the check at connection time does not apply.

Related rules in other modules: `robots.txt` and the interval per host apply to the [crawler](CRAWLER_SPEC.md), not to single pages. Outgoing webhooks pass the same address checks ([ALERTING_SPEC.md](ALERTING_SPEC.md)).

## Targets, not implemented
- A list of malware and phishing domains.
- A filter for output that violates a usage policy.
- A review log for ambiguous cases. What no rule refuses is allowed without a record — see [../resilience/EDGE_CASES.md](../resilience/EDGE_CASES.md).
