# Explainability

Explainability is a core requirement, not an add-on. AgentWeb does not only return an answer; it also shows which sources were used, how they were scored, which steps ran, why the research stopped, and what was not found.

This matters because grounded internet workflows are often used for decisions, monitoring, research, or compliance-sensitive tasks, where users need to inspect the basis of a result rather than accept a black-box output.

In practice, explainability is delivered through:

- **Citations** that map each part of the answer to source IDs (see [api/citations.md](../api/citations.md))
- **`actions`, `research_trace`, `selection_logic`, and `stop_reason`** in a `/solve` response
- **`evidence_gaps`, `conflicts`, and `insufficient_evidence`**, which say what is missing or contradictory
- **Execution graphs** that store the steps of a run (see [Execution Graphs](execution-graphs.md))
- **A trust score** on every source (see [Trust Model](trust-model.md))
- **Diffs** between two stored snapshots of a page

The score is a simple rule, and the response does not break it down into its parts; the rule is documented in [Trust Model](trust-model.md).

Enterprise and compliance-sensitive users should treat this as a first-class evaluation criterion — see [guides/enterprise-rollout.md](../guides/enterprise-rollout.md).
