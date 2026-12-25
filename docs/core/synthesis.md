# Synthesis

Synthesis builds the answer from the ranked sources. It quotes passages; it does not write new text, and it uses no language model. If you want a flowing answer, give the result to your own model.

## Output formats

Set `output_format` in `/solve` or `/execute`:

| Format | Result |
|---|---|
| `text` | A numbered list of sources with the matching passage and, where useful, a table row or video detail |
| `comparison` | A table of sources, trust scores, and evidence |
| `timeline` | A list of sources with their evidence, in ranking order; it is not sorted by date |
| `json` | The same evidence as JSON |

Without the option, a matching [skill](../concepts/internet-skills.md) decides, else `text`. Comparisons of AI agent frameworks have their own format with one row per framework and a list of gaps.

`comparison`, `timeline`, and `json` also fill `structured_output`.

## Citations

Every line of the answer has a citation with its position in the text and the IDs of its sources. Lines about all sources, such as the heading, cite all of them. See [api/citations.md](../api/citations.md).

## Missing or conflicting evidence

- With no usable source, or an evidence score below 0.25, the answer says so and `insufficient_evidence` is `true`.
- For certain factual questions the answer is withheld if no source states the fact.
- `evidence_gaps` lists what is missing, including words of the task that no quoted source mentions.
- If general web search was unavailable, the answer says so.
- `conflicts` lists different prices and different availability statements. Other contradictions are not detected.

See the [Trust Model](../concepts/trust-model.md) for how sources are scored.
