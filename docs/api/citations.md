# Citations

An answer from `/solve` or `/execute` is assembled from its sources. `citations` says which source supports which part of the answer.

## Response shape

```json
{
  "answer": "AgentWeb reviewed 2 source(s) for this task: ...",
  "sources": [
    { "id": "src_0fd0fd2cd5af", "url": "https://retailer-a.example.com/...", "title": "...", "snippet": "...", "trust_score": 0.65, "cited": true },
    { "id": "src_fbe15137122c", "url": "https://retailer-b.example.com/...", "title": "...", "snippet": "...", "trust_score": 0.5, "cited": false }
  ],
  "citations": [
    { "claim_span": [0, 55], "source_ids": ["src_0fd0fd2cd5af"] }
  ]
}
```

- `sources` lists the evidence considered. `cited` says whether a source is used in the answer.
- `citations` maps parts of the answer to source IDs. `claim_span` holds the start and end position in `answer`, counted in characters from zero; the end is not included. There is one span for each line that is not empty.
- A line about one source cites that source. Headings and other shared lines cite all sources used.

With `max_chars`, `sources` holds only the cited sources and leaves out `cited` and `snippet`, unless `include_all_evidence` is `true`. Neighboring spans with the same sources are joined.

When `insufficient_evidence` is `true` because no source was good enough, `citations` is empty.

See [concepts/explainability.md](../concepts/explainability.md) for the rationale, and [guides/citations-in-your-app.md](../guides/citations-in-your-app.md) for rendering citations in a UI.
