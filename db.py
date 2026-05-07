"""SQLite persistence: memory, conversations, messages, export/import."""

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from supabase import create_client, Client

_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None
_supabase: Optional[Client] = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_path() -> str:
    return os.environ.get("FRIDAY_DB_PATH", "./friday.db")


def get_supabase() -> Optional[Client]:
    global _supabase
    if _supabase is None:
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_KEY")
        if url and key:
            try:
                _supabase = create_client(url, key)
            except Exception as e:
                print(f"[Supabase init error] {e}")
    return _supabase


def get_conn() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            path = db_path()
            parent = os.path.dirname(os.path.abspath(path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            _conn = sqlite3.connect(path, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA foreign_keys = ON")
            _init_schema(_conn)
            _migrate_json_if_empty(_conn)
        return _conn


def _init_schema(c: sqlite3.Connection) -> None:
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS memory (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL DEFAULT 'default',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id)
        );
        CREATE TABLE IF NOT EXISTS recent_opens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL DEFAULT 'default',
            label TEXT NOT NULL,
            opened_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL DEFAULT 'default',
            label TEXT NOT NULL,
            remind_at TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'one_off',
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        );
        """
    )
    c.commit()


def _value_to_text(v: Any) -> str:
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    return json.dumps(v, ensure_ascii=False)


def _text_to_value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _migrate_json_if_empty(c: sqlite3.Connection) -> None:
    n = c.execute("SELECT COUNT(*) AS n FROM memory").fetchone()["n"]
    if n > 0:
        return
    legacy = os.environ.get("FRIDAY_MEMORY_PATH", "memory.json")
    if not os.path.isfile(legacy):
        return
    try:
        data = json.load(open(legacy, encoding="utf-8"))
        if not isinstance(data, dict):
            return
        now = _now_iso()
        for k, v in data.items():
            c.execute(
                "INSERT INTO memory (key, value, updated_at) VALUES (?, ?, ?)",
                (str(k), _value_to_text(v), now),
            )
        c.commit()
    except Exception as e:
        print(f"[db migrate memory.json] {e}")


def load_memory_dict(c: sqlite3.Connection) -> Dict[str, Any]:
    with _lock:
        out: Dict[str, Any] = {}
        for row in c.execute("SELECT key, value FROM memory"):
            out[row["key"]] = _text_to_value(row["value"])
        return out


def persist_memory(c: sqlite3.Connection, data: Dict[str, Any]) -> None:
    now = _now_iso()
    with _lock:
        c.execute("BEGIN IMMEDIATE")
        try:
            c.execute("DELETE FROM memory")
            for k, v in data.items():
                c.execute(
                    "INSERT INTO memory (key, value, updated_at) VALUES (?, ?, ?)",
                    (str(k), _value_to_text(v), now),
                )
            c.commit()
        except Exception:
            c.rollback()
            raise

    # Optional Supabase sync
    sb = get_supabase()
    if sb:
        try:
            # For memory, we'll use a simple upsert if possible, or just replace
            rows = [{"key": k, "value": _value_to_text(v), "updated_at": now} for k, v in data.items()]
            if rows:
                sb.table("memory").upsert(rows).execute()
        except Exception as e:
            print(f"[Supabase memory sync error] {e}")


def get_or_create_default_conversation(c: sqlite3.Connection) -> int:
    with _lock:
        row = c.execute(
            "SELECT id FROM conversations WHERE session_id = ? LIMIT 1",
            ("default",),
        ).fetchone()
        if row:
            return int(row["id"])
        c.execute(
            "INSERT INTO conversations (session_id, created_at) VALUES (?, ?)",
            ("default", _now_iso()),
        )
        c.commit()
        rid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        return int(rid)


def add_message(c: sqlite3.Connection, conversation_id: int, role: str, content: str) -> None:
    now = _now_iso()
    with _lock:
        c.execute(
            "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (conversation_id, role, content, now),
        )
        c.commit()

    # Optional Supabase sync
    sb = get_supabase()
    if sb:
        try:
            sb.table("messages").insert({
                "conversation_id": conversation_id,
                "role": role,
                "content": content,
                "created_at": now
            }).execute()
        except Exception as e:
            print(f"[Supabase message sync error] {e}")


def list_messages_for_export(c: sqlite3.Connection) -> List[Dict[str, Any]]:
    with _lock:
        rows = c.execute(
            """
            SELECT m.id, m.conversation_id, m.role, m.content, m.created_at
            FROM messages m
            ORDER BY m.id ASC
            """
        ).fetchall()
        return [
            {
                "id": r["id"],
                "conversation_id": r["conversation_id"],
                "role": r["role"],
                "content": r["content"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]


def replace_memory_from_backup(c: sqlite3.Connection, mem: Dict[str, Any]) -> None:
    persist_memory(c, mem if isinstance(mem, dict) else {})


def append_messages_from_backup(
    c: sqlite3.Connection, conversation_id: int, messages: List[Dict[str, Any]]
) -> None:
    with _lock:
        for m in messages:
            role = m.get("role") or "user"
            content = m.get("content") or ""
            created = m.get("created_at") or _now_iso()
            c.execute(
                "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (conversation_id, role, content, created),
            )
        c.commit()


def clear_messages(c: sqlite3.Connection) -> None:
    with _lock:
        c.execute("DELETE FROM messages")
        c.commit()


def add_reminder(c: sqlite3.Connection, label: str, remind_at: str, kind: str = "one_off") -> int:
    now = _now_iso()
    with _lock:
        c.execute(
            "INSERT INTO reminders (label, remind_at, kind, created_at) VALUES (?, ?, ?, ?)",
            (label, remind_at, kind, now),
        )
        c.commit()
        rid = c.execute("SELECT last_insert_rowid()").fetchone()[0]

    # Optional Supabase sync
    sb = get_supabase()
    if sb:
        try:
            sb.table("reminders").insert({
                "label": label,
                "remind_at": remind_at,
                "kind": kind,
                "status": "pending",
                "created_at": now
            }).execute()
        except Exception as e:
            print(f"[Supabase reminder sync error] {e}")

    return rid


def list_reminders(c: sqlite3.Connection, status: Optional[str] = None) -> List[Dict[str, Any]]:
    with _lock:
        query = "SELECT * FROM reminders"
        args = []
        if status:
            query += " WHERE status = ?"
            args.append(status)
        query += " ORDER BY remind_at ASC"
        rows = c.execute(query, args).fetchall()
        return [dict(r) for r in rows]


def update_reminder_status(c: sqlite3.Connection, reminder_id: int, status: str) -> None:
    with _lock:
        c.execute("UPDATE reminders SET status = ? WHERE id = ?", (status, reminder_id))
        c.commit()
