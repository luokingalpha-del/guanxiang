"""持久化：SQLite（标准库 sqlite3）。

为什么不用 ORM：M1 只有 sessions / messages 两张表、查询全部是按主键取，
ORM 换不来任何东西，反而多一个依赖与一层隐式行为。SQLAlchemy 已被批准，
但按"最小改动"原则这里不用——如果后续需要迁移到 PostgreSQL，再评估引入。

表结构刻意简单：
- `sessions`：会话状态 + 槽位 + 计划（JSON 文本），一行一个会话
- `messages`：逐条消息，含盘面快照引用（charts 字段只在会话上存一份）
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from engine.orchestrator.session import Session

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    state       TEXT NOT NULL,
    slots       TEXT NOT NULL DEFAULT '{}',
    charts      TEXT NOT NULL DEFAULT '{}',
    domain      TEXT,
    plan        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT NOT NULL,
    text        TEXT NOT NULL,
    events      TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
"""


class Store:
    """单文件 SQLite + 一把写锁。多标签页并发写实测够用（WAL 下读不阻塞）。"""

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # ---------------------------------------------------------------- 会话

    def create_session(self, session_id: str | None = None,
                       slots: dict | None = None) -> Session:
        sid = session_id or f"s_{uuid.uuid4().hex[:12]}"
        session = Session(id=sid)
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO sessions (id, state, slots, charts) VALUES (?,?,?,?)",
                (sid, session.state, json.dumps({}, ensure_ascii=False), json.dumps({})),
            )
            self._conn.commit()
        return session

    def load_session(self, session_id: str) -> Session | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            return None
        session = Session(id=row["id"], state=row["state"])
        slots = json.loads(row["slots"] or "{}")
        if slots:
            for key, value in slots.items():
                if hasattr(session.slots, key):
                    setattr(session.slots, key, value)
        session.charts = json.loads(row["charts"] or "{}") or {}
        session.domain = row["domain"]
        session.plan = json.loads(row["plan"]) if row["plan"] else None
        return session

    def save_session(self, session: Session) -> None:
        with self._lock:
            self._conn.execute(
                """UPDATE sessions SET state=?, slots=?, charts=?, domain=?, plan=?,
                   updated_at=datetime('now') WHERE id=?""",
                (session.state,
                 json.dumps(session.slots.to_dict(), ensure_ascii=False),
                 json.dumps(session.charts, ensure_ascii=False),
                 session.domain,
                 json.dumps(session.plan, ensure_ascii=False) if session.plan else None,
                 session.id),
            )
            self._conn.commit()

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------------------------------------------------------- 消息

    def append_message(self, session_id: str, role: str, text: str,
                       events: list[dict] | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO messages (session_id, role, text, events) VALUES (?,?,?,?)",
                (session_id, role, text,
                 json.dumps(events, ensure_ascii=False) if events else None),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def messages(self, session_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, role, text, events, created_at FROM messages "
                "WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()
        return [{"id": r["id"], "role": r["role"], "text": r["text"],
                 "events": json.loads(r["events"]) if r["events"] else None,
                 "created_at": r["created_at"]} for r in rows]

    def close(self) -> None:
        self._conn.close()


_default_store: Store | None = None


def get_store() -> Store:
    """进程级默认库；测试用 `set_store()` 换成 `:memory:`。"""
    global _default_store
    if _default_store is None:
        import os
        _default_store = Store(os.environ.get("DB_PATH", "app.db"))
    return _default_store


def set_store(store: Store | None) -> None:
    global _default_store
    _default_store = store
