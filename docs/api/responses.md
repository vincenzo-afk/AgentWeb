# Responses

Each endpoint returns its own fields at the top level, plus a reserved `_meta` object in every successful JSON response.

## Success metadata

```json
{
  "status": "ok",
  "service": "agentweb",
  "checks": {"memory": "ok", "metrics": "ok", "audit": "ok", "queue": "disabled"},
  "_meta": {
    "request_id": "req_6bafa1ff0bd8438f",
    "api_version": "v1",
    "path": "/v1/health",
    "deprecated": false
  }
}
```

The `_meta` object contains the request-scoped identifier echoed by the `X-Request-ID` header, the canonical API version, the canonical `/v1` path, and whether the request used the deprecated bare-path compatibility bridge. Versioned requests have `deprecated: false`; equivalent unversioned requests have `deprecated: true` and return `Deprecation: true`.

The server also returns `X-AgentWeb-API-Version: v1` on JSON and no-content responses. A `204 No Content` response has no body and therefore has no `_meta` object. Its headers still carry the API version and, when applicable, request and deprecation metadata.

## Standard solve payload

`/solve` returns this full response unless you set `max_chars`. Fields without a value, such as an unknown `published_at`, are left out:

```json
{
  "execution_id": "exec_863e633d68da4b73",
  "mode": "dive",
  "answer": "...",
  "output_format": "text",
  "evidence_score": 0.82,
  "conflicts": [],
  "insufficient_evidence": false,
  "sources": [
    { "id": "src_0fd0fd2cd5af", "url": "https://...", "title": "...", "snippet": "...", "trust_score": 0.65, "cited": true }
  ],
  "citations": [
    { "claim_span": [0, 101], "source_ids": ["src_0fd0fd2cd5af"] }
  ],
  "structured_output": {},
  "created_at": "2026-07-31T12:00:00Z",
  "plan": {
    "id": "plan_abc123",
    "intent": "comparison",
    "estimated_mode": "dive",
    "skill": "comparison",
    "steps": [{"type": "search"}, {"type": "extract"}, {"type": "rank"}, {"type": "synthesize"}],
    "routed_tools": ["search", "extract", "rank", "synthesize"]
  },
  "selection_logic": {
    "source_strategy": "provider_search",
    "memory_reuse_window_seconds": 86400,
    "ranker": "trust_relevance_corroboration_recency_content_type_extraction_confidence",
    "source_limit": 10,
    "include_all_evidence": true,
    "adaptive_rounds": 1
  },
  "actions": [
    {"tool": "router", "operation": "route", "status": "complete", "call_count": 4},
    {"tool": "search", "operation": "adaptive_search_wave", "status": "complete", "wave": 1, "query_count": 4, "candidate_count": 21, "concurrency": 4},
    {"tool": "ranking", "operation": "rank_sources", "status": "complete", "candidate_count": 21, "included_count": 10, "selected_source_ids": ["src_0fd0fd2cd5af"]},
    {"tool": "synthesis", "operation": "synthesize", "status": "complete", "citation_count": 2, "evidence_score": 0.82}
  ],
  "research_trace": {"mode": "dive", "queries": ["..."], "waves": [], "stop_reason": "..."},
  "evidence_gaps": [],
  "stop_reason": "...",
  "next_research_actions": [],
  "_meta": {
    "request_id": "req_abc123",
    "api_version": "v1",
    "path": "/v1/solve",
    "deprecated": false
  }
}
```

## Fields

- `_meta` — request and API metadata, described above.
- `plan` — sanitized plan identity, intent, mode estimate, matched skill, step types, and routed tool names; task parameters are omitted.
- `selection_logic` — source strategy, memory reuse window, ranker, and source limit used for the run.
- `actions` — bounded router, memory/extraction, search, ranking, and synthesis summaries with statuses, counts, selected source IDs, and evidence metrics; secrets and raw page/task content are omitted.
- `execution_id` — unique identifier for the run; use with [`/report`](reference/agents.md) to inspect the execution trace.
- `mode` — the retrieval mode actually used.
- `answer` — the assembled, cited text.
- `output_format` — the rendering used: `text`, `comparison`, `timeline`, or `json`.
- `evidence_score` — bounded local score derived from included ranked-source quality and evidence coverage.
- `conflicts` — detected disagreements, including the field and source observations; an empty array means none were detected.
- `insufficient_evidence` — true when the evidence is missing or too weak, or when general web search was unavailable and the remaining sources probably do not answer the task.
- `structured_output` — machine-readable output for the `json`, `comparison`, or `timeline` formats; empty for `text`.
- `research_trace` — the search rounds, their limits and queries, and why the research stopped.
- `evidence_gaps` — what the evidence does not cover, including a note when general web search is limited.
- `stop_reason` — why the research stopped.
- `next_research_actions` — suggested follow-up queries.
- `plan_id` — the executed plan; only from `/execute`.
- `sources` — evidence considered, each with a trust score, citation flag, optional publication time, content type, extraction confidence, and bounded `structured_data` containing extracted tables and entities when available.
- `citations` — line-level claim spans mapped to one or more source IDs; spans use zero-based offsets into `answer`.

## Compact solve payload

With `max_chars`, `/solve` and `/execute` return at most about that many characters, not counting `_meta`. The compact response has `execution_id`, `mode`, `evidence_score`, `stop_reason`, `insufficient_evidence`, `answer`, `sources`, and `citations`. It adds `conflicts`, `evidence_gaps`, `suggested_queries`, and `next_step` when they apply. `next_step` is advice written for an agent that uses the MCP tools.

Only cited sources are listed, with `id`, `url`, `title`, `trust_score`, and `published_at`. Set `include_all_evidence` to `true` to also get uncited sources, snippets, and a short `research_trace`. If the limit still cuts something, `truncated` is `true`; if it cuts the answer, `answer_truncated` is `true` and `answer_total_chars` gives its full length.

## Other endpoints

- Extraction responses expose `tables`, `entities`, and `source_spans`; source spans are offsets into the returned title or text field. See [reference/extract.md](reference/extract.md) for the compact form.
- Monitor responses never contain a diff. Compare the snapshots through [`/memory/{target}/diff`](reference/memory.md).
- Crawl responses expose a durable `crawl_id`, bounded page metadata, `pages_crawled`, and `truncated`; `GET /crawl` and `GET /crawl/{id}` return only the authenticated organization’s history.
- Browser session-state lifecycle responses expose only opaque IDs, labels, normalized origins, timestamps, and revocation metadata. They never expose cookies, local-storage values, or session tokens.
- `DELETE /admin/data` returns deletion counts for snapshots, crawl history, browser session states, traces, graph entities/relations, vectors, learning outcomes, workflows, and queued workflow jobs owned by the authenticated organization. It does not delete API keys, audit events, or usage records.
- `GET /admin/metrics` returns organization-filtered counters, observations, and gauges. Authenticated responses expose `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset`; a `429` response also exposes `Retry-After`.

## Idempotent responses

An idempotent mutation stores the endpoint result, not a new business operation. A replay preserves the original endpoint-specific fields and status code, but receives a new request-scoped `request_id` in `_meta` and `X-Request-ID`. This keeps request correlation correct while ensuring the replay does not create a second solve, monitor, crawl, key, or credential.

## Errors

Error responses have no `_meta` object:

```json
{
  "error": {
    "type": "invalid_request",
    "message": "task must contain between 1 and 2000 characters",
    "request_id": "req_4f1c2a9be07d4e35"
  }
}
```

See [citations.md](citations.md) for how claims map to sources and [errors.md](errors.md) for error status/type mappings.
