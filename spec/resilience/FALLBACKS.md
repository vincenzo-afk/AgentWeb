# Fallbacks

| Primary path fails | Fallback today |
|---|---|
| Web search provider refuses | Next provider of the chain ([../module-specs/SEARCH_SPEC.md](../module-specs/SEARCH_SPEC.md)) |
| All web search providers fail | Specialist sources; also Wikipedia, Hacker News, and for technical questions Stack Exchange |
| Source unreachable | The other candidates of the search |
| Page is gone or its server fails (`/extract`) | Internet Archive copy, marked as such |
| Rendering of a script-heavy page fails | The static text; `/extract` adds a warning |
| Obscura missing or failing | Chromium |
| Explicit browser step of a task fails | None; the step is recorded as failed and the run continues |
| Skill match fails | Keyword classification and a general plan |
| Plugin hook fails or exceeds 0.1 seconds | Default behavior; the failure is not logged |
| Reasoning model fails | Built-in queries |

## Targets, not implemented

- Answering without graph context when the graph query fails. Today an invalid `graph_query` is a `400`, and a storage error fails the run.
- Answering without memory when the store is unavailable ([FAILURE_MODES.md](FAILURE_MODES.md)).

Fallbacks should always be reflected in the response or execution trace so degraded results are inspectable, not silently indistinguishable from a full-quality run.
