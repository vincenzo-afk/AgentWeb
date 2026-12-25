# `POST /solve`

Describe a task. AgentWeb searches, reads pages, ranks the evidence, and returns an answer with citations. The answer is assembled from passages of the sources by fixed rules; it is not written by a language model.

## Request

```json
{
  "task": "Compare SQLite and DuckDB for analytics",
  "mode": "dive",
  "output_format": "comparison",
  "max_chars": 8000,
  "idempotency_key": "optional-client-uuid"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `task` | string | yes | What you want to know, 1 to 2,000 characters |
| `mode` | string | no | `flash`, `focus`, `dive`, or `monitor`; chosen from the task if omitted |
| `output_format` | string | no | `text`, `comparison`, `timeline`, or `json`. The default is `text`, or `comparison` when the `comparison` or `price_lookup` skill is used |
| `max_chars` | integer | no | Return a [compact response](../responses.md#compact-solve-payload) of about this size, 1,200 to 40,000; larger values are lowered |
| `include_all_evidence` | boolean | no | List every ranked source instead of only the selected ones. Defaults to `true`, or `false` with `max_chars` |
| `skill` | string | no | Use a named [Internet Skill](../../concepts/internet-skills.md). Built in are `comparison`, `price_lookup`, and `source_summary`; an unknown name returns `400` |
| `inputs` | object | no | Browser `actions`, `credential_id`, and `session_state_id` for a task that contains a URL and asks for rendering or interaction (see [browser.md](browser.md)), or `graph_query` |
| `graph_query` | object | no | Use the [knowledge graph](graph.md) as evidence, with `entity_type`, `related_to`, `relation`, `depth` (1–3), and `limit` (1–100). The same as `inputs.graph_query` |
| `idempotency_key` | string | no | See [idempotency.md](../idempotency.md) |

The request returns when the result is ready. There is no asynchronous delivery, so use a client timeout of a few minutes for `dive`.

## Modes

| Mode | Search rounds | Search time limit | Result pages read per round |
|---|---|---|---|
| `flash` | up to 2 | 35 s | none; uses search snippets |
| `focus`, `monitor` | up to 3 | 75 s | up to 5 |
| `dive` | up to 5 | 120 s | up to 8 |

These are upper limits. A run stops early when the evidence is sufficient. The time limit is checked between rounds, so a run can take longer. Comparisons of AI agent frameworks can read more pages.

## Which sources are used

- A task without a URL is answered through search.
- URLs in the task are read first, in every mode. Search is added only when the task asks for it with words such as "research", "compare", "sources", "verify", or "latest".
- With `graph_query` and no such word, only the graph is used.

A result page that cannot be read stays in the evidence with its search snippet. Pages that were read recently are taken from memory, for 15 minutes to 7 days depending on the task.

If the task contains a URL and asks for rendering or interaction, the page is opened in the browser. An invalid credential or session state is never replaced by an anonymous visit.

## Response

See [responses.md](../responses.md) for all fields and [citations.md](../citations.md) for how citations work. Check these before you use the answer:

- `insufficient_evidence` is `true` when the evidence is missing or too weak.
- `evidence_gaps` says what is not covered, and whether general web search was limited.
- `conflicts` lists sources that disagree on prices or availability; AgentWeb does not pick one.

`plan`, `selection_logic`, `actions`, and `research_trace` show how the result came about. They contain no credentials, cookies, or page content.
