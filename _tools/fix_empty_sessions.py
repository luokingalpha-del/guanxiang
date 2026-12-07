# -*- coding: utf-8 -*-
"""把"生成失败却存成正常解读"的历史会话标成 SX（P1-4 的数据侧收尾）。

判定同时满足两条才算失败：
1. 没有 assistant 消息，或正文长度 0；
2. `sessions.plan` 里没有 `cards_doc.cards`（卡路径的正文在 plan 里，正文短是正常的）。

默认只**试算**、不写库；确认后加 `--apply`。

用法：
    .\\_tools\\python311\\python.exe _tools\\fix_empty_sessions.py
    .\\_tools\\python311\\python.exe _tools\\fix_empty_sessions.py --apply
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

DB = Path("app.db")


def has_cards(plan_json: str | None) -> bool:
    try:
        plan = json.loads(plan_json or "{}")
    except (TypeError, ValueError):
        return False
    doc = plan.get("cards_doc") or {}
    return bool(isinstance(doc, dict) and doc.get("cards"))


def find(db: Path) -> list[tuple[str, str, int]]:
    con = sqlite3.connect(db)
    rows = con.execute(
        "select s.id, s.state, s.created_at, s.plan,"
        " coalesce((select length(text) from messages m"
        "           where m.session_id = s.id and m.role = 'assistant'), 0) as size"
        " from sessions s"
        " where s.state = 'S5'"
        " order by s.created_at").fetchall()
    bad: list[tuple[str, str, int]] = []
    for session_id, state, created, plan, size in rows:
        if size > 0 or has_cards(plan):
            continue
        bad.append((session_id, created, size))
    return bad


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="真写库（默认只试算）")
    args = parser.parse_args()
    bad = find(DB)
    print(f"候选 {len(bad)} 条（state=S5、无正文、无 cards_doc）")
    for session_id, created, _ in bad[:10]:
        print("  ", session_id, created)
    if len(bad) > 10:
        print(f"   … 另外 {len(bad) - 10} 条")
    if not args.apply:
        print("试算模式：未写库。加 --apply 执行。")
        return 0
    if not bad:
        return 0
    con = sqlite3.connect(DB)
    with con:
        con.executemany("update sessions set state = 'SX' where id = ?",
                        [(session_id,) for session_id, _, _ in bad])
    print(f"已标记 {len(bad)} 条为 SX")
    left = con.execute("select count(*) from sessions where state='S5'").fetchone()[0]
    print("剩余 S5 会话:", left)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
