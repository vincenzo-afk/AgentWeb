# Synthesis Spec

## Purpose
Produce the final grounded, cited output. See [docs/core/synthesis.md](../../docs/core/synthesis.md) and [docs/api/citations.md](../../docs/api/citations.md).

## Interface
```
synthesize(ranked_sources: RankedSource[], task: string, output_format: string = "text") -> SynthesisResult
```

The answer is assembled from passages of the sources by fixed rules. No language model writes it. `output_format` is `text`, `comparison`, `timeline`, or `json`.

## Output guarantee
Every line that states something from a source must map to at least one cited source via a `claim_span → source_ids` mapping. See [../api/RESPONSE_SCHEMA.md](../api/RESPONSE_SCHEMA.md).

## Handling conflicting evidence
When sources disagree, synthesis surfaces the disagreement explicitly (e.g., "Source A reports X; Source B reports Y") rather than silently picking one. Today this works for differing prices and availability only; other contradictions are not detected. See [docs/concepts/trust-model.md](../../docs/concepts/trust-model.md).

## Handling insufficient evidence
If there are no included sources or the evidence score is below 0.25, return a partial answer with an explicit `insufficient_evidence` flag rather than fabricating content.
