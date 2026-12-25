# Internet Skills

Internet Skills are reusable plan templates for recurring kinds of tasks. Three are built in:

| Skill | Used for | Default mode |
|---|---|---|
| `comparison` | Comparing products, services, or tools | `dive` |
| `price_lookup` | Current prices and availability | `focus` |
| `source_summary` | Summarizing a source or topic | `focus` |

AgentWeb picks a skill from the words of the task, or you name one. An unknown name is an error. Skills for company research, competitor monitoring, or release tracking are not built in; you can add your own in Python.

Skills act as a bridge between generic orchestration and domain-specific outcomes: they fix the steps, the default mode, and the output format for a kind of task. AgentWeb does not create or improve skills by itself.

```bash
curl -s http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "Compare SQLite, DuckDB, and PostgreSQL", "skill": "comparison"}'
```

See [guides/creating-skills.md](../guides/creating-skills.md) for how to define a custom skill, and [core/planner.md](../core/planner.md) for how a skill is chosen.
