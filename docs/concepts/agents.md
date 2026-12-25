# Agents

AI agents can use AgentWeb in three ways: through the [MCP server](../guides/mcp.md), the [HTTP API](../api/index.md), or `AgentWebEngine` in Python. Agents often need more than one search: they plan work, look at results, react to changes, and leave a record that somebody can check.

The HTTP steps for this (see [api/reference/agents.md](../api/reference/agents.md)):

| Step | Route | What it does |
|---|---|---|
| Plan | `POST /v1/plan` | Returns a plan without running it. The plan is kept for 15 minutes, in the memory of that process. |
| Execute | `POST /v1/execute` | Runs exactly that plan, by `plan_id`. |
| Observe | `POST /v1/observe` | Creates a monitor for a URL named in the task. |
| Diff | `GET /v1/memory/{target}/diff` | Compares two stored snapshots by hash. |
| Report | `GET /v1/report/{execution_id}` | Returns the recorded steps of a run. |

```bash
curl -s http://127.0.0.1:8000/v1/plan \
  -H "Content-Type: application/json" \
  -d '{"task": "Compare SQLite and PostgreSQL for a small web service"}'
```

An agent or its supervisor can read a plan before it runs, and read the report afterwards. See [Execution Graphs](execution-graphs.md).
