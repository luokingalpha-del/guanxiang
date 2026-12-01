"""看七条建议在真模型上落地了没有。

检查项：金句有没有、张力是不是先给能力、尝试是不是两级、反思有没有灾难化、
依据里的人话在不在、卡片张数与边界。花一次真实调用。
"""
from __future__ import annotations

import json
import sys
import urllib.request

sys.path.insert(0, ".")

from engine.orchestrator.cards import (BENEFIT_MARKERS, COST_MARKERS,  # noqa: E402
                                       FEAR_WORDS)

BASE = "http://127.0.0.1:8000"
# 键名照 api/routes/reading.py 的 SLOT_FIELDS：地点只有一个 birthplace，
# 没有 province/city/district 三件套（那是前端表单自己的结构）
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
         "time_precision": "L1", "birthplace": "北京", "calendar_type": "solar"}


def main() -> int:
    body = json.dumps({"mode": "chart", "slots": SLOTS, "tier": "deep",
                       "focus": "overall"}, ensure_ascii=False).encode()
    request = urllib.request.Request(f"{BASE}/api/reading", data=body,
                                     headers={"Content-Type": "application/json"})
    name = ""
    cards: list[dict] = []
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
            if name == "card":
                cards.append(event)
            if name == "boundary":
                boundary = event.get("items") or []
            if name == "error":
                print("ERROR", json.dumps(event, ensure_ascii=False)[:300])
            if name == "done":
                plan = event.get("plan") or {}

    print(f"卡片 {len(cards)} 张，边界 {len(boundary)} 条")
    ok = True
    for card in cards:
        title = card.get("title", "")
        takeaway = card.get("takeaway") or ""
        tension = card.get("tension") or ""
        attempt = card.get("attempt") or ""
        reflect = " ".join(card.get("reflect") or [])
        evidence = card.get("evidence") or []
        glossed = [row for row in evidence if (row.get("detail") or "").strip()]
        two_sided = (any(word in tension for word in BENEFIT_MARKERS)
                     and any(word in tension for word in COST_MARKERS))
        # 两级不等于必须有"如果"三个字：模型常写成"先……。当场说不出口，就……"。
        # 这里只看有没有"退一步的替代"，措辞不管。
        two_step = any(word in attempt for word in (
            "如果", "太难", "或者", "也可以", "不行就", "说不出口", "做不到",
            "会后", "私下", "写在", "记在", "先", "哪怕"))
        fear = [word for word in FEAR_WORDS if word in reflect]
        flags = []
        if not takeaway:
            flags.append("缺金句"); ok = False
        if not two_sided:
            flags.append("张力只写一面"); ok = False
        if not two_step:
            flags.append("尝试只有一级"); ok = False
        if fear:
            flags.append("反思灾难化：" + "、".join(fear)); ok = False
        if evidence and not glossed:
            flags.append("依据没人话"); ok = False
        print(f"\n## {title}  {('[' + takeaway + ']') if takeaway else ''}")
        print(f"   依据 {len(evidence)} 条，其中带人话 {len(glossed)} 条")
        if glossed:
            print("   人话示例：", glossed[0].get("detail")[:70])
        print("   尝试：", attempt[:120])
        print("   判定：", "、".join(flags) if flags else "通过")

    findings = plan.get("cards", {})
    print("\n自检计数：", json.dumps(findings, ensure_ascii=False)[:160])
    print("\n总判定：", "通过" if ok else "未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
