"""塔罗引擎四项改动的线上验证：跑真实抽牌 → 打印 → 逐项判定。

不依赖模型、不依赖 key：验证的是"引擎算出来的东西对不对、有没有到达提示词"。
四项：编号口径、缺席花色三档、A3 元素相性、位置语义。

用法：
    python _tools/verify_tarot_engine.py
"""

from __future__ import annotations

import json
import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.reading.pipeline import render_chart_only
from engine.reading.prompt_builder import build_messages, prompt_view
from engine.tarot.analysis import MAJOR_NUMBER, analyze
from engine.tarot.engine import build_tarot_draw
from engine.tarot.meanings import describe
from engine.tarot.spreads import coverage as spread_coverage


def build(spread: str, seed: int) -> dict:
    return build_tarot_draw({"spread": spread, "question": "要不要换工作",
                             "seed": seed, "time_factor": "afternoon"})


def main() -> int:
    problems: list[str] = []

    print("=" * 78)
    print("1. 编号口径（韦特 0–21）")
    print("-" * 78)
    bad = [(c, MAJOR_NUMBER[c], describe(c, "正位").get("number")) for c in MAJOR_NUMBER
           if describe(c, "正位").get("number") != MAJOR_NUMBER[c]]
    print(f"  大阿卡纳 22 张逐一核对 → 不一致 {len(bad)} 处")
    if bad:
        problems.append(f"编号不一致：{bad}")
    print(f"  愚者={describe('愚者','正位').get('number')}  世界={describe('世界','正位').get('number')}")
    court = describe("权杖侍从", "正位")
    print(f"  权杖侍从 → number 键存在={'number' in court}  court={court.get('court')}")
    if "number" in court or court.get("court") != "侍从":
        problems.append("宫廷牌编号没处理干净")

    print()
    print("=" * 78)
    print("2. 缺席花色三档")
    print("-" * 78)
    cases = {
        "全大牌(3)": analyze({"cards": [
            {"position": "一", "card": "愚者", "orientation": "正位", "is_major": True},
            {"position": "二", "card": "世界", "orientation": "正位", "is_major": True},
            {"position": "三", "card": "命运之轮", "orientation": "正位", "is_major": True}]}),
        "2 大 + 1 小": analyze({"cards": [
            {"position": "一", "card": "愚者", "orientation": "正位", "is_major": True},
            {"position": "二", "card": "权杖三", "orientation": "正位", "is_major": False},
            {"position": "三", "card": "世界", "orientation": "正位", "is_major": True}]}),
        "3 小(缺 3 色)": analyze({"cards": [
            {"position": "一", "card": "权杖三", "orientation": "正位", "is_major": False},
            {"position": "二", "card": "权杖四", "orientation": "正位", "is_major": False},
            {"position": "三", "card": "权杖五", "orientation": "正位", "is_major": False}]}),
    }
    for label, out in cases.items():
        print(f"  {label:14s} confidence={out['absent_confidence']:6s} "
              f"absent={out['absent_suits']} unseen={out['unseen_suits']}")
    if cases["全大牌(3)"]["absent_confidence"] != "不适用" or cases["全大牌(3)"]["absent_suits"]:
        problems.append("全大牌仍报缺席花色")

    print()
    print("=" * 78)
    print("3. A3 元素相性（真实抽牌里的相邻对）")
    print("-" * 78)
    hits = 0
    for spread in ("three", "diamond", "celtic"):
        chart = build(spread, 20260720)
        for pair in chart["analysis"]["adjacent_pairs"]:
            for hint in pair["hints"]:
                if hint["code"].startswith("A3"):
                    hits += 1
                    print(f"  [{chart['draw']['spread_name']}] {hint['code']} "
                          f"{hint['label']} :: {hint['evidence']}")
    print(f"  共出现 A3 提示 {hits} 条")
    if hits == 0:
        problems.append("真实抽牌里没有任何 A3 提示")

    print()
    print("=" * 78)
    print("4. 位置语义")
    print("-" * 78)
    print(f"  {spread_coverage()}")
    chart = build("celtic", 20260720)
    view = prompt_view("tarot", chart)
    print(f"  prompt_view.positions = {len(view['positions'])} 条；"
          f"draw.cards = {len(view['draw']['cards'])} 张")
    if len(view["positions"]) != len(view["draw"]["cards"]):
        problems.append("positions 与抽出的牌数不一致")
    for p in view["positions"][:2]:
        print(f"    · {p['name']}：{p['asks']}")
        print(f"      读偏：{p['watch']}")
    body = "\n".join(m.content for m in build_messages("tarot", chart))
    print(f"  消息总长 {len(body)} 字符")
    for needle in ("positions", "absent_confidence", "A3-助", "交叉"):
        ok = needle in body
        print(f"    {needle:18s} 到达={'✓' if ok else '✗'}")
        if not ok:
            problems.append(f"提示词里缺 {needle}")
    text = render_chart_only("tarot", chart)
    for needle in ("这一位在问什么", "常见读偏", "缺席花色"):
        ok = needle in text
        print(f"    降级文案含「{needle}」={'✓' if ok else '✗'}")
        if not ok:
            problems.append(f"降级文案缺 {needle}")

    print()
    print("=" * 78)
    print("5. 全牌阵抽样")
    print("-" * 78)
    for spread in ("single", "three", "diamond", "moon", "horseshoe", "celtic"):
        c = build(spread, 777)
        got = len(c["positions"])
        want = len(c["draw"]["cards"])
        flag = "✓" if got == want else "✗"
        print(f"  {spread:10s} {c['draw']['spread_name']:8s} 牌 {want:2d} 位 {got:2d} {flag}")
        if got != want:
            problems.append(f"{spread} 位置数不符")

    print()
    print("=" * 78)
    if problems:
        print(f"判定：失败（{len(problems)} 项）")
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print("判定：通过（4 项改动全部生效并到达提示词/降级文案）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
