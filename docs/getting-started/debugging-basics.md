# Debugging Basics

There are two places to see what a run did.

**The `/v1/solve` response.** Without `max_chars`, it describes the run itself:

| Field | Content |
|---|---|
| `plan` | Intent, mode, skill, steps, and routed tools. |
| `actions` | What each stage did, with its status and counts. |
| `research_trace` | Queries sent, sources found and selected, and why the search stopped. |
| `sources` | Every source considered; `cited` tells which ones the answer uses. |
| `evidence_gaps` | What is missing, including limits of web search. |

**The stored trace.** Each run is saved under its `execution_id`. This sample runs a task and then reads its trace:

```python
import json
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000/v1"

request = Request(
    BASE + "/solve",
    data=json.dumps({"task": "Summarize https://example.com", "mode": "flash"}).encode(),
    headers={"Content-Type": "application/json"},
)
with urlopen(request, timeout=180) as response:
    result = json.load(response)

with urlopen(f"{BASE}/report/{result['execution_id']}", timeout=30) as response:
    trace = json.load(response)

for span in trace["spans"]:
    print(span["component"], span["operation"], span["status"], span["output_summary"])
```

`GET /v1/report/{execution_id}/replay` returns the same record as a graph of steps with durations. It does not run anything again. For a monitor, use the monitor `id` as the execution ID to see its latest check.

If you configured a key, send the `Authorization` header with both requests.

## Common things to check

- **Wrong mode used**: pass `mode` explicitly (`flash`, `focus`, `dive`, or `monitor`). See [concepts/retrieval-modes.md](../concepts/retrieval-modes.md).
- **Missing sources**: look for sources with `cited: false`; they were found but ranked too low. If `evidence_gaps` says that web search is limited, configure a search key as described in [Installation](installation.md).
- **Stale monitor results**: check that the worker is running, then compare `last_checked_at` with the frequency of the monitor.
- **No webhook arrives**: `last_delivery_status` and `last_delivery_error` in `GET /v1/observe` give the reason.
- **Unexpected browser behavior**: see [core/browser-engine.md](../core/browser-engine.md) and [guides/using-browser-workflows.md](../guides/using-browser-workflows.md).

See [concepts/execution-graphs.md](../concepts/execution-graphs.md) for the full model, and [concepts/explainability.md](../concepts/explainability.md) for the reasons behind it.
