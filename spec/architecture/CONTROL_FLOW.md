# Control Flow

## Branching logic in the `solve` pipeline

- **Mode not specified** → Planner selects mode based on task classification (see [../module-specs/PLANNER_SPEC.md](../module-specs/PLANNER_SPEC.md)).
- **Skill matched** → Router follows the skill's plan template rather than freeform planning.
- **Static fetch insufficient** → the engine renders the page with a browser (see [../module-specs/BROWSER_SPEC.md](../module-specs/BROWSER_SPEC.md)).
- **Memory hit (a fresh snapshot of a URL named in the task)** → skip the fetch and use the stored text.
- **Evidence not sufficient after a search round** → search again with new queries until the budget of the mode is used ([../module-specs/SEARCH_SPEC.md](../module-specs/SEARCH_SPEC.md)).
- **Source fails/times out** → retry per [../resilience/RETRY_POLICY.md](../resilience/RETRY_POLICY.md); if exhausted, exclude source and continue with remaining evidence rather than failing the whole run.
- **Insufficient evidence for synthesis** → Synthesis surfaces uncertainty explicitly rather than fabricating a confident answer (see [../module-specs/SYNTHESIS_SPEC.md](../module-specs/SYNTHESIS_SPEC.md)).

See [../resilience/FAILURE_MODES.md](../resilience/FAILURE_MODES.md) for the full failure taxonomy these branches guard against.
