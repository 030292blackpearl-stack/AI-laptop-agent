"""SQLite-backed persistent memory for conversations and user facts."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import DB_PATH


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tool_trace TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'general',
                    fact TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                );
                """
            )

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        tool_trace: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        trace_json = json.dumps(tool_trace or [])
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO messages (session_id, role, content, tool_trace, created_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, role, content, trace_json, _utc_now()),
            )
            return int(cur.lastrowid)

    def get_recent_messages(self, session_id: str = "default", limit: int = 24) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, session_id, role, content, tool_trace, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        items = []
        for row in reversed(rows):
            items.append(
                {
                    "id": row["id"],
                    "session_id": row["session_id"],
                    "role": row["role"],
                    "content": row["content"],
                    "tool_trace": json.loads(row["tool_trace"] or "[]"),
                    "created_at": row["created_at"],
                }
            )
        return items

    def clear_messages(self, session_id: str = "default") -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))

    def add_fact(self, fact: str, category: str = "general") -> Dict[str, Any]:
        cleaned = fact.strip()
        if not cleaned:
            return {"saved": False, "reason": "Empty fact"}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO facts (category, fact, created_at) VALUES (?, ?, ?)",
                (category.strip() or "general", cleaned, _utc_now()),
            )
        return {"saved": True, "fact": cleaned, "category": category}

    def list_facts(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, category, fact, created_at FROM facts ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_fact(self, fact_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
            return cur.rowcount > 0

    def format_facts_for_prompt(self, limit: int = 20) -> str:
        facts = self.list_facts(limit=limit)
        if not facts:
            return "No saved user memories yet."
        return "\n".join(f"- [{f['category']}] {f['fact']}" for f in facts)
