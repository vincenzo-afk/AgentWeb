# Disaster Recovery

AgentWeb makes no backups and has no failover. All data is in one SQLite file, so protect that file.

## Back up

Use SQLite's own backup, which also works while AgentWeb runs:

```bash
python -c "import sqlite3; a=sqlite3.connect('agentweb.sqlite3'); b=sqlite3.connect('agentweb-backup.sqlite3'); a.backup(b); b.close(); a.close()"
```

Do not simply copy the file while AgentWeb is running: recent changes can be missing.

Store separately and safely:

- `AGENTWEB_BROWSER_CREDENTIAL_KEY`. Without it, stored browser credentials and session states cannot be read.
- `WEBHOOK_SIGNING_KEY` and your other secrets and settings.
- With the shared queue, a backup of the PostgreSQL database.

A backup contains page texts, task texts, and hashed API keys. Protect it like the original.

## Restore

1. Stop the server and the worker.
2. Put the backup in place of the database file, and remove files next to it that end in `-wal` or `-shm`.
3. Start the server and check `GET /v1/health`.
4. Start the worker. Checks that are due run now; missed checks are not repeated.

Test this from time to time.

## What happens in a failure

| Problem | Effect |
|---|---|
| The server stops | Running requests get 10 seconds to finish. Plans that were not executed are lost |
| The worker stops | Monitors wait. A job in progress is taken over after 120 seconds |
| The database is lost | Everything since the last backup is lost. The next check of a monitor has no earlier version and reports `no_change` |
| A webhook receiver is down | Up to 5 attempts within about 15 hours, then `dead_letter`. `GET /v1/observe` shows `last_delivery_status` |
| A temporary disk (for example a free Render plan) | All data is lost at each restart |

How much you can lose depends on how often you back up; how long you are down depends on how fast you can restore.
