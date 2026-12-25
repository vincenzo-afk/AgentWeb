# Skills Spec

## Purpose
Reusable strategy templates for recurring task classes. See [docs/concepts/internet-skills.md](../../docs/concepts/internet-skills.md) and [docs/guides/creating-skills.md](../../docs/guides/creating-skills.md).

## Interface
```
Skill {
  name: string
  description: string
  input_schema: Schema
  plan_template: PlanTemplate
  keywords: string[]
  success_rate: number     # 0-1, fixed at registration
  default_mode: string
}
engine.planner.skills.register(skill: Skill) -> void
engine.planner.skills.match(task: string) -> Skill | null
```

Built in: `comparison` (mode `dive`), `price_lookup`, and `source_summary`. Skills live in the process. `register_skill` and `match_skill` use a default registry; every new engine starts with a copy of it. `input_schema` is a description; inputs are not validated against it.

## Matching
A skill matches when enough of its keywords occur in the task. Without a keyword match, word similarity with the descriptions is used ([../data/VECTOR_STORE.md](../data/VECTOR_STORE.md)). Ties are broken toward the higher `success_rate`. This number is not learned: recorded outcomes do not change it (see [../../docs/research/economic-model.md](../../docs/research/economic-model.md) for the learning-loop idea).

## Promotion to built-in library (target, not implemented)
Skills with consistently high output quality and low cost across many organizations are candidates for promotion into AgentWeb's built-in skill library, subject to privacy review (no organization-specific task content is generalized without consent).
