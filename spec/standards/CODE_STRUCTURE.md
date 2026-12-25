# Code Structure

The implementation is one flat Python package, `src/agentweb/`:

| Area | Files |
|---|---|
| Servers and command line | `api.py`, `mcp_server.py`, `cli.py`, `maintenance.py` |
| Connection of all parts | `engine.py`, `models.py`, `errors.py` |
| Planning | `planner.py`, `router.py`, `skills.py`, `adaptive.py`, `quality.py`, `model_router.py` |
| Search | `search.py`, `web_search.py`, `mode_connectors.py` |
| Page access | `fetch.py`, `crawler.py`, `browser.py`, `browser_pool.py`, `browser_sessions.py`, `obscura.py`, `trust_engine.py` |
| Content | `parser.py`, `documents.py`, `normalizer.py` |
| Memory and knowledge | `memory.py`, `graph.py`, `vector_store.py`, `learning.py` |
| Answers | `ranking.py`, `synthesis.py`, `framework_comparison.py`, `compaction.py` |
| Background work | `scheduler.py`, `workflows.py`, `alerting.py` |
| Extension | `connectors.py`, `plugins.py` |
| Security | `auth.py`, `credentials.py`, `secrets.py`, `redaction.py` |
| Storage | `sqlite_utils.py`, `rdbms.py`, `migrations.py` |
| Observability | `trace.py`, `metrics.py`, `structured_logging.py` |

Tests are in `tests/`, checks in `scripts/`, evaluation tasks in `evals/`, JSON Schemas in `schemas/`, and the OpenAPI document in `openapi/`.

New modules go into the same package. Add them to [../architecture/MODULES.md](../architecture/MODULES.md), so that code and spec match. A split into folders per tier was the original suggestion and has not been made.
