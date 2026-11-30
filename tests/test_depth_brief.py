"""深度版首轮解读：四层推演契约（结构 / 机制 / 时间 / 互证与反证）。

起因是一条具体反馈：用户看着三段式报告说「这样的分析还是太简单了点」。
查下来不是数据不够，也不是 token 不够，而是提示词**写死了浅**：

- `engine/orchestrator/prompts/chat_system.md:11-16`：依据 2–3 句、结论 ≤40 字。
- `llm_writer.stream()` 的问题文本很短（"整体，想看…"），`pick_tier` 判成 quick：
  2000 token、**重写 0 次**——校验失败一次就直接没有解读。

所以深度要补在三处：契约（depth_brief）、档位（deep 至少 standard/deep）、闸门（三项结构提示）。
闸门那一项只做提示，不进"整篇格式崩"的计数：因为格式丢整篇的代价，用户已经用一句话付过一次。
"""

from __future__ import annotations

import pytest

from engine.orchestrator.answer import _is_fatal
from engine.reading.pipeline import _quality_is_fatal
from engine.orchestrator.llm_writer import LLMWriter, _system_prompt, build_messages
from engine.orchestrator.oneshot import ReadingRequest, _description
from engine.orchestrator.segment_check import check_segment

LAYERS = ("**结构**", "**机制**", "**时间**", "**互证与反证**")

THIN = "日主身弱，扛不住耗泄，宜借印比。"
STRUCTURED = (
    "**结构** 甲木日主身弱[八字.日主.强弱=身弱]，月令酉金本气正官，取正官格[八字.格局.选定=正官格]。"
    "身弱而官旺，是典型的「有规制、缺底气」。\n"
    "**机制** 官星当令、日主无根，遇事先承压再找办法[八字.日主.评分=-2.7]；"
    "责任一旦落在肩上反而稳，因为正官给的是外部框架，不是内在驱动。\n"
    "**时间** 2026 年走丙午大运[八字.大运.当前.干支=丙午]，火土在 7 月中到 9 月中最旺，"
    "这一段适合借力蓄势，把需要长期推进的事压在这几个月里启动。\n"
    "**互证与反证** 紫微官禄宫与八字正官指向同一件事：靠规则与位置站稳。"
    "但另一派把身弱遇官旺直接读成压力过载，两种读法的差别在于是否算印星护身；"
    "若出生时辰记错，时柱一变，这条结论就不成立。"
)


class TestDepthBrief:
    def test_brief_only_on_deep(self):
        deep = _system_prompt(("bazi",), deep=True)
        plain = _system_prompt(("bazi",), deep=False)
        assert all(layer in deep for layer in LAYERS)
        assert not any(layer in plain for layer in LAYERS)

    def test_brief_rides_on_the_user_turn_context(self):
        """`deep` 在 ctx 上，不改调用签名——追问走同一份 writer 但不追加契约。"""
        ctx = {"charts": {"bazi": {"pillars": {}}}, "user_text": "整体", "deep": True}
        system = build_messages(ctx)[0].content
        assert all(layer in system for layer in LAYERS)
        shallow = build_messages({**ctx, "deep": False})[0].content
        assert not any(layer in shallow for layer in LAYERS)

    def test_chart_mode_is_deep_and_zodiac_is_not(self):
        chart = _description(ReadingRequest(mode="chart", slots={}), {"bazi": {}}, __import__("datetime").date.today())
        assert chart["deep"] is True
        zodiac = _description(ReadingRequest(mode="zodiac", zodiac_sign="金牛"),
                              {}, __import__("datetime").date.today())
        assert zodiac["deep"] is False

    def test_deep_widen_the_budget(self):
        """deep 时不许停在 quick：2000 token、0 次重写装不下四层，也修不了任何失败。"""
        seen = {}

        class Provider:
            def stream(self, messages, *, temperature=0.0, max_tokens=0, meta=None):
                seen["max_tokens"] = max_tokens
                yield "<<<结论>>>\n甲木身弱[八字.日主.强弱=身弱]。"
                yield "<<<依据>>>\n**结构** 身弱。"
                yield "<<<建议>>>\n1. [明天] 动手（自检：完成 1 件）"

        ctx = {"charts": {"bazi": {"pillars": {}}}, "user_text": "整体",
               "deep": True, "intent": {"action": "advice"}}
        list(LLMWriter(Provider()).stream(ctx))
        assert seen["max_tokens"] >= 6000

    def test_shallow_flow_keeps_the_short_budget(self):
        seen = {}

        class Provider:
            def stream(self, messages, *, temperature=0.0, max_tokens=0, meta=None):
                seen["max_tokens"] = max_tokens
                yield "<<<结论>>>\n好。"
                yield "<<<依据>>>\n好。"
                yield "<<<建议>>>\n1. [明天] 动手（自检：完成 1 件）"

        ctx = {"charts": {"bazi": {"pillars": {}}}, "user_text": "整体",
               "deep": False, "intent": {"action": "advice"}}
        list(LLMWriter(Provider()).stream(ctx))
        assert seen["max_tokens"] == 2000


class TestStructureHints:
    def test_thin_plain_reason_is_flagged_only_in_deep_mode(self):
        deep = {f["kind"] for f in check_segment("reason", THIN, {}, deep=True)}
        assert {"quality:thin_reason", "quality:unstructured_reason",
                "quality:missing_counter"} <= deep
        plain = {f["kind"] for f in check_segment("reason", THIN, {}, deep=False)}
        assert not ({"quality:thin_reason", "quality:unstructured_reason",
                     "quality:missing_counter"} & plain)

    def test_four_layer_reason_passes_the_hints(self):
        hits = {f["kind"] for f in check_segment("reason", STRUCTURED, {}, deep=True)}
        assert not ({"quality:thin_reason", "quality:unstructured_reason",
                     "quality:missing_counter"} & hits), hits

    def test_missing_counter_is_caught(self):
        """三盘不可能处处一致。只写"三盘一致"、不写分歧与失效条件，等于假装确定。"""
        no_counter = STRUCTURED.replace("**互证与反证**", "**互证**").split("但另一派")[0]
        kinds = {f["kind"] for f in check_segment("reason", no_counter, {}, deep=True)}
        assert "quality:missing_counter" in kinds

    def test_hints_never_grade_the_whole_report(self):
        """三条结构提示同时命中也不能判死：格式丢整篇比少写一个小标题糟得多。

        两道闸门都要查：`answer._is_fatal` 是白名单（只列会作废的 kind），
        `pipeline._quality_is_fatal` 才是"整篇格式崩了"的计数闸。
        """
        advisories = [{"kind": "quality:thin_reason"}, {"kind": "quality:unstructured_reason"},
                      {"kind": "quality:missing_counter"}] * 4
        assert _is_fatal(advisories) is False

        class F:
            def __init__(self, kind):
                self.kind = kind

        assert _quality_is_fatal([F("quality:thin_reason")] * 6) is False
        # 对照组：别的形式问题仍然有上限（这条闸门没被整体放松）
        assert _quality_is_fatal([F("quality:anchor_not_used")] * 6) is True
