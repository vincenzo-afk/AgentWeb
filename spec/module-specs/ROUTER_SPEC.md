# Router Spec

## Purpose
Translate a Plan into concrete tool calls. See [docs/core/router.md](../../docs/core/router.md).

## Interface
```
route(plan: Plan, org_id: string) -> ToolCall[]
```

## Responsibilities
- Map each plan step to an operation (`search`, `crawl`, `browser`, `extract`, `rank`, `synthesize`); unknown steps are an error.
- Turn a step with several URLs into one call for each, at most 5.
- Apply [Connector](CONNECTOR_SPEC.md) and plugin overrides where a target matches a known pattern.

The Router does not choose sources, decide whether a page needs rendering, or apply rate limits and budgets. Sources are chosen by [Search](SEARCH_SPEC.md) and [Ranking](RANKING_SPEC.md), rendering is decided while a page is read ([BROWSER_SPEC.md](BROWSER_SPEC.md)), rate limits are checked by the API, and the budgets of a mode are in `src/agentweb/adaptive.py` ([../config/DEFAULTS.md](../config/DEFAULTS.md)).

## Failure modes
A page that cannot be read is recorded as a degraded action and the run continues with the other candidates; see [../resilience/FALLBACKS.md](../resilience/FALLBACKS.md).
