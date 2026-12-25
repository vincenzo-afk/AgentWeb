# Planner

The planner is the first stage after intent input: it determines what kind of internet work a task requires — search-only, search plus browsing, multi-source comparison, structured extraction, ongoing monitoring, or some combination.

## Inputs

- The task description (natural language or structured `skill` + `inputs`)
- Optional `mode` hint (Flash/Focus/Dive/Monitor)
- Available Internet Skills matching the task pattern (see [concepts/internet-skills.md](../concepts/internet-skills.md))

## Outputs

A **plan**: an ordered set of serializable `PlanStep` objects to hand to the [Router](router.md), along with an estimated retrieval mode if none was specified. The local planner emits a bounded plan identifier, intent classification, optional matched skill name, and concrete step parameters without persisting task content.

## Responsibilities

- Classify task intent (lookup, comparison, monitoring, longitudinal tracking, etc.)
- Choose a [mode](../concepts/retrieval-modes.md) when none was given: `dive` for comparisons, trends, and current topics, otherwise `focus`
- Decide whether a matching Internet Skill template applies
- Produce a plan inspectable through the Python `Planner.plan()` contract, exposed through the authenticated `/plan` endpoint, and reused by `/execute` after approval (see [api/reference/agents.md](../api/reference/agents.md))

## Current local implementation

The local MVP provides deterministic `Planner`, `Plan`, `PlanStep`, and expiring `PlanStore` objects. Built-in matching currently covers comparison, current price/availability lookup, and source-summary tasks. An explicitly named unknown skill fails closed with a validation error; an unmatched task falls back to a conservative focus-style search, extraction, ranking, and synthesis plan. When a task includes an absolute URL and explicitly requests rendering or interaction, the planner changes the bounded URL step to `browser`; ordinary tasks continue to prefer static extraction. `POST /plan` keeps the plan in the memory of that process for 15 minutes (at most 256 plans; a restart deletes them), while `POST /execute` reuses that exact plan instead of silently replanning.

## Optional language model

The planner uses fixed rules, not a language model. If you set `AGENTWEB_REASONING_ENDPOINT`, `AGENTWEB_REASONING_API_KEY`, and `AGENTWEB_REASONING_MODEL`, a model with an OpenAI-compatible API may suggest further search queries in later rounds. It does not write the answer.

## Learning (not implemented)

Each run stores its strategy, mode, evidence score, and time, and `GET /v1/learning/summary` shows them. The planner does not use them yet. The idea is described in [research/economic-model.md](../research/economic-model.md).
