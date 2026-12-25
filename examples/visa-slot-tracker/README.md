# Example: Visa Slot Tracker

Checks an availability page every minute and alerts when its wording changes to available.

Replace the address with the page you want to watch:

```js
const response = await fetch("http://127.0.0.1:8000/v1/observe", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    task: "Watch https://example.com/appointments for available slots",
    webhook_url: "https://myapp.example.com/webhooks/agentweb",
    frequency: "minutely",
    change_policy: { kind: "availability", required_state: "available" }
  })
});
const monitor = await response.json();
if (!response.ok) throw new Error(monitor.error.message);
console.log(monitor.id);
```

With this policy, a change counts only when the word "available" appears on the page and was absent at the previous check. Other changes, such as a new date in the footer, are ignored. The check looks only for the word, so "not available" counts as well. The other states are `unavailable`, `in stock`, `out of stock`, and `sold out`.

Before you rely on it:

- Run the worker and set `WEBHOOK_SIGNING_KEY`, as in the [monitoring agent example](../monitoring-agent/). Without them, there are no checks and no alerts.
- The page must be public and readable without JavaScript, a login, or a CAPTCHA. Many appointment systems are not. AgentWeb does not bypass such barriers.
- The worker runs at most about 100 scheduled checks an hour for each organization, after an initial allowance of 100. One monitor that runs every minute uses 60 of them, so two exceed the limit and their checks are delayed.
- Check that the terms of the site allow automated checks.

See [guides/building-monitors.md](../../docs/guides/building-monitors.md#defining-change-that-matters) for other policies.
