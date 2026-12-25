# Edge Cases

## Handled

- **Empty or near-empty search results** for a valid but obscure task — the answer is marked `insufficient_evidence: true`, and `evidence_gaps` and `next_research_actions` say what is missing.
- **Task description is ambiguous or underspecified** — the Planner defaults to intent `lookup` and mode `focus`.
- **Incomplete browser action** (e.g., `click` without a selector) — refused with `400` before a browser starts.
- **Typing errors in the task** — corrected from the words of the search results when they show a clear spelling.
- **Idempotency key reused with a semantically-identical but not byte-identical payload** (e.g., different key ordering) — the payload is normalized before comparison, so there is no false `409 conflict`.
- **Skill inputs with extra fields** — accepted; inputs are not checked against `input_schema`.

## Not handled yet

- **Duplicate/near-duplicate sources** (mirrors, syndicated content) — the same address is used once, but copies under different addresses count as separate sources.
- **Monitor target's structure changes entirely** (e.g., a page redesign) — reported as an ordinary content change with a line diff. There is no separate signal for a redesign.

See [FAILURE_MODES.md](FAILURE_MODES.md) for outright failures and [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for cases we accept as out of scope rather than solve.
