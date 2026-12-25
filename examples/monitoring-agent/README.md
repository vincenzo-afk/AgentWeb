# Example: Monitoring Agent

Watches a page and passes each change to your own code through a signed webhook.

Set the same signing key in every terminal below:

```bash
export WEBHOOK_SIGNING_KEY="replace-with-a-long-random-value"
```

Run the server and the worker in two terminals. The worker performs the checks and sends the webhooks:

```bash
agentweb
```

```bash
agentweb --worker --data agentweb.sqlite3
```

Create the monitor. The task must contain the address of the page:

```bash
curl http://127.0.0.1:8000/v1/observe \
  -H "Content-Type: application/json" \
  -d '{
    "task": "Watch https://www.python.org/downloads/ for changes",
    "webhook_url": "https://myapp.example.com/webhooks/agentweb",
    "frequency": "daily"
  }'
```

`webhook_url` must be a public address of your receiver. AgentWeb refuses private addresses such as `127.0.0.1`. To try everything on one machine, set `AGENTWEB_ALLOW_PRIVATE_TARGETS=1` for the server and the worker. Never set it on a server that others can reach.

The receiver, saved as `receiver.mjs` and started with `node receiver.mjs`, verifies the signature before it trusts the message:

```js
import { createHmac, timingSafeEqual } from "node:crypto";
import { createServer } from "node:http";

const key = process.env.WEBHOOK_SIGNING_KEY;
if (!key) throw new Error("WEBHOOK_SIGNING_KEY is not set");

function verified(header, body) {
  const match = /^t=(\d+),v1=([0-9a-f]{64})$/.exec(header ?? "");
  if (!match || Math.abs(Date.now() / 1000 - Number(match[1])) > 300) return false;
  const expected = createHmac("sha256", key).update(`${match[1]}.`).update(body).digest();
  return timingSafeEqual(expected, Buffer.from(match[2], "hex"));
}

createServer(async (request, response) => {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const body = Buffer.concat(chunks);
  if (!verified(request.headers["x-agentweb-signature"], body)) {
    response.writeHead(401).end();
    return;
  }
  response.writeHead(200).end();
  const { event, monitor_id, diff } = JSON.parse(body);
  console.log(event, monitor_id, diff.target); // notify your team here
}).listen(3000);
```

The message names the page and the hashes of both versions, not the changed text. To see the difference, call `GET /v1/memory/{target}/diff?from={from_hash}&to={to_hash}` with the URL-encoded page address as `{target}`.

See [guides/building-monitors.md](../../docs/guides/building-monitors.md) for frequency and for deciding which changes count.
