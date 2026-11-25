"""紫微三方四正：算清楚，别让模型自己推（docs/14 §2.2）。

背景：提示词一直允许模型谈"三方四正"（`prompt_builder.py:147` 把它列为可用术语），
但盘里从来没有这个字段。于是模型说"命宫三方四正见化忌"时，我们**没有事实可对账**。

现在引擎算出来了，本文件守住四件事：
1. 定义正确（三方＝三合三宫含本宫；四正＝三方＋对宫）——定义错等于事实错；
2. 结构不变量（12 宫齐备、对宫对称、三合分成 4 组）；
3. 校验层能拿它对账（锚点写得对不报错、写得错要报错）；
4. 提示词里真的出现了这张表（否则算了也白算）。
"""

from __future__ import annotations

import re

import pytest

from api.deps import get_engines
from engine.orchestrator.slots import Slots
from engine.reading.verify import check_anchors

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京", calendar_type="solar")
ZHI = "子丑寅卯辰巳午未申酉戌亥"


@pytest.fixture(scope="module")
def chart() -> dict:
    return get_engines().build("ziwei", SLOTS)


def _palace(chart: dict, name: str) -> dict:
    return next(p for p in chart["palaces"] if p["name"] == name)


class TestStructure:
    def test_every_palace_has_surrounded(self, chart):
        for palace in chart["palaces"]:
            got = palace.get("surrounded") or {}
            assert set(got) == {"trine_branches", "four_branches", "four_names",
                                "opposite_branch", "opposite_name"}, palace["name"]

    def test_trine_is_three_branches(self, chart):
        for palace in chart["palaces"]:
            trine = palace["surrounded"]["trine_branches"]
            assert len(trine) == 3, palace["name"]
            assert set(trine) <= set(ZHI)

    def test_four_is_trine_plus_opposite(self, chart):
        for palace in chart["palaces"]:
            s = palace["surrounded"]
            assert set(s["four_branches"]) == set(s["trine_branches"]) | {s["opposite_branch"]}
            assert len(s["four_branches"]) == 4

    def test_opposite_is_symmetric(self, chart):
        """对宫的对宫是自己——不对称说明索引算错了。"""
        by_branch = {p["branch"]: p for p in chart["palaces"]}
        for palace in chart["palaces"]:
            opposite = by_branch[palace["surrounded"]["opposite_branch"]]
            assert opposite["surrounded"]["opposite_branch"] == palace["branch"]

    def test_trine_groups_partition_the_ring(self, chart):
        """三合只有 4 组，12 宫正好分成 4 组互不重叠的三合。"""
        groups = {frozenset(p["surrounded"]["trine_branches"]) for p in chart["palaces"]}
        assert len(groups) == 4, f"三合组数应为 4，实得 {len(groups)}"
        covered = set().union(*groups)
        assert len(covered) == 12

    def test_self_is_inside_its_own_trine(self, chart):
        """三方含本宫——这是最容易写错的定义细节。"""
        for palace in chart["palaces"]:
            assert palace["branch"] in palace["surrounded"]["trine_branches"]


class TestReferenceChart:
    """1990-05-20 14:30 男 北京：命宫戌、财帛午、官禄寅、迁移辰。"""

    def test_soul_palace_trine(self, chart):
        soul = _palace(chart, "命宫")
        assert soul["branch"] == "戌"
        assert set(soul["surrounded"]["trine_branches"]) == {"寅", "午", "戌"}
        assert soul["surrounded"]["opposite_branch"] == "辰"
        assert soul["surrounded"]["opposite_name"] == "迁移"

    def test_four_names_are_the_four_palaces(self, chart):
        four = set(_palace(chart, "命宫")["surrounded"]["four_names"].split("、"))
        assert four == {"命宫", "财帛", "官禄", "迁移"}


class TestAnchorVerification:
    def test_correct_four_is_accepted(self, chart):
        text = "[紫微.宫.命宫.四正=戌寅午辰]"
        assert check_anchors(text, chart) == []

    def test_correct_trine_in_any_order_is_accepted(self, chart):
        for value in ("戌寅午", "寅午戌", "午戌寅"):
            assert check_anchors(f"[紫微.宫.命宫.三方={value}]", chart) == [], value

    def test_opposite_accepts_name_or_branch(self, chart):
        assert check_anchors("[紫微.宫.命宫.对宫=迁移]", chart) == []
        assert check_anchors("[紫微.宫.命宫.对宫=辰]", chart) == []

    def test_wrong_branch_is_caught(self, chart):
        """写错要报出来——否则补这个字段就没有意义。"""
        problems = check_anchors("[紫微.宫.命宫.四正=子卯酉丑]", chart)
        assert problems, "错误的三方四正应当被判为不一致"
        assert "子卯酉丑" in problems[0]["detail"], problems[0]

    def test_unknown_field_still_suggests(self, chart):
        """写错字段名时，替代建议里要能看到新字段。"""
        problems = check_anchors("[紫微.宫.命宫.三方四正=戌寅午辰]", chart)
        assert problems, "「三方四正」不是字段名，应当给出建议"
        hint = str(problems[0].get("suggest") or "")
        assert "三方" in hint or "四正" in hint, hint


class TestPromptRendering:
    """模型看到的那份东西里必须有它。

    注意区分两条路径（这里曾经写错，测试断言了错的对象）：
    - `prompt_view()` → `build_messages()` 是**真正喂给模型的提示词**（JSON）
    - `render_chart_only()` 只在生成失败时做**降级文案**
    """

    def test_prompt_view_carries_surrounded(self, chart):
        from engine.reading.prompt_builder import prompt_view

        view = prompt_view("ziwei", chart)
        for palace in view["palaces"]:
            got = palace["surrounded"]
            assert set(got) == {"三方", "四正", "对宫"}, palace["name"]
            assert len(got["三方"]) == 3
            assert len(got["四正"]) == 4

    def test_build_messages_mentions_surrounded(self, chart):
        """端到端：拼出来的消息里真的带着这三个字，模型才知道能引用。"""
        from engine.reading.prompt_builder import build_messages

        messages = build_messages("ziwei", chart)
        body = "\n".join(m.content for m in messages)
        assert "surrounded" in body
        assert "四正" in body

    def test_degraded_text_lists_surrounded(self, chart):
        """降级文案同样要给出三方四正——失败时用户看到的也是这张盘。"""
        from engine.reading.pipeline import render_chart_only

        text = render_chart_only("ziwei", chart)
        assert "三方四正" in text
        assert "三合三宫" in text and "对宫" in text

    def test_degraded_table_keeps_every_palace(self, chart):
        from engine.reading.pipeline import render_chart_only

        block = render_chart_only("ziwei", chart).split("三方四正")[1]
        for name in ("命宫", "财帛", "官禄", "迁移", "夫妻", "福德"):
            assert re.search(rf"\|\s*{name}\s*\|", block), name