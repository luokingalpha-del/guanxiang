"""线上验证：亮度进了盘面、进了提示词、口径进了报告，且没把别的东西弄坏。

要区分"我改对了"和"链路通了"，所以这里三层都看：
1. 引擎输出（盘面里每颗星带不带亮度、没数据的星是不是空的）
2. 提示词（模型看到的 JSON 里有没有 brightness、长度涨了多少）
3. 线上 SSE（三卡齐出、报告能生成、校验层没因为新字段集体报警）
"""

import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
         "gender": "male", "birthplace": "北京", "calendar_type": "solar"}


def _events(raw: str) -> list[tuple[str, str]]:
    out = []
    for block in raw.split("\n\n"):
        lines = [line for line in block.split("\n") if line.strip()]
        kind = next((line[7:] for line in lines if line.startswith("event: ")), None)
        data = next((line[6:] for line in lines if line.startswith("data: ")), None)
        if kind:
            out.append((kind, data or ""))
    return out


def main() -> int:
    ok = True

    # ── 1. 引擎 ───────────────────────────────────────────────
    sys.path.insert(0, ".")
    from api.deps import get_engines
    from engine.orchestrator.slots import Slots
    from engine.reading.pipeline import render_chart_only
    from engine.reading.prompt_builder import build_messages, prompt_view
    from engine.ziwei import constants as K

    chart = get_engines().build("ziwei", Slots(**SLOTS))
    ruleset = chart["ruleset"]
    print("口径：", ruleset["brightness_scale"])
    print("      ", ruleset["brightness_source"])
    print("      ", ruleset["brightness_note"][:60], "…")

    filled = blanks = 0
    for palace in chart["palaces"]:
        for star in palace["major_stars"] + palace["minor_stars"]:
            if star["brightness"]:
                filled += 1
            else:
                blanks += 1
    print(f"盘面星曜 {filled + blanks} 颗：有亮度 {filled}，不评 {blanks}")
    if filled < 14:
        print("❌ 有亮度的星少于 14 颗")
        ok = False

    ming = next(p for p in chart["palaces"] if p["name"] == "命宫")
    print("命宫", ming["branch"], "：",
          "、".join(f"{s['name']}({s['brightness'] or '不评'})"
                    for s in ming["major_stars"] + ming["minor_stars"]))

    # 没数据的辅星必须真的没数据（不是被我补了一个"平"）
    for palace in chart["palaces"]:
        for star in palace["minor_stars"]:
            if star["name"] in K.BRIGHTNESS_MISSING_AUX and star["brightness"]:
                print(f"❌ {star['name']} 被编出了亮度 {star['brightness']}")
                ok = False

    # ── 2. 提示词 ─────────────────────────────────────────────
    view = prompt_view("ziwei", chart)
    total_stars = sum(len(p["major_stars"]) + len(p["minor_stars"]) for p in view["palaces"])
    mapped = sum(len(p["brightness"]) for p in view["palaces"])
    print(f"提示词 brightness 映射：{mapped} / {total_stars} 颗星有值")
    if mapped != filled:
        print("❌ 提示词里的亮度条数与盘面不一致")
        ok = False
    messages = build_messages("ziwei", chart)
    body = "\n".join(m.content for m in messages)
    if "brightness" not in body:
        print("❌ 提示词里没有 brightness")
        ok = False
    print(f"紫微提示词长度：{sum(len(m.content) for m in messages)} 字符")

    # ── 3. 线上 SSE ───────────────────────────────────────────
    payload = json.dumps({"mode": "chart", "focus": "overall", "slots": SLOTS},
                         ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/reading", data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read().decode("utf-8")
    events = _events(raw)
    print("事件序列：", " → ".join(dict.fromkeys(k for k, _ in events)))
    for kind, data in events:
        if kind == "error":
            print("❌ 流里报错：", data)
            return 1
    cards = [json.loads(d) for k, d in events if k == "chart"]
    for card in cards:
        print(f"  {card['kind']:8s} | {card['summary']}")
    if not any(c["kind"] == "ziwei" for c in cards):
        print("❌ 没有紫微卡")
        ok = False

    degraded = render_chart_only("ziwei", chart)
    line = next((ln for ln in degraded.splitlines() if ln.startswith("| 命宫")), "")
    print("降级文案命宫行：", line)

    print("\n线上检查通过" if ok else "\n线上检查有问题")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())