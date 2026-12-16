"""「你」的口径统一：三份契约同一段措辞，判据覆盖结论 / 依据 / 建议。

起因是 `docs/78` H2：同一句话在三处有三种待遇——`chat_system.md` 强制结论里写
「不是**你**的本命盘」、`gua_cards.md` 的正例本身就是第二人称，而
`segment_check` 只判结论。结果判据结果取决于模型把同一句话放在哪一段。

本轮统一为**说明书写法**：正文不出现「你」，主语是盘面、行为或条件。
这份测试钉两件事：

1. 三份提示词里的「以下三条对所有入口生效」是**逐字相同**的（改一处必须三处同改）；
2. 判据范围与文案同一轮对齐：`style:subject_you` 判结论 / 依据 / 建议三段。
"""

from __future__ import annotations

import re
from pathlib import Path

from engine.orchestrator.segment_check import check_segment

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "engine" / "orchestrator" / "prompts"
FILES = ("theme_cards.md", "chat_system.md", "gua_cards.md")
HEADING = "## 以下三条对所有入口生效"


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _common_rules(name: str) -> list[str]:
    """取共用小节里的三条编号行（只看 `1.` `2.` `3.`，不看标题与说明）。"""
    text = _prompt(name)
    start = text.index(HEADING)
    rules: list[str] = []
    for line in text[start:].splitlines()[1:]:
        stripped = line.strip()
        if re.match(r"^[123]\.\s", stripped):
            rules.append(stripped)
            if len(rules) == 3:
                break
    return rules


class TestCommonThreeRules:
    def test_three_prompts_carry_the_same_wording(self):
        blocks = {name: _common_rules(name) for name in FILES}
        assert all(len(rules) == 3 for rules in blocks.values()), blocks
        first = blocks[FILES[0]]
        assert blocks[FILES[1]] == first == blocks[FILES[2]]

    def test_the_rules_are_the_three_asked_for(self):
        text = "\n".join(_common_rules("theme_cards.md"))
        assert "不出现「你」" in text, "第一条：全入口说明书写法"
        assert all(word in text for word in ("不编造对白", "次数", "内心")), \
            "第二条：不编对白 / 具体次数 / 内心活动"
        assert all(word in text for word in ("核心处解释一次", "不再逐词套括号", "意思是", "常见情形")), \
            "第三条：术语只在核心处解释一次，不写提示语"


class TestChatSystemVoice:
    def test_the_boundary_sentence_is_impersonal(self):
        """旧句「不是你的本命盘」自己就带「你」，与判据互为反例（docs/78a 发现 3）。"""
        text = _prompt("chat_system.md")
        assert "不是你的本命盘" not in text
        assert "这是太阳星座的通用解读，不是本命盘" in text

    def test_no_prompt_for_a_concrete_scene(self):
        """「第二句讲场景（所以你在什么时候会怎么做）」是在要求模型编（docs/78a 发现 2）。"""
        text = _prompt("chat_system.md")
        assert "第二句讲场景" not in text
        assert "你在什么时候会怎么做" not in text
        assert "只写倾向" in text and "不编具体场景" in text

    def test_the_star_line_example_has_no_second_person(self):
        text = _prompt("chat_system.md")
        line = next(line for line in text.splitlines()
                    if line.startswith("- **「依据」第一句必须是星象句**"))
        assert "你" not in line


class TestGuaCardsVoice:
    def test_positive_examples_use_the_manual_voice(self):
        """卦的正例原来是第二人称（`你会在对方还没说完时…`），模型照着写就永远命中判据。"""
        text = _prompt("gua_cards.md")
        positives = [line for line in text.splitlines() if line.strip().startswith("✅")]
        assert positives
        offenders = [line for line in positives if "你" in line]
        assert not offenders, offenders

    def test_basics_positive_examples_are_impersonal(self):
        """basics.md 被所有入口追加，它的 ✅ 正例写"你会…"，模型就照抄（P1-2）。"""
        text = _prompt("basics.md")
        positives = [line for line in text.splitlines() if line.strip().startswith("✅")]
        assert positives
        offenders = [line for line in positives if "你" in line]
        assert not offenders, offenders

    def test_anchor_examples_follow_the_systems_present(self):
        """锚点示例只给本会话真有的体系（P1-3）：卦/星座不该读到紫微宫位示例。"""
        from engine.reading.prompt_builder import anchor_rules

        gua = anchor_rules(["gua"])
        assert "紫微" not in gua and "夫妻宫" not in gua
        zodiac = anchor_rules(["zodiac"])
        assert "紫微" not in zodiac and "八字" not in zodiac
        chart = anchor_rules(["bazi", "ziwei"])
        assert "[紫微.宫.官禄.主星=空宫]" in chart


class TestSubjectYouScope:
    """判据范围与文案对齐：三段正文都判，不只结论（docs/78a 建议 3）。"""

    def test_reason_segment_is_checked(self):
        kinds = {finding["kind"]
                 for finding in check_segment("reason", "所以你会先反复确认再动手。", {})}
        assert "style:subject_you" in kinds

    def test_advice_segment_is_checked(self):
        advice = "1. [本周内] 先把待办列成清单（自检：划掉的比留下的多），你会更容易收尾。"
        kinds = {finding["kind"] for finding in check_segment("advice", advice, {})}
        assert "style:subject_you" in kinds

    def test_clean_reason_does_not_trip_it(self):
        kinds = {finding["kind"]
                 for finding in check_segment("reason", "所以先反复确认，再动手。", {})}
        assert "style:subject_you" not in kinds
