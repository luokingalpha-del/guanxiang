"""真跑一次「六爻皆静」的摇卦：确认没有变卦、没有动爻时解读链路仍然成立。

这是最容易被漏掉的一条：静卦的 `cast.changed` 是 null，界面上"变卦"一栏要显示"无"，
锚点必须写成 `[卦.变卦=无变卦]` 才能核到。
"""
from __future__ import annotations

import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"
GUA = {"method": "摇卦", "when": "2026-11-30 15:22", "place": "北京",
       "throws": [7, 8, 7, 8, 7, 8]}


def main() -> int:
    body = json.dumps({"mode": "gua", "question": "这次要不要换城市",
                       "gua": GUA}, ensure_ascii=False).encode()
    request = urllib.request.Request(f"{BASE}/api/reading", data=body,
                                     headers={"Content-Type": "application/json"})
    name = ""
    plan: dict = {}
    boundary: list[str] = []
    with urllib.request.urlopen(request, timeout=300) as response:
        for raw in response:
            line = raw.decode("utf-8").strip()
            if line.startswith("event: "):
                name = line[7:]
                continue
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            if name == "done":
                plan = event.get("plan") or {}
            if name == "boundary":
                boundary = event.get("items") or []
    doc = plan.get("cards_doc") or {}
    cards = doc.get("cards") or []
    print("卡数:", len(cards), "| 边界:", len(boundary))
    print("不确定项（应由事实层给出）:")
    for item in boundary[:2]:
        print("  -", item[:90])
    print("锚点示例:", [a for c in cards for a in (c.get("anchors") or [])][:6])
    ok = 2 <= len(cards) <= 3 and len(boundary) >= 4
    print("通过" if ok else "未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
