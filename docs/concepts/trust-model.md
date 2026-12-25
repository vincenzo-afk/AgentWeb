# Trust Model

Every source has a `trust_score` between 0 and 1. It is a simple rule about the address, not a judgment of the content:

| Signal | Points |
|---|---|
| Starting value | 0.55 |
| Host ends in `.gov` or `.edu` | +0.30 |
| Host ends in `.org` | +0.10 |
| The page has a title | +0.05 |
| The address uses `https` | +0.05 |

So a `.gov` page is not proven right, and a good company page scores no higher than any other `https` site. Reputation, past reliability, and authorship are not measured. Check important claims yourself.

## From trust to selection

The trust score is one part of the [ranking](../core/ranking.md), next to relevance, date, and content type. AgentWeb also checks the evidence as a whole:

- **Evidence gate:** research continues until enough different sites cover the question, or a limit is reached.
- **Factual gate:** for some factual questions (for example a capital, a population, or a boiling point) the answer is withheld when no quoted source contains such a fact.
- **Conflicts:** different prices or availability statements in the quoted sources are listed.

## What a response shows

- `trust_score` and `cited` on every source
- `evidence_score`, `insufficient_evidence`, `evidence_gaps`, and `conflicts` for the whole answer
- `selection_logic` and `research_trace` for how the sources were chosen

```bash
curl -s http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "What is the population of Iceland?"}' \
  | python -c "import json,sys; [print(s['trust_score'], s['cited'], s['url']) for s in json.load(sys.stdin)['sources']]"
```

You can change the order of sources in your own installation; see [guides/source-trust-tuning.md](../guides/source-trust-tuning.md). The checks that decide whether a page may be fetched at all are described in [core/trust-and-safety.md](../core/trust-and-safety.md).
