"""一致性检查：把"跨次自相矛盾"变成一条能重跑的命令（docs/47）。

用户规范第 6 条要"跨次一致性"，但一致性有两层，混在一起就不可测：

1. **硬一致（必须永远成立）**：同一份生辰，排出来的盘必须逐字节相同。
   这条与模型无关——引擎是确定性的，不同就是 bug。
2. **软一致（允许措辞不同，不允许结论打架）**：两次解读用词必然不同，
   但**盘面事实不许说反**：盘里身弱、文本断言身强，就是矛盾。

本脚本检查这两层，外加三条内容纪律：
- 每张卡的锚点必须能落到盘上（`verify.check_anchors` 净通过）；
- 卡片不得出现恐吓词/绝对化/通用文案（`cards.check_cards`）；
- 精度不足时（L0 分钟未知 / L3 时辰未知）边界段必须提到精度。

用法：
    # 只查硬一致 + 当前回放写手的内容纪律（不需要 key，随时可跑）
    .\\_tools\\python311\\python.exe _tools\\check_consistency.py

    # 加一轮真实模型（需要 DEEPSEEK_API_KEY），连跑两次看软一致
    .\\_tools\\python311\\python.exe _tools\\check_consistency.py --live --runs 2
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.orchestrator import events as ev                       # noqa: E402
from engine.orchestrator.cards import check_cards  # noqa: E402
from engine.orchestrator.oneshot import ReadingRequest, reading, _charts_of  # noqa: E402
from engine.orchestrator.replay import RealEngines, ReplayWriter  # noqa: E402
from engine.llm.base import DeepSeekProvider                        # noqa: E402
from engine.reading.verify import check_anchors                   # noqa: E402

SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}
# L1 = 只知时辰、不知分钟（时辰是推断值）：八字与紫微排得出来，
# 但上升点与宫头会漂移——这正是"边界段必须提精度"的那一档。
# L2 需要候选时辰、L3 紫微拒绝排盘，作为一致性样本都不合适。
SLOTS_ROUGH_HOUR = {**SLOTS, "hour": 14, "minute": None, "time_precision": "L1"}

# 盘面断言的反面：文本里出现反面，且没有同句否定，就算矛盾。
# 只收"有明确两面"的字段——"火旺/火弱"这类收进来会大量误报，宁缺不滥。
OPPOSITES = [("身强", "身弱"), ("身弱", "身强")]
NEGATORS = ("不是", "并非", "不算", "没有", "谈不上")


def hard_determinism(engines) -> list[str]:
    """同一份生辰排两次，三盘逐字节相同。"""
    problems: list[str] = []
    first = _charts_of(ReadingRequest(mode="chart", slots=SLOTS), engines)
    second = _charts_of(ReadingRequest(mode="chart", slots=SLOTS), engines)
    for kind in ("bazi", "ziwei", "astro"):
        if json.dumps(first[kind], ensure_ascii=False, sort_keys=True) != \
                json.dumps(second[kind], ensure_ascii=False, sort_keys=True):
            problems.append(f"hard: {kind} 两次排盘不一致")
    return problems


def contradictions(text: str, charts: dict) -> list[str]:
    """文本与盘面打架：盘里身弱，文本却说身强。"""
    weak = ((charts.get("bazi") or {}).get("strength") or {}).get("verdict") \
        or ((charts.get("bazi") or {}).get("strength") or {}).get("label")
    if not weak:
        return []
    hits: list[str] = []
    for say, opposite in OPPOSITES:
        if opposite not in weak:
            continue
        start = 0
        while True:
            index = text.find(say, start)
            if index < 0:
                break
            clause = text[max(0, index - 6): index]
            if not any(negator in clause for negator in NEGATORS):
                hits.append(f"soft: 盘面判「{weak}」，文本却说「{say}」")
            start = index + len(say)
    return hits


def run_once(engines, writer, slots: dict) -> dict:
    request = ReadingRequest(mode="chart", slots=slots)
    text, cards, boundary, charts = "", [], [], {}
    for event in reading(request, writer=writer, engines=engines):
        if event.type == ev.CARD:
            # 收尾会补发"内容变过"的卡（同 index），不去重会把张数算多
            cards = [card for card in cards if card.get("index") != event.data["index"]]
            cards.append(event.data)
            cards.sort(key=lambda card: card["index"])
        elif event.type == ev.BOUNDARY:
            boundary = event.data.get("items") or []
        elif event.type == ev.CHART:
            charts[event.data["kind"]] = {"summary": event.data["summary"]}
    raw = "\n".join(json.dumps(card, ensure_ascii=False) for card in cards)
    return {"cards": cards, "boundary": boundary, "text": raw, "charts": charts}


def content_discipline(engines, writer, slots: dict, precision_ok: bool) -> list[str]:
    """内容纪律：只看**发出去的事件**，不看中间态。

    第一版这里重新解析了一遍 JSON 文本，`parse_cards` 拿到的是 JSON 当然解析不出
    锚点，于是每卡锚点 0.0——检查脚本自己错了一次。现在直接数卡片事件里的字段。
    """
    problems: list[str] = []
    result = run_once(engines, writer, slots)
    cards = result["cards"]
    if not cards:
        return ["content: 一张卡都没有（卡路径没生效）"]
    anchors = sum(len(card.get("anchors") or []) for card in cards)
    harsh = sum(1 for card in cards for finding in (card.get("quality") or [])
                if finding.get("kind") == "tone:harsh")
    generic = sum(1 for card in cards for finding in (card.get("quality") or [])
                  if finding.get("kind") == "tone:generic")
    if harsh:
        problems.append(f"content: 恐吓词命中 {harsh}")
    if generic:
        problems.append(f"content: 通用文案命中 {generic}")
    if anchors / len(cards) < 1:
        problems.append(f"content: 每卡锚点 {anchors / len(cards):.2f}（应 ≥1）")
    if not result["boundary"]:
        problems.append("content: 没有边界段")
    for card in cards:
        for finding in card.get("quality") or []:
            problems.append(f"content: 「{card['title']}」{finding['kind']} {finding['reason']}")
        for blocked in card.get("blocked") or []:
            problems.append(f"content: 「{card['title']}」fatal {blocked}")
    if precision_ok:
        joined = " ".join(result["boundary"])
        if "精度" not in joined and "时间" not in joined:
            problems.append("boundary: 精度不足，边界段却没提时间精度")
    return problems


def live_runs(engines, runs: int) -> list[str]:
    """连跑 N 次真实模型：措辞可变，结论不许打架。"""
    key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("LLM_API_KEY")
    if not key:
        return ["live: 没配置 API key，跳过真实模型校验（其余检查已跑）"]
    from api.deps import make_writer
    from engine.orchestrator.llm_writer import LLMWriter

    if make_writer().__class__.__name__ != "LLMWriter":
        return ["live: make_writer 回退到回放写手（key 不可用），跳过真实模型校验"]

    problems: list[str] = []
    seen_titles: list[set[str]] = []
    seen_insights: list[str] = []
    for index in range(runs):
        result = run_once(engines, LLMWriter(DeepSeekProvider()), SLOTS)
        charts = _charts_of(ReadingRequest(mode="chart", slots=SLOTS), engines)
        text = " ".join(json.dumps(card, ensure_ascii=False) for card in result["cards"])
        problems += [f"live#{index + 1} " + item for item in contradictions(text, charts)]
        seen_titles.append({card["title"] for card in result["cards"]})
        seen_insights.append((result["cards"][0].get("observe") or "")[:20])
        print(f"  第 {index + 1} 轮：{len(result['cards'])} 张卡，"
              f"边界 {len(result['boundary'])} 条")
    if len(seen_titles) > 1:
        if not (seen_titles[0] & seen_titles[1]):
            problems.append("live: 两轮卡片标题完全不重叠——同一张盘不该换一套主题")
        if seen_insights[0] and seen_insights[0] == seen_insights[1]:
            problems.append("live: 两轮开头一字不差——像是在背同一份文案")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="一致性检查（硬一致 + 软一致 + 内容纪律）")
    parser.add_argument("--live", action="store_true", help="加一轮真实模型校验")
    parser.add_argument("--runs", type=int, default=2, help="真实模型跑几次（默认 2）")
    args = parser.parse_args()

    engines = RealEngines()
    problems: list[str] = []
    problems += hard_determinism(engines)
    print("硬一致（同生辰两次排盘逐字节相同）："
          + ("通过" if not problems else "失败"))
    problems += content_discipline(engines, ReplayWriter(), SLOTS, precision_ok=False)
    problems += content_discipline(engines, ReplayWriter(), SLOTS_ROUGH_HOUR,
                                   precision_ok=True)
    print("内容纪律（回放写手 × 2 组精度）：" + ("通过" if not problems else "见下"))
    if args.live:
        problems += live_runs(engines, max(1, args.runs))
        print("软一致（真实模型）：" + ("通过" if not problems else "见下"))

    if problems:
        print("\n问题：")
        for item in problems:
            print("  ✗", item)
        return 1
    print("\n全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
