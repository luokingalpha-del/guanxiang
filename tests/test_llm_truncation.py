"""真实模型跑出来的两个坑，必须被测试钉住。

这两个 bug 在回放写手上永远看不见——回放永远返回完整文本、永远不被截断：

1. **重写把好结果覆盖成空**：第一次写作拿到 800 字，重写那次模型一个正文字都没吐
   （预算全被思考吃了），旧实现直接 `text = 新的`，于是报告变成 0 字，
   而 `degraded=False`、`ok=True`，表面上一切正常。
2. **截断被当成完整报告**：`finish_reason == "length"` 是"写到一半被砍断"，
   旧实现根本不看这个字段，把半份报告当完整报告渲染出去。

修法不是"多试几次"，而是让这两种结束状态**可被上层看见**。
"""

from __future__ import annotations

import pytest
from fakes import FakeProvider

from engine.reading.pipeline import build_reading


@pytest.fixture()
def chart():
    from engine.bazi.engine import build_bazi_chart

    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                       "tz_offset_minutes": 480},
    })


# 锚点必须是**真盘能认的**（`check_anchors` 会逐条核对路径与值）；
# 早先我在这写了 `day_master.strength.verdict`，它不在白名单里，
# 于是测试触发的是"事实漂移重写"，把要验的截断路径整个绕过去了。
GOOD = (
    "<<<结论>>>\n"
    "这张盘力气要用在水木上[八字.yongshen.favorable=['水','木']]。\n\n"
    "<<<依据>>>\n"
    "日柱乙酉[八字.pillars.day.ganzhi=乙酉]，年柱庚午[八字.pillars.year.ganzhi=庚午]。\n\n"
    "<<<建议>>>\n"
    "- [本周内] 每天写十分钟，记下能改的部分 [自检：数得出至少一条能自己动的地方]\n"
)


class _TruncatingProvider:
    """第一次正常结束，第二次报 length（模拟预算耗尽）。"""

    name = "fake-truncating"

    def __init__(self, responses: list[str], endings: list[str], repeat_last: bool = True):
        self.responses = responses
        self.endings = endings
        self.repeat_last = repeat_last
        self.calls: list[dict] = []
        self._idx = 0

    def stream(self, messages, *, temperature=0.6, max_tokens=2048, meta=None):
        self.calls.append({"max_tokens": max_tokens,
                           "messages": [(m.role, m.content) for m in messages]})
        if self._idx < len(self.responses):
            text = self.responses[self._idx]
            ending = self.endings[self._idx]
            self._idx += 1
        elif self.repeat_last:
            text, ending = self.responses[-1], self.endings[-1]
        else:
            text, ending = "", "stop"
        if meta is not None:
            meta["finish_reason"] = ending
            meta["reasoning_chars"] = 900 if ending == "length" else 0
        yield text


class TestEmptyRewriteDoesNotDestroyTheReport:
    def test_blank_rewrite_keeps_previous_text(self, chart):
        """重写返回空 → 必须保住第一次的正文，而不是交白卷。

        首写被截断（因而需要重写），重写那一次模型一个正文字都没给——
        这正是真实模型跑出来的形态：预算被思考吃光，改写请求返回空。
        """
        provider = _TruncatingProvider([GOOD, ""], ["length", "stop"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=1)
        assert outcome.text.strip(), "重写返回空文本时，报告被清空了"
        assert "<<<结论>>>" in outcome.text
        assert outcome.rewrites == 1

    def test_blank_rewrite_is_visible_in_audit(self, chart):
        provider = _TruncatingProvider([GOOD, ""], ["length", "stop"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=1)
        passes = [a["pass"] for a in outcome.attempts]
        assert passes == [1, 2], "空重写那一次也要留痕，不能静默跳过"

    def test_rewrite_gets_a_wider_budget(self, chart):
        """重写要读上一版全文，预算必须比首写宽，否则又会被截断。"""
        provider = _TruncatingProvider([GOOD, GOOD], ["length", "stop"])
        build_reading("bazi", chart, provider, max_rewrites=1, max_tokens=1200)
        assert provider.calls[0]["max_tokens"] == 1200
        assert provider.calls[1]["max_tokens"] >= 4096


class TestTruncationIsNeverSilent:
    def test_truncated_report_says_so(self, chart):
        provider = _TruncatingProvider([GOOD], ["length"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=0)
        assert "被截断" in outcome.text
        assert "不是完整报告" in outcome.text
        assert outcome.facts.get("truncated") is True

    def test_truncation_triggers_a_rewrite_before_giving_up(self, chart):
        provider = _TruncatingProvider([GOOD, GOOD], ["length", "stop"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=1)
        assert outcome.rewrites == 1
        instruction = provider.calls[1]["messages"][-1][1]
        assert "截断" in instruction
        assert "不是完整报告" not in outcome.text, "重写成功后不该再挂截断说明"

    def test_reasoning_burn_is_reported_in_audit(self, chart):
        provider = _TruncatingProvider([GOOD], ["length"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=0)
        assert outcome.attempts[0]["finish_reason"] == "length"
        assert outcome.attempts[0]["reasoning_chars"] == 900


class TestMetaContract:
    def test_collect_passes_meta_through(self):
        from engine.llm.base import Message, collect

        provider = FakeProvider([GOOD])
        meta: dict = {}
        text = collect(provider, [Message("user", "hi")], meta=meta)
        assert text == GOOD
        assert meta["finish_reason"] == "stop"


class TestEmptyOutputIsItsOwnFailure:
    """"正文 0 字"与"正文被截断"不是一回事，重试话术和兜底都不一样。

    实测：同一份 prompt，思考量波动会让正文从 842 字掉到 **0 字**。
    0 字时如果只按"截断"处理，等于让用户看一份空白报告。
    """

    def test_blank_first_pass_recovers_on_rewrite(self, chart):
        provider = _TruncatingProvider(["", GOOD], ["length", "stop"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=1)
        assert outcome.degraded is False
        assert "<<<结论>>>" in outcome.text

    def test_blank_twice_degrades_instead_of_shipping_nothing(self, chart):
        provider = _TruncatingProvider(["", ""], ["length", "length"])
        outcome = build_reading("bazi", chart, provider, max_rewrites=1)
        assert outcome.degraded is True
        assert "仅结构化结果" in outcome.text, "空输出绝不能原样交给用户"

    def test_blank_instruction_tells_the_model_to_stop_thinking(self, chart):
        provider = _TruncatingProvider(["", GOOD], ["length", "stop"])
        build_reading("bazi", chart, provider, max_rewrites=1)
        instruction = provider.calls[1]["messages"][-1][1]
        assert "正文" in instruction and "直接开始写" in instruction


class TestDropUnsupportedHasLimits:
    """删句是有边界的：它不是"只要删掉就能过"。没有这两条，删句就等于放宽校验。"""

    def test_too_many_dropped_falls_back_to_degrade(self, chart):
        """幻觉铺满全文时，"留下剩下的"没有意义——必须降级。"""
        woven = (
            "<<<结论>>>\n"
            "流月看，这个月该动[八字.pillars.day.ganzhi=乙酉]。流日看，周五最合适。\n"
            "合盘看，你和搭档互补。流年看，明年更好。\n\n"
            "<<<依据>>>\n"
            "流月冲命，流日得令，合盘见禄。\n\n"
            "<<<建议>>>\n"
            "- [本周内] 先别动，等流月过去 [自检：下个月再问一次同样问题]\n"
        )
        provider = FakeProvider([woven])
        outcome = build_reading("bazi", chart, provider, max_rewrites=0)
        assert outcome.degraded is True
        assert "文字解读部分暂不可用" in outcome.text

    def test_structure_broken_falls_back_to_degrade(self, chart):
        """结论段整段都是越界句 → 删完就空了 → 降级，不能交一份没有结论的报告。"""
        broken = (
            "<<<结论>>>\n"
            "流月与流日一起看，这周不能动。\n\n"
            "<<<依据>>>\n"
            "日柱乙酉[八字.pillars.day.ganzhi=乙酉]。\n\n"
            "<<<建议>>>\n"
            "- [本周内] 先观察 [自检：记录三天的情绪变化]\n"
        )
        outcome = build_reading("bazi", chart, FakeProvider([broken]), max_rewrites=0)
        assert outcome.degraded is True

    def test_small_contamination_is_kept_with_a_note(self, chart):
        """只有一两句越界 → 删句保留全文，并且明说删了几句。"""
        mostly_clean = (
            "<<<结论>>>\n"
            "这张盘该往水木上使劲[八字.yongshen.favorable=['水','木']]。\n\n"
            "<<<依据>>>\n"
            "日柱乙酉[八字.pillars.day.ganzhi=乙酉]，年柱庚午[八字.pillars.year.ganzhi=庚午]。\n"
            "流月看，下个月更顺。\n\n"
            "<<<建议>>>\n"
            "- [本周内] 每天写十分钟 [自检：数得出至少一条能自己动的地方]\n"
        )
        outcome = build_reading("bazi", chart, FakeProvider([mostly_clean]), max_rewrites=0)
        assert outcome.degraded is False
        assert "流月" not in outcome.text
        assert "已被删除" in outcome.text
        assert outcome.facts["dropped_sentences"] == 1
        assert "该往水木上使劲" in outcome.text
