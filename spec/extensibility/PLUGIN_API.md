# Plugin API

## Registration interface
```python
engine.plugins.register({
    "name": "my-plugin",
    "version": "1.0",
    "org_id": "development",
    "type": "ranker",            # "connector", "skill", or "ranker"
    "match": lambda context: True,
    "hooks": {"score_override": lambda context: min(1.0, context["base_score"] + 0.1)},
})
```

All six fields are required. `match` and every callable hook receive one argument, a dictionary with the data of the current step. `match` must return exactly `True`. An error in a hook is ignored without a message. Register on the engine's own registry, or call `agentweb.plugins.register_plugin` before engines are created: every new engine starts with a copy of that default registry. There is no HTTP endpoint for plugins.

## Connector-type hooks
`extraction_hints`, `interaction_script`, `ranking_bias`, as a function or a fixed value. The context has `org_id`, `url`, `tool`, and `params` — see [../module-specs/CONNECTOR_SPEC.md](../module-specs/CONNECTOR_SPEC.md).

## Skill-type hooks
`plan_template`, `input_schema`. The context has `org_id`, `task`, and `inputs` — see [../module-specs/SKILLS_SPEC.md](../module-specs/SKILLS_SPEC.md).

## Ranker-type hooks
`score_override(context) -> float`, which replaces the score. The context has `org_id`, `source`, `task_context`, and `base_score` — see [../module-specs/RANKING_SPEC.md](../module-specs/RANKING_SPEC.md).

## Versioning
Plugin API changes follow the same [../api/VERSIONING.md](../api/VERSIONING.md) policy as the public REST API — breaking changes require a major version bump.
