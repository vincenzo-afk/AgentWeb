# Production RDBMS Migration

This runbook covers the additive SQLite-to-PostgreSQL migration boundary implemented by AgentWeb. It does not migrate snapshots, graph data, execution traces, workflows, or browser credentials.

> **Read this first.** AgentWeb does not read the migrated records. The HTTP API, the worker, and the MCP server keep using the SQLite file for keys, monitors, and everything else; PostgreSQL is used only for the shared job queue, limits, and metrics (`AGENTWEB_DISTRIBUTED_QUEUE=1`). The migration is a copy for a later step, so **keep the SQLite file**.

## Preconditions

Set `AGENTWEB_ENV=staging` or `production`. Platform secrets must come from an external provider: use `AGENTWEB_SECRET_PROVIDER=command` with an executable that accepts a validated name such as `DATABASE_URL` and writes only the value to stdout. Install the optional driver from the repository folder with `python -m pip install '.[production]'`. The target `DATABASE_URL` must use `postgresql://` or `postgres://`.

Do not place credentials in the migration directory, command-line arguments, logs, manifests, or committed files. The export contains one-way API-key hashes because those rows must preserve authentication during cutover; protect the directory like the source database and delete it after the transfer window.

## Export and validation

The export is read-only against the SQLite source. It emits one JSON Lines file per relational table and a checksum manifest:

```bash
agentweb migrate-export --source agentweb.sqlite3 --output ./migration-export --dry-run
agentweb migrate-export --source agentweb.sqlite3 --output ./migration-export
```

The exporter projects legacy SQLite schemas into the production column set, fills fields absent from old local databases with null, and reports row counts and SHA-256 checksums. Check the manifest into the deployment evidence system only if that system is approved for sensitive migration metadata; do not commit it to this repository.

## Import and smoke test

First run a dry-run against the production-shaped secret provider:

```bash
AGENTWEB_ENV=production \
AGENTWEB_SECRET_PROVIDER=command \
AGENTWEB_SECRET_COMMAND=/secure/bin/agentweb-secrets \
agentweb migrate-import --input ./migration-export --dry-run
```

Then apply the validated manifest:

```bash
AGENTWEB_ENV=production \
AGENTWEB_SECRET_PROVIDER=command \
AGENTWEB_SECRET_COMMAND=/secure/bin/agentweb-secrets \
agentweb migrate-import --input ./migration-export
```

The importer creates the tables and indexes and copies organizations, API keys, monitors, scheduler jobs, audit events, runs, usage records, webhook deliveries and their attempts, and queue limits. It validates every file checksum before opening the target transaction. The import is additive and idempotent: the same export is not applied twice (it is recorded as `relational-v1:<hash>`), rows that already exist are skipped, and no destructive down-migration is provided.

After the import, compare the row counts in PostgreSQL with those in the manifest. Then check the running service: `GET /v1/health`, and a request with a key for each scope you use. These requests test the SQLite data, not the copy.

## Rollback

If migration validation or smoke tests fail, stop the new API tier first. Continue with the SQLite file, preserve the failed manifest and database diagnostics securely, and correct the import or schema before retrying. Do not delete or alter the source SQLite database as part of rollback. Because the migration is additive, data-store rollback is not a destructive down-migration operation.
