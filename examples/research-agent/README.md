# Example: Research Agent

Plans a research task, lets you inspect the plan, and then runs it, instead of one `/solve` call. See [Agent APIs](../../docs/concepts/agents.md).

```js
const BASE = "http://127.0.0.1:8000/v1";

async function call(method, path, body) {
  const response = await fetch(BASE + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body)
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error.message);
  return payload;
}

const created = await call("POST", "/plan", {
  task: "Research open source alternatives to Elasticsearch and their licenses",
  mode: "focus"
});
console.log(created.plan.estimated_mode, created.plan.steps); // inspect before running

const result = await call("POST", "/execute", { plan_id: created.plan_id });
console.log(result.answer);

const trace = await call("GET", `/report/${result.execution_id}`);
console.log(trace.spans.map((span) => `${span.component}: ${span.status}`));
```

This helps when an agent or a person must approve a plan before it runs. A plan expires after 15 minutes and is kept in the memory of the server process, so a restart removes it. To change a plan, create a new one. See [core/planner.md](../../docs/core/planner.md).
