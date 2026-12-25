# Types

The main request and response shapes in TypeScript. AgentWeb does not publish these as a package; copy what you need. Names match the JSON of the HTTP API.

```ts
type Mode = "flash" | "focus" | "dive" | "monitor";

interface SolveRequest {
  task: string; // 1 to 2,000 characters
  mode?: Mode; // chosen by the planner when omitted
  skill?: string;
  inputs?: Record<string, unknown>;
  graph_query?: Record<string, unknown>;
  output_format?: "text" | "comparison" | "timeline" | "json";
  max_chars?: number; // 1,200 to 40,000; requests a compact response
  include_all_evidence?: boolean;
  idempotency_key?: string;
}

interface ObserveRequest {
  task: string; // must contain the URL to watch
  frequency?: "minutely" | "hourly" | "daily"; // default: hourly
  webhook_url?: string;
  change_policy?: Record<string, unknown>;
  idempotency_key?: string;
}

interface Source {
  id: string;
  url: string;
  title?: string;
  snippet?: string;
  trust_score: number; // 0 to 1
  cited?: boolean; // absent in compact responses
  published_at?: string;
  content_type?: string;
  extraction_confidence?: number;
  structured_data?: Record<string, unknown>;
}

interface Citation {
  claim_span: [number, number]; // start and end in answer, counted in Unicode code points
  source_ids: string[];
}

interface SolveResponse {
  execution_id: string;
  mode: Mode;
  answer: string;
  sources: Source[];
  citations: Citation[];
  insufficient_evidence: boolean;
  evidence_score: number;
  evidence_gaps?: string[];
  stop_reason?: string;
  // Only without max_chars:
  created_at?: string;
  output_format?: string;
  structured_output?: Record<string, unknown>;
  plan?: Record<string, unknown>;
  actions?: Record<string, unknown>[];
  selection_logic?: Record<string, unknown>;
  research_trace?: Record<string, unknown>;
  next_research_actions?: string[];
  // Only with max_chars:
  next_step?: string;
  truncated?: boolean;
  answer_truncated?: boolean;
}

interface Monitor {
  id: string;
  task: string;
  status: string;
  frequency: "minutely" | "hourly" | "daily";
  target_url?: string;
  webhook_url?: string;
  change_policy?: Record<string, unknown>;
  last_checked_at?: string;
  last_change_at?: string;
  last_event?: "change_detected" | "no_change" | "check_failed";
  last_error?: string;
  last_delivery_status?: string;
  last_delivery_attempts: number;
  last_delivery_error?: string;
  org_id: string;
}

interface ErrorResponse {
  error: { type: string; message: string; request_id?: string };
}
```

Successful JSON objects also carry `_meta` with `request_id`, `api_version`, `path`, and `deprecated`. Fields without a value are left out rather than sent as `null`.

See [api/responses.md](../api/responses.md) and [api/citations.md](../api/citations.md) for explanations. In Python, the same shapes are dataclasses in [`agentweb.models`](../../src/agentweb/models.py).
