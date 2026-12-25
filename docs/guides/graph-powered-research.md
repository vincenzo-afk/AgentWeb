# Graph-Powered Research

AgentWeb keeps a small [Knowledge Graph](../core/knowledge-graph.md) in the same database. Use it to store relationships you know and to bring them into a research task.

## What the graph contains

- When `/extract` or a monitor reads a page, AgentWeb adds the page and the names found on it, joined by the relation `mentions`.
- Everything else, such as who competes with whom, comes from you. AgentWeb does not work out such relationships itself.

## Example: store and query competitors

```python
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000/v1"


def call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    with urlopen(Request(BASE + path, data=data, headers={"Content-Type": "application/json"}), timeout=180) as response:
        return json.load(response)


postgres = call("/graph/entities", {"type": "Product", "name": "PostgreSQL", "confidence": 0.9})
mysql = call("/graph/entities", {"type": "Product", "name": "MySQL", "confidence": 0.9})
call("/graph/relations", {"from_id": postgres["id"], "to_id": mysql["id"], "relation": "competitor", "confidence": 0.9})

graph = call("/graph/query?" + urlencode({"related_to": "PostgreSQL", "relation": "competitor"}))
names = [node["name"] for node in graph["nodes"]]
print(names)
```

`related_to` takes an entity name or ID, `depth` follows up to three relations, and `entity_type` filters by type. Relation names must match exactly. With API keys, writing needs the scope `graph:write` and querying needs `graph:read`.

## Example: combine the graph with a task

Continue the program above:

```python
report = call("/solve", {"task": "Compare the licenses of " + " and ".join(names), "mode": "focus"})
print(report["answer"])
```

You can also pass the query to `/solve` as `graph_query`, for example `{"task": "...", "graph_query": {"related_to": "PostgreSQL", "relation": "competitor"}}`. The matching part of the graph then becomes evidence for the answer. In this case AgentWeb searches the web only when the task contains a word such as "research", "compare", or "latest".

See [api/reference/graph.md](../api/reference/graph.md) for all fields.
