"""SQLite-backed conversation logger with session & checkpoint support."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

from src.config import settings

logger = logging.getLogger(__name__)

_DB_PATH = settings.database_url.replace("sqlite:///", "")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id   TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    role         TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    content      TEXT NOT NULL,
    metadata     TEXT,                          -- JSON blob
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS checkpoints (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    step_name    TEXT NOT NULL,
    state_json   TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS step_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   TEXT NOT NULL REFERENCES sessions(session_id),
    step_name    TEXT NOT NULL,
    duration_ms  REAL,
    input_json   TEXT,
    output_json  TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    """Return a thread-local connection, creating it (and the schema) if needed."""
    if not hasattr(_local, "conn") or _local.conn is None:
        Path(_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.executescript(_SCHEMA)
    return _local.conn


@contextmanager
def _cursor() -> Generator[sqlite3.Cursor, None, None]:
    conn = _get_conn()
    cur = conn.cursor()
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# ---------- public API -------------------------------------------------------


def ensure_session(session_id: str) -> None:
    with _cursor() as cur:
        cur.execute(
            "INSERT OR IGNORE INTO sessions (session_id) VALUES (?)",
            (session_id,),
        )
        cur.execute(
            "UPDATE sessions SET updated_at = datetime('now') WHERE session_id = ?",
            (session_id,),
        )


def save_message(
    session_id: str,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    ensure_session(session_id)
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO messages (session_id, role, content, metadata) VALUES (?, ?, ?, ?)",
            (session_id, role, content, json.dumps(metadata) if metadata else None),
        )
    logger.debug("Saved %s message for session %s", role, session_id)


def save_checkpoint(session_id: str, step_name: str, state: dict[str, Any]) -> None:
    ensure_session(session_id)
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO checkpoints (session_id, step_name, state_json) VALUES (?, ?, ?)",
            (session_id, step_name, json.dumps(state, default=str)),
        )
    logger.debug("Checkpoint '%s' saved for session %s", step_name, session_id)


def log_step(
    session_id: str,
    step_name: str,
    duration_ms: float,
    input_data: Any = None,
    output_data: Any = None,
) -> None:
    ensure_session(session_id)
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO step_logs (session_id, step_name, duration_ms, input_json, output_json) VALUES (?, ?, ?, ?, ?)",
            (
                session_id,
                step_name,
                duration_ms,
                json.dumps(input_data, default=str) if input_data else None,
                json.dumps(output_data, default=str) if output_data else None,
            ),
        )


def list_sessions() -> list[dict[str, Any]]:
    """Return all sessions with message counts, ordered by most recent."""
    with _cursor() as cur:
        cur.execute(
            """
            SELECT s.session_id, s.created_at, s.updated_at,
                   COUNT(m.id) AS message_count
            FROM sessions s
            LEFT JOIN messages m ON m.session_id = s.session_id
            GROUP BY s.session_id
            ORDER BY s.updated_at DESC
            """
        )
        return [dict(row) for row in cur.fetchall()]


def get_conversation_history(session_id: str) -> list[dict[str, Any]]:
    with _cursor() as cur:
        cur.execute(
            "SELECT role, content, metadata, created_at FROM messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        return [dict(row) for row in cur.fetchall()]


def get_session_logs(session_id: str) -> list[dict[str, Any]]:
    with _cursor() as cur:
        cur.execute(
            "SELECT step_name, duration_ms, input_json, output_json, created_at "
            "FROM step_logs WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        return [dict(row) for row in cur.fetchall()]


def get_session_stats(session_id: str) -> dict[str, Any] | None:
    """Aggregate session data for the Stats tab."""
    with _cursor() as cur:
        cur.execute(
            "SELECT created_at, updated_at FROM sessions WHERE session_id = ?",
            (session_id,),
        )
        session_row = cur.fetchone()
        if not session_row:
            return None

        cur.execute(
            "SELECT role, content, metadata, created_at FROM messages "
            "WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        messages = [dict(row) for row in cur.fetchall()]

        cur.execute(
            "SELECT step_name, duration_ms, input_json, output_json, created_at "
            "FROM step_logs WHERE session_id = ? ORDER BY id",
            (session_id,),
        )
        step_logs = [dict(row) for row in cur.fetchall()]

    user_count = sum(1 for m in messages if m["role"] == "user")
    assistant_count = sum(1 for m in messages if m["role"] == "assistant")

    return {
        "session_id": session_id,
        "session": dict(session_row),
        "messages": {
            "total": len(messages),
            "user_count": user_count,
            "assistant_count": assistant_count,
        },
        "step_logs": step_logs,
    }
