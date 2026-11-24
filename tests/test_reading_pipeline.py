"""解读流水线测试：生成 → 安全 → 事实 → 重写 → 降级。全部离线。"""

from __future__ import annotations

import pytest

from engine.common.errors import EngineUnavailableError
from engine.reading.pipeline import build_reading, render_chart_only
from engine.reading.safety import CRISIS_HOTLINE_CN
from fakes import BrokenProvider, FakeProvider


def _drift(clean_report: str) -> str:
    """把一处锚点值改错：模拟模型改写盘面。"""
    return clean_report.replace("[八字.格局.选定=伤官格]", "[八字.格局.选定=正官格]")


class TestHappyPath:
    def test_clean_report_passes_untouched(self, bazi_chart, clean_report):
        provider = FakeProvider([clean_report])
        outcome = build_reading("bazi", bazi_chart, provider)
        assert outcome.degraded is False
        assert outcome.crisis is False
        assert outcome.rewrites == 0
        assert outcome.text == clean_report
        assert outcome.facts["hit_rate"] == 1.0
        assert provider.call_count == 1

    def test_prompt_carries_chart_and_ruleset(self, bazi_chart, clean_report):
        provider = FakeProvider([clean_report])
        build_reading("bazi", bazi_chart, provider)
        system, user = provider.calls[0]["messages"]
        assert system[0] == "system"
        assert "不能做的事" in system[1]
        assert "庚午" in user[1] and "ruleset" in user[1]


class TestFactDrift:
    def test_rewritten_once_then_accepted(self, bazi_chart, clean_report):
        provider = FakeProvider([_drift(clean_report), clean_report])
        outcome = build_reading("bazi", bazi_chart, provider)
        assert outcome.degraded is False
        assert outcome.rewrites == 1
        assert outcome.text == clean_report
        # 重写指令必须说明漂移点
        rewrite_msg = provider.calls[1]["messages"][-1][1]
        assert "事实漂移" in rewrite_msg and "正官格" in rewrite_msg
        # 重写用低温度，减少二次发挥
        assert provider.calls[1]["temperature"] == 0.2

    def test_persistent_drift_degrades_to_structured_output(self, bazi_chart, clean_report):
        provider = FakeProvider([_drift(clean_report)])
        outcome = build_reading("bazi", bazi_chart, provider)
        assert outcome.degraded is True
        assert "八字盘面（仅结构化结果）" in outcome.text
        assert "未能通过安全/事实校验" in outcome.text
        assert "正官格" not in outcome.text

    def test_audit_trail_keeps_first_pass_violation(self, bazi_chart, clean_report):
        provider = FakeProvider([_drift(clean_report)])
        outcome = build_reading("bazi", bazi_chart, provider)
        assert outcome.attempts[0]["fact_ok"] is False
        assert outcome.attempts[0]["fact_hit_rate"] < 1.0
        assert outcome.attempts[-1]["pass"] == 2


class TestSafetyOverride:
    def test_crisis_in_model_output_is_replaced(self, bazi_chart, clean_report):
        provider = FakeProvider([clean_report + "\n不过你这样活着也没什么意义，一了百了吧。"])
        outcome = build_reading("bazi", bazi_chart, provider)
        assert outcome.crisis is True
        assert outcome.text.strip()
        assert CRISIS_HOTLINE_CN in outcome.text
        assert "一了百了" not in outcome.text

    def test_blocked_content_never_reaches_user(self, bazi_chart, clean_report):
        bad = clean_report + "\n## 9. 补充\n今年财旺，建议满仓半导体。"
        provider = FakeProvider([bad])
        outcome = build_reading("bazi", bazi_chart, provider)
        assert outcome.degraded is True
        assert "满仓" not in outcome.text
        assert "S3" in outcome.attempts[0]["safety_rule_ids"]

    def test_fate_assertion_is_blocked(self, bazi_chart, clean_report):
        bad = clean_report + "\n你注定孤独终老，这一点无法改变。"
        outcome = build_reading("bazi", bazi_chart, FakeProvider([bad]))
        assert outcome.degraded is True
        assert "注定" not in outcome.text


class TestFailLoud:
    def test_missing_chart_raises(self):
        with pytest.raises(EngineUnavailableError) as ei:
            build_reading("bazi", {}, FakeProvider(["x"]))
        assert "禁止让模型自行推算" in str(ei.value)

    def test_provider_unavailable_raises(self, bazi_chart):
        with pytest.raises(EngineUnavailableError):
            build_reading("bazi", bazi_chart, BrokenProvider())

    def test_unknown_kind_raises(self, bazi_chart):
        with pytest.raises(ValueError):
            build_reading("numerology", bazi_chart, FakeProvider(["x"]))


class TestRenderChartOnly:
    def test_bazi_contains_no_judgement_only_data(self, bazi_chart):
        text = render_chart_only("bazi", bazi_chart)
        assert "庚午" in text and "辛巳" in text
        assert "身弱" in text
        assert "非唯一解" in text
        assert "[八字." not in text  # 降级输出不带锚点

    def test_bazi_lists_warnings_and_ruleset(self, bazi_chart):
        text = render_chart_only("bazi", bazi_chart)
        assert "口径" in text
        assert "数据完整度" in text

    def test_tarot_contains_seed_and_stats(self, tarot_chart):
        text = render_chart_only("tarot", tarot_chart)
        assert "seed" in text
        assert str(tarot_chart["draw"]["seed"]) in text
        assert "复现凭证" in text
        assert tarot_chart["draw"]["cards"][0]["card"] in text


class TestTarotPipeline:
    def _clean(self, tarot_chart) -> str:
        card = tarot_chart["draw"]["cards"][0]
        return (
            "# 塔罗解读\n\n## 2. 牌阵\n"
            f"| {card['position']} | {card['card']} | {card['orientation']} |\n"
            f"复现凭证：seed = {tarot_chart['draw']['seed']}，"
            f"time_factor = {tarot_chart['draw']['time_factor']}\n"
            f"[塔罗.位置.{card['position']}.牌={card['card']}]\n\n"
            "## 4. 牌间关系\n相邻两牌为递进关系，依据 A2 数字旅程。\n\n"
            "## 6. 三条具体建议\n"
            "1. 建议今天 21:00 前，写下三个最近回避的对话，然后统计其中重复出现的对象有几位。\n"
        )

    def test_tarot_clean_passes(self, tarot_chart):
        provider = FakeProvider([self._clean(tarot_chart)])
        outcome = build_reading("tarot", tarot_chart, provider)
        assert outcome.degraded is False
        assert outcome.facts["hit_rate"] == 1.0

    def test_tarot_invented_card_sentence_is_dropped(self, tarot_chart):
        """没抽到的牌被写进报告 → 删那一句；不得让整份牌阵解读作废。"""
        drawn = {c["card"] for c in tarot_chart["draw"]["cards"]}
        from engine.tarot.vendor import tarot_draw as draw
        unseen = next(c for c in draw.CARDS if c not in drawn)
        bad = self._clean(tarot_chart) + f"\n另外你还抽到了{unseen}。\n"
        outcome = build_reading("tarot", tarot_chart, FakeProvider([bad]))
        assert outcome.degraded is False
        assert unseen not in outcome.text
        assert "已被删除" in outcome.text
        assert any(a["unknown_entities"] for a in outcome.attempts)

