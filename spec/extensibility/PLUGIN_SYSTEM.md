# Plugin System

## Purpose
Generalizes [Connectors](../module-specs/CONNECTOR_SPEC.md) and [Skills](../module-specs/SKILLS_SPEC.md) into a common extension mechanism, so future extension points (custom rankers, custom normalizers for a domain) can reuse the same registration/execution model.

## Registration model
Plugins register a `match` predicate (when do I apply) and one or more hook implementations (what do I do). The [Router](../module-specs/ROUTER_SPEC.md) and [Planner](../module-specs/PLANNER_SPEC.md) consult registered plugins before falling back to default behavior.

Registration happens in Python code and lasts as long as the process ([PLUGIN_API.md](PLUGIN_API.md)).

## Isolation
Hooks run in a thread of the server with a limit of 0.1 seconds. After that the default behavior is used, but the thread itself is not stopped. There is no sandbox: plugin code can use the network and all data of the process. Register only code you have reviewed.

Target, not implemented: a constrained execution context for code supplied by a customer, like [custom ranker](../../docs/guides/custom-rankers.md) logic — no arbitrary network access, bounded execution time — consistent with [../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md).
