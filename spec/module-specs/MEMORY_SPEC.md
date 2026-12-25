# Memory Spec

## Purpose
Snapshot, hash, compare, and reuse prior page/content state. See [docs/core/memory.md](../../docs/core/memory.md) and [docs/concepts/memory-model.md](../../docs/concepts/memory-model.md).

## Interface
```
snapshot(target: string, content: string, captured_at: string, org_id: string, structured_data?: object) -> Snapshot
diff(target: string, from_hash: string, to_hash: string, org_id: string) -> Diff
get_latest(target: string, org_id: string) -> Snapshot | null
```
`MemoryStore` in `src/agentweb/memory.py` also holds monitors, jobs, idempotency records, usage, and crawl history.

## Storage model
The key is organization, target, and the SHA-256 of the page text; see [../data/STORAGE_SPEC.md](../data/STORAGE_SPEC.md) and [../data/OBJECT_MODEL.md](../data/OBJECT_MODEL.md). Snapshots are written by `solve`, monitors, and the crawler, not by `/extract` or `/search`.

## Reuse policy
`solve` reuses a stored page only for a URL that the task names, and only while it is fresh enough. The words of the task decide:

| Task mentions | Reuse for |
|---|---|
| "latest" or "current" and similar | 15 minutes |
| price or stock | 1 hour |
| history | 7 days |
| none of these | 24 hours |

`AGENTWEB_MEMORY_REUSE_ENABLED=0` turns reuse off. The windows cannot be configured. Pages found by search are fetched again.

## Returning content
Unchanged content adds nothing. When a page returns to content it had before, that content is stored again as the latest version and its older record is removed, so the history shows the later date only.

## Retention
See [../../docs/operations/data-retention.md](../../docs/operations/data-retention.md).
