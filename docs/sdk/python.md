# Python

There is no client package. Call the HTTP API with any HTTP client, or use the engine directly in your process.

## HTTP

This needs only the standard library. Start the server with `agentweb` first:

```python
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000/v1"


def agentweb(method, path, body=None):
    headers = {"Content-Type": "application/json"}
    if os.getenv("AGENTWEB_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["AGENTWEB_API_KEY"]
    data = None if body is None else json.dumps(body).encode()
    with urlopen(Request(BASE + path, data=data, headers=headers, method=method), timeout=180) as response:
        raw = response.read()
    return json.loads(raw) if raw else None


result = agentweb("POST", "/solve", {"task": "What changed in Python 3.13?", "max_chars": 8000})
print(result["answer"])

monitor = agentweb("POST", "/observe", {
    "task": "Watch https://www.python.org/downloads/ for changes",
    "frequency": "daily",
})
print(monitor["id"])

try:
    agentweb("POST", "/solve", {"task": ""})
except HTTPError as error:
    problem = json.load(error)["error"]
    print(error.code, problem["type"], problem["message"], problem["request_id"])
```

After status `429`, wait for the number of seconds in the `Retry-After` header before you try again. See [api/errors.md](../api/errors.md) for all error types.

## Without a server

Install AgentWeb from the repository, as described in [Installation](../getting-started/installation.md), and use `AgentWebEngine`:

```python
from agentweb import AgentWebEngine
from agentweb.memory import MemoryStore

engine = AgentWebEngine(MemoryStore("agentweb.sqlite3"))

result = engine.solve("What changed in Python 3.13?", mode="focus")
print(result.answer)

page = engine.extract("https://example.com")
print(page["title"], page["text"])
```

`solve` returns an object with attributes; `result.to_dict()` gives the same shape as the HTTP response. `extract` returns a dictionary.

The engine reports invalid input as `ValueError` or `InvalidRequestError` and a page it cannot read as `RuntimeError`. It has no authentication and no request rate limit; those belong to the HTTP server.

## Asynchronous code

The engine is synchronous. In an `asyncio` program, run it in a thread:

```python
import asyncio

from agentweb import AgentWebEngine


async def main():
    engine = AgentWebEngine()
    result = await asyncio.to_thread(engine.solve, "What changed in Python 3.13?", "focus")
    print(result.answer)


asyncio.run(main())
```
