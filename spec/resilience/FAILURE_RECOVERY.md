# Failure Recovery

## Run-level recovery
Failed pages and sources do not fail a run; they appear as degraded `actions` in the response. If the run itself ends with an error, the caller gets the error object with a `request_id` and an `execution_id`. The trace under that ID has the status `failed` and names the error.

Target, not implemented: a failed run (see [../architecture/STATE_MACHINE.md](../architecture/STATE_MACHINE.md)) should still store whatever partial execution trace exists, so the caller can inspect what happened via [../../docs/getting-started/debugging-basics.md](../../docs/getting-started/debugging-basics.md).

## Monitor-level recovery
A monitor experiencing repeated `check_failed` events (see [FAILURE_MODES.md](FAILURE_MODES.md)) does not auto-cancel; it continues attempting on schedule and shows `last_event` and `last_error` in `GET /observe` and `GET /observe/{id}`. Delete the monitor to stop it; monitors cannot be paused.

A job that itself fails five times moves to `dead_letter`, and its monitor is not checked on schedule any more. `queue_dead_letter` in `GET /admin/metrics` counts these jobs. Create the monitor again to restart it.

## System-level recovery
See [../../docs/operations/disaster-recovery.md](../../docs/operations/disaster-recovery.md) for restoring the database file. AgentWeb makes no backups itself.

## Principle
Prefer partial, honestly-labeled results over total failure wherever the missing piece doesn't invalidate the whole result's trustworthiness.
