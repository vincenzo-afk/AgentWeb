# Failure Modes

| Failure | Detection | Response today |
|---|---|---|
| Target site unreachable | Connection timeout/error on fetch | Up to 3 attempts per [RETRY_POLICY.md](RETRY_POLICY.md); research continues without the page |
| Target site rate-limits/blocks AgentWeb | 403/429 from target | 429 is retried, 403 is not. Research uses other sources; `/extract` returns an error, or an archived copy when the page is gone or the server fails |
| No web search provider answers | Refusal or timeout of all providers | Specialist sources only; the response says that web search was limited ([FALLBACKS.md](FALLBACKS.md)) |
| Browser session crash/hang | Timeout or process exit | The worker pool is replaced and the request gets a retryable error. Inside `solve` only that step fails |
| Extraction produces low-confidence data | Confidence score | Slightly lower rank (weight 0.05); the page is not discarded |
| Database unavailable | SQLite error; `GET /health` answers 503 | The request fails. Running without memory is not implemented |
| Webhook receiver down | Non-2xx / timeout on delivery | Retry per [RETRY_POLICY.md](RETRY_POLICY.md); surface via monitor status after exhaustion |
| Conflicting evidence across sources | Comparison of prices and availability | Listed in `conflicts` and in the answer, not silently resolved. Other contradictions are not detected |

See [RISK_ANALYSIS.md](RISK_ANALYSIS.md) for likelihood/impact assessment of each.
