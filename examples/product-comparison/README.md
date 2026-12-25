# Example: Product Comparison

Compares options and returns the evidence as a table.

```js
const response = await fetch("http://127.0.0.1:8000/v1/solve", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    task: "Compare Raspberry Pi 5 and Orange Pi 5 on price and specifications",
    mode: "focus",
    output_format: "comparison"
  })
});
const result = await response.json();
if (!response.ok) throw new Error(result.error.message);

console.log(result.answer); // Markdown table: source, trust, evidence
console.log(result.conflicts); // values on which the sources disagree
```

The table has one row for each source, not one for each product. Prices change quickly, so check the cited page before you rely on one.

If you repeat this kind of task, define a [custom skill](../custom-skill/); see [docs/guides/creating-skills.md](../../docs/guides/creating-skills.md).
