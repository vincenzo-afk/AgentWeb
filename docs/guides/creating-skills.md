# Creating Skills

An [Internet Skill](../concepts/internet-skills.md) is a reusable plan for a recurring kind of task.

## Built-in skills

AgentWeb includes `comparison`, `price_lookup`, and `source_summary`. Name one in a request, or let the planner match one from the words of the task:

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "Raspberry Pi 5 and Orange Pi 5", "skill": "comparison"}'
```

An unknown skill name is an error. It never silently changes the strategy. Matching by words is deterministic; when two skills match equally well, the one with the higher `success_rate` wins.

## Define a skill

Skills are Python objects, registered on the engine at startup. No HTTP endpoint creates them.

```python
from agentweb import AgentWebEngine, Skill

engine = AgentWebEngine()
engine.planner.skills.register(
    Skill(
        name="release-news",
        description="Find recent release announcements for a software project",
        keywords=("release", "changelog", "announcement"),
        input_schema={"type": "object"},
        default_mode="focus",
        plan_template=(
            {"type": "search", "params": {"limit": 10, "freshness": "month"}},
            {"type": "rank"},
            {"type": "synthesize", "params": {"output_format": "timeline"}},
        ),
    )
)

result = engine.solve("Django release announcements", skill="release-news")
print(result.answer)
```

Register on `engine.planner.skills`, as shown, for one engine. Skills registered with `register_skill` before an engine is created are copied into every new engine.

To offer a skill through the HTTP server, use `create_server()` and register on `server.engine.planner.skills`; see the [custom-skill example](../../examples/custom-skill/).

## What a plan template can contain

| Step | Parameters with an effect |
|---|---|
| `search` | `limit`, `freshness` (`day`, `week`, `month`, or `year`), and `query_count`. |
| `extract` | Reads the page addresses written in the task. Without an address it does nothing. |
| `rank` | None. |
| `synthesize` | `output_format`: `text`, `comparison`, `timeline`, or `json`. |

Ranking and synthesis always run, in this order. A template without a `search` step does not search. Any other step type is an error.

`input_schema` describes the inputs but is not enforced. `task` is always required and supplies the search words; `inputs` do not change the search.

## Guidelines

- Keep skills narrow, instead of covering every variant of a task in one skill.
- Do not put task content or private data into a template. The task is supplied at planning time and is not stored in the registry.
- A skill also works with `/plan` followed by `/execute`, so a person can approve the plan first. Plans belong to one organization, expire after 15 minutes, and are never written to disk.
- An organization-specific [skill plugin](plugins.md) supplies a template when no registered skill matches.
- `GET /v1/learning/summary` compares strategies by success, evidence, and latency. It contains no task text.
