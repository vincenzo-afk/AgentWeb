# Quickstart

Ask AgentWeb to research a question and return the evidence with its sources. Start the server first, as shown in [Installation](installation.md):

```bash
agentweb
```

Then, in a second terminal:

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "What changed in Python 3.13?", "max_chars": 8000}'
```

If you configured a key, add `-H "Authorization: Bearer $AGENTWEB_API_KEY"`.

The same request in Python, with the standard library only:

```python
import json
from urllib.request import Request, urlopen

request = Request(
    "http://127.0.0.1:8000/v1/solve",
    data=json.dumps({"task": "What changed in Python 3.13?", "max_chars": 8000}).encode(),
    headers={"Content-Type": "application/json"},
)
with urlopen(request, timeout=180) as response:
    result = json.load(response)

print(result["answer"])
for source in result["sources"]:
    print(source["url"])
```

The response includes:

- `answer`: passages quoted from the best sources, in numbered rows. AgentWeb does not write prose with a language model; give the answer to your own model if you need a summary.
- `sources`: the evidence, each with an `id`, `url`, and `trust_score`.
- `citations`: which part of the answer comes from which source.
- `mode`: the retrieval mode used. The planner chooses it unless you pass `mode`.
- `insufficient_evidence` and `evidence_gaps`: whether the evidence was too weak, and what is missing. Check these before you use the answer.
- `execution_id`: a reference for [inspecting the run](debugging-basics.md).

`max_chars` limits the size of the response. Leave it out to receive every field.

Next, set up recurring checks with [Your First Monitor](first-monitor.md), or look at a single query more closely in [Your First Query](first-query.md).
