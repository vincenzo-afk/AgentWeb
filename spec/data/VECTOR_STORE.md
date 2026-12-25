# Vector Store

## Purpose

Similarity search in two places:

1. **Skill matching** — a fallback when no [Skill](../module-specs/SKILLS_SPEC.md) keyword matches a task (similarity of at least 0.50).
2. **Entity resolution** — finds an existing [graph](../module-specs/GRAPH_SPEC.md) entity of the same type with nearly the same name (at least 0.90) before a new one is created, for example "Company X" written with different punctuation.

## Implementation

`src/agentweb/vector_store.py` counts hashed words in 64 dimensions. It is deterministic and needs no model or service, but it compares words, not meaning: synonyms are not similar. Semantic embeddings or a vector database are targets, not implemented.

## Interface

```
embed(text: str) -> Vector
upsert(namespace: str, item_id: str, text: str, metadata: dict | None) -> None
nearest(vector: Vector, k: int = 10, namespace: str = "") -> list[Match]
```

## Namespaces

`skills` (in memory) and `entities:<org_id>` (in SQLite), so similarity search doesn't cross-contaminate between uses or organizations.
