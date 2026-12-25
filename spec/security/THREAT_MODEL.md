# Threat Model

See [docs/security/threat-model.md](../../docs/security/threat-model.md) for the full enumeration (arbitrary third-party page execution, credential leakage, webhook spoofing/replay, cross-organization data leakage, scraping/DoS abuse). The largest exposure of a default setup is an MCP HTTP server, or an HTTP API without keys, that strangers can reach. This spec's [SECURITY_MODEL.md](SECURITY_MODEL.md) documents the corresponding build-level controls, and [../resilience/RISK_ANALYSIS.md](../resilience/RISK_ANALYSIS.md) documents likelihood/impact for each.
