# Memory Model

AgentWeb keeps the text of pages it has read. It uses these snapshots in two ways:

- **Reuse.** If your task names a URL that was read recently, `/solve` uses the stored text instead of fetching the page again.
- **Change detection.** A monitor compares the new text of a page with the previous snapshot.

```
Page -> text -> SHA-256 hash -> store if new -> reuse while fresh, or compare
```

How long a snapshot counts as fresh depends on words in the task:

| Task is about | Reused for |
|---|---|
| price, cost, stock, availability, sale | 1 hour |
| latest, today, current, breaking | 15 minutes |
| history, historical, background | 7 days |
| anything else | 24 hours |

Limits to know:

- Pages found by search are always fetched again. Only URLs in the task are reused.
- Pages are fetched and stored as a whole. There is no partial refresh of changed sections.
- `/extract` and monitor checks always fetch the live page.

Set `AGENTWEB_MEMORY_REUSE_ENABLED=0` to turn reuse off.

See [core/memory.md](../core/memory.md) for the implementation and [api/reference/memory.md](../api/reference/memory.md) to read stored snapshots.
