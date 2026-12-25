# Example: Docs Watcher

Watches a release notes page once a day, and researches what is new whenever it changes.

A monitor reports that a page changed; it does not describe the change. A workflow attached to the monitor runs a research task for that.

```js
async function post(path, body) {
  const response = await fetch("http://127.0.0.1:8000/v1" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error.message);
  return payload;
}

const monitor = await post("/observe", {
  task: "Watch https://docs.python.org/3/whatsnew/changelog.html for changes",
  frequency: "daily"
});

const workflow = await post("/workflows", {
  name: "Summarize Python changes",
  monitor_id: monitor.id,
  event: "monitor.change_detected",
  task_template: "Summarize the newest entries on {target}"
});
console.log(monitor.id, workflow.id);
```

The checks and the workflow run in the worker, so keep it running with the same data file:

```bash
agentweb --worker --data agentweb.sqlite3
```

`GET /v1/workflows/runs` lists the runs. Each finished run has an `execution_id` whose steps you can read at `GET /v1/report/{execution_id}`. The answer itself is not stored; to receive it, call `/v1/solve` from your own [webhook receiver](../monitoring-agent/).

A monitor watches one page. To list the pages of a documentation site first, use the [crawl endpoint](../../docs/api/reference/crawl.md), then create a monitor for each page that matters.
