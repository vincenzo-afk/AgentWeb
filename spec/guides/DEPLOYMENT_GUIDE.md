# Deployment Guide

## Pre-deployment checklist
- CI is green for the commit ([quality gates](../testing/QUALITY_GATES.md))
- [Environment variables](../config/ENVIRONMENT_VARIABLES.md) are configured. `staging` and `production` need PostgreSQL and a secret command
- At least one API key exists, and a proxy with TLS is in front of the HTTP API
- The MCP server is reachable only from the same machine or through an authenticating proxy; it has no authentication
- Chromium and, if wanted, Obscura are installed for pages that need JavaScript
- The database file is on a disk that survives restarts, and is backed up. AgentWeb makes no backups

## Deployment sequence
1. Stop the worker and the servers, then copy the database file.
2. Install the new version. Tables and columns are added at startup.
3. Start the HTTP API and wait until `GET /health` answers `200`.
4. Send one `/extract` and one `/solve` request to test it.
5. Start the worker: `agentweb --worker`. `deploy/agentweb-scheduler.service` is an example for systemd.
6. Run `agentweb gc` regularly, for example every night with cron; otherwise nothing is deleted. `agentweb gc --schedule` queues one cleanup for the worker, not a repeating one.

`render.yaml` deploys the MCP server on Render's free plan with a database in `/tmp`, which is lost on every restart. Use it for a trial.

## Rollback
Stop the processes, install the previous version, and restore the copy of the database file if the new version changed it.

The staged rollout of separate tiers in [../architecture/DEPLOYMENT_ARCHITECTURE.md](../architecture/DEPLOYMENT_ARCHITECTURE.md) is a target, not implemented.

See [../../docs/operations/disaster-recovery.md](../../docs/operations/disaster-recovery.md) for recovery beyond a failed deploy.
