# Known Limitations

- **The graph is small-scale and mostly filled by the caller.** Automatic ingestion adds only pages and the names they mention; `solve` uses the graph only when the request has a `graph_query`. See [../module-specs/GRAPH_SPEC.md](../module-specs/GRAPH_SPEC.md).
- **Answers are assembled from source passages, not written by a model.** They quote well and reason little.
- **Trust scoring is not domain-certified.** `trust_score` comes from the address and title only. It is a relative reliability signal, not a compliance or legal certification — see [../../docs/security/compliance-notes.md](../../docs/security/compliance-notes.md).
- **Browser workflows requiring CAPTCHA-solving or multi-factor authentication are not supported** — these require human-in-the-loop interaction outside AgentWeb's automation model.
- **Memory reuse has an inherent staleness tradeoff.** Even with task-aware freshness windows, monitoring cannot guarantee zero-latency detection of a change — see [TIMEOUT_POLICY.md](TIMEOUT_POLICY.md) and [../module-specs/MONITOR_SPEC.md](../module-specs/MONITOR_SPEC.md) for the achievable frequency tiers.
- **Non-English and low-resource-language content extraction quality may lag English** in the current Extractor/Normalizer implementation.
- **Monitors do not render JavaScript** and can check at most once per minute.
- **One organization and no authentication over MCP.** See [../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md).
- **One SQLite file.** Several processes must share it; there is no multi-node operation for all records.
- **Graceful degradation, not elimination, of third-party unreliability.** No amount of retry/fallback logic can guarantee availability of content AgentWeb doesn't control.
