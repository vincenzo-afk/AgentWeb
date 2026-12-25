# Object Model

Objects as the code returns them. `?` marks fields that are left out when empty.

```
Snapshot { org_id, target, content_hash, content, captured_at }
Diff { org_id, target, from_hash, to_hash, changed, summary, changes }
Entity { id, org_id, type, name, attributes, confidence, source_ids, created_at, updated_at }
Relation { id, from, to, relation, confidence, source_ids, observations, created_at, updated_at }
Source { id, url, title, snippet, trust_score, cited, published_at?, content_type?, extraction_confidence?, structured_data? }
Citation { claim_span, source_ids }
Plan { id, steps, estimated_mode, intent, skill }
ToolCall { tool, params }
ExecutionTrace { execution_id, org_id, created_at, status, spans }
Monitor { id, org_id, task, status, frequency, target_url?, webhook_url?, change_policy?, last_checked_at?, last_change_at?,
          last_event?, last_error?, last_delivery_id?, last_delivery_status?, last_delivery_attempts, last_delivery_error? }
Workflow { id, org_id, name, monitor_id, event, task_template, mode, status, created_at, updated_at }
WorkflowRun { id, workflow_id, org_id, monitor_id, event, status, execution_id, error, created_at, completed_at }
```

`Diff.summary` is `content changed` or `no change`; `changes` holds the first 100 lines of a unified diff. `claim_span` is a start and end position in `answer`.

See [../architecture/DATA_FLOW.md](../architecture/DATA_FLOW.md) for how these objects move through the pipeline, and [ER_DIAGRAM.md](ER_DIAGRAM.md) for the graph-specific detail on `Entity`/`Relation`.
