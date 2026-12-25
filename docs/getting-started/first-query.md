# Your First Query

`POST /v1/solve` is the main entry point for one-off research. Start the server with `agentweb`, then send a task:

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "Compare SQLite and PostgreSQL for a small web application", "mode": "focus"}'
```

`mode` is optional; leave it out to let the planner choose. `task` can hold up to 2,000 characters. It may contain page addresses, which AgentWeb then reads directly.

The request stays open until the answer is ready. Depending on the mode, this can take from a few seconds to about two minutes, so set a generous timeout in your client.

## What happens internally

1. The **planner** interprets the task and decides what work is needed. See [core/planner.md](../core/planner.md).
2. The **router** turns the plan into tool calls. See [core/router.md](../core/router.md).
3. The **execution layer** gathers evidence: search results, pages, and structured data. It stops early when the evidence is sufficient.
4. The **memory layer** reuses recent copies of pages that the task names.
5. The **ranking/trust layer** scores the sources.
6. The **synthesis layer** builds the cited answer from passages in the sources.

## Use the library instead of the server

In Python you can call the same engine without HTTP:

```python
from agentweb import AgentWebEngine

engine = AgentWebEngine()
result = engine.solve("Compare SQLite and PostgreSQL for a small web application", mode="focus")

print(result.answer)
for source in result.sources:
    if source.cited:
        print(source.trust_score, source.url)
print(result.mode, result.execution_id)
if result.insufficient_evidence:
    print("Not enough evidence:", result.evidence_gaps)
```

The engine stores its data in `agentweb.sqlite3` in the current directory. To choose another file, pass `MemoryStore("path/to/file.sqlite3")` from `agentweb.memory` as the first argument.

See [api/reference/solve.md](../api/reference/solve.md) for the request and response fields, and [concepts/retrieval-modes.md](../concepts/retrieval-modes.md) to choose between speed and depth.
