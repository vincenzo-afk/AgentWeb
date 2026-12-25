# Ranking

Ranking orders the sources and decides which ones the answer quotes. It uses fixed rules, so the same sources always get the same order, apart from their age.

## Score

| Part | Weight | Meaning |
|---|---|---|
| Relevance | 0.35 | How well title and text match the task |
| Trust score | 0.35 | A rule about the address; see [Trust Model](../concepts/trust-model.md) |
| Date | 0.10 | From 1.0 (one day old) down to 0.25 (over a year); 0.5 if unknown |
| Corroboration | 0.10 | A small bonus for each other site that shares several details with the source |
| Content type | 0.05 | HTML, plain text, and PDF count more than others |
| Extraction confidence | 0.05 | How well the page could be read |

Then some corrections apply:

- Questions about documentation, APIs, or releases favour a list of known official documentation sites. For some products, such as LangGraph or Python asyncio, other sites lose points.
- Questions such as "what is" or "capital of" favour sources that state the fact, structured data, and Wikipedia.
- A matching [connector](../guides/building-connectors.md) can add or take away up to 0.15.
- A ranker plugin can replace the score.

## Selection

A source is quoted when its score is at least 0.25 and its relevance is not far below the best one. URLs named in the task skip the relevance check. An answer quotes at most two pages each from GitHub, Stack Overflow, Hacker News, and Reddit, and one from Wikidata.

The internal score is not in the response. You see `trust_score` and `cited` for each source, and the chosen IDs in `actions`.

## Your own ranking

Rankers are Python functions registered when your program starts, for one organization. There is no ranking option in HTTP requests. See [guides/custom-rankers.md](../guides/custom-rankers.md) and [guides/plugins.md](../guides/plugins.md).
