# -*- coding: utf-8 -*-
"""P5-25：并列对照的固定写法 + 形态检查的接线。

## 这一批定了什么

「对照」必须写成一行固定形状：`对照：甲名：甲的表现／乙名：乙的表现`。
定死不是为了好看，是因为**不定死就没法判**——"丙子较旺，丁丑较静"、"前者…后者…"、
两句分开写的，都算并列。判据一旦写成"看着像对比"，检查器只能靠关键词猜。

## 接线之后，形态检查回答的是"整篇能不能扫读"

它跑在全文拼好之后（`answer.stream_answer`），只出 advisory：不改内容、不消耗重写预算、
不降级。理由与 `quality:long_bullets` 那批一样：格式问题换整段重写，实测会越修越薄。

## 反证

每条判据都必须能指出"它真的会报"，而且报的是这一条不是别条。
不判的边界也要写出来：像「与上一步对照来看」这种顺带提到的 \(\`对照\`\) 不判——
判据只覆盖声明出来的对照，不去猜哪句在对比。
"""
from __future__ import annotations

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator.answer import ADVISORY_KINDS
from engine.orchestrator.segment_check import check_segment
from engine.reading import form


def _codes(text: str) -> list[str]:
    return [problem["code"] for problem in form.lint_body(text)]


class TestContrastFixedForm:
    def test_the_fixed_form_passes(self):
        assert "contrast_without_form" not in _codes(
            "对照：丙子：水势较旺、想法多／丁丑：水势较静、心思重")

    def test_the_fixed_form_passes_as_a_bullet(self):
        assert "contrast_without_form" not in _codes(
            "- 对照：丙子：水势较旺／丁丑：水势较静")

    def test_former_and_latter_is_rejected(self):
        """「前者/后者」正是这条规则要拦的写法：读者得回头数谁在前。"""
        assert "contrast_without_form" in _codes("对照：前者较旺，后者较静")

    def test_two_sides_without_names_are_rejected(self):
        """两边都得自己报名（甲名：…）。只写「丙子较旺／丁丑较静」读者要靠猜对齐。"""
        assert "contrast_without_form" in _codes("对照：丙子较旺／丁丑较静")

    def test_a_passing_mention_is_not_policed(self):
        """边界：顺带提到的「对照」不判——判据只覆盖声明出来的对照。"""
        assert "contrast_without_form" not in _codes("与上一步对照来看，这步偏动。")

    def test_the_reason_names_the_expected_shape(self):
        problems = [p for p in form.lint_body("对照：前者较旺，后者较静")
                    if p["code"] == "contrast_without_form"]
        assert problems, "构造失败"
        assert "／" in problems[0]["detail"], problems[0]["detail"]


class TestFindingsShape:
    def test_findings_are_event_shaped(self):
        text = "一坨字，没有分节，也不分点。" + "很长的一段话。" * 20
        findings = form.findings(text)
        assert findings, "构造失败：这段应当报问题"
        for finding in findings:
            assert finding["kind"].startswith("form:"), finding
            assert finding["severity"] == "advisory", finding
            assert finding["reason"] and finding["detail"] == finding["reason"]

    def test_every_form_kind_is_declared_advisory_in_answer(self):
        """新增形态判据却忘了加进 ADVISORY_KINDS，界面会把它当硬伤 → 直接重写。

        这里用"把所有判据都触发一遍"的方式枚举：不靠手写清单，漏一个就红。
        """
        samples = [
            "一坨字",                                             # too_few_sections
            "## 1. 甲\n\n只有一句话。\n\n## 2. 乙\n\n好。\n",      # section_without_bullets
            "## 1. 甲\n\n" + "\n".join(f"- 第{i}条" for i in range(9)),  # too_many_bullets
            "## 1. 甲\n\n- " + "很长的一条分点。" * 20,             # bullet_too_long
            "## 1. 甲\n\n" + "\n".join(f"- **甲{i}** 就是甲" for i in range(9)),  # too_many_bold
            "## 1. 甲\n\n- **乙**先算出来\n",                        # bold_without_explanation
            "## 1. 甲\n\n正文里有个🔆符号\n",                        # emoji_in_body
            "## 1. 甲\n\n对照：前者较旺，后者较静\n",                # contrast_without_form
            "## 1. 甲\n\n这一节回答甲。\n接下来看乙。\n总的来说丙。\n",  # too_many_meta_openers
        ]
        seen = set()
        for sample in samples:
            seen.update(finding["kind"] for finding in check_segment(ev.SEG_FORM, sample))
        assert seen, "构造失败：没触发任何形态判据"
        missing = seen - ADVISORY_KINDS
        assert not missing, f"这些形态判据没进 ADVISORY_KINDS：{sorted(missing)}"


class TestSegmentContract:
    def test_form_is_emittable_but_not_a_writer_segment(self):
        """`form` 能作为事件发出去，但它不是生成器要吐的三段之一。"""
        assert ev.SEG_FORM in ev.EMITTABLE
        assert ev.SEG_FORM not in ev.SEGMENTS
        with pytest.raises(ValueError):
            ev.delta(ev.SEG_FORM, "x")
        with pytest.raises(ValueError):
            ev.corrected(ev.SEG_FORM, "x", "y")

    def test_segment_name_is_the_same_in_both_layers(self):
        """reading 层与事件层各写一份字面量（避免反向依赖），所以必须有测试钉住它们相等。"""
        assert form.SEGMENT_NAME == ev.SEG_FORM

    def test_the_form_event_carries_detail_for_troubleshooting(self):
        event = ev.segment(ev.SEG_FORM, status="warn", why="形态",
                           detail=[{"kind": "form:too_few_sections"}])
        assert event.data["seg"] == ev.SEG_FORM
        assert event.data["status"] == "warn"
        assert event.data["detail"] == [{"kind": "form:too_few_sections"}]


class TestPipelineEmitsIt:
    def test_stream_answer_yields_a_form_segment_when_the_body_is_a_wall(self):
        """端到端最小复现：写手吐一坨没有分节的字，事件流里应当出现 form 段。"""
        from engine.orchestrator import answer as answer_mod

        class WallWriter:
            def stream(self, ctx):
                # P5-54：三段式的契约里没有 `## ` 节，整篇形态检查不再用
                # "≥4 个节"量它（那是报告/卡片的判据）。这条用例要钉的是
                # "整篇形态检查仍然接在三段路径上"，所以换一条对三段式成立的
                # 判据来触发 `form` 事件（元话语超过 2 处）；下面的断言一字未改。
                yield "verdict", "这一节先看 12 月 3 日的月令。接下来看日主强度。"
                yield "reason", "总的来说偏弱，所以取生扶。"

            def rewrite(self, seg, text, findings, ctx):   # 不该被调到
                raise AssertionError("形态问题不该触发重写")

        events = list(answer_mod.stream_answer(
            WallWriter(), {"charts": {}}, charts={}, tier=None))
        forms = [e for e in events if e.data.get("seg") == ev.SEG_FORM]
        assert forms, [e.type for e in events]
        assert forms[0].data["status"] == "warn"
        assert forms[0].data["why"], "黄条要有人能看懂的理由"
