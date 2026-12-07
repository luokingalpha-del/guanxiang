# -*- coding: utf-8 -*-
"""导出 50 条真样本到 `docs/79-样本评分表.csv`（docs/74 P2-7 的第一步）。

为什么从库里取、不重新生成：
- 库里是**真实会话**（含重写后的终稿），重新生成既慢又引入模型漂移；
- 评分要评"读者实际看到的东西"，落库文本就是那个东西。

分模块配额（尽量平均，缺额由其它模块补）：
chart（八字/紫微）15、星盘 8、塔罗 10、卦 8、星座 9 —— 合计 50。

用法：
    .\\_tools\\python311\\python.exe _tools\\export_scoring_samples.py
    .\\_tools\\python311\\python.exe _tools\\export_scoring_samples.py --limit 20
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path

DB = Path("app.db")
OUT = Path("docs/79-样本评分表.csv")
MODES = ("chart", "astro", "tarot", "gua", "zodiac")
QUOTA = {"chart": 15, "astro": 8, "tarot": 10, "gua": 8, "zodiac": 9}
TEXT_LIMIT = 0          # 0 = 不截断：评分要读完整结尾，截断会让"结尾不完整"变成假象
MIN_CHARS, MAX_CHARS = 150, 8000


def mode_of(charts_json: str) -> str:
    try:
        keys = set(json.loads(charts_json or "{}"))
    except (TypeError, ValueError):
        return ""
    if {"bazi", "ziwei"} & keys:
        return "chart"
    for name in ("astro", "tarot", "gua", "zodiac"):
        if name in keys:
            return name
    return ""


def cards_text(plan_json: str) -> str:
    """卡路径的 `messages.text` 只有洞察一句（≈25 字），正文在 `plan.cards_doc` 里。

    评分要评"读者看到的整份"，所以把卡片的标题/解释/场景/张力/尝试/反思拼回来。
    拼不出来就返回空串，让调用方跳过这条。
    """
    try:
        plan = json.loads(plan_json or "{}")
    except (TypeError, ValueError):
        return ""
    doc = plan.get("cards_doc") or {}
    cards = doc.get("cards") if isinstance(doc, dict) else None
    if not isinstance(cards, list):
        return ""
    parts: list[str] = []
    insight = (doc.get("insight") or "").strip()
    if insight:
        parts.append(insight)
    for card in cards:
        if not isinstance(card, dict):
            continue
        for key in ("title", "takeaway", "observe", "tension", "attempt"):
            value = card.get(key)
            if isinstance(value, str) and value.strip():
                parts.append(value.strip())
        for key in ("scenes", "reflect"):
            for line in card.get(key) or []:
                if isinstance(line, str) and line.strip():
                    parts.append(line.strip())
    return "\n".join(parts)


def collect(limit: int, since: str) -> list[dict]:
    con = sqlite3.connect(DB)
    rows = con.execute(
        "select m.session_id, m.text, s.charts, s.domain, m.created_at, s.plan"
        " from messages m join sessions s on s.id = m.session_id"
        " where m.role = 'assistant' and length(m.text) between ? and ?"
        "   and m.created_at >= ?"
        " order by m.created_at desc",
        (MIN_CHARS, MAX_CHARS, since)).fetchall()
    # 卡路径的正文不在 messages.text：另取一批短文本的会话，用 plan.cards_doc 拼回来。
    short_rows = con.execute(
        "select m.session_id, m.text, s.charts, s.domain, m.created_at, s.plan"
        " from messages m join sessions s on s.id = m.session_id"
        " where m.role = 'assistant' and length(m.text) < ?"
        "   and m.created_at >= ?"
        " order by m.created_at desc limit 400",
        (MIN_CHARS, since)).fetchall()
    picked: dict[str, list[dict]] = {mode: [] for mode in MODES}
    seen: set[str] = set()
    for session_id, text, charts, domain, created, plan in list(rows) + list(short_rows):
        mode = mode_of(charts)
        if mode not in picked or session_id in seen:
            continue
        if len(picked[mode]) >= QUOTA.get(mode, limit):
            continue
        body = text or ""
        if len(body) < MIN_CHARS and plan:
            rebuilt = cards_text(plan)
            if len(rebuilt) >= MIN_CHARS:
                body = rebuilt
        if len(body) < MIN_CHARS:
            continue
        seen.add(session_id)
        picked[mode].append({
            "session": session_id,
            "mode": mode,
            "domain": domain or "",
            "created": created or "",
            "text": body,
        })
    out: list[dict] = []
    for mode in MODES:
        out.extend(picked[mode])
    # 配额没凑满时，从所有没选中的会话里按时间补，直到 limit。
    if len(out) < limit:
        for session_id, text, charts, domain, created, plan in list(rows) + list(short_rows):
            if len(out) >= limit:
                break
            if session_id in seen:
                continue
            mode = mode_of(charts)
            if not mode:
                continue
            body = text or ""
            if len(body) < MIN_CHARS and plan:
                rebuilt = cards_text(plan)
                if len(rebuilt) >= MIN_CHARS:
                    body = rebuilt
            if len(body) < MIN_CHARS:
                continue
            seen.add(session_id)
            out.append({"session": session_id, "mode": mode, "domain": domain or "",
                        "created": created or "", "text": body})
    return out[:limit]


def load_previous_scores(path: Path) -> dict[str, tuple[str, str, str]]:
    """按会话 id 保留已经打过的分：重导出只换正文，不该把人工分冲掉。"""
    if not path.exists():
        return {}
    scores: dict[str, tuple[str, str, str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            session = (row.get("会话id") or "").strip()
            values = tuple((row.get(key) or "").strip() for key in
                           ("具体性(1-5)", "可核对性(1-5)", "专业性(1-5)"))
            if session and any(values):
                scores[session] = values  # type: ignore[assignment]
    return scores


def write_csv(samples: list[dict]) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    scores = load_previous_scores(OUT)
    with OUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["编号", "会话id", "模块", "方向", "生成时间",
                         "正文（全文）",
                         "具体性(1-5)", "可核对性(1-5)", "专业性(1-5)", "备注"])
        for index, sample in enumerate(samples, 1):
            body = " ".join((sample["text"] or "").split())
            if TEXT_LIMIT:
                body = body[:TEXT_LIMIT]
            kept = scores.get(sample["session"], ("", "", ""))
            writer.writerow([index, sample["session"], sample["mode"], sample["domain"],
                             sample["created"], body, *kept, ""])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=50)
    # 只评"现在的写法"：P5-103 之前的会话是旧文体（满篇"你"、套话多），
    # 放进基线会把分数拉低并掩盖新问题。默认从改造落地当天算起。
    parser.add_argument("--since", default="2026-12-07")
    args = parser.parse_args()
    samples = collect(args.limit, args.since)
    write_csv(samples)
    counts: dict[str, int] = {}
    for sample in samples:
        counts[sample["mode"]] = counts.get(sample["mode"], 0) + 1
    print(f"wrote {len(samples)} samples -> {OUT}")
    print("by mode:", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
