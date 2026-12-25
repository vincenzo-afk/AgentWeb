# SLA / SLO

AgentWeb is software that you run yourself. **There is no service agreement and no guaranteed availability or speed.** This page lists the built-in limits and gives you a start for your own targets.

## Built-in limits

| Item | Limit |
|---|---|
| Search time in `flash` / `focus` / `dive` / `monitor` | 35 / 75 / 120 / 75 seconds, checked between rounds |
| Rendering a page | 15 seconds per load in Obscura; 90 seconds per Chromium session |
| Monitor frequency | Every minute, hour, or day, plus the time the job waits for the worker |
| Webhook | 5 attempts within about 15 hours, 10 seconds each |

These are limits, not typical times. Speed depends on the search services, the sites, and your server, so measure it yourself.

## Setting your own targets

- **Availability:** the share of successful `GET /v1/health` calls.
- **Speed:** measure in your client. AgentWeb's metrics give only averages.
- **Monitors:** compare `last_checked_at` with the chosen frequency.
- **Webhooks:** count deliveries with the status `dead_letter`.

Count errors of other sites (`upstream_error`) separately from errors of your installation (`internal_error`), because you cannot fix the first kind.
