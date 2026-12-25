# Memory (Core Implementation)

Implements [concepts/memory-model.md](../concepts/memory-model.md).

## Parts

- **Snapshots:** the extracted text of a page, stored by organization and address, with a SHA-256 hash. Pages read by `/solve`, crawls, and monitors are stored; `/extract` stores none.
- **Projection:** monitors and crawls also store title, links, tables, names, and JSON data. Monitors use it to compare one field.
- **Diff:** `GET /v1/memory/{target}/diff?from=<hash>&to=<hash>` returns a line diff of two snapshots, at most 100 lines.
- **Reuse:** a URL named in a `/solve` task is taken from memory while its latest snapshot is fresh: 15 minutes to 7 days, depending on the task.

## Good to know

Each different text of a page is stored once:

- An unchanged page keeps the date of its first snapshot. After the reuse period, it is fetched every time until its text changes.
- If a page returns to an earlier text (A, B, then A again), A becomes the latest snapshot again, with the new date. Its first date is not kept.
- Every monitor remembers which version it saw last, so other monitors, crawls, and research on the same page do not hide a change from it.
- Cleanup goes by that first date, so the only snapshot of an old, unchanged page is deleted too. The next monitor check then starts again without a comparison.

## Retention

Nothing is deleted by itself. Run `agentweb gc`, or `agentweb gc --schedule` for the worker; snapshots and crawls older than 90 days are deleted by default. See [operations/data-retention.md](../operations/data-retention.md).

See [api/reference/memory.md](../api/reference/memory.md) for direct access.
