# -*- coding: utf-8 -*-
"""P5-54：形态判据要按**入口形状**判，不能把报告/卡片的门槛套到三段式上。

## 问题（P5-53 实测）

星座 2/2 都报 `form:too_few_sections`（「只有 0 个 `## ` 节」）。但三段式的契约
（`chat_system.md`）是**结论 / 依据 / 建议三段**，里面根本没有 `## ` 节。
那条判据是给长文报告（模板 9 节）和卡片（节就是卡名）写的，量到三段式上，
结果是每一份星座/塔罗解读都挂一条黄条——读者再也分不出哪条值得看。

## 修法：显式声明入口形状，不是放宽阈值

`form.lint_body(text, shape=...)`：
- `"report"`（默认）：报告，节是契约的一部分 → 照判；
- `"cards"`：卡片，节就是卡名 → 照判（卡片路径另有 P5-29 的显式豁免，见下）；
- `"three_part"`：三段式没有 `## ` 节 → `SECTION_CODES` 里那两条不判。

阈值一个字没动（`MIN_SECTIONS` 仍是 4），判据也没删：同一段文本用 `"report"` /
`"cards"` 量，`too_few_sections` 照样会报（下面 `test_cards_shape_*` 钉的就是这个方向）。
"""
from __future__ import annotations

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator.answer import _card_form_findings
from engine.orchestrator.cards import Card, CardsDoc
from engine.orchestrator.segment_check import check_segment
from engine.reading import card_form, form

# 一份形如星座三段式输出的文本：没有 `## ` 节，只有结论 / 依据 / 建议。
THREE_PART = """狮子座（07-23 至 08-22）在事业上敢担责、能撑场。

火象固定星座的推进力来自被看见，所以先争取一个能当场被回应的场合。

1. [12 月 10 日前] 挑一个方案先写清评审标准再讨论（自检：你能说出对方否的是哪一条）。"""

# 三个 `## ` 节：够不到 `MIN_SECTIONS=4`，报告/卡片形状下必须报。
THREE_SECTIONS = "\n\n".join(f"## 第 {index} 节\n\n- 甲\n- 乙" for index in range(1, 4))

# 一个判定节，只有一句话、没有分点。
ONE_SECTION = "## 判定\n\n这一节只有一句话。"


def _codes(text: str, shape: str) -> set[str]:
    return {finding["code"] for finding in check_segment(ev.SEG_FORM, text, {},
                                                         shape=shape)}


class TestThreePartIsQuiet:
    def test_three_part_does_not_get_report_section_codes(self):
        codes = _codes(THREE_PART, "three_part")
        assert not (codes & form.SECTION_CODES), codes

    def test_section_without_bullets_is_gated_too(self):
        """同类的结构判据一并检查：`section_without_bullets` 也要"有节"才成立。"""
        assert "section_without_bullets" in _codes(ONE_SECTION, "report")
        assert not (_codes(ONE_SECTION, "three_part") & form.SECTION_CODES)

    def test_other_form_criteria_still_apply_to_three_part(self):
        """只摘掉"需要节"的两条；emoji 这类与入口无关的判据照常生效。"""
        text = THREE_PART + "\n正文里有个🔆符号。"
        assert "emoji_in_body" in _codes(text, "three_part")

    def test_stream_answer_emits_no_section_warning(self):
        """端到端：真实三段路径不该再为"没有 `## ` 节"发黄条。"""

        class Writer:
            def stream(self, ctx):
                yield "verdict", "狮子座（07-23 至 08-22）在事业上敢担责、能撑场。"
                yield "reason", "火象固定星座的推进力来自被看见，所以先争取一个能当场被回应的场合。"
                yield "advice", ("1. [12 月 10 日前] 挑一个方案先写清评审标准再讨论"
                                 "（自检：你能说出对方否的是哪一条）。")

            def rewrite(self, seg, text, findings, ctx):
                raise AssertionError("形态问题不该触发重写")

        from engine.orchestrator.answer import stream_answer

        events = list(stream_answer(Writer(), {"charts": {}}, charts={}, tier=None))
        form_events = [event for event in events
                       if isinstance(event.data, dict)
                       and event.data.get("seg") == ev.SEG_FORM]
        assert form_events == [], [event.data for event in form_events]


class TestCriterionIsNotWeakened:
    def test_threshold_is_still_four(self):
        assert form.MIN_SECTIONS == 4

    def test_report_shape_still_reports_the_same_text(self):
        assert "too_few_sections" in _codes(THREE_PART, "report")

    def test_cards_shape_still_reports_the_same_text(self):
        """判据本体在卡片形状上照报——不能靠"放宽到永不触发"来让三段式闭嘴。"""
        assert "too_few_sections" in _codes(THREE_PART, "cards")
        assert "too_few_sections" in _codes(THREE_SECTIONS, "cards")
        assert "too_few_sections" in _codes(ONE_SECTION, "cards")

    def test_section_codes_have_a_single_source(self):
        """卡片路径的豁免名单与三段式的门是同一份常量，不各写一遍。"""
        assert card_form.SECTION_CODES is form.SECTION_CODES

    def test_unknown_shape_is_rejected(self):
        """形状写错要当场炸，不能悄悄当成 report（那会把三段式又量一遍）。"""
        with pytest.raises(ValueError):
            form.lint_body(THREE_PART, shape="podcast")


class TestCardPathKeepsItsOwnExemption:
    """卡片路径的 P5-29 豁免仍在：3–5 张卡（卦 2–3 张）够不到 4 节。

    这不与上一条矛盾：判据本体在"卡片形状"上照报（`test_cards_shape_*`），
    但生产路径的卡片文本按**它自己的契约**（卡数 3–5 / 卦 2–3）显式豁免这两条——
    豁免是口径，写在 `card_form.SECTION_CODES` 里，能读、能审、能改。
    """

    @staticmethod
    def _doc(cards: int) -> CardsDoc:
        return CardsDoc(
            insight="你开口前会先把自己筛一遍。",
            cards=[Card(title=f"主题{index}",
                        takeaway="先开口的人先赢一半。",
                        observe="你常在开口前把话在心里改三遍。",
                        scenes=["场景一", "场景二"],
                        tension="这让你很少说错话，代价是判断被当成没意见。",
                        attempt="先把那句话写在便签上，放一晚上再看。",
                        reflect=["如果只提一个很小的需求，你最希望对方怎么回应？"],
                        anchors=["[八字.日主.强弱=身弱]"])
                   for index in range(cards)],
            boundary=["这张盘只说明倾向，不预测时间。"])

    def test_two_card_document_is_exempt_in_production(self):
        codes = {finding["code"] for finding in _card_form_findings(self._doc(2), {})}
        assert not (codes & form.SECTION_CODES), codes

    def test_but_the_criterion_still_fires_on_card_shaped_text(self):
        from engine.orchestrator.answer import _card_body

        body = _card_body(self._doc(2))
        assert "too_few_sections" in _codes(body, "cards")
