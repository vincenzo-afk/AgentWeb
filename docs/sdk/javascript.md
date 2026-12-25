# JavaScript / TypeScript

There is no npm package. Call the HTTP API with `fetch`, which Node.js 18 and newer include.

## Usage

Start the server with `agentweb`, save this as `agentweb-example.mjs`, and run `node agentweb-example.mjs`:

```js
const BASE = "http://127.0.0.1:8000/v1";

async function agentweb(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  if (process.env.AGENTWEB_API_KEY) {
    headers.Authorization = `Bearer ${process.env.AGENTWEB_API_KEY}`;
  }
  const response = await fetch(BASE + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(180_000)
  });
  const payload = response.status === 204 ? null : await response.json();
  if (!response.ok) {
    const { type, message, request_id } = payload.error;
    throw Object.assign(new Error(message), { type, requestId: request_id, status: response.status });
  }
  return payload;
}

const result = await agentweb("POST", "/solve", {
  task: "What changed in Python 3.13?",
  max_chars: 8000
});
console.log(result.answer);

const monitor = await agentweb("POST", "/observe", {
  task: "Watch https://www.python.org/downloads/ for changes",
  frequency: "daily"
});
console.log(monitor.id);
```

Field names use `snake_case`, as in the API. Call the server from your backend, so that the API key does not reach a browser. If a web page must call it directly, list its origin in `AGENTWEB_ALLOWED_ORIGINS`.

## TypeScript types

No type package exists. Copy the definitions you need from [types.md](types.md).

## Error handling

With the function above:

```js
try {
  await agentweb("POST", "/solve", { task: "" });
} catch (error) {
  console.error(error.status, error.type, error.message, error.requestId);
}
```

After status `429`, wait for the number of seconds in the `Retry-After` header before you try again. See [api/errors.md](../api/errors.md) for all error types.
