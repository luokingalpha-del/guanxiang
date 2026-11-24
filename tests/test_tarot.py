"""塔罗测试：6 牌阵、真随机与可复现、加权行为、统计派生层。

关键约束（来自需求方案 §4.4）：
- 抽牌只能来自 vendored `draw.py`，且该文件必须与上游**逐字节一致**（sha256 校验）。
- 同 seed + time_factor 必须逐字复现。
- 元素分布/大阿卡纳比例/正逆位比例由程序计算，不由模型数牌。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engine.common.errors import ChartInputError
from engine.tarot.analysis import _adjacent_hints, analyze
from engine.tarot.engine import available_spreads, build_tarot_draw
from engine.tarot.vendor import tarot_draw as draw

UPSTREAM_SHA256 = "b2fb21ab9e2b8adccd5c43ba39490e3349c5d9cf6445491f3c8073ffda8ae38d"


def test_vendored_draw_py_is_byte_identical_to_upstream():
    path = Path(draw.__file__)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == UPSTREAM_SHA256, (
        "vendored draw.py 被修改过。改算法前必须先在阶段二评审记录里说明理由。"
    )


def test_six_spreads_available():
    spreads = available_spreads()
    assert set(spreads) == {"single", "three", "diamond", "moon", "horseshoe", "celtic"}
    assert spreads["celtic"].startswith("凯尔特十字")


@pytest.mark.parametrize("spread", ["single", "three", "diamond", "moon", "horseshoe", "celtic"])
def test_spread_shape_and_no_duplicate_cards(spread):
    out = build_tarot_draw({"spread": spread, "question": "测试", "seed": 42, "time_factor": "morning"})
    expected_positions = len(draw.SPREADS[spread][1].split("|"))
    cards = out["draw"]["cards"]
    assert len(cards) == expected_positions
    assert len({c["card"] for c in cards}) == len(cards), "抽牌不得重复"
    assert out["draw"]["spread"] == spread
    assert out["draw"]["seed"] == 42
    assert out["draw"]["time_factor"] == "morning"
    for c in cards:
        assert c["orientation"] in ("正位", "逆位")
        assert isinstance(c["is_major"], bool)


@pytest.mark.parametrize("spread", ["single", "three", "celtic"])
def test_same_seed_and_time_factor_reproduces_exactly(spread):
    a = build_tarot_draw({"spread": spread, "question": "事业", "seed": 20261123, "time_factor": "night"})
    b = build_tarot_draw({"spread": spread, "question": "事业", "seed": 20261123, "time_factor": "night"})
    assert json.dumps(a["draw"], ensure_ascii=False) == json.dumps(b["draw"], ensure_ascii=False)


def test_different_seed_changes_outcome():
    first_cards = set()
    for seed in range(20):
        out = build_tarot_draw({"spread": "single", "seed": seed, "time_factor": "afternoon"})
        first_cards.add(out["draw"]["cards"][0]["card"])
    assert len(first_cards) >= 3, "不同 seed 应产生不同牌面，否则抽牌不随机"


def test_time_factor_changes_seedless_draw_statistics():
    """night 档放大阿卡纳加权，单张牌的大阿卡纳比例应显著高于白天档。"""
    def major_rate(factor: str, n: int = 1200) -> float:
        majors = 0
        for seed in range(n):
            out = build_tarot_draw({"spread": "single", "seed": seed, "time_factor": factor})
            majors += out["analysis"]["major_count"]
        return majors / n

    night = major_rate("night")
    morning = major_rate("morning")
    assert 0.35 <= night <= 0.62, f"night 大阿卡纳比例异常：{night}"
    assert night > morning, f"night({night}) 应高于 morning({morning})"


def test_position_weight_raises_upright_rate():
    """three 牌阵正逆位概率由 SPREADS 第三个字段 upright 决定：
    未来=1 → 0.7，过去/现在=0 → 0.6。（key=1 影响的是大阿卡纳加权，不是正逆位。）
    """
    n = 1500
    upright = {"过去": 0, "未来": 0}
    for seed in range(n):
        out = build_tarot_draw({"spread": "three", "seed": seed, "time_factor": "morning"})
        for c in out["draw"]["cards"]:
            if c["position"] in upright and c["orientation"] == "正位":
                upright[c["position"]] += 1
    future_rate = upright["未来"] / n
    past_rate = upright["过去"] / n
    assert future_rate > past_rate + 0.05, f"未来位(0.7) 应高于过去位(0.6)：{future_rate} vs {past_rate}"


def test_spread_upright_field_matches_orientation_bias():
    """回归锚点：确实标了 upright=1 的位置，正位率才更高。"""
    fields = {}
    for spread, (_, raw) in draw.SPREADS.items():
        fields[spread] = {item.split(",")[0]: item.split(",")[2] for item in raw.split("|")}
    assert fields["three"]["未来"] == "1"
    assert fields["three"]["现在"] == "0"
    assert fields["diamond"]["建议"] == "1"
    assert fields["single"]["当前指引"] == "0"


def test_no_time_factor_warns_about_reproducibility():
    out = build_tarot_draw({"spread": "single", "seed": 1})
    assert out["warnings"], "未显式传 time_factor 时必须提示复现风险"
    assert any("time_factor" in w for w in out["warnings"])


class TestAnalysisLayer:
    def test_counts_are_consistent(self):
        out = build_tarot_draw({"spread": "celtic", "seed": 7, "time_factor": "night"})
        a = out["analysis"]
        n = a["card_count"]
        assert n == 10
        assert a["major_count"] + a["minor_count"] == n
        assert sum(a["suit_count"].values()) == a["minor_count"]
        assert sum(a["element_count"].values()) == n
        assert a["major_ratio"] == pytest.approx(a["major_count"] / n, abs=1e-4)

    def test_adjacent_pairs_require_semantic_labels(self):
        out = build_tarot_draw({"spread": "three", "seed": 11, "time_factor": "afternoon"})
        pairs = out["analysis"]["adjacent_pairs"]
        assert len(pairs) == 2
        for p in pairs:
            assert p["required_labels"] == ["因果", "对话", "递进", "转折"]
            assert p["decided"] is None, "语义标签属于解读层，统计层不得代填"
            assert isinstance(p["hints"], list)

    def test_single_card_has_no_adjacent_pairs(self):
        out = build_tarot_draw({"spread": "single", "seed": 3, "time_factor": "morning"})
        assert out["analysis"]["adjacent_pairs"] == []

    def test_major_verdict_thresholds(self):
        def verdict(cards):
            return analyze({"cards": cards})["major_verdict"]["level"]

        major = {"position": "p", "card": "愚者", "orientation": "正位", "is_major": True}
        minor = {"position": "p", "card": "权杖二", "orientation": "正位", "is_major": False}
        assert verdict([major, major, minor]) == "high"          # 66.7% > 50%
        assert verdict([major, minor, minor]) == "mid"            # 33.3% ∈ [30%, 50%]
        assert verdict([major, minor, minor, minor]) == "low"     # 25% < 30%


class TestAdjacentHints:
    def _card(self, name, orientation="正位"):
        return {"position": "p", "card": name, "orientation": orientation,
                "is_major": name in draw.MAJORS}

    def test_fools_journey_sequence(self):
        hints = _adjacent_hints(self._card("愚者"), self._card("魔术师"))
        codes = {h["code"] for h in hints}
        assert "A1" in codes

    def test_counterpart_pair_sums_to_21(self):
        hints = _adjacent_hints(self._card("愚者"), self._card("世界"))
        assert "B1" in {h["code"] for h in hints}

    def test_same_suit_consecutive_numbers(self):
        hints = _adjacent_hints(self._card("权杖二"), self._card("权杖三"))
        codes = {h["code"] for h in hints}
        assert {"A2", "A2+", "ELEM"} <= codes

    def test_number_resonance_across_suits(self):
        hints = _adjacent_hints(self._card("权杖三"), self._card("圣杯三"))
        assert "B3" in {h["code"] for h in hints}

    def test_orientation_flip_flagged(self):
        hints = _adjacent_hints(self._card("愚者", "正位"), self._card("魔术师", "逆位"))
        assert "ORI" in {h["code"] for h in hints}


class TestEngineGate:
    def test_unknown_spread_blocks(self):
        with pytest.raises(ChartInputError) as ei:
            build_tarot_draw({"spread": "pyramid"})
        assert "spread" in ei.value.problems[0]["field"]

    def test_missing_spread_blocks(self):
        with pytest.raises(ChartInputError):
            build_tarot_draw({"question": "随便看看"})

    def test_bad_seed_type_blocks(self):
        with pytest.raises(ChartInputError):
            build_tarot_draw({"spread": "single", "seed": "abc"})

    def test_bad_time_factor_blocks(self):
        with pytest.raises(ChartInputError):
            build_tarot_draw({"spread": "single", "time_factor": "midnight"})

    def test_guard_statement_present(self):
        out = build_tarot_draw({"spread": "single", "seed": 5, "time_factor": "night"})
        assert "不得自行选牌" in out["guard"]
        assert out["chart_source"] == "engine"
        assert out["reproduce"]["seed"] == 5
