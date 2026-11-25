"""位置语义：六个牌阵、30 个位置，每一位在问什么、最常见的读偏。

测这些是因为它进提示词、等于给模型立规矩，而"规矩本身对不对"没人会自动发现：

1. **与上游逐字对齐**——位置名来自被 sha256 锁死的 vendored 抽牌表，
   我们只能派生 + 核对。`spreads.py` 在导入时就断言，这里再测一遍是为了
   让"两边走形"变成一个测试失败而不是一次 import 崩。
2. **内容到位**——每位都有 asks 与 watch，且 watch 讲的是"常见读偏"，
   不是把 asks 抄一遍（抄一遍等于没写）。
3. **能到达模型**——prompt_view / build_messages / 降级文案三处都要有，
   否则定义了也白定义。
4. **不进锚点白名单**——位置定义是上下文，不是可引用的盘面事实。
   让模型能锚 `塔罗.位置.交叉.定义` 等于给它一个可以拿来自我背书的字段。
"""

from __future__ import annotations

import pytest

from engine.reading.pipeline import render_chart_only
from engine.reading.prompt_builder import build_messages, prompt_view
from engine.tarot.engine import build_tarot_draw
from engine.tarot.spreads import POSITIONS, coverage, positions_for
from engine.tarot.vendor import tarot_draw as draw

ALL_SPREADS = tuple(draw.SPREADS)


def _build(spread: str, seed: int = 20260720) -> dict:
    return build_tarot_draw({"spread": spread, "question": "要不要换工作",
                             "seed": seed, "time_factor": "afternoon"})


class TestAlignmentWithUpstream:
    def test_every_spread_is_covered(self):
        assert set(POSITIONS) == set(draw.SPREADS)

    def test_position_names_and_order_match_exactly(self):
        for key, items in POSITIONS.items():
            upstream = [part.split(",")[0] for part in draw.SPREADS[key][1].split("|")]
            assert [i.name for i in items] == upstream, key

    def test_total_is_thirty(self):
        info = coverage()
        assert info["spreads"] == 6
        assert info["positions"] == 30
        assert info["per_spread"] == {"single": 1, "three": 3, "diamond": 5,
                                      "moon": 4, "horseshoe": 7, "celtic": 10}


class TestContentQuality:
    def test_each_position_has_both_fields(self):
        for key, items in POSITIONS.items():
            for item in items:
                assert len(item.asks) >= 10, f"{key}.{item.name} 的 asks 太短"
                assert len(item.watch) >= 10, f"{key}.{item.name} 的 watch 太短"

    def test_watch_is_not_a_copy_of_asks(self):
        """watch 必须是"常见读偏"，不是 asks 的同义复述。"""
        for key, items in POSITIONS.items():
            for item in items:
                assert item.watch != item.asks, f"{key}.{item.name}"

    def test_cross_position_is_not_the_result(self):
        """凯尔特十字第 2 位最典型的误读：把「交叉」当结果或对方想法。"""
        celtic = {p["name"]: p for p in positions_for("celtic")}
        assert "对方的想法" in celtic["交叉"]["watch"]
        assert "阻力" in celtic["交叉"]["asks"]

    def test_past_position_is_not_fatalism(self):
        three = {p["name"]: p for p in positions_for("three")}
        assert "注定" in three["过去"]["watch"], "过去位的读偏必须点出宿命论"

    def test_positions_for_unknown_spread_is_empty(self):
        assert positions_for("不存在的牌阵") == []


class TestReachesTheModel:
    @pytest.mark.parametrize("spread", ALL_SPREADS)
    def test_prompt_view_carries_them(self, spread):
        chart = _build(spread)
        view = prompt_view("tarot", chart)
        assert len(view["positions"]) == len(view["draw"]["cards"])
        for item in view["positions"]:
            assert item["asks"] and item["watch"]

    def test_positions_are_ordered_like_the_draw(self):
        view = prompt_view("tarot", _build("celtic"))
        assert [p["name"] for p in view["positions"]] == \
               [c["position"] for c in view["draw"]["cards"]]

    def test_messages_mention_the_asks(self):
        body = "\n".join(m.content for m in build_messages("tarot", _build("three")))
        assert "这一位" in body or "asks" in body
        assert "过去的" in body or "成因" in body   # three 的"过去"位定义

    def test_degraded_text_has_a_column_and_bias_lines(self):
        text = render_chart_only("tarot", _build("celtic"))
        assert "这一位在问什么" in text
        assert "常见读偏" in text
        assert text.count("\n| ") >= 11, "十个位置都要在表里"

    def test_degraded_text_reports_absent_confidence(self):
        text = render_chart_only("tarot", _build("single"))
        assert "缺席花色" in text


class TestNotAnAnchor:
    def test_alias_tables_do_not_expose_position_meaning(self):
        from engine.reading.verify import ALIAS_PATTERNS, TAROT_ALIASES

        assert not [k for k in TAROT_ALIASES if "位置" in k and "定" in k]
        assert not [p for p in ALIAS_PATTERNS.get("tarot", []) if "定义" in p]

    def test_anchoring_a_definition_fails_loudly(self):
        from engine.reading.verify import check_anchors

        problems = check_anchors("[塔罗.位置.交叉.定义=横在核心上的力]", _build("celtic"))
        assert problems, "位置定义不该能被锚住"
        assert problems[0]["reason"] == "path_not_found"