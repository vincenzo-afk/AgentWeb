# Connector Spec

## Purpose
Site-specific extraction/interaction logic layered on top of generic Search/Browser/Extract behavior. See [docs/guides/building-connectors.md](../../docs/guides/building-connectors.md).

## Interface
```
Connector {
  name: string
  pattern: string                  # domain, or domain and path prefix
  extraction_hints?: object
  interaction_script?: Action[]
  ranking_bias?: { boost?: string[], penalize?: string[] }
  match(url: string) -> bool
}
```

## Registration
`engine.router.connectors.register(Connector(...))` in Python code at startup. Connectors live in the memory of the process; there is no HTTP endpoint for them and none is built in. The [Router](ROUTER_SPEC.md) looks for a matching connector for each extract and browser step, that is, for URLs named in the task or in `inputs`. It does not apply connectors to pages found by search.

`interaction_script` is used only for a browser step without actions of its own. `ranking_bias` changes a score by at most 0.15 in each direction.

## Priority
When multiple connectors match, the longest pattern wins.

The site-specific search sources of `src/agentweb/mode_connectors.py` are something else; see [SEARCH_SPEC.md](SEARCH_SPEC.md).
