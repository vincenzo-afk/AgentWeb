# Enterprise Rollout

What to check before you run AgentWeb in production or in a compliance-sensitive environment. AgentWeb is alpha software that you operate yourself. It comes without a support contract or service level.

## Evaluation checklist

- **Explainability**: confirm that execution traces and citations meet your audit requirements ([concepts/explainability.md](../concepts/explainability.md)).
- **Data handling**: review [security/data-privacy.md](../security/data-privacy.md) for how page content is stored and retained.
- **Access control**: give each team or use case its own key with limited scopes ([api/authentication.md](../api/authentication.md)). The [MCP server](mcp.md) has no authentication of its own, so protect it separately.
- **Usage**: read `GET /v1/admin/usage` regularly. AgentWeb has no usage alerts and cannot restrict modes for each key; add alerts in your own monitoring ([operations/cost-controls.md](../operations/cost-controls.md)).
- **Reliability**: review [operations/sla-slo.md](../operations/sla-slo.md) and [operations/disaster-recovery.md](../operations/disaster-recovery.md).

## Phased rollout

1. Pilot one low-risk workflow, such as an internal research assistant, on a separate server.
2. Move to production with scoped keys and an external secret provider, and watch the usage.
3. Enable monitors for recurring work once you trust the quality of the output.
4. Set up an internal review for any customer-facing use of the output, particularly where citations drive decisions.
