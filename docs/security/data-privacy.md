# Data Privacy

You run AgentWeb yourself, so its database stays with you. The project receives no data from your installation.

## What is stored

In the [database file](../core/storage.md), which is not encrypted as a whole:

- Texts of pages that were read, including parts that you may not own
- The tasks of monitors and workflows, and short summaries of research runs, which can contain the task text
- Complete responses to requests with an idempotency key, for at least 24 hours
- Names and connections found on pages
- Usage counts, audit events, and hashed API keys
- Browser credentials and session states, encrypted

Secrets in addresses and common forms of keys and passwords are removed from traces and logs. This works by pattern and can miss some, so do not put secrets or personal data into a task.

## What is sent to others

- **Search services** receive your question or parts of it. Which ones depends on your keys and on the kind of question: Brave, Tavily, Exa, TinyFish, your SearXNG, and public sources such as Wikipedia, GitHub, Stack Exchange, or arXiv. Without a key, keyless Tavily is used; turn it off with `AGENTWEB_KEYLESS_SEARCH=0`.
- **Websites** see a request from your server's address, with AgentWeb's name.
- **The Internet Archive** receives the address of a page that no longer loads. Turn it off with `AGENTWEB_ARCHIVE_FALLBACK=0`.
- **YouTube and noembed.com** receive the address of a video whose page could not be read.
- **A language model**, only if you set the `AGENTWEB_REASONING_*` variables, receives the task and the search queries.

## Separation of organizations

In the HTTP API every key belongs to an organization, and data is limited to it: another organization's key gets "not found". Nothing is shared between organizations, including the graph.

The MCP server and requests without a key all use the organization `development`. Everyone who uses the same MCP server sees the same monitors.

## Deleting data

See [operations/data-retention.md](../operations/data-retention.md) for cleanup and for `DELETE /v1/admin/data`, including what it does not delete.

For regulated data, read [compliance-notes.md](compliance-notes.md) first.
