"""SQLite connection helper that releases file handles deterministically."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager


class ClosingConnection(sqlite3.Connection):
    """Commit or roll back like ``sqlite3.Connection``, then close on ``with`` exit.

    The standard connection context manager only ends the transaction. Leaving the
    handle open leaks descriptors in long-running servers and keeps the database
    file locked on Windows.
    """

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class SharedConnection:
    """Let nested ``with`` blocks reuse an open transaction instead of committing each step."""

    def __init__(self) -> None:
        self._local = threading.local()

    def current(self) -> "_Borrowed | None":
        connection = getattr(self._local, "connection", None)
        return _Borrowed(connection) if connection is not None else None

    @contextmanager
    def use(self, connection: sqlite3.Connection):
        self._local.connection = connection
        try:
            yield
        finally:
            self._local.connection = None


class _Borrowed:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def __enter__(self) -> sqlite3.Connection:
        return self._connection

    def __exit__(self, *_exc: object) -> None:
        return None  # the owner of the transaction commits or rolls back


def connect(path: str, timeout: float = 30) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=timeout, factory=ClosingConnection)
