# Outcomes over Tools

Most internet retrieval products expose tools — `search()`, `crawl()`, `browser.extract()` — and leave orchestration to the developer. AgentWeb inverts this: developers describe an **outcome** (research a company, compare products, monitor a competitor) and the platform decides which tools to use, in what order, and how to combine results.

```bash
# Tool-first: you decide each step
curl -s http://127.0.0.1:8000/v1/search -H "Content-Type: application/json" -d '{"query": "python 3.13 release notes"}'
curl -s http://127.0.0.1:8000/v1/extract -H "Content-Type: application/json" -d '{"url": "https://docs.python.org/3/whatsnew/3.13.html"}'

# Outcome-first: AgentWeb searches, reads, ranks, and cites
curl -s http://127.0.0.1:8000/v1/solve -H "Content-Type: application/json" -d '{"task": "What is new in Python 3.13?"}'
```

This doesn't remove low-level control — advanced users can still call search, crawl, browser, and extract directly (see [api/reference](../api/index.md)) — but the default path optimizes for describing *what* you want, not *how* to get it.

AgentWeb records how well each strategy worked (see [api/reference/learning.md](../api/reference/learning.md)), but it does not yet change its plans because of it. Reusable plans are written by people as [Internet Skills](internet-skills.md).
