"""主题卡真实一轮：起盘 → 流式收卡 → 打印内容质量指标。

这一轮关心的是**内容**，不是接口：读者读完会不会觉得"被说中，但没被说死"。
所以脚本把五件事打出来：

1. 洞察句（是否无术语、是否像通用文案）；
2. 每张卡的六字段是否齐全、场景数、锚点数；
3. 自检 finding（恐吓词 / 通用句 / 缺字段 / 无锚点）；
4. 边界条数（出生时间精度、宫位、行运倾向）；
5. 原始文本落盘 `_tools/last_cards.md`，方便对照改提示词。

用法：
    .\\_tools\\python311\\python.exe _tools\\probe_cards.py [focus]
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}


def run(focus: str = "overall") -> None:
    body = {"mode": "chart", "focus": focus, "tier": "deep", "slots": SLOTS}
    req = urllib.request.Request(f"{BASE}/api/reading",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    started = time.time()
    cards: list[dict] = []
    insight = ""
    boundary: list[str] = []
    subject: dict = {}
    raw_text = ""
    plan: dict = {}
    states: list[str] = []

    # SSE 的**事件名在 `event:` 行**，`data:` 里只有字段。
    # 这一点错了会静默地"什么也收不到"——所以这里显式跟踪事件名。
    current = ""
    with urllib.request.urlopen(req, timeout=900) as resp:
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event: "):
                current = line[7:].strip()
                continue
            if not line.startswith("data: "):
                continue
            try:
                payload = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue
            kind = current
            if kind == "error":
                print("！服务端报错：", payload)
                return
            if kind == "subject":
                subject = payload
            elif kind == "card":
                # 收尾时后端会用最终文档把所有卡重发一遍（前端按 index 覆盖），
                # 所以这里也按 index 覆盖，否则统计会翻倍
                cards = [card for card in cards if card["index"] != payload["index"]]
                cards.append(payload)
                cards.sort(key=lambda card: card["index"])
            elif kind == "boundary":
                boundary = payload.get("items") or []
            elif kind == "delta":
                raw_text += payload.get("text", "")
                if payload.get("seg") == "verdict":
                    insight += payload.get("text", "")
            elif kind == "state":
                states.append(payload.get("label", ""))
            elif kind == "done":
                plan = payload.get("plan") or {}
                break

    took = time.time() - started
    print(f"用时 {took:.0f}s · 状态：{' → '.join(states)}")
    offset = subject.get("tz_offset_minutes")
    tz_text = (f"UTC{'+' if (offset or 0) >= 0 else '-'}"
               f"{abs(int(offset or 0)) // 60:02d}:{abs(int(offset or 0)) % 60:02d}"
               if isinstance(offset, int) else "时区未知")
    print(f"出生确认卡：{subject.get('date')} {subject.get('hour')}:{subject.get('minute')}"
          f" · {subject.get('precision_label')} · {subject.get('house_system')}"
          f" · {tz_text} · 坐标 {subject.get('latitude')},{subject.get('longitude')}")

    print(f"\n洞察（{len(insight)} 字）：{insight}")

    print(f"\n主题卡 {len(cards)} 张")
    for card in cards:
        scenes = card.get("scenes") or []
        anchors = card.get("anchors") or []
        reflect = card.get("reflect") or []
        print(f"\n[{card['index'] + 1}] {card['title']}")
        print(f"  观察：{card.get('observe', '')}")
        for scene in scenes:
            print(f"  场景：{scene}")
        print(f"  张力：{card.get('tension', '')}")
        print(f"  尝试：{card.get('attempt', '')}")
        for question in reflect:
            print(f"  反思：{question}")
        print(f"  依据：{' '.join(anchors) or '（无）'}")
        for finding in card.get("quality") or []:
            print(f"  ! {finding['kind']}：{finding['reason']}")
        for blocked in card.get("blocked") or []:
            print(f"  ✗ 致命：{blocked}")

    print(f"\n边界 {len(boundary)} 条")
    for item in boundary:
        print(f"  - {item}")

    print(f"\n指标：{plan.get('cards')}")

    # 原文落盘：改提示词时对照看，比看结构化结果更接近模型原话
    raw = json.dumps({"insight": insight, "cards": cards, "boundary": boundary,
                      "stream_text": raw_text},
                     ensure_ascii=False, indent=2)
    Path("_tools/last_cards.json").write_text(raw, encoding="utf-8")
    print("\n结构化结果已写入 _tools/last_cards.json")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "overall")
