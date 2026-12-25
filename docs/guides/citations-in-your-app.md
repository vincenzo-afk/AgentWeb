# Citations in Your App

How to show AgentWeb's [citation data](../api/citations.md) to your users. The samples use a response of `POST /v1/solve`, requested by your backend.

## A list of sources

Without `max_chars`, the response contains every source it considered, and `cited` marks the ones the answer uses. With `max_chars`, it contains only the cited sources and leaves the field out. This component handles both:

```jsx
function Answer({ result }) {
  return (
    <div>
      <p style={{ whiteSpace: "pre-wrap" }}>{result.answer}</p>
      <ul>
        {result.sources.filter((s) => s.cited !== false).map((s) => (
          <li key={s.id}>
            <a href={s.url}>{s.title || s.url}</a> (trust: {Math.round(s.trust_score * 100)}%)
          </li>
        ))}
      </ul>
    </div>
  );
}
```

## Inline citation markers

Each entry in `citations` connects a part of the answer to its sources. `claim_span` holds the start and end position, counted in Unicode code points. JavaScript counts differently, so convert the answer with `Array.from` first:

```js
function withMarkers(result) {
  const numbers = new Map(result.sources.map((source, index) => [source.id, index + 1]));
  const characters = Array.from(result.answer);
  let output = "";
  let position = 0;
  for (const { claim_span: [, end], source_ids } of result.citations) {
    output += characters.slice(position, end).join("");
    output += source_ids.map((id) => `[${numbers.get(id)}]`).join("");
    position = end;
  }
  return output + characters.slice(position).join("");
}
```

This lets a user go from a claim to its evidence, in line with the [explainability](../concepts/explainability.md) principle. The answer contains text from web pages, so escape it like any other untrusted input.

## Handling weak results

- If `insufficient_evidence` is `true`, say that no reliable answer was found.
- Show `evidence_gaps`, which names what the sources did not cover.
- If `conflicts` is not empty, the sources give different values. Show them side by side.
- `trust_score` is a simple rule based on the address of a page. A high value does not prove that a claim is true.
