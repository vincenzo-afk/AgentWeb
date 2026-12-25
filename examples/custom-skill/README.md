# Example: Custom Skill

A reusable [Internet Skill](../../docs/concepts/internet-skills.md) for a recurring kind of task, called by name. Skills are registered in Python when the server starts; there is no HTTP endpoint to create them.

Save this as `server.py` and run it with the Python that has AgentWeb installed. It replaces the `agentweb` command:

```python
from agentweb import Skill, create_server

server = create_server(port=8000)
server.engine.planner.skills.register(
    Skill(
        name="compare-products",
        description="Compare products on price, availability, and key specifications",
        input_schema={"type": "object"},
        default_mode="dive",
        plan_template=(
            {"type": "search", "params": {"limit": 10, "freshness": "month"}},
            {"type": "rank"},
            {"type": "synthesize", "params": {"output_format": "comparison"}},
        ),
    )
)
print("Listening on http://127.0.0.1:8000")
try:
    server.serve_forever()
except KeyboardInterrupt:
    server.server_close()
```

Then call the skill by name:

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "Compare Raspberry Pi 5 and Orange Pi 5 on price and specifications", "skill": "compare-products"}'
```

`task` is always required, because the search uses its words. The answer is a table of sources with their evidence.

See [guides/creating-skills.md](../../docs/guides/creating-skills.md) for what a template can contain.
