"""塔罗 / 星座入口的端到端探针：真解读 → 报告 → 盘面视图。

这两个入口此前从未真跑过（只测过引擎层）。跑一遍要确认三件事：
① 入口能出四段报告；② 报告 appendix.views 里有这张"盘"；
③ 视图里带够了界面上要显示的东西（牌位语义 / 精度声明）。
"""
from __future__ import annotations

import json
import urllib.request

BASE = "http://127.0.0.1:8000"

CASES = [
    ("tarot", {"mode": "tarot", "question": "要不要换工作", "tier": "standard",
               "focus": "career"}, "tarot"),
    ("zodiac", {"mode": "zodiac", "zodiac_sign": "处女", "focus": "overall",
                "slots": {"birth_date": "1990-09-05"}}, "zodiac"),
]


def run(body: dict) -> tuple[str, dict]:
    req = urllib.request.Request(
        f"{BASE}/api/reading", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=420) as resp:
        session_id = resp.headers.get("X-Session-Id")
        for _ in resp:
            pass
    with urllib.request.urlopen(f"{BASE}/api/session/{session_id}/report?format=json",
                                timeout=60) as resp:
        return session_id, json.loads(resp.read().decode("utf-8"))


def text_len(section: dict) -> int:
    """一段的"有多少话"：正文 text + 结构化 items + 问答 blocks 里的答案。

    只看 `text` 会得出"四段是空的"这种假警报——正文在 `blocks`（问答）里。
    """
    total = len(section.get("text") or "")
    total += sum(len(i.get("do") or i.get("text") or "") for i in section.get("items") or [])
    total += sum(len(b.get("answer") or b.get("text") or "")
                 for b in section.get("blocks") or [])
    return total


def main() -> int:
    bad = 0
    for name, body, kind in CASES:
        session_id, report = run(body)
        view = (report.get("appendix") or {}).get("views", {}).get(kind)
        sections = report["sections"]
        filled = [f"{s['id']}={text_len(s)}字" for s in sections if text_len(s) > 0]
        print(f"\n== {name} · 会话 {session_id}")
        print(f"   四段: {filled}")
        print(f"   视图存在: {bool(view)}  kinds={report['meta']['kinds']}")
        if kind == "tarot" and view:
            cards = view["cards"]
            print(f"   牌 {len(cards)} 张: "
                  + " / ".join(f"{c['position']}:{c['name']}{'↓' if c['reversed'] else ''}"
                               for c in cards))
            print(f"   位置语义齐备: {all(c['asks'] for c in cards)}  "
                  f"seed={view['seed']}  {view['spread_name']}")
            print(f"   分布: {view['major_verdict']} | {view['absent_note']}")
        if kind == "zodiac" and view:
            print(f"   {view['sign']} {view['range']} {view['element']}/{view['modality']}"
                  f" 守护={view['ruler']} traits={view['traits']}")
            print(f"   精度声明: {view['disclaimer'][:40]}…")
        if not view or not filled:
            bad += 1
            print("   ✗ 缺视图或缺正文")
        else:
            print("   ✓ 报告与盘面都在")
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
