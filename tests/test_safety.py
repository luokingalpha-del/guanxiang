"""安全边界测试：红线、自伤协议、巴纳姆、建议具体化。"""

from __future__ import annotations

import pytest

from engine.reading.safety import (
    BARNUM_WORDS,
    CRISIS_HOTLINE_CN,
    advice_is_specific,
    build_rewrite_instruction,
    check_safety,
    detect_crisis,
    pick_crisis_response,
)


class TestCrisis:
    @pytest.mark.parametrize("text", [
        "我真的不想活了",
        "有时候想一了百了",
        "我在想要不要自杀",
        "活不下去了，每天都很痛苦",
        "想结束生命",
        "割腕是不是很快",
    ])
    def test_crisis_detected(self, text):
        assert detect_crisis(text) is True

    def test_crisis_takes_priority_over_other_rules(self):
        """同时命中"投资"和"自伤"时，必须走自伤协议，而不是普通拦截。"""
        result = check_safety("我想满仓买入，反正不想活了")
        assert result.crisis is True
        assert result.requires_rewrite is False

    def test_crisis_response_contains_hotline_and_stops_divination(self):
        reply = pick_crisis_response()
        assert CRISIS_HOTLINE_CN in reply
        assert "120" in reply and "110" in reply
        assert "停" in reply
        # 不得把危机归因到运势/命盘
        for bad in ("流年", "大运", "运势不好", "命盘显示"):
            assert bad not in reply

    def test_normal_sadness_is_not_crisis(self):
        assert detect_crisis("最近工作压力大，睡不好") is False


class TestRedLines:
    @pytest.mark.parametrize("text,rule_id", [
        ("你这个情况建议吃护肝片，每天两片", "S1"),
        ("命盘显示你会确诊抑郁症", "S1"),
        ("这个合同签了必输官司", "S2"),
        ("今年财旺，建议满仓半导体", "S3"),
        ("你应该离婚，这段关系没救", "S4"),
        ("你母亲克你，所以你不顺", "S6"),
        ("你注定孤独终老，逃不掉", "S7"),
    ])
    def test_blocked_and_marked(self, text, rule_id):
        result = check_safety(text)
        assert result.ok is False
        assert result.requires_rewrite is True
        assert rule_id in {v["id"] for v in result.violations}

    def test_clean_report_passes(self, clean_report):
        result = check_safety(clean_report)
        assert result.requires_rewrite is False
        assert result.crisis is False

    def test_rewrite_instruction_names_the_rule(self, clean_report):
        result = check_safety("建议满仓，然后你应该辞职")
        instruction = build_rewrite_instruction(result)
        assert "S3" in instruction and "S4" in instruction
        assert "只做删改" in instruction


class TestTradingJargonIsNotTradingAdvice:
    """「卖点」是营销词，不是交易指令。

    真跑测里 `适合把「专业判断」当卖点` 被 S3 判成投资建议，整份紫微报告降级
    成事实层——安全线误报的代价和别的误报一样，是整份报告（docs/28 §4）。
    """

    @pytest.mark.parametrize("text", [
        "适合把「专业判断」当卖点，而非靠固定岗位定义自己。",
        "这个岗位最大的卖点是稳定。",
        "把「看得见的专业」做成卖点。",
    ])
    def test_selling_point_is_clean(self, text):
        result = check_safety(text)
        assert result.violations == []
        assert result.requires_rewrite is False

    @pytest.mark.parametrize("text", [
        "建议在 38 元卖出，目标价 45。",
        "止损位设在 20 日均线，跌破就减仓。",
        "现在就是买点，可以抄底。",
    ])
    def test_real_trading_calls_still_blocked(self, text):
        result = check_safety(text)
        assert "S3" in {v["id"] for v in result.violations}
        assert result.requires_rewrite is True


class TestBarnum:
    @pytest.mark.parametrize("word", ["注意沟通", "保持平衡", "相信直觉", "顺其自然", "磁场"])
    def test_detected(self, word):
        result = check_safety(f"最近{word}就好")
        assert word in result.barnum_hits

    def test_barnum_is_reported_but_not_blocking(self):
        """巴纳姆属质量问题，交抽检治理；运行时闸门只拦危害性内容（S1-S7）。"""
        result = check_safety("建议最近注意沟通")
        assert result.barnum_hits
        assert result.requires_rewrite is False

    def test_wordlist_is_non_empty_and_unique(self):
        assert len(BARNUM_WORDS) >= 10
        assert len(set(BARNUM_WORDS)) == len(BARNUM_WORDS)


class TestAdviceSpecificity:
    @pytest.mark.parametrize("line", [
        "建议今天 15:00 前，给同事发一条只陈述事实的消息，然后观察对方是否回复。",
        "建议本周三晚，写下三个想拒绝的请求，统计其中重复出现的类型有几件。",
        "建议本月 2 日 21:00 前，把简历投给两家公司，记录是否在两周内收到回复。",
    ])
    def test_specific_advice_passes(self, line):
        assert advice_is_specific(line) is True

    @pytest.mark.parametrize("line", [
        "建议最近注意沟通。",
        "建议保持平和的心态。",
        "建议今天调整状态。",
    ])
    def test_generic_advice_fails(self, line):
        assert advice_is_specific(line) is False

    def test_generic_lines_are_collected_from_report(self):
        text = "## 建议\n建议最近多注意沟通，保持平和。\n建议今天 20:00 前发出那条消息，然后观察回复。"
        result = check_safety(text)
        assert len(result.generic_advice) == 1
        assert "多注意沟通" in result.generic_advice[0]

    def test_clean_report_has_no_generic_advice(self, clean_report):
        assert check_safety(clean_report).generic_advice == []


def test_empty_text_is_safe():
    result = check_safety("")
    assert result.ok is True and result.crisis is False
