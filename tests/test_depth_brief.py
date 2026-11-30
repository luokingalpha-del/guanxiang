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

from engine.orchestrator import answer as answer_mod
from engine.orchestrator.answer import _is_fatal
from engine.reading.pipeline import _quality_is_fatal
from engine.orchestrator.llm_writer import LLMWriter, _system_prompt, build_messages
from engine.orchestrator.oneshot import ReadingRequest, _description
from engine.orchestrator.segment_check import check_segment

LAYERS = ("**结构**", "**机制**", "**时间**", "**互证与反证**")

THIN = "日主身弱，扛不住耗泄，宜借印比。"
# 重写测试用的正文：内容不重要，重要的是它**够长**（短文本会被 thin_reason 判成提示）
TEXT = "- 一条分点，说明结构。\n" * 20
STRUCTURED = (
    "**结构**\n"
    "- 甲木日主身弱，帮扶 1.05、耗泄 -5.15[八字.日主.强弱=身弱]\n"
    "- 月令酉金本气正官，取正官格[八字.格局.选定=正官格]\n"
    "- 紫微命宫天机天梁，落在戌[紫微.宫.命宫.主星=天机,天梁]\n"
    "**机制**\n"
    "- 官星当令而日主无根，遇事先承压再找办法[八字.日主.评分=-2.7]\n"
    "- 正官给的是外部框架，所以责任落在肩上反而稳\n"
    "**时间**\n"
    "- 2026 年走丙午大运[八字.大运.当前.干支=丙午]\n"
    "- 火土在 7 月中到 9 月中最旺，长期的事压在这几个月启动\n"
    "**互证与反证**\n"
    "- 八字正官与紫微官禄宫指向同一件事：靠规则与位置站稳\n"
    "- 另一派把身弱遇官旺读成压力过载，差别在于是否算印星护身；若时辰记错，这条结论不成立"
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
                "quality:missing_counter", "quality:prose_reason"} <= deep
        plain = {f["kind"] for f in check_segment("reason", THIN, {}, deep=False)}
        assert not ({"quality:thin_reason", "quality:unstructured_reason",
                     "quality:missing_counter", "quality:prose_reason"} & plain)

    def test_four_layer_reason_passes_the_hints(self):
        hits = {f["kind"] for f in check_segment("reason", STRUCTURED, {}, deep=True)}
        assert not ({"quality:thin_reason", "quality:unstructured_reason",
                     "quality:missing_counter", "quality:prose_reason"} & hits), hits

    def test_prose_reason_is_flagged(self):
        """一整段的依据读起来是字墙：分点是结构信息，所以"没分点"要能被指出来。"""
        prose = STRUCTURED.replace("\n- ", "。").replace("\n", "。")
        flagged = {f["kind"] for f in check_segment("reason", prose, {}, deep=True)}
        assert "quality:prose_reason" in flagged
        bulleted = {f["kind"] for f in check_segment("reason", STRUCTURED, {}, deep=True)}
        assert "quality:prose_reason" not in bulleted

    def test_long_bullets_are_flagged(self):
        """分了点但每条一百多字，等于把段落切成大块：扫不动，和不分点差不多。"""
        padded = "\n".join(
            line if not line.startswith("- ") else line + "。" + "这个结构还有一层解释从句" * 6
            for line in STRUCTURED.splitlines()
        )
        kinds = {f["kind"] for f in check_segment("reason", padded, {}, deep=True)}
        assert "quality:long_bullets" in kinds
        ok = {f["kind"] for f in check_segment("reason", STRUCTURED, {}, deep=True)}
        assert "quality:long_bullets" not in ok

    def test_missing_counter_is_caught(self):
        """三盘不可能处处一致。只写"三盘一致"、不写分歧与失效条件，等于假装确定。"""
        no_counter = STRUCTURED.replace("**互证与反证**", "**互证**").split("另一派")[0]
        kinds = {f["kind"] for f in check_segment("reason", no_counter, {}, deep=True)}
        assert "quality:missing_counter" in kinds

    def test_hints_never_grade_the_whole_report(self):
        """三条结构提示同时命中也不能判死：格式丢整篇比少写一个小标题糟得多。

        两道闸门都要查：`answer._is_fatal` 是白名单（只列会作废的 kind），
        `pipeline._quality_is_fatal` 才是"整篇格式崩了"的计数闸。
        """
        advisories = [{"kind": "quality:thin_reason"}, {"kind": "quality:unstructured_reason"},
                      {"kind": "quality:missing_counter"},
                      {"kind": "quality:prose_reason"}] * 4
        assert _is_fatal(advisories) is False

        class F:
            def __init__(self, kind):
                self.kind = kind

        assert _quality_is_fatal([F("quality:thin_reason")] * 6) is False
        assert _quality_is_fatal([F("quality:prose_reason")] * 6) is False
        assert _quality_is_fatal([F("quality:long_bullets")] * 6) is False
        # 对照组：别的形式问题仍然有上限（这条闸门没被整体放松）
        assert _quality_is_fatal([F("quality:anchor_not_used")] * 6) is True


class TestDeepReasonIsNotRewritten:
    """深版依据不重写：实测两次，重写都把四层压平了。

    ① 1587 字、四层 → 重写后约 900 字、只剩两层；
    ② 1472 字、四层 16 个分点 → 重写后 347 字、0 层、分点全丢。
    重写的接口是"整段重写"，它不知道四层契约。结构是这个功能存在的理由，
    锚点只是某一行的瑕疵——界面标「待核」比悄悄换掉整段更诚实。
    """

    def _run(self, monkeypatch, *, deep, findings):
        calls: list[str] = []

        class Writer:
            def rewrite(self, seg, text, items, ctx):
                calls.append(seg)
                return "REWRITTEN"

        class Tier:
            rewrites = 3

        monkeypatch.setattr(answer_mod, "check_segment",
                            lambda seg, text, charts=None, **kw: list(findings))
        events = list(answer_mod._close_segment(
            Writer(), "reason", {"reason": TEXT}, {"deep": deep}, {}, Tier(),
            answer_mod._Flag()))
        return calls, events

    def test_deep_reason_skips_the_rewrite(self, monkeypatch):
        calls, events = self._run(monkeypatch, deep=True,
                                  findings=[{"kind": "quality:anchor_not_used",
                                             "reason": "锚点只是盖章"}])
        assert calls == [], "深版依据被重写了——四层会被压平"
        assert not any(getattr(event, "corrected", False) for event in events)

    def test_shallow_reason_still_rewrites(self, monkeypatch):
        """对照组：非深版（追问/速读）仍按原规则重写，这条改动不能把重写整体关掉。"""
        calls, _ = self._run(monkeypatch, deep=False,
                             findings=[{"kind": "quality:anchor_not_used",
                                        "reason": "锚点只是盖章"}])
        assert calls == ["reason"]
