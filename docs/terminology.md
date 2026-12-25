# Terminology (API-Level)

This page covers terms as they appear specifically in API requests, responses, and configuration. For conceptual definitions, see [GLOSSARY.md](../GLOSSARY.md) at the repository root and [concepts/index.md](concepts/index.md).

| Term | Meaning in API context |
|---|---|
| `task` | The description of what you want, sent to `/solve`, `/plan`, or `/observe`. At most 2,000 characters. |
| `mode` | One of `flash`, `focus`, `dive`, `monitor` — controls [how much work](concepts/retrieval-modes.md) is done. |
| `run` | A single execution instance of a task, identified by its `execution_id`. |
| `plan` | The planner's output: mode, intent, skill, and steps. A plan from `/plan` has a `plan_id` and is kept for 15 minutes. |
| `source` | A single evidence unit (a page, document, or dataset) referenced in a result. |
| `citation` | A position in the answer (`claim_span`) with the IDs of its sources (`source_ids`). |
| `trust_score` | A number from 0 to 1 from a [simple rule](concepts/trust-model.md) about the address of a source. |
| `snapshot` | The stored text of a page, with its hash (`content_hash`). |
| `diff` | The line differences between two snapshots. |
| `monitor` | A stored task that checks one URL on a schedule. |
| `webhook` | An HTTP callback that reports a change found by a monitor. `/solve` has no webhooks. |
| `skill` | A reusable strategy template for a recurring class of task. |
| execution graph | The stored steps of a run, read from `/report/{execution_id}` (`spans`) or its `/replay` (`nodes` and `edges`). |
| `evidence_score` | How well the selected sources support the answer, from 0 to 1. |
| `evidence_gaps` | What the evidence does not cover. |
| `max_chars` | The largest size of a response, in characters. |

See [api/index.md](api/index.md) for how these terms map onto request/response schemas.
