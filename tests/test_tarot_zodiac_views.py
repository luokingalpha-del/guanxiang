"""塔罗与星座的"盘面"视图。

为什么这值得单独立一组测试：这两个入口在报告页的「附 · 盘面」里**曾经什么都不显示**
（`ChartBody` 落进"不是排盘类结果"的分支，只印一句话）。而它们各自是一个入口，
用户点进去、拿到报告、想在报告里回看牌，看到的却是空的。

现在两者都有 view：塔罗是牌阵（牌位 + 正逆 + 位置语义 + 相性），
星座是属性带（区间/元素/形态/守护 + 精度声明）。两者都由
`api/viewmodel.py` 生成，前端 `TarotSpread` / `ZodiacPanel` 只负责排版。
"""

from __future__ import annotations

import pytest

from api.report import build_report_sections
from api.viewmodel import view_for
from engine.tarot.engine import build_tarot_draw
from engine.zodiac import knowledge as zodiac

TAROT = build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7})


def _reversed_draw() -> dict:
    """造一份带逆位的盘：真抽牌不保证出逆位，而逆位渲染是必须覆盖的分支。"""
    chart = build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7})
    chart["draw"]["cards"][0]["orientation"] = "逆位"
    return chart


class TestTarotView:
    def test_cards_carry_everything_the_panel_draws(self):
        view = view_for("tarot", TAROT)
        assert len(view["cards"]) == 3
        for card in view["cards"]:
            assert card["position"] and card["name"]
            assert isinstance(card["reversed"], bool)
            assert isinstance(card["is_major"], bool)
            assert card["asks"]          # 位置语义是引擎给的确定知识
            assert card["watch"]         # 常见读偏也要带上，否则用户会读错位

    def test_reversed_flag_comes_from_orientation(self):
        view = view_for("tarot", _reversed_draw())
        assert view["cards"][0]["reversed"] is True
        assert view["cards"][1]["reversed"] is False

    def test_distribution_and_reproduce_are_carried(self):
        view = view_for("tarot", TAROT)
        assert view["spread_name"]
        assert view["seed"] == 7
        assert view["major_verdict"]           # 「大阿卡纳 0.0%：日常选择主导」
        assert isinstance(view["adjacent"], list)
        assert view["reproduce"], "塔罗必须带复现信息，否则回不到同一卦"

    def test_no_chart_means_no_view(self):
        """空盘没有视图：返回 None 让前端显示"没有可画的视图数据"，而不是空壳。"""
        assert view_for("tarot", {}) is None

    def test_draw_without_cards_is_empty_not_an_error(self):
        assert view_for("tarot", {"draw": {}})["cards"] == []


class TestZodiacView:
    def test_carries_attributes_and_the_precision_note(self):
        view = view_for("zodiac", zodiac.facts("处女"))
        assert view["sign"] == "处女"
        assert view["element"] == "土"
        assert view["modality"] == "变动"
        assert view["ruler"] == "水星"
        assert view["traits"]
        # 精度声明必须一路带到界面上：这是 1/12 的精度，不是本命盘
        assert "本命盘" in view["disclaimer"]

    def test_missing_sign_does_not_raise(self):
        """有内容但没 sign（异常盘）时给空串，前端 ZodiacPanel 会整块不渲染。"""
        assert view_for("zodiac", {"traits": []})["sign"] == ""

    def test_no_chart_means_no_view(self):
        assert view_for("zodiac", {}) is None


class TestReportShowsThem:
    """报告层：这两个入口以前在 appendix.views 里根本没有条目。"""

    def _report(self, charts: dict) -> dict:
        return build_report_sections(
            session_id="s1", slots={"birth_date": "1990-05-20", "gender": "male"},
            charts=charts, summaries={k: "" for k in charts},
            messages=[{"role": "user", "text": "看看"},
                      {"role": "assistant", "text": "整体平稳。"}])

    def test_tarot_gets_a_view(self):
        report = self._report({"tarot": TAROT})
        assert "tarot" in report["appendix"]["views"]
        assert report["appendix"]["views"]["tarot"]["cards"]

    def test_zodiac_gets_a_view(self):
        report = self._report({"zodiac": zodiac.facts("处女")})
        assert report["appendix"]["views"]["zodiac"]["sign"] == "处女"

    def test_kinds_still_reported_for_the_appendix(self):
        report = self._report({"tarot": TAROT, "zodiac": zodiac.facts("处女")})
        assert set(report["meta"]["kinds"]) == {"tarot", "zodiac"}
