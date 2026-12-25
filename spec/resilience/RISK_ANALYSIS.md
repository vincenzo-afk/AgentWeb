# Risk Analysis

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Third-party site blocks AgentWeb traffic at scale | Medium | Medium | Minimum interval per host in the crawler; circuit breakers are a design only ([CIRCUIT_BREAKERS.md](CIRCUIT_BREAKERS.md)); respectful crawling behavior ([../module-specs/TRUST_ENGINE_SPEC.md](../module-specs/TRUST_ENGINE_SPEC.md)) |
| Trust scoring miscalibrated for a niche domain, producing misleading citations | Medium | High | Connector bias and ranker plugins ([../../docs/guides/source-trust-tuning.md](../../docs/guides/source-trust-tuning.md)); explicit uncertainty surfacing in Synthesis |
| Browser sandbox escape / malicious page exploit | Low | High | Strict sandboxing ([../../docs/security/sandboxing.md](../../docs/security/sandboxing.md)); network egress restriction by the operator ([../architecture/NETWORK_ARCHITECTURE.md](../architecture/NETWORK_ARCHITECTURE.md)) |
| Runaway monitor cost from high-frequency, high-volume monitors | Medium | Medium | Hourly check limit per organization; usage summary in `/admin/usage`, no alerts ([../../docs/operations/cost-controls.md](../../docs/operations/cost-controls.md)) |
| Data privacy exposure via shared graph intelligence | Low | High | Organizational isolation; sharing between organizations does not exist ([../../docs/security/data-privacy.md](../../docs/security/data-privacy.md)) |
| Webhook signing secret leaked, enabling forged alerts | Low | Medium | Replace the platform key, which affects all receivers at once; signature + timestamp verification requirement ([../api/WEBHOOKS.md](../api/WEBHOOKS.md)) |
| MCP HTTP server reachable by strangers | Medium | High | No built-in authentication; bind to loopback or use an authenticating proxy ([../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md)) |
| Webhook address points into the internal network | Low | Medium | Private addresses are refused at connection time ([../module-specs/ALERTING_SPEC.md](../module-specs/ALERTING_SPEC.md)) |

See [../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md) for the broader threat model these risks sit within.
