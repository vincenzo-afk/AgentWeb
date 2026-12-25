# Examples

Short samples for real workflows. Each folder contains one README with code to copy; there are no separate programs.

All samples need a running local server, except [custom-skill](custom-skill/), which starts its own. Install AgentWeb as described in [Installation](../docs/getting-started/installation.md), then run:

```bash
agentweb
```

JavaScript samples need Node.js 18 or newer and no packages. Save them as `example.mjs` and run `node example.mjs`. Python samples use only the standard library and AgentWeb. If your server has an API key, add an `Authorization: Bearer` header to each request, as shown in [docs/sdk](../docs/sdk/index.md).

| Example | Demonstrates |
|---|---|
| [research-agent](research-agent/) | Planning, reviewing, and running research in separate steps |
| [monitoring-agent](monitoring-agent/) | Watching a page and receiving signed webhooks |
| [company-analysis](company-analysis/) | Longer company research with citations, using `dive` mode |
| [product-comparison](product-comparison/) | Comparing options in a table |
| [visa-slot-tracker](visa-slot-tracker/) | Frequent checks of an availability page |
| [docs-watcher](docs-watcher/) | Watching release notes, and researching each change |
| [browser-flow](browser-flow/) | Explicit steps in a browser |
| [custom-skill](custom-skill/) | Defining and using a custom [Internet Skill](../docs/concepts/internet-skills.md) |

If you are new to AgentWeb, read [docs/getting-started](../docs/getting-started/index.md) first.
