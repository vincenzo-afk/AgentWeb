"""SQLite-backed immutable snapshots, tenant-scoped monitor state, and durable jobs."""

from __future__ import annotations

import difflib
import hashlib
import json
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import Monitor
from .redaction import redact_mapping
from .sqlite_utils import connect


class MemoryStore:
    def __init__(self, path: str | Path = "agentweb.sqlite3") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        connection = connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def health(self) -> bool:
        try:
            with self._connect() as connection:
                return connection.execute("SELECT 1").fetchone()[0] == 1
        except sqlite3.Error:
            return False

    def _init_db(self) -> None:
        with self._connect() as connection:
            snapshot_columns = {row[1] for row in connection.execute("PRAGMA table_info(snapshots)")}
            legacy_snapshots = bool(snapshot_columns) and "org_id" not in snapshot_columns
            if legacy_snapshots:
                connection.execute("ALTER TABLE snapshots RENAME TO snapshots_legacy")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    org_id TEXT NOT NULL,
                    target TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    content TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    structured_data_json TEXT,
                    UNIQUE(org_id, target, content_hash)
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_org_target_time
                    ON snapshots(org_id, target, captured_at);
                CREATE TABLE IF NOT EXISTS monitors (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL DEFAULT 'legacy',
                    task TEXT NOT NULL,
                    status TEXT NOT NULL,
                    frequency TEXT NOT NULL,
                    target_url TEXT,
                    webhook_url TEXT,
                    last_checked_at TEXT,
                    last_change_at TEXT,
                    last_event TEXT,
                    last_error TEXT,
                    last_delivery_id TEXT,
                    last_delivery_status TEXT,
                    last_delivery_attempts INTEGER NOT NULL DEFAULT 0,
                    last_delivery_error TEXT,
                    change_policy_json TEXT,
                    last_content_hash TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_monitors_org ON monitors(org_id, status);
                CREATE TABLE IF NOT EXISTS scheduler_jobs (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL DEFAULT 'legacy',
                    job_type TEXT NOT NULL,
                    monitor_id TEXT,
                    priority INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    run_at REAL NOT NULL,
                    lease_until REAL,
                    lease_token TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    last_error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    payload_json TEXT,
                    UNIQUE(job_type, org_id, monitor_id)
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_org_due
                    ON scheduler_jobs(org_id, status, run_at, priority);
                CREATE TABLE IF NOT EXISTS webhook_deliveries (
                    job_id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    monitor_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    last_status_code INTEGER,
                    last_error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    delivered_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_webhook_deliveries_org_status
                    ON webhook_deliveries(org_id, status, updated_at);
                CREATE TABLE IF NOT EXISTS webhook_delivery_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    delivered INTEGER NOT NULL,
                    status_code INTEGER,
                    error TEXT,
                    attempted_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_webhook_attempts_job
                    ON webhook_delivery_attempts(job_id, attempted_at);
                CREATE TABLE IF NOT EXISTS idempotency_records (
                    org_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    response_status INTEGER,
                    response_body TEXT,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    PRIMARY KEY(org_id, idempotency_key)
                );
                CREATE INDEX IF NOT EXISTS idx_idempotency_expiry
                    ON idempotency_records(expires_at);
                CREATE TABLE IF NOT EXISTS usage_records (
                    org_id TEXT NOT NULL,
                    period TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    cost REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY(org_id, period, mode)
                );
                CREATE INDEX IF NOT EXISTS idx_usage_org_period
                    ON usage_records(org_id, period);
                CREATE TABLE IF NOT EXISTS crawl_runs (
                    id TEXT PRIMARY KEY,
                    org_id TEXT NOT NULL,
                    start_url TEXT NOT NULL,
                    max_pages INTEGER NOT NULL,
                    depth INTEGER NOT NULL,
                    url_pattern TEXT,
                    status TEXT NOT NULL,
                    pages_crawled INTEGER NOT NULL DEFAULT 0,
                    truncated INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_crawl_runs_org_created
                    ON crawl_runs(org_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS crawl_pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    crawl_id TEXT NOT NULL,
                    org_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    status INTEGER NOT NULL,
                    extracted INTEGER NOT NULL,
                    depth INTEGER NOT NULL,
                    error TEXT,
                    content_hash TEXT,
                    content_type TEXT,
                    title TEXT,
                    parse_warnings_json TEXT,
                    UNIQUE(crawl_id, url)
                );
                CREATE INDEX IF NOT EXISTS idx_crawl_pages_org_run
                    ON crawl_pages(org_id, crawl_id, id);
                """
            )
            job_columns = {row[1] for row in connection.execute("PRAGMA table_info(scheduler_jobs)")}
            if job_columns and "payload_json" not in job_columns:
                connection.execute("ALTER TABLE scheduler_jobs ADD COLUMN payload_json TEXT")
            snapshot_columns = {row[1] for row in connection.execute("PRAGMA table_info(snapshots)")}
            if snapshot_columns and "structured_data_json" not in snapshot_columns:
                connection.execute("ALTER TABLE snapshots ADD COLUMN structured_data_json TEXT")
            monitor_columns = {row[1] for row in connection.execute("PRAGMA table_info(monitors)")}
            if monitor_columns and "org_id" not in monitor_columns:
                connection.execute("ALTER TABLE monitors ADD COLUMN org_id TEXT NOT NULL DEFAULT 'legacy'")
            monitor_columns = {row[1] for row in connection.execute("PRAGMA table_info(monitors)")}
            for name, definition in (("webhook_url", "TEXT"), ("last_event", "TEXT"), ("last_delivery_id", "TEXT"), ("last_delivery_status", "TEXT"), ("last_delivery_attempts", "INTEGER NOT NULL DEFAULT 0"), ("last_delivery_error", "TEXT"), ("change_policy_json", "TEXT"), ("last_content_hash", "TEXT")):
                if name not in monitor_columns:
                    connection.execute(f"ALTER TABLE monitors ADD COLUMN {name} {definition}")
            job_columns = {row[1] for row in connection.execute("PRAGMA table_info(scheduler_jobs)")}
            if job_columns and "org_id" not in job_columns:
                connection.execute("ALTER TABLE scheduler_jobs ADD COLUMN org_id TEXT NOT NULL DEFAULT 'legacy'")
            job_columns = {row[1] for row in connection.execute("PRAGMA table_info(scheduler_jobs)")}
            if job_columns and "lease_token" not in job_columns:
                connection.execute("ALTER TABLE scheduler_jobs ADD COLUMN lease_token TEXT")
            if legacy_snapshots:
                legacy_columns = {row[1] for row in connection.execute("PRAGMA table_info(snapshots_legacy)")}
                target_column = "target" if "target" in legacy_columns else "key"
                connection.execute(
                    f"INSERT OR IGNORE INTO snapshots(org_id, target, content_hash, content, captured_at, structured_data_json) "
                    f"SELECT 'legacy', {target_column}, content_hash, content, captured_at, NULL FROM snapshots_legacy"
                )
                connection.execute("DROP TABLE snapshots_legacy")

    @staticmethod
    def _decode_crawl_run(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        data = dict(row)
        data["truncated"] = bool(data.get("truncated"))
        return data

    @staticmethod
    def _decode_crawl_page(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        raw_warnings = data.pop("parse_warnings_json", None)
        try:
            data["parse_warnings"] = json.loads(raw_warnings) if raw_warnings else []
        except (TypeError, json.JSONDecodeError):
            data["parse_warnings"] = []
        data["extracted"] = bool(data.get("extracted"))
        return data

    def create_crawl(self, crawl_id: str, org_id: str, start_url: str, max_pages: int, depth: int, url_pattern: str | None) -> None:
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO crawl_runs(id, org_id, start_url, max_pages, depth, url_pattern, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'running', ?)",
                (crawl_id, org_id, start_url, max_pages, depth, url_pattern, created_at),
            )

    def save_crawl_page(self, crawl_id: str, org_id: str, page: dict[str, Any]) -> None:
        warnings = page.get("parse_warnings") or []
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO crawl_pages(crawl_id, org_id, url, status, extracted, depth, error, content_hash, content_type, title, parse_warnings_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    crawl_id,
                    org_id,
                    page.get("url", ""),
                    int(page.get("status", 0)),
                    1 if page.get("extracted") else 0,
                    int(page.get("depth", 0)),
                    page.get("error"),
                    page.get("content_hash"),
                    page.get("content_type"),
                    page.get("title"),
                    json.dumps(warnings, separators=(",", ":"), ensure_ascii=False),
                ),
            )

    def complete_crawl(self, crawl_id: str, org_id: str, pages_crawled: int, truncated: bool, status: str) -> None:
        completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with self._connect() as connection:
            connection.execute(
                "UPDATE crawl_runs SET status=?, pages_crawled=?, truncated=?, completed_at=? WHERE id=? AND org_id=?",
                (status, int(pages_crawled), 1 if truncated else 0, completed_at, crawl_id, org_id),
            )

    def get_crawl(self, crawl_id: str, org_id: str = "development") -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, org_id, start_url, max_pages, depth, url_pattern, status, pages_crawled, truncated, created_at, completed_at FROM crawl_runs WHERE id=? AND org_id=?",
                (crawl_id, org_id),
            ).fetchone()
        return self._decode_crawl_run(row)

    def list_crawls(self, org_id: str = "development", limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(int(limit), 101))
        bounded_offset = max(0, int(offset))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, org_id, start_url, max_pages, depth, url_pattern, status, pages_crawled, truncated, created_at, completed_at FROM crawl_runs WHERE org_id=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (org_id, bounded_limit, bounded_offset),
            ).fetchall()
        return [self._decode_crawl_run(row) for row in rows if row is not None]

    def list_crawl_pages(self, crawl_id: str, org_id: str = "development", limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(int(limit), 100))
        bounded_offset = max(0, int(offset))
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, crawl_id, org_id, url, status, extracted, depth, error, content_hash, content_type, title, parse_warnings_json FROM crawl_pages WHERE crawl_id=? AND org_id=? ORDER BY id ASC LIMIT ? OFFSET ?",
                (crawl_id, org_id, bounded_limit, bounded_offset),
            ).fetchall()
        return [self._decode_crawl_page(row) for row in rows]

    @staticmethod
    def content_hash(content: str) -> str:
        return hashlib.sha256(content.encode("utf-8", errors="replace")).hexdigest()

    @staticmethod
    def _snapshot_row(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        encoded = result.pop("structured_data_json", None)
        try:
            result["structured_data"] = json.loads(encoded) if encoded else None
        except (TypeError, json.JSONDecodeError):
            result["structured_data"] = None
        return result

    def get_latest(self, target: str, org_id: str = "development") -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT org_id, target, content_hash, content, captured_at, structured_data_json FROM snapshots "
                "WHERE org_id = ? AND target = ? ORDER BY id DESC LIMIT 1",
                (org_id, target),
            ).fetchone()
        return self._snapshot_row(row) if row else None

    def get_snapshot(self, key: str, org_id: str = "development") -> dict[str, str] | None:
        return self.get_latest(key, org_id)

    def claim_idempotency(self, org_id: str, idempotency_key: str, request_hash: str, ttl_seconds: int = 86400) -> dict[str, Any] | None:
        now = time.time()
        with self._connect() as connection:
            connection.execute("DELETE FROM idempotency_records WHERE expires_at <= ?", (now,))
            inserted = connection.execute(
                "INSERT OR IGNORE INTO idempotency_records(org_id, idempotency_key, request_hash, status, created_at, expires_at) "
                "VALUES (?, ?, ?, 'in_progress', ?, ?)",
                (org_id, idempotency_key, request_hash, now, now + ttl_seconds),
            ).rowcount
            if inserted:
                return None
            row = connection.execute(
                "SELECT org_id, idempotency_key, request_hash, status, response_status, response_body, created_at, expires_at "
                "FROM idempotency_records WHERE org_id = ? AND idempotency_key = ?",
                (org_id, idempotency_key),
            ).fetchone()
        return dict(row) if row else None

    def complete_idempotency(self, org_id: str, idempotency_key: str, request_hash: str, response_status: int, response_body: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE idempotency_records SET status='completed', response_status=?, response_body=? "
                "WHERE org_id=? AND idempotency_key=? AND request_hash=? AND status='in_progress'",
                (response_status, response_body, org_id, idempotency_key, request_hash),
            )

    def release_idempotency(self, org_id: str, idempotency_key: str, request_hash: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM idempotency_records WHERE org_id=? AND idempotency_key=? AND request_hash=? AND status='in_progress'",
                (org_id, idempotency_key, request_hash),
            )

    @staticmethod
    def _usage_cost(mode: str) -> float:
        return {"flash": 0.01, "focus": 0.05, "dive": 0.20, "monitor_checks": 0.01}.get(mode, 0.0)

    def record_usage(self, org_id: str, mode: str, count: int = 1, now: float | None = None) -> None:
        if count <= 0:
            return
        normalized = "monitor_checks" if mode in {"monitor", "monitor_checks"} else mode
        if normalized not in {"flash", "focus", "dive", "monitor_checks"}:
            raise ValueError("usage mode is not supported")
        period = time.strftime("%Y-%m", time.gmtime(time.time() if now is None else now))
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO usage_records(org_id, period, mode, count, cost) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(org_id, period, mode) DO UPDATE SET count=count+excluded.count, cost=cost+excluded.cost",
                (org_id, period, normalized, count, count * self._usage_cost(normalized)),
            )

    def usage_summary(self, org_id: str, period: str | None = None) -> dict[str, Any]:
        period = period or time.strftime("%Y-%m", time.gmtime())
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT mode, count, cost FROM usage_records WHERE org_id=? AND period=?",
                (org_id, period),
            ).fetchall()
        counts = {mode: 0 for mode in ("flash", "focus", "dive", "monitor_checks")}
        estimated_cost = 0.0
        for row in rows:
            if row["mode"] in counts:
                counts[row["mode"]] = int(row["count"])
                estimated_cost += float(row["cost"])
        return {"period": period, "requests_by_mode": counts, "estimated_cost": round(estimated_cost, 2)}

    def list_snapshots(self, target: str, org_id: str = "development") -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT org_id, target, content_hash, content, captured_at FROM snapshots "
                "WHERE org_id = ? AND target = ? ORDER BY id ASC",
                (org_id, target),
            ).fetchall()
        return [dict(row) for row in rows]

    def snapshot(
        self,
        target: str,
        content: str,
        captured_at: str,
        org_id: str = "development",
        structured_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        content_hash = self.content_hash(content)
        encoded = json.dumps(structured_data, separators=(",", ":"), ensure_ascii=False) if structured_data is not None else None
        with self._connect() as connection:
            latest = connection.execute(
                "SELECT content_hash FROM snapshots WHERE org_id = ? AND target = ? ORDER BY id DESC LIMIT 1", (org_id, target)
            ).fetchone()
            if latest and latest["content_hash"] != content_hash:
                # A page that returns to earlier content makes that content the latest version again.
                connection.execute("DELETE FROM snapshots WHERE org_id = ? AND target = ? AND content_hash = ?", (org_id, target, content_hash))
            connection.execute(
                "INSERT OR IGNORE INTO snapshots(org_id, target, content_hash, content, captured_at, structured_data_json) VALUES(?, ?, ?, ?, ?, ?)",
                (org_id, target, content_hash, content, captured_at, encoded),
            )
            row = connection.execute(
                "SELECT org_id, target, content_hash, content, captured_at, structured_data_json FROM snapshots "
                "WHERE org_id = ? AND target = ? AND content_hash = ?",
                (org_id, target, content_hash),
            ).fetchone()
        return self._snapshot_row(row)

    def save_snapshot(
        self,
        key: str,
        url: str,
        content: str,
        captured_at: str,
        org_id: str = "development",
        structured_data: dict[str, Any] | None = None,
    ) -> bool:
        previous = self.get_latest(key, org_id)
        self.snapshot(key, content, captured_at, org_id, structured_data)
        return previous is not None and previous["content_hash"] != self.content_hash(content)

    def reusable_snapshot(self, target: str, org_id: str = "development", max_age_seconds: int = 86_400, now: float | None = None) -> dict[str, str] | None:
        """Return the latest snapshot only when reuse is enabled and within its freshness window."""
        import os
        if os.getenv("AGENTWEB_MEMORY_REUSE_ENABLED", "1").strip().lower() in {"0", "false", "off"}:
            return None
        latest = self.get_latest(target, org_id)
        if not latest:
            return None
        try:
            captured = datetime.fromisoformat(latest["captured_at"].replace("Z", "+00:00"))
            age = (datetime.fromtimestamp(time.time() if now is None else now, tz=timezone.utc) - captured).total_seconds()
        except (KeyError, TypeError, ValueError):
            return None
        return latest if 0 <= age <= max(0, int(max_age_seconds)) else None

    def delete_crawls(self, org_id: str, crawl_id: str | None = None) -> int:
        with self._connect() as connection:
            if crawl_id is None:
                deleted = connection.execute("DELETE FROM crawl_runs WHERE org_id=?", (org_id,)).rowcount
                connection.execute("DELETE FROM crawl_pages WHERE org_id=?", (org_id,))
                return int(deleted)
            deleted = connection.execute("DELETE FROM crawl_runs WHERE id=? AND org_id=?", (crawl_id, org_id)).rowcount
            connection.execute("DELETE FROM crawl_pages WHERE crawl_id=? AND org_id=?", (crawl_id, org_id))
            return int(deleted)

    def delete_snapshots(self, org_id: str, target: str | None = None) -> int:
        query = "DELETE FROM snapshots WHERE org_id=?"
        params: list[Any] = [org_id]
        if target is not None:
            query += " AND target=?"
            params.append(target)
        with self._connect() as connection:
            return int(connection.execute(query, tuple(params)).rowcount)

    def purge_expired_snapshots(self, retention_seconds: int = 90 * 86_400, now: float | None = None, org_id: str | None = None) -> int:
        current = time.time() if now is None else now
        cutoff = datetime.fromtimestamp(max(0.0, current - max(0, int(retention_seconds))), tz=timezone.utc).isoformat().replace("+00:00", "Z")
        query = "DELETE FROM snapshots WHERE captured_at < ?"
        params: list[Any] = [cutoff]
        if org_id is not None:
            query += " AND org_id=?"
            params.append(org_id)
        with self._connect() as connection:
            return int(connection.execute(query, tuple(params)).rowcount)

    def purge_expired_crawls(self, retention_seconds: int = 90 * 86_400, now: float | None = None, org_id: str | None = None) -> int:
        if retention_seconds < 0:
            raise ValueError("crawl retention cannot be negative")
        current = time.time() if now is None else now
        cutoff = datetime.fromtimestamp(max(0.0, current - int(retention_seconds)), tz=timezone.utc).isoformat().replace("+00:00", "Z")
        clauses = ["created_at < ?"]
        params: list[Any] = [cutoff]
        if org_id is not None:
            clauses.append("org_id=?")
            params.append(org_id)
        with self._connect() as connection:
            rows = connection.execute(f"SELECT id FROM crawl_runs WHERE {' AND '.join(clauses)}", tuple(params)).fetchall()
            if not rows:
                return 0
            ids = [row["id"] for row in rows]
            placeholders = ",".join("?" for _ in ids)
            connection.execute(f"DELETE FROM crawl_pages WHERE crawl_id IN ({placeholders})", tuple(ids))
            connection.execute(f"DELETE FROM crawl_runs WHERE id IN ({placeholders})", tuple(ids))
            return len(ids)

    def diff(self, target: str, from_hash: str, to_hash: str, org_id: str = "development") -> dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT content_hash, content FROM snapshots WHERE org_id = ? AND target = ? "
                "AND content_hash IN (?, ?)",
                (org_id, target, from_hash, to_hash),
            ).fetchall()
        contents = {row["content_hash"]: row["content"] for row in rows}
        if from_hash not in contents or to_hash not in contents:
            raise KeyError("snapshot hash not found for target")
        changes = list(difflib.unified_diff(contents[from_hash].splitlines(), contents[to_hash].splitlines(), lineterm=""))
        return {
            "org_id": org_id,
            "target": target,
            "from_hash": from_hash,
            "to_hash": to_hash,
            "changed": bool(changes),
            "summary": "content changed" if changes else "no change",
            "changes": changes[:100],
        }

    @staticmethod
    def _frequency_seconds(frequency: str) -> int:
        return {"minutely": 60, "hourly": 3600, "daily": 86400}.get(frequency, 3600)

    @staticmethod
    def _decode_monitor_row(row: Any) -> dict[str, Any]:
        data = dict(row)
        raw_policy = data.pop("change_policy_json", None)
        if raw_policy:
            try:
                data["change_policy"] = json.loads(raw_policy)
            except (TypeError, ValueError):
                data["change_policy"] = None
        else:
            data["change_policy"] = None
        return data

    @staticmethod
    def _frequency_priority(frequency: str) -> int:
        return {"minutely": 30, "hourly": 20, "daily": 10}.get(frequency, 10)

    def create_monitor(self, monitor: Monitor) -> str:
        now = time.time()
        job_id = "job_" + uuid.uuid4().hex[:16]
        with self._connect() as connection:
            connection.execute(
                                "INSERT INTO monitors(id, org_id, task, status, frequency, target_url, webhook_url, "
                    "last_checked_at, last_change_at, last_event, last_error, change_policy_json) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (monitor.id, monitor.org_id, monitor.task, monitor.status, monitor.frequency, monitor.target_url,
                 monitor.webhook_url, monitor.last_checked_at, monitor.last_change_at, monitor.last_event, monitor.last_error,
                 json.dumps(monitor.change_policy, separators=(",", ":"), ensure_ascii=False) if monitor.change_policy else None),

            )
            connection.execute(
                "INSERT INTO scheduler_jobs(id, org_id, job_type, monitor_id, priority, status, run_at, lease_until, "
                "attempts, max_attempts, last_error, created_at, updated_at) VALUES(?, ?, 'monitor_check', ?, ?, 'pending', ?, NULL, 0, 5, NULL, ?, ?)",
                (job_id, monitor.org_id, monitor.id, self._frequency_priority(monitor.frequency), now, now, now),
            )
        return job_id

    def list_monitors(self, org_id: str = "development") -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, org_id, task, status, frequency, target_url, webhook_url, last_checked_at, last_change_at, last_event, last_error, "
                "last_delivery_id, last_delivery_status, last_delivery_attempts, last_delivery_error, change_policy_json "
                "FROM monitors WHERE org_id=? ORDER BY id ASC",
                (org_id,),
            ).fetchall()
        return [self._decode_monitor_row(row) for row in rows]

    def get_monitor(self, monitor_id: str, org_id: str = "development") -> Monitor | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, task, status, frequency, target_url, webhook_url, last_checked_at, last_change_at, "
                "last_event, last_error, last_delivery_id, last_delivery_status, last_delivery_attempts, last_delivery_error, change_policy_json, org_id "
                "FROM monitors WHERE id = ? AND org_id = ?",
                (monitor_id, org_id),
            ).fetchone()
        return Monitor(**self._decode_monitor_row(row)) if row else None

    def monitor_baseline(self, monitor: Monitor, first_check: bool) -> dict[str, Any] | None:
        """Return the version this monitor saw last. Other readers of the page may have stored newer ones."""
        with self._connect() as connection:
            row = connection.execute("SELECT last_content_hash FROM monitors WHERE id=? AND org_id=?", (monitor.id, monitor.org_id)).fetchone()
            seen = row["last_content_hash"] if row else None
            if seen is None:  # a new monitor, or one checked before this was recorded
                return None if first_check else self.get_latest(monitor.target_url, monitor.org_id)
            snapshot = connection.execute(
                "SELECT org_id, target, content_hash, content, captured_at, structured_data_json FROM snapshots "
                "WHERE org_id=? AND target=? AND content_hash=?",
                (monitor.org_id, monitor.target_url, seen),
            ).fetchone()
        return self._snapshot_row(snapshot) if snapshot else None

    def set_monitor_baseline(self, monitor: Monitor, content: str) -> None:
        with self._connect() as connection:
            connection.execute("UPDATE monitors SET last_content_hash=? WHERE id=? AND org_id=?", (self.content_hash(content), monitor.id, monitor.org_id))

    def update_monitor(self, monitor: Monitor) -> None:
        with self._connect() as connection:
            connection.execute(
                                "UPDATE monitors SET status=?, frequency=?, target_url=?, webhook_url=?, last_checked_at=?, "
                    "last_change_at=?, last_event=?, last_error=?, last_delivery_id=?, last_delivery_status=?, "
                    "last_delivery_attempts=?, last_delivery_error=?, change_policy_json=? WHERE id=? AND org_id=?",
                (monitor.status, monitor.frequency, monitor.target_url, monitor.webhook_url, monitor.last_checked_at,
                 monitor.last_change_at, monitor.last_event, monitor.last_error, monitor.last_delivery_id,
                 monitor.last_delivery_status, monitor.last_delivery_attempts, monitor.last_delivery_error,
                 json.dumps(monitor.change_policy, separators=(",", ":"), ensure_ascii=False) if monitor.change_policy else None,
                 monitor.id, monitor.org_id),

            )
            if monitor.status != "active":
                connection.execute(
                    "UPDATE scheduler_jobs SET status='cancelled', updated_at=? WHERE monitor_id=? AND org_id=? "
                    "AND status IN ('pending', 'leased')",
                    (time.time(), monitor.id, monitor.org_id),
                )

    def enqueue_retention_job(
        self,
        target_org: str | None = None,
        *,
        snapshot_retention_days: int = 90,
        crawl_retention_days: int = 90,
        trace_retention_days: int = 30,
        metric_retention_days: int = 30,
        audit_retention_days: int = 730,
        run_at: float | None = None,
        job_id: str | None = None,
    ) -> str:
        values = {
            "org_id": target_org,
            "snapshot_retention_days": int(snapshot_retention_days),
            "crawl_retention_days": int(crawl_retention_days),
            "trace_retention_days": int(trace_retention_days),
            "metric_retention_days": int(metric_retention_days),
            "audit_retention_days": int(audit_retention_days),
        }
        if any(value < 0 for key, value in values.items() if key.endswith("_days")):
            raise ValueError("retention days cannot be negative")
        queue_org = target_org or "system"
        current = time.time() if run_at is None else float(run_at)
        payload = json.dumps(values, separators=(",", ":"), ensure_ascii=False)
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT id FROM scheduler_jobs WHERE job_type='retention_gc' AND org_id=? AND monitor_id='retention'",
                (queue_org,),
            ).fetchone()
            if existing:
                state_id = existing["id"]
                connection.execute(
                    "UPDATE scheduler_jobs SET status='pending', priority=1, run_at=?, lease_until=NULL, lease_token=NULL, attempts=0, max_attempts=3, last_error=NULL, payload_json=?, updated_at=? WHERE id=? AND org_id=?",
                    (current, payload, current, state_id, queue_org),
                )
                return state_id
            state_id = job_id or ("job_" + uuid.uuid4().hex[:16])
            connection.execute(
                "INSERT INTO scheduler_jobs(id, org_id, job_type, monitor_id, priority, status, run_at, lease_until, attempts, max_attempts, last_error, created_at, updated_at, payload_json) VALUES(?, ?, 'retention_gc', 'retention', 1, 'pending', ?, NULL, 0, 3, NULL, ?, ?, ?)",
                (state_id, queue_org, current, current, current, payload),
            )
        return state_id

    def enqueue_workflow_run(
        self,
        org_id: str,
        run_id: str,
        workflow_id: str,
        values: dict[str, Any],
        run_at: float | None = None,
        job_id: str | None = None,
    ) -> str:
        if not isinstance(values, dict):
            raise ValueError("workflow values must be an object")
        now = time.time() if run_at is None else float(run_at)
        job_id = job_id or ("job_" + uuid.uuid4().hex[:16])
        payload = json.dumps({"run_id": run_id, "workflow_id": workflow_id, "values": values}, separators=(",", ":"), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO scheduler_jobs(id, org_id, job_type, monitor_id, priority, status, run_at, lease_until, attempts, max_attempts, last_error, created_at, updated_at, payload_json) VALUES(?, ?, 'workflow_run', NULL, 4, 'pending', ?, NULL, 0, 3, NULL, ?, ?, ?)",
                (job_id, org_id, now, now, now, payload),
            )
        return job_id

    def enqueue_webhook_delivery(
        self,
        org_id: str,
        monitor_id: str,
        url: str,
        payload: dict[str, Any],
        max_attempts: int = 5,
        run_at: float | None = None,
        job_id: str | None = None,
    ) -> str:
        now = time.time() if run_at is None else run_at
        job_id = job_id or ("job_" + uuid.uuid4().hex[:16])
        attempts = max(1, min(int(max_attempts), 5))
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO scheduler_jobs(id, org_id, job_type, monitor_id, priority, status, run_at, lease_until, "
                "attempts, max_attempts, last_error, created_at, updated_at) VALUES(?, ?, 'webhook_delivery', NULL, 5, 'pending', ?, NULL, 0, ?, NULL, ?, ?)",
                (job_id, org_id, run_at if run_at is not None else now, attempts, now, now),
            )
            connection.execute(
                "INSERT INTO webhook_deliveries(job_id, org_id, monitor_id, url, payload_json, status, attempts, max_attempts, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, 'pending', 0, ?, ?, ?)",
                (job_id, org_id, monitor_id, url, json.dumps(payload, separators=(",", ":"), ensure_ascii=False), attempts, now, now),
            )
            connection.execute(
                "UPDATE monitors SET last_delivery_id=?, last_delivery_status='pending', last_delivery_attempts=0, last_delivery_error=NULL WHERE id=? AND org_id=?",
                (job_id, monitor_id, org_id),
            )
        return job_id

    def get_webhook_delivery(self, job_id: str, org_id: str | None = None) -> dict[str, Any] | None:
        query = "SELECT * FROM webhook_deliveries WHERE job_id=?"
        params: list[Any] = [job_id]
        if org_id is not None:
            query += " AND org_id=?"
            params.append(org_id)
        with self._connect() as connection:
            row = connection.execute(query, tuple(params)).fetchone()
            success = connection.execute(
                "SELECT 1 FROM webhook_delivery_attempts WHERE job_id=? AND org_id=? AND delivered=1 LIMIT 1",
                (job_id, org_id) if org_id is not None else (job_id, row["org_id"] if row else ""),
            ).fetchone()
        if not row:
            return None
        delivery = dict(row)
        delivery["payload"] = json.loads(delivery.pop("payload_json"))
        delivery["already_delivered"] = bool(success)
        return delivery

    def record_webhook_attempt(
        self,
        job_id: str,
        org_id: str,
        delivered: bool,
        status_code: int | None,
        error: str | None,
        attempted_at: float | None = None,
    ) -> int:
        attempted_at = time.time() if attempted_at is None else attempted_at
        with self._connect() as connection:
            row = connection.execute(
                "SELECT attempts FROM webhook_deliveries WHERE job_id=? AND org_id=?",
                (job_id, org_id),
            ).fetchone()
            if not row:
                raise ValueError("webhook delivery job not found")
            attempt = int(row["attempts"]) + 1
            connection.execute(
                "INSERT INTO webhook_delivery_attempts(job_id, org_id, attempt, delivered, status_code, error, attempted_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                (job_id, org_id, attempt, int(delivered), status_code, (error or "")[:500] or None, attempted_at),
            )
            connection.execute(
                "UPDATE webhook_deliveries SET attempts=?, last_status_code=?, last_error=?, updated_at=? WHERE job_id=? AND org_id=?",
                (attempt, status_code, (error or "")[:500] or None, attempted_at, job_id, org_id),
            )
            connection.execute(
                "UPDATE monitors SET last_delivery_attempts=?, last_delivery_error=? WHERE last_delivery_id=? AND org_id=?",
                (attempt, (error or "")[:500] or None, job_id, org_id),
            )
        return attempt

    def mark_webhook_delivery(self, job_id: str, org_id: str, status: str, error: str | None = None, delivered_at: float | None = None) -> None:
        if status not in {"pending", "retrying", "delivered", "dead_letter", "rate_limited"}:
            raise ValueError("unsupported webhook delivery status")
        delivered_at = time.time() if delivered_at is None else delivered_at
        with self._connect() as connection:
            delivery = connection.execute(
                "SELECT monitor_id, attempts FROM webhook_deliveries WHERE job_id=? AND org_id=?",
                (job_id, org_id),
            ).fetchone()
            if not delivery:
                return
            connection.execute(
                "UPDATE webhook_deliveries SET status=?, last_error=?, updated_at=?, delivered_at=? WHERE job_id=? AND org_id=?",
                (status, (error or "")[:500] or None, delivered_at, delivered_at if status == "delivered" else None, job_id, org_id),
            )
            connection.execute(
                "UPDATE monitors SET last_delivery_status=?, last_delivery_error=? WHERE id=? AND org_id=?",
                (status, (error or "")[:500] or None, delivery["monitor_id"], org_id),
            )

    def delete_monitor(self, monitor_id: str, org_id: str = "development") -> bool:
        with self._connect() as connection:
            delivery_jobs = [row[0] for row in connection.execute(
                "SELECT job_id FROM webhook_deliveries WHERE monitor_id=? AND org_id=?", (monitor_id, org_id)
            ).fetchall()]
            if delivery_jobs:
                placeholders = ",".join("?" for _ in delivery_jobs)
                connection.execute(
                    f"DELETE FROM webhook_delivery_attempts WHERE org_id=? AND job_id IN ({placeholders})",
                    (org_id, *delivery_jobs),
                )
                connection.execute(
                    f"DELETE FROM webhook_deliveries WHERE org_id=? AND job_id IN ({placeholders})",
                    (org_id, *delivery_jobs),
                )
                connection.execute(
                    f"DELETE FROM scheduler_jobs WHERE org_id=? AND id IN ({placeholders})",
                    (org_id, *delivery_jobs),
                )
            cursor = connection.execute("DELETE FROM monitors WHERE id = ? AND org_id = ?", (monitor_id, org_id))
            connection.execute("DELETE FROM scheduler_jobs WHERE monitor_id = ? AND org_id = ?", (monitor_id, org_id))
        return cursor.rowcount > 0

    def delete_scheduler_jobs(self, org_id: str, job_type: str | None = None) -> int:
        if not isinstance(org_id, str) or not org_id.strip():
            raise ValueError("org_id must be a non-empty string")
        with self._connect() as connection:
            if job_type is None:
                deleted = connection.execute("DELETE FROM scheduler_jobs WHERE org_id=?", (org_id,)).rowcount
            else:
                deleted = connection.execute("DELETE FROM scheduler_jobs WHERE org_id=? AND job_type=?", (org_id, job_type)).rowcount
        return int(deleted)

    def claim_due_job(self, now: float | None = None, lease_seconds: float = 120.0, org_id: str | None = None) -> dict[str, Any] | None:
        now = time.time() if now is None else now
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE scheduler_jobs SET status='pending', lease_until=NULL, updated_at=? "
                "WHERE status='leased' AND lease_until IS NOT NULL AND lease_until < ?",
                (now, now),
            )
            query = "SELECT * FROM scheduler_jobs WHERE status='pending' AND run_at <= ?"
            params: list[Any] = [now]
            if org_id is not None:
                query += " AND org_id = ?"
                params.append(org_id)
            query += " ORDER BY priority DESC, run_at ASC LIMIT 1"
            row = connection.execute(query, tuple(params)).fetchone()
            if not row:
                connection.commit()
                return None
            lease_until = now + lease_seconds
            lease_token = "lease_" + uuid.uuid4().hex
            connection.execute("UPDATE scheduler_jobs SET status='leased', lease_until=?, lease_token=?, attempts=attempts+1, updated_at=? WHERE id=? AND status='pending'", (lease_until, lease_token, now, row["id"]))
            claimed = dict(row)
            claimed.update(status="leased", lease_until=lease_until, lease_token=lease_token, attempts=int(row["attempts"]) + 1)
            connection.commit()
        return claimed

    def acknowledge_job(self, job_id: str, frequency: str, now: float | None = None, org_id: str | None = None, lease_token: str | None = None) -> bool:
        now = time.time() if now is None else now
        next_run = now + self._frequency_seconds(frequency)
        query = "UPDATE scheduler_jobs SET status='pending', run_at=?, lease_until=NULL, lease_token=NULL, attempts=0, last_error=NULL, priority=?, updated_at=? WHERE id=? AND status='leased'"
        params: list[Any] = [next_run, self._frequency_priority(frequency), now, job_id]
        if org_id is not None:
            query += " AND org_id=?"
            params.append(org_id)
        if lease_token is not None:
            query += " AND lease_token=?"
            params.append(lease_token)
        with self._connect() as connection:
            cursor = connection.execute(query, tuple(params))
        return cursor.rowcount > 0

    def fail_job(self, job_id: str, error: str, now: float | None = None, org_id: str | None = None, retry_delay: float | None = None, lease_token: str | None = None, count_attempt: bool = True) -> str:
        now = time.time() if now is None else now
        with self._connect() as connection:
            query = "SELECT attempts, max_attempts FROM scheduler_jobs WHERE id=? AND status='leased'"
            params: list[Any] = [job_id]
            if org_id is not None:
                query += " AND org_id=?"
                params.append(org_id)
            if lease_token is not None:
                query += " AND lease_token=?"
                params.append(lease_token)
            row = connection.execute(query, tuple(params)).fetchone()
            if not row:
                return "missing"
            attempts = int(row["attempts"]) if count_attempt else max(0, int(row["attempts"]) - 1)
            status = "dead_letter" if count_attempt and attempts >= int(row["max_attempts"]) else "pending"
            default_delay = min(0.5 * (2 ** max(0, attempts - 1)), 30.0)
            run_at = now if status == "dead_letter" else now + (default_delay if retry_delay is None else max(0.0, float(retry_delay)))
            update = "UPDATE scheduler_jobs SET status=?, attempts=?, run_at=?, lease_until=NULL, lease_token=NULL, last_error=?, updated_at=? WHERE id=? AND status='leased'"
            update_params: list[Any] = [status, attempts, run_at, error[:500], now, job_id]
            if org_id is not None:
                update += " AND org_id=?"
                update_params.append(org_id)
            if lease_token is not None:
                update += " AND lease_token=?"
                update_params.append(lease_token)
            connection.execute(update, tuple(update_params))
        return status

    def cancel_job(self, job_id: str, org_id: str | None = None, lease_token: str | None = None) -> bool:
        query = "UPDATE scheduler_jobs SET status='cancelled', lease_until=NULL, lease_token=NULL, updated_at=? WHERE id=?"
        params: list[Any] = [time.time(), job_id]
        if org_id is not None:
            query += " AND org_id=?"
            params.append(org_id)
        if lease_token is not None:
            query += " AND status='leased' AND lease_token=?"
            params.append(lease_token)
        with self._connect() as connection:
            cursor = connection.execute(query, tuple(params))
        return cursor.rowcount > 0

    def get_job(self, job_id: str, org_id: str | None = None) -> dict[str, Any] | None:
        query = "SELECT * FROM scheduler_jobs WHERE id=?"
        params: list[Any] = [job_id]
        if org_id is not None:
            query += " AND org_id=?"
            params.append(org_id)
        with self._connect() as connection:
            row = connection.execute(query, tuple(params)).fetchone()
        return dict(row) if row else None

    def list_jobs(self, status: str | None = None, org_id: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM scheduler_jobs WHERE 1=1"
        params: list[Any] = []
        if status:
            query += " AND status=?"
            params.append(status)
        if org_id is not None:
            query += " AND org_id=?"
            params.append(org_id)
        query += " ORDER BY priority DESC, run_at ASC"
        with self._connect() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def queue_summary(self, org_id: str) -> dict[str, int]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT status, COUNT(*) AS count FROM scheduler_jobs WHERE org_id=? GROUP BY status",
                (org_id,),
            ).fetchall()
            due = connection.execute(
                "SELECT COUNT(*) AS count FROM scheduler_jobs WHERE org_id=? AND status='pending' AND run_at <= ?",
                (org_id, time.time()),
            ).fetchone()
        summary = {str(row["status"]): int(row["count"]) for row in rows}
        summary["due"] = int(due["count"] if due else 0)
        return summary

    def export_debug(self, org_id: str | None = None) -> dict[str, Any]:
        with self._connect() as connection:
            clause = "" if org_id is None else " WHERE org_id=?"
            params = () if org_id is None else (org_id,)
            monitors = [dict(row) for row in connection.execute("SELECT * FROM monitors" + clause, params)]
            snapshots = [dict(row) for row in connection.execute("SELECT org_id, target, content_hash, captured_at FROM snapshots" + clause, params)]
            jobs = [dict(row) for row in connection.execute("SELECT * FROM scheduler_jobs" + clause, params)]
            deliveries = [dict(row) for row in connection.execute("SELECT job_id, org_id, monitor_id, url, status, attempts, max_attempts, last_status_code, last_error, created_at, updated_at, delivered_at FROM webhook_deliveries" + clause, params)]
            attempts = [dict(row) for row in connection.execute("SELECT id, job_id, org_id, attempt, delivered, status_code, error, attempted_at FROM webhook_delivery_attempts" + clause, params)]
            crawls = [dict(row) for row in connection.execute("SELECT id, org_id, start_url, max_pages, depth, url_pattern, status, pages_crawled, truncated, created_at, completed_at FROM crawl_runs" + clause, params)]
            crawl_pages = [dict(row) for row in connection.execute("SELECT id, crawl_id, org_id, url, status, extracted, depth, error, content_hash, content_type, title FROM crawl_pages" + clause, params)]
        return redact_mapping({"monitors": monitors, "snapshots": snapshots, "jobs": jobs, "webhook_deliveries": deliveries, "webhook_attempts": attempts, "crawls": crawls, "crawl_pages": crawl_pages})
