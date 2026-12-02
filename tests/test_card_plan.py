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

from engine.orchestrator.cards import (Card, CardsDoc, check_cards, parse_cards, parse_plan,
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
