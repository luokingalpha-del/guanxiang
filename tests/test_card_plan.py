# -*- coding: utf-8 -*-
"""P5-31 测试：卡片计划段（解析 + 两条判据 + 契约）。

## 为什么要有这一批

改措辞两次都没能改变卡片形状（15/15 张盘场景条数完全相同）。计划段是换结构手段：
让模型先声明"每张卡几分场景"，再照着写。所以测试要钉住的不只是"能解析"，
而是**"说与做不一致会被抓"**——那是这段结构唯一的价值。

## 刻意的口径

计划段缺失**不报**（实验性结构，缺了不影响读者）。这条有测试钉住，
因为它是"别把新东西变成常驻黄条"的保险。
"""
from __future__ import annotations

from pathlib import Path

from engine.orchestrator.cards import (Card, CardsDoc, check_cards, parse_cards,
                                       parse_plan, parse_plan_direction, parse_plan_rows,
                                       plan_findings)


def _card(title: str, scenes: int, *, takeaway: str = "话到嘴边先改三遍") -> Card:
    return Card(
        title=title, takeaway=takeaway, observe="你开口前会先在心里排练一遍。",
        scenes=[f"场景第 {index + 1} 条：具体到一个时刻" for index in range(scenes)],
        tension="这让你少犯错，也把主动权交到对方手里。",
        attempt="今晚把想说的话写成一条草稿，不发送。",
        reflect=["你在等的是时机，还是等别人先动？"],
        anchors=["[八字.日主=乙]"])


def _doc(text: str) -> CardsDoc:
    return parse_cards(text)


PLAN = "<<<计划>>>\n- 表达 | 3\n- 关系 | 2\n\n"
THEMES = ("<<<主题>>>\n"
          "## 表达\n观察：x\n场景：\n- 一\n- 二\n- 三\n依据：[八字.日主=乙]\n\n"
          "## 关系\n观察：y\n场景：\n- 一\n- 二\n依据：[八字.日主=乙]\n")


class TestParsePlan:
    def test_pipe_form(self):
        assert parse_plan(PLAN) == [("表达", 3), ("关系", 2)]

    def test_colon_and_corner_forms(self):
        text = "<<<计划>>>\n表达：3\n* 关系｜2条\n"
        assert parse_plan(text) == [("表达", 3), ("关系", 2)]

    def test_missing_plan_is_empty_not_error(self):
        assert parse_plan(THEMES) == []
        assert _doc(THEMES).plan == []

    def test_plan_does_not_leak_into_cards(self):
        """计划行里也有 `- `，不能被抓成某张卡的场景。"""
        doc = _doc(PLAN + THEMES)
        assert [len(card.scenes) for card in doc.cards] == [3, 2]

    def test_garbage_lines_are_skipped(self):
        text = "<<<计划>>>\n- 表达 | 3\n这是一句解释，不带数字\n- 关系 | 很多\n"
        assert parse_plan(text) == [("表达", 3)]

    def test_plan_reaches_to_dict(self):
        doc = _doc(PLAN + THEMES)
        assert doc.to_dict()["plan"] == [{"title": "表达", "scenes": 3},
                                        {"title": "关系", "scenes": 2}]


class TestPlanFindings:
    def test_missing_plan_is_silent(self):
        """计划段缺失不报：实验性结构缺了不影响读者，报出来就是常驻黄条。"""
        doc = _doc(THEMES)
        assert plan_findings(doc) == []

    def test_uniform_plan_is_reported(self):
        doc = _doc("<<<计划>>>\n- 表达 | 3\n- 关系 | 3\n\n" + THEMES)
        kinds = {finding["kind"] for finding in plan_findings(doc)}
        assert "plan:uniform" in kinds

    def test_varied_plan_is_not_reported(self):
        doc = _doc(PLAN + THEMES)
        assert plan_findings(doc) == []

    def test_mismatch_is_reported_with_both_numbers(self):
        doc = _doc("<<<计划>>>\n- 表达 | 4\n- 关系 | 2\n\n" + THEMES)
        findings = [f for f in plan_findings(doc) if f["kind"] == "plan:mismatch"]
        assert findings, plan_findings(doc)
        assert "4" in findings[0]["reason"] and "3" in findings[0]["reason"]

    def test_unknown_card_name_does_not_count_as_mismatch(self):
        """卡名对不上不算"说与做不一致"——那是另一条问题，别混进来。"""
        doc = _doc("<<<计划>>>\n- 表达 | 3\n- 不存在的卡 | 2\n\n" + THEMES)
        assert plan_findings(doc) == []

    def test_findings_are_advisory(self):
        doc = _doc("<<<计划>>>\n- 表达 | 3\n- 关系 | 3\n\n" + THEMES)
        assert all(f["severity"] == "advisory" for f in plan_findings(doc))

    def test_check_cards_carries_the_plan_findings(self):
        doc = _doc("<<<计划>>>\n- 表达 | 4\n- 关系 | 4\n\n" + THEMES)
        kinds = {finding["kind"] for finding in check_cards(doc, {})}
        assert {"plan:uniform", "plan:mismatch"} <= kinds


class TestPromptCarriesThePlan:
    def test_prompt_asks_for_a_plan_and_variance(self):
        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        assert "<<<计划>>>" in text
        assert "至少有一张与其它不同" in text
        assert "对得上" in text, "提示词必须要求计划与交付一致，否则计划只是装饰"

class TestPlanDirection:
    """方向进计划段（P5-33）：实测「选事业」那次四张卡里三张是通用标题。"""

    def test_direction_line_is_parsed(self):
        assert parse_plan_direction("<<<计划>>>\n方向：事业工作\n- 甲 | 3\n") == "事业工作"

    def test_direction_from_pipe_form(self):
        assert parse_plan_direction("<<<计划>>>\n- 方向 | 感情关系\n- 甲 | 2\n") == "感情关系"

    def test_rows_carry_the_direction(self):
        rows = parse_plan_rows("<<<计划>>>\n方向：事业工作\n- 甲 | 3\n- 乙 | 2\n")
        assert rows == [("甲", 3, "事业工作"), ("乙", 2, "事业工作")]

    def test_missing_direction_is_silent(self):
        doc = _doc(PLAN + THEMES)
        assert doc.plan_direction == ""
        assert plan_findings(doc, "事业工作") == []

    def test_matching_direction_is_not_reported(self):
        doc = _doc("<<<计划>>>\n方向：事业\n- 表达 | 3\n- 关系 | 2\n\n" + THEMES)
        assert doc.plan_direction == "事业"
        assert plan_findings(doc, "事业工作") == [], "「事业」与「事业工作」应视为同一方向"

    def test_mismatched_direction_is_reported(self):
        doc = _doc("<<<计划>>>\n方向：感情关系\n- 表达 | 3\n- 关系 | 2\n\n" + THEMES)
        findings = [f for f in plan_findings(doc, "事业工作")
                    if f["kind"] == "plan:focus_mismatch"]
        assert findings, plan_findings(doc, "事业工作")
        assert "事业工作" in findings[0]["reason"] and "感情关系" in findings[0]["reason"]

    def test_direction_reaches_to_dict(self):
        doc = _doc("<<<计划>>>\n方向：事业工作\n- 表达 | 3\n- 关系 | 2\n\n" + THEMES)
        assert doc.to_dict()["plan_direction"] == "事业工作"

    def test_check_cards_passes_the_focus_through(self):
        doc = _doc("<<<计划>>>\n方向：感情关系\n- 表达 | 3\n- 关系 | 2\n\n" + THEMES)
        kinds = {f["kind"] for f in check_cards(doc, {}, focus_label="事业工作")}
        assert "plan:focus_mismatch" in kinds

class TestFocusLabelReachesTheJudge:
    """方向要真的从编排层传到判据：ctx["focus_label"] → metrics → check_cards。

    这条链路断在哪里都不会报错，只会让对账判据永远沉默——所以钉一条端到端的。
    """

    def _run(self, text: str, focus_label: str) -> dict:
        from engine.orchestrator import answer as answer_mod

        class _Writer:
            name = "fake"

            def __init__(self, body: str) -> None:
                self.body = body

            def stream_cards(self, ctx):
                yield self.body

        # stream_cards 不发 done：它把 facts 作为生成器的**返回值**交出去，
        # done 事件由 oneshot.stream_reading 组装。所以这里收返回值。
        generator = answer_mod.stream_cards(_Writer(text), {"charts": {}, "focus_label": focus_label},
                                            charts={})
        while True:
            try:
                next(generator)
            except StopIteration as stop:
                _text, _degraded, facts, _doc = stop.value
                return facts

    def test_mismatch_reaches_the_done_payload(self):
        text = ("<<<计划>>>\n方向：感情关系\n- 表达 | 3\n- 关系 | 2\n\n"
                "<<<主题>>>\n## 表达\n观察：x\n场景：\n- 一\n- 二\n- 三\n依据：[八字.日主=乙]\n\n"
                "## 关系\n观察：y\n场景：\n- 一\n- 二\n依据：[八字.日主=乙]\n"
                "<<<边界>>>\n- 一条\n")
        facts = self._run(text, "事业工作")
        assert facts["findings"] >= 1, facts

    def test_matching_direction_does_not_add_findings(self):
        """同一条正文，只换方向行：对得上的那份**恰好少一条** finding。"""
        tail = ("<<<主题>>>\n## 表达\n观察：x\n场景：\n- 一\n- 二\n- 三\n依据：[八字.日主=乙]\n\n"
                "## 关系\n观察：y\n场景：\n- 一\n- 二\n依据：[八字.日主=乙]\n"
                "<<<边界>>>\n- 一条\n")
        matching = self._run("<<<计划>>>\n方向：事业工作\n- 表达 | 3\n- 关系 | 2\n\n" + tail,
                             "事业工作")
        mismatching = self._run("<<<计划>>>\n方向：感情关系\n- 表达 | 3\n- 关系 | 2\n\n" + tail,
                                "事业工作")
        assert mismatching["findings"] == matching["findings"] + 1, (matching, mismatching)
