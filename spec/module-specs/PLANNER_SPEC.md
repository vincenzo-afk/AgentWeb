# Planner Spec

## Purpose
Classify task intent and produce an executable plan. See [docs/core/planner.md](../../docs/core/planner.md) for the conceptual overview.

## Interface
```
plan(task: string, mode?: Mode, skill?: string, inputs?: object, org_id: string) -> Plan
```

## Plan object
```json
{ "id": "plan_abc", "steps": [{ "type": "search", "params": {...} }], "estimated_mode": "focus", "intent": "lookup", "skill": null }
```

## Algorithm (summary)
1. Match task against known [Skills](SKILLS_SPEC.md) templates; if matched, use the skill's plan template.
2. Otherwise, classify intent (lookup / comparison / monitoring / longitudinal) with fixed keyword rules. No model is used; `lookup` is the default.
3. Set `estimated_mode` if not provided: `dive` for comparisons, history over time, and words such as "latest" or "breaking", otherwise `focus`. `flash` is never chosen automatically.
4. Emit step sequence for the [Router](ROUTER_SPEC.md).

## Failure modes
No matching skill and no matching keyword → default to a conservative `focus`-equivalent plan rather than failing. See [../resilience/EDGE_CASES.md](../resilience/EDGE_CASES.md).

## Testing
See [../testing/UNIT_TESTS.md](../testing/UNIT_TESTS.md) for test requirements.

## Stored plans
`POST /plan` keeps a plan in memory for 15 minutes, at most 256 of them. `POST /execute` runs it and can be repeated until it expires. A restart loses all plans.
