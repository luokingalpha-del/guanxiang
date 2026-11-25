"""线上验证：三方四正进了盘面、进了提示词，且没有把解读弄坏。

本轮能验证的（有 replay writer 就够）：
1. `/api/reading` 全流程不报错，紫微卡照旧出（含流年）；
2. 校验层对紫微盘的断言没有被新字段破坏（没有 path_not_found / value_mismatch）；
3. 渲染出来的提示词里真的有「三方四正」表与定义。

本轮**验证不了**的，如实标出：模型会不会主动写 `[紫微.宫.命宫.四正=…]` 这类新锚点，
需要真 key 跑一次（当前环境没有 key，走 replay）。契约侧已由
`tests/test_ziwei_surrounded.py` 与 `tests/test_prompt_anchor_contract.py` 锁住。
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
    body = json.dumps({"mode": "chart", "focus": "overall", "slots": SLOTS},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/reading", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read().decode("utf-8")

    events = _events(raw)
    kinds = [k for k, _ in events]
    print("事件序列：", " → ".join(dict.fromkeys(kinds)))

    for kind, data in events:
        if kind == "error":
            print("❌ 流里报错：", data)
            return 1

    cards = [json.loads(d) for k, d in events if k == "chart"]
    for card in cards:
        print(f"  {card['kind']:8s} | {card['summary']}")
    ziwei = next((c for c in cards if c["kind"] == "ziwei"), None)
    if ziwei is None:
        print("❌ 没有紫微卡")
        return 1
    if "流年" not in ziwei["summary"]:
        print("❌ 紫微摘要丢了流年（回归）")
        ok = False

    # 校验层：把 SSE 里的 verify/facts 事件全部过一遍
    bad = []
    for kind, data in events:
        if kind not in ("verify", "facts", "degraded", "done"):
            continue
        if kind != "verify":
            continue
        payload = json.loads(data)
        for problem in payload.get("problems") or payload.get("errors") or []:
            reason = problem.get("reason")
            if reason in ("path_not_found", "value_mismatch", "value_shape_unsupported"):
                bad.append(problem)
        print(f"  verify: {json.dumps(payload, ensure_ascii=False)[:200]}")
    if bad:
        print(f"❌ 校验层报出 {len(bad)} 处问题，新字段可能破坏了既有锚点：")
        for problem in bad[:5]:
            print("   ", json.dumps(problem, ensure_ascii=False)[:200])
        ok = False

    # 提示词渲染：直接看服务端会喂给模型的那段文字（build_messages → prompt_view）
    sys.path.insert(0, ".")
    from api.deps import get_engines
    from engine.orchestrator.slots import Slots
    from engine.reading.pipeline import render_chart_only
    from engine.reading.prompt_builder import build_messages, prompt_view

    chart = get_engines().build("ziwei", Slots(**SLOTS))
    view = prompt_view("ziwei", chart)
    missing = [p["name"] for p in view["palaces"] if not p.get("surrounded")]
    if missing:
        print(f"❌ 提示词视图缺三方四正：{missing}")
        ok = False
    else:
        soul = next(p for p in view["palaces"] if p["name"] == "命宫")["surrounded"]
        print(f"  提示词里命宫三方四正：{json.dumps(soul, ensure_ascii=False)}")
    prompt_len = sum(len(m.content) for m in build_messages("ziwei", chart))
    print(f"  紫微提示词长度：{prompt_len} 字符")
    if "surrounded" not in "".join(m.content for m in build_messages("ziwei", chart)):
        print("❌ 拼出来的消息里没有 surrounded——模型看不到这张表")
        ok = False

    rendered = render_chart_only("ziwei", chart)
    if "三方四正" not in rendered:
        print("❌ 降级文案里没有三方四正段")
        ok = False
    else:
        section = rendered.split("三方四正", 1)[1].split("\n\n", 2)[1]
        rows = [line for line in section.splitlines() if line.startswith("|") and "宫位" not in line]
        print(f"  降级文案三方四正表：{len(rows)} 行")
        if len(rows) < 12:
            print("❌ 三方四正表不足 12 行")
            ok = False
        print("  命宫那行：", next((r for r in rows if r.startswith("| 命宫")), "（缺）"))

    print("\n线上检查通过" if ok else "\n线上检查有问题")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())