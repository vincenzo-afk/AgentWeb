# Compliance Notes

AgentWeb is alpha software without certifications; this page tracks compliance-relevant considerations.

## Considerations for regulated use cases

- **Auditability** — [execution graphs](../concepts/execution-graphs.md) store the steps of a run, and audit events record key changes and data deletions. This is useful, but the steps are summaries without the page content. It should be evaluated against your specific regulatory framework's requirements before relying on it as a compliance artifact.
- **Data residency** — you choose where the server and its database file run. Search queries and page requests still go to outside services; see [data-privacy.md](data-privacy.md).
- **Retention alignment** — default retention windows are described in [operations/data-retention.md](../operations/data-retention.md); you set the periods yourself, and data is only deleted when you run the cleanup.
- **Source reliability disclosure** — [trust scores](../concepts/trust-model.md) and citations should be treated as decision-support signals, not a substitute for your own verification process in high-stakes compliance contexts.

## Recommendation

Treat this page as a starting point for your own compliance review, not a substitute for it. See [guides/enterprise-rollout.md](../guides/enterprise-rollout.md) for a broader rollout checklist.
