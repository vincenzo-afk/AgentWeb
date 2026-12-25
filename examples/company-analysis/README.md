# Example: Company Analysis

Cited company research in `dive` mode, which reads more sources and can take about two minutes.

```js
const response = await fetch("http://127.0.0.1:8000/v1/solve", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    task: "Research Mozilla: funding, leadership, and recent product launches",
    mode: "dive"
  })
});
const result = await response.json();
if (!response.ok) throw new Error(result.error.message);

console.log(result.answer);
for (const source of result.sources.filter((item) => item.cited)) {
  console.log(source.trust_score, source.url);
}
if (result.insufficient_evidence || result.evidence_gaps.length) {
  console.log("Gaps:", result.evidence_gaps);
}
```

The answer quotes passages from the sources. For a written report, pass it to a language model together with the sources.

See [guides/citations-in-your-app.md](../../docs/guides/citations-in-your-app.md) for showing the cited sources in a user interface.
