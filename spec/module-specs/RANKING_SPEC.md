# Ranking Spec

## Purpose
Score sources/evidence for reliability and relevance. See [docs/core/ranking.md](../../docs/core/ranking.md) and [docs/concepts/trust-model.md](../../docs/concepts/trust-model.md).

## Interface
```
rank(sources: Source[], task_context: string, source_biases?, plugins?, org_id, pinned?) -> RankedSource[]
RankedSource { source, score, include }
```

## Score
A fixed formula with a result from 0 to 1:

| Signal | Weight |
|---|---|
| `trust_score` of the source | 0.35 |
| Relevance to the task, by words | 0.35 |
| Corroboration: number of other sites that share several details with the source | 0.10 |
| Recency | 0.10 |
| Content type | 0.05 |
| Extraction confidence (from [EXTRACTOR_SPEC.md](EXTRACTOR_SPEC.md)) | 0.05 |

Official documentation and answer-bearing pages of simple factual questions get a bonus. Connectors and ranker plugins can change the score ([docs/guides/custom-rankers.md](../../docs/guides/custom-rankers.md)).

`trust_score` depends only on the address and title: 0.55, plus 0.30 for `.gov` and `.edu`, 0.10 for `.org`, 0.05 for a title, and 0.05 for `https`, at most 0.99. It is a rough signal, not a reputation database.

## Output
A source is included for [SYNTHESIS_SPEC.md](SYNTHESIS_SPEC.md) when its score is at least 0.25 and its relevance is at least 45% of the best one. Sources named in the task are not held to the relevance rule.

## Not implemented
Detection of syndicated copies, and calibration against labeled data.

## Relationship to Trust Engine
Ranking scores *relevance/reliability* for ordering; [TRUST_ENGINE_SPEC.md](TRUST_ENGINE_SPEC.md) gates *whether a source should be touched/used at all*.
