# Migrating from Search APIs

If you call a search API and then fetch, rank, and deduplicate the results yourself, AgentWeb can do those steps in one call.

AgentWeb does not replace the search index. It uses a search provider itself, and works best with a key for one of them; see [Installation](../getting-started/installation.md#optional-parts).

## Before

```text
results = search_api.query(question)
pages   = fetch(results)
ranked  = my_ranking(pages)
summary = my_model.summarize(ranked)
```

## After

```python
import json
from urllib.request import Request, urlopen

request = Request(
    "http://127.0.0.1:8000/v1/solve",
    data=json.dumps({"task": "How do I cancel an asyncio task?", "mode": "focus", "max_chars": 8000}).encode(),
    headers={"Content-Type": "application/json"},
)
with urlopen(request, timeout=180) as response:
    result = json.load(response)

print(result["answer"])  # ranked passages with citations
```

The answer quotes passages; it is not a written summary. If you used a language model for that step, keep it and give it `answer` and `sources`.

## Migration tips

- Use `flash` for the shortest wait. It relies on search results and does not open the pages it finds. `focus` reads pages, and `dive` reads more of them; both take longer than a search API.
- If you need links instead of an answer, call [`/search`](../api/reference/search.md):

  ```bash
  curl http://127.0.0.1:8000/v1/search \
    -H "Content-Type: application/json" \
    -d '{"query": "asyncio cancel task", "source": "web", "sites": ["docs.python.org"], "limit": 5}'
  ```

- To keep your own ranking rules, write a [custom ranker](custom-rankers.md).
