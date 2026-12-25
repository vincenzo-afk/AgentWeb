# API Examples

These examples call a server on your own computer. Start it with `agentweb`; it listens on `http://127.0.0.1:8000`. Leave out the `Authorization` header if you have not configured a [key](authentication.md).

## Grounded research

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"task": "What changed in the latest stable Python release?", "max_chars": 6000}'
```

## Monitoring

The task must contain the full address of the page to watch.

```bash
curl http://127.0.0.1:8000/v1/observe \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"task": "Track changes at https://example.com/", "frequency": "daily"}'
```

Scheduled checks run only while a worker is running: `agentweb --worker`, with the same `--data` file as the server.

## Comparison / multi-source research

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"task": "Compare SQLite and DuckDB for analytics", "mode": "dive", "output_format": "comparison"}'
```

## Python without extra packages

```python
import json
import urllib.request

request = urllib.request.Request(
    "http://127.0.0.1:8000/v1/search",
    data=json.dumps({"query": "vector databases", "source": "papers", "limit": 5}).encode(),
    headers={"Content-Type": "application/json"},  # add "Authorization": "Bearer ..." if a key is configured
)
with urllib.request.urlopen(request) as response:
    for result in json.load(response)["results"]:
        print(result["title"], result["url"])
```

More examples are under [examples/](../../examples/README.md).
