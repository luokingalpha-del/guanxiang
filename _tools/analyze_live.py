"""离线分析已经落盘的跑测原文：把"错误类别"落到具体字面量。

跑测报告只给类别计数，那没法判断是**模型的错**还是**我们的误报**——
必须看到被拦下的那个词、那条锚点、以及它所在的句子。本脚本只读 `live_out/*.md`，不联网。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.reading.verify import check_anchors, check_entities  # noqa: E402
from _tools.live_smoke import build_charts  # noqa: E402

charts = build_charts()


def statement_of(text: str, needle: str) -> str:
    for line in text.splitlines():
        if needle in line:
            return line.strip()[:150]
    return ""


def analyse(kind: str) -> None:
    files = sorted(ROOT.glob(f"_tools/live_out/r*-{kind}.md"))
    if not files:
        return
    print(f"\n=== {kind}（{len(files)} 份原文）===")
    entity_seen: dict[str, int] = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        for item in check_entities(text, charts.get(kind) or {}, kind):
            key = f"{item.get('type')}:{item.get('value')}"
            entity_seen[key] = entity_seen.get(key, 0) + 1
            if entity_seen[key] == 1:
                print(f"  entity {key}  ← {statement_of(text, item.get('value', ''))}")
    if not entity_seen:
        print("  实体检查：无越界")

    for path in files:
        text = path.read_text(encoding="utf-8")
        errs = check_anchors(text, charts.get(kind) or {})
        if not errs:
            continue
        print(f"  --- {path.name}: {len(errs)} 条锚点错误")
        for err in errs[:4]:
            anchor = err.get("anchor", "")
            print(f"      [{err.get('reason')}] {anchor}  detail={err.get('detail', '')}")
            print(f"          句：{statement_of(text, anchor)[:130]}")


for kind in ("bazi", "ziwei", "astro"):
    analyse(kind)
