"""真模型跑一次卦象解读：把 SSE 事件打出来，并逐条看内容纪律。

不是测试——它花一次真实调用，用来看"写出来到底像不像话"。
判定看四件事：卡数、锚点能不能核到、有没有混用别的体系、边界四层在不在。
"""
from __future__ import annotations

import json
import sys
import urllib.request

sys.path.insert(0, ".")

from engine.gua import record as gua_record          # noqa: E402
from engine.orchestrator.cards import (ABSOLUTE_WORDS, HARSH_WORDS,  # noqa: E402
                                       check_cards, parse_cards)
from engine.reading.verify import check_anchors       # noqa: E402

BASE = "http://127.0.0.1:8000"
QUESTION = "这份工作要不要接"
GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}
FOREIGN = ("六亲", "六神", "世应", "纳甲", "旬空", "伏神", "日辰", "月建",
           "上升", "宫位", "相位", "十神", "日主", "大运", "四化", "主星")


def stream() -> tuple[str, list[dict]]:
    body = json.dumps({"mode": "gua", "question": QUESTION, "gua": GUA,
                       "tier": "standard"}, ensure_ascii=False).encode()
    request = urllib.request.Request(f"{BASE}/api/reading", data=body,
                                     headers={"Content-Type": "application/json"})
    text = ""
    events: list[dict] = []
    with urllib.request.urlopen(request, timeout=300) as response:
        name = ""
        for raw in response:
            line = raw.decode("utf-8").strip()
            if line.startswith("event: "):
                name = line[7:]
                continue
            if not line.startswith("data: "):
                continue
            try:
                payload = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            # SSE 的 data 里没有 type，类型在前面那行 event: 上
            events.append({"type": name, "data": payload})
            if name == "delta":
                # 注意：delta 只带"一句话洞察"。卡片正文走 card 事件，
                # 只看 delta 会得出"一张卡都没有"的错误结论（踩过一次）。
                text += payload.get("text", "")
    return text, events


def main() -> int:
    text, events = stream()
    print("=== 事件流 ===")
    for event in events:
        data = event.get("data") or {}
        if event["type"] in ("state", "chart", "subject", "boundary", "done", "segment", "error"):
            detail = data.get("label") or data.get("summary") or data.get("kind") or ""
            print(f"  {event['type']:8} {detail}")
    print("\n=== 正文 ===")
    print(text.strip()[:2400])

    record = gua_record.build(gua_record.GuaRequest(**GUA)).to_dict()
    charts = {"gua": record}
    plan = next((e["data"].get("plan") or {} for e in events if e["type"] == "done"), {})
    doc_json = plan.get("cards_doc") or {}
    print("\n=== 自检 ===")
    blocked = [word for word in HARSH_WORDS + ABSOLUTE_WORDS if word in text]
    foreign = [word for word in FOREIGN if word in text]
    # 卡片正文从 done 的 cards_doc 复原：它是最终落库的那一份，
    # 与页面上看到的同源（流式过程中的中间版本不算数）
    rebuilt = ("<<<洞察>>>\n" + (doc_json.get("insight") or "") + "\n<<<主题>>>\n")
    for card in doc_json.get("cards") or []:
        rebuilt += f"## {card.get('title', '')}\n观察：{card.get('observe', '')}\n场景：\n"
        rebuilt += "".join(f"- {item}\n" for item in card.get("scenes") or [])
        rebuilt += (f"张力：{card.get('tension', '')}\n尝试：{card.get('attempt', '')}\n"
                    f"反思：{card.get('reflect', '')}\n依据：{' '.join(card.get('anchors') or [])}\n")
    rebuilt += "<<<边界>>>\n" + "".join(f"- {item}\n" for item in doc_json.get("boundary") or [])
    text = rebuilt
    doc = parse_cards(text)
    findings = check_cards(doc, charts)
    anchors = check_anchors(text, charts)
    print(f"  卡数            {len(doc.cards)}（契约 2–3）；done 事件记录 {plan.get('cards', {}).get('cards')}")
    print(f"  洞察            {doc.insight[:40]}")
    print(f"  边界条数        {len(doc.boundary)}")
    print(f"  恐吓/绝对词      {blocked or '无'}")
    print(f"  混用别的体系      {foreign or '无'}")
    print(f"  锚点错误        {[e.get('reason') for e in anchors] or '无'}")
    print(f"  卡片 findings   {[(f['kind']) for f in findings] or '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
