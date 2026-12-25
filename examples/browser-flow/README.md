# Example: Browser Flow

Explicit browser steps, for a page that shows its content only after an interaction.

This needs Chromium. From the AgentWeb checkout, run `python -m pip install ".[browser]"` and `python -m playwright install chromium`, then start `agentweb`.

```js
const response = await fetch("http://127.0.0.1:8000/v1/browser/sessions", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    url: "https://docs.python.org/3/",
    actions: [
      { type: "wait_for", selector: "h1" },
      { type: "extract", selector: "h1" }
    ]
  })
});
const session = await response.json();
if (!response.ok) throw new Error(session.error.message);

console.log(session.status); // "partial" if an action failed; see session.error
console.log(session.extracted); // [{ selector: "h1", text: "Python 3... documentation" }]
```

For a real page, add steps such as `{ "type": "click", "selector": "#accept-cookies" }` before the `wait_for`. Each selector must match exactly one element.

See [guides/using-browser-workflows.md](../../docs/guides/using-browser-workflows.md) for all actions and [core/browser-engine.md](../../docs/core/browser-engine.md) for how sessions are isolated.
