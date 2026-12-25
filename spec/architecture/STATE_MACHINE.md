# State Machine

## Run states (`solve`)

This is a logical model. A run happens inside one request; its state is not stored and cannot be queried. The caller sees either the complete result or an error.

```
queued → planning → executing → ranking → synthesizing → complete
                                                        └─▶ failed
```

## Monitor states (`observe`)

Today a monitor is `active` until `DELETE /observe/{id}` deletes it. `paused` and `cancelled` are a design, not implemented. ([Workflows](../api/REQUEST_SCHEMA.md) can be paused and resumed.)

```
active ⇄ paused
active → cancelled
active → (per check) checking → active
```

## Job states

```
pending → leased → pending     (monitor check done, next one scheduled)
             ├─▶ cancelled   (one-time job done, or its monitor was deleted)
             ├─▶ pending   (retry)
             └─▶ dead_letter
```

| State | Meaning |
|---|---|
| `queued` | Accepted, not yet planned |
| `planning` | Planner is producing a plan |
| `executing` | Execution workers are gathering evidence |
| `ranking` | Trust/ranking scoring in progress |
| `synthesizing` | Final answer generation |
| `complete` | Result available |
| `failed` | Unrecoverable error; see [../resilience/FAILURE_RECOVERY.md](../resilience/FAILURE_RECOVERY.md) |
| `active` (monitor) | Scheduled checks running normally |
| `paused` (monitor) | Checks suspended, resumable (design) |
| `cancelled` (monitor) | Terminated, not resumable (design) |

See [../api/RESPONSE_SCHEMA.md](../api/RESPONSE_SCHEMA.md) for how state surfaces in API responses.
