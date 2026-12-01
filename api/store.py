"""持久化：SQLite（标准库 sqlite3）。

为什么不用 ORM：M1 只有 sessions / messages 两张表、查询全部是按主键取，
ORM 换不来任何东西，反而多一个依赖与一层隐式行为。SQLAlchemy 已被批准，
但按"最小改动"原则这里不用——如果后续需要迁移到 PostgreSQL，再评估引入。

表结构刻意简单：
- `sessions`：会话状态 + 槽位 + 计划（JSON 文本），一行一个会话
- `messages`：逐条消息，含盘面快照引用（charts 字段只在会话上存一份）
"""

from __future__ import annotations

import contextlib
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
    client      TEXT,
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
-- 反馈：一次解读的某一条建议，「做到 / 做了一部分 / 没做」。
-- 只回答"这条对你有没有落地"，不回答"准不准"——准不准没有外部真值，
-- 而落地与否是用户自己知道的事实（docs/32）。
CREATE TABLE IF NOT EXISTS feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    client      TEXT,
    item_index  INTEGER NOT NULL,
    verdict     TEXT NOT NULL,
    note        TEXT,
    -- suggestion = 破局段的建议（做没做）；card = 主题卡（像不像/想深入）
    target      TEXT NOT NULL DEFAULT 'suggestion',
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(session_id, item_index, target)
);
CREATE INDEX IF NOT EXISTS idx_feedback_client ON feedback(client, session_id);
"""

# 「做没做」与「像不像」是两类反馈：
# done/partial/not_done 属于建议（做没做），fit/off/think 属于主题卡（像不像/想深入）。
# 合成一套会逼用户回答一个他没被问到的问题。
FEEDBACK_VERDICTS = ("done", "partial", "not_done", "fit", "off", "think")


def _widen_feedback_unique(conn: sqlite3.Connection) -> None:
    """把 `UNIQUE(session_id, item_index)` 放宽成三元组。

    SQLite 改不了约束，只能重建表。这段只在**老库**上跑一次：
    新库建表语句已经是三元组，`sqlite_master` 里查不到两元组就什么都不做。

    为什么必须改：建议与主题卡的序号都从 0 起，两元组唯一键会让
    "第 1 张卡不太像"和"第 1 条建议做到了"互相覆盖（docs/47）。
    """
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='feedback'").fetchone()
    if not row or not row["sql"] or "target" in (row["sql"] or "").split("UNIQUE", 1)[-1]:
        return
    conn.executescript("""
        ALTER TABLE feedback RENAME TO feedback_old;
        CREATE TABLE feedback (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            client      TEXT,
            item_index  INTEGER NOT NULL,
            verdict     TEXT NOT NULL,
            note        TEXT,
            target      TEXT NOT NULL DEFAULT 'suggestion',
            created_at  TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(session_id, item_index, target)
        );
        INSERT INTO feedback (id, session_id, client, item_index, verdict, note, target,
                              created_at, updated_at)
            SELECT id, session_id, client, item_index, verdict, note,
                   COALESCE(target, 'suggestion'), created_at, updated_at
              FROM feedback_old;
        DROP TABLE feedback_old;
        CREATE INDEX IF NOT EXISTS idx_feedback_client ON feedback(client, session_id);
    """)
    conn.commit()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """给既有库补列（`CREATE TABLE IF NOT EXISTS` 不会给老表加字段）。

    线上库是既成事实：不能要求用户删库重建，也不能悄悄丢掉历史会话。
    """
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


class StoreTimeout(RuntimeError):
    """等写锁超时。带上库路径，好让日志直接指到出问题的文件。"""


class Store:
    """单文件 SQLite + 一把写锁。多标签页并发写实测够用（WAL 下读不阻塞）。

    ## 为什么加超时（这条是被事故逼出来的）

    原来只有 `threading.Lock()` 与 sqlite 的默认等待：**任何一个卡住的语句会让这把锁
    永远不释放，之后所有落库操作无声挂死**。实测过一次：服务跑了一段时间后
    `POST /api/session` 与 `POST /api/reading`（它在开流前就建会话）双双无响应、
    零字节返回，而 `/api/health`、`/api/chart`（不碰库）照常 200；重启进程立刻恢复。
    症状是"页面一直转圈"，日志里什么都没有——最坏的一类故障：不报错、不降级、只是不动。

    现在两道闸：`PRAGMA busy_timeout` 限制 sqlite 自己等锁的时间，
    `_lock.acquire(timeout=…)` 限制在这一层等锁的时间；超时抛 `StoreTimeout`，
    由上层变成一个带 code 的错误响应。宁可让一次请求失败，也不要整站静默停摆。
    """

    # 等锁上限（秒）。正常写入是毫秒级，10 秒还没拿到锁基本可以断定有语句卡住了，
    # 再等下去只会把所有请求一起拖死。
    LOCK_TIMEOUT_S = 10.0
    # sqlite 自己的等锁上限（毫秒）：比上一档短，让"有人占着库"尽早暴露。
    BUSY_TIMEOUT_MS = 5000

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute(f"PRAGMA busy_timeout={self.BUSY_TIMEOUT_MS}")
        self._conn.executescript(SCHEMA)
        # 老库补列：`sessions.client` 是本批次新增的（反馈要能串起同一个人的前后两次）
        _ensure_column(self._conn, "sessions", "client", "TEXT")
        # 主题卡反馈（docs/46）：老库的 feedback 表没有 target 列，补上；
        # 唯一键仍是 (session_id, item_index)——同一张卡重复点只留最后一次。
        _ensure_column(self._conn, "feedback", "target", "TEXT NOT NULL DEFAULT 'suggestion'")
        _widen_feedback_unique(self._conn)
        self._conn.commit()

    @contextlib.contextmanager
    def _write(self):
        """拿写锁，最多等 `LOCK_TIMEOUT_S` 秒；超时抛 StoreTimeout，不无限期挂着。"""
        acquired = self._lock.acquire(timeout=self.LOCK_TIMEOUT_S)
        if not acquired:
            raise StoreTimeout(
                f"等写锁超过 {self.LOCK_TIMEOUT_S:g} 秒（库：{self.path}）："
                "多半是有一条语句卡住了，请检查是否有长事务或外部进程占着这个库")
        try:
            yield
        finally:
            self._lock.release()

    # ---------------------------------------------------------------- 会话

    def create_session(self, session_id: str | None = None,
                       slots: dict | None = None,
                       client: str | None = None) -> Session:
        sid = session_id or f"s_{uuid.uuid4().hex[:12]}"
        session = Session(id=sid)
        with self._write():
            self._conn.execute(
                "INSERT OR IGNORE INTO sessions (id, state, slots, charts, client) "
                "VALUES (?,?,?,?,?)",
                (sid, session.state, json.dumps({}, ensure_ascii=False), json.dumps({}),
                 client),
            )
            self._conn.commit()
        return session

    def load_session(self, session_id: str) -> Session | None:
        with self._write():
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
        with self._write():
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
        with self._write():
            cur = self._conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------------------------------------------------------- 消息

    def append_message(self, session_id: str, role: str, text: str,
                       events: list[dict] | None = None) -> int:
        with self._write():
            cur = self._conn.execute(
                "INSERT INTO messages (session_id, role, text, events) VALUES (?,?,?,?)",
                (session_id, role, text,
                 json.dumps(events, ensure_ascii=False) if events else None),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def messages(self, session_id: str) -> list[dict[str, Any]]:
        with self._write():
            rows = self._conn.execute(
                "SELECT id, role, text, events, created_at FROM messages "
                "WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()
        return [{"id": r["id"], "role": r["role"], "text": r["text"],
                 "events": json.loads(r["events"]) if r["events"] else None,
                 "created_at": r["created_at"]} for r in rows]

    # ---------------------------------------------------------------- 反馈

    def save_feedback(self, session_id: str, item_index: int, verdict: str,
                      *, client: str | None = None, note: str | None = None,
                      target: str = "suggestion") -> dict:
        """记一条反馈。同一条建议再提交就覆盖——人会改答案，重复记会算成两次。

        返回落库后的状态，便于接口直接回显（前端不用再拉一次）。
        """
        if verdict not in FEEDBACK_VERDICTS:
            raise ValueError(f"未知的反馈取值：{verdict}")
        with self._write():
            self._conn.execute(
                """INSERT INTO feedback (session_id, client, item_index, verdict, note, target)
                   VALUES (?,?,?,?,?,?)
                   ON CONFLICT(session_id, item_index, target) DO UPDATE SET
                     verdict=excluded.verdict,
                     note=COALESCE(excluded.note, feedback.note),
                     client=COALESCE(feedback.client, excluded.client),
                     updated_at=datetime('now')""",
                (session_id, client, item_index, verdict, note, target),
            )
            self._conn.commit()
            # 回显必须带上 target：建议与卡的序号都从 0 起，少一个条件会读到别人的行
            row = self._conn.execute(
                """SELECT * FROM feedback
                    WHERE session_id = ? AND item_index = ? AND target = ?""",
                (session_id, item_index, target)).fetchone()
        return dict(row) if row else {}

    def feedback(self, session_id: str) -> dict[int, dict[str, Any]]:
        with self._write():
            rows = self._conn.execute(
                "SELECT item_index, verdict, note, updated_at FROM feedback "
                "WHERE session_id = ? ORDER BY item_index", (session_id,)).fetchall()
        return {int(r["item_index"]): {"verdict": r["verdict"], "note": r["note"],
                                       "updated_at": r["updated_at"]} for r in rows}

    def client_history(self, client: str, limit: int = 20) -> list[dict[str, Any]]:
        """同一个人的历史会话，带各自的反馈与议题（新→旧）。

        `client` 是浏览器本地生成的匿名 id，不是账户：换设备、清缓存就断了。
        这一点在 docs/32 里写明，不假装有账户体系。
        """
        with self._write():
            rows = self._conn.execute(
                """SELECT id, domain, plan, created_at, updated_at FROM sessions
                   WHERE client = ? ORDER BY updated_at DESC, id DESC LIMIT ?""",
                (client, limit)).fetchall()
            out = []
            for row in rows:
                items = self._conn.execute(
                    """SELECT item_index, verdict, note, target FROM feedback
                       WHERE session_id = ?""",
                    (row["id"],)).fetchall()
                out.append({
                    "session_id": row["id"],
                    "focus": row["domain"] or "overall",
                    "plan": json.loads(row["plan"]) if row["plan"] else {},
                    "created_at": row["created_at"],
                    # 建议反馈与主题卡反馈的序号都从 0 起，**必须分开**：
                    # 合成一个 dict 会让"第 2 张卡不太像"被读成"第 2 条建议没做"
                    "feedback": {int(i["item_index"]): {"verdict": i["verdict"],
                                                       "note": i["note"]}
                                 for i in items
                                 if (i["target"] or "suggestion") == "suggestion"},
                    "card_feedback": {int(i["item_index"]): {"verdict": i["verdict"],
                                                            "note": i["note"]}
                                      for i in items if i["target"] == "card"},
                })
        return out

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
