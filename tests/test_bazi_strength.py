# -*- coding: utf-8 -*-
"""P5-73：八字定格细化的守门测试（中气透干 / 月令合冲 / 特殊格只声明）。

## 这一层改了什么、没改什么

改动（`engine/bazi/strength.py::pattern_candidates`）：

1. 月支**中气**所藏之干透于年/月/时干、而本气未透时，该中气格权重由 0.5 提到 1.5，
   成为候选首选；**例外**：本气之五行克中气之五行（巳月丙克庚、丑月己克癸）时不升，
   只在候选项 `basis` 里注明"被本气所克"。
2. 月支被年/日/时支六合或六冲时，新增顶层键 `caveats` 记一句"月令被合/冲"。
3. 从格/化格/专旺：只把"可能的特征"写进 `caveats`，句式固定为"可能……本工具不判"，
   **不**改 `selected`。

没改：顶层键（除新增 `caveats`）、`selected` 的类型/含义、`disputed=True`。
合冲与特殊格都**不参与排序**——那几步是流派主张，能算的只有结构事实。

## 为什么把这些盘钉成用例

- 1990-05-20（乙日巳月）：P5-53 真样本、也是 `test_knowledge_geju.py` 的一格。
  巳中气庚虽透年干，但本气丙克庚 → 不升。这条同时守住"中气透干不得无条件越本气"。
- 1988-07-03（己日午月）：建禄格 2.0 必须压过被提升的中气 1.5——禄/刃优先是 v1 就有的口径。
- 四类 caveat 各取一张真实盘，钉住"说的是可能，不是结论"。
"""

from __future__ import annotations

import pytest

from engine.bazi.engine import build_bazi_chart
from engine.bazi.strength import TRANSPARENT_MID_WEIGHT, pattern_candidates

OLD_TOP_KEYS = {"candidates", "selected", "method", "disputed", "note"}


def _chart(date: str, hour: int, minute: int = 0, gender: str = "male") -> dict:
    year, month, day = (int(x) for x in date.split("-"))
    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": year, "month": month, "day": day,
                  "hour": hour, "minute": minute},
        "gender": gender,
        "time_precision": "L0",
        "query_year": 2026,
    })


def _cand(pattern: dict, name: str) -> dict:
    return next(c for c in pattern["candidates"] if c["pattern"] == name)


class TestMidQiTransparent:
    """中气透干：只在"本气未透 + 中气透 + 本气不克中气"三条同时成立时升首选。"""

    def test_mid_qi_transparent_becomes_first(self):
        """1988-06-17 14:00：癸日午月，本气丁未透、中气己透时干（七杀）→ 七杀格首选。"""
        chart = _chart("1988-06-17", 14)
        pattern = chart["pattern"]
        assert chart["pillars"]["month"]["zhi"] == "午"
        assert chart["pillars"]["month"]["hide_gan"] == ["丁", "己"]
        assert pattern["selected"] == "七杀格"
        top = pattern["candidates"][0]
        assert top["pattern"] == "七杀格"
        assert top["weight"] == TRANSPARENT_MID_WEIGHT == 1.5
        assert "月支午中气己透于时干" in top["basis"]
        # 本气格仍在，只是排第二：候选表没被吞掉
        assert _cand(pattern, "偏财格")["weight"] == 1.0
        assert "本气丁未透" in top["basis"]

    def test_lu_branch_still_wins(self):
        """1988-07-03 10:00：己日午月是禄地，中气己透时干升到 1.5，但建禄 2.0 仍首选。"""
        chart = _chart("1988-07-03", 10)
        pattern = chart["pattern"]
        assert pattern["selected"] == "建禄格"
        assert pattern["candidates"][0] == {
            "pattern": "建禄格",
            "basis": "月支午为日主己的临官禄地",
            "weight": 2.0,
        }
        promoted = _cand(pattern, "月令比肩格")
        assert promoted["weight"] == TRANSPARENT_MID_WEIGHT
        assert "月支午中气己透于时干" in promoted["basis"]

    def test_main_qi_keeps_pattern_when_it_controls_mid_qi(self):
        """1990-05-20：巳中气庚透年干，但本气丙克庚 → 仍是伤官格，basis 要说清为什么。"""
        pattern = _chart("1990-05-20", 14, 30)["pattern"]
        assert pattern["selected"] == "伤官格"
        zhengguan = _cand(pattern, "正官格")
        assert zhengguan["weight"] == 0.5
        assert "虽透于年干" in zhengguan["basis"]
        assert "被本气丙所克" in zhengguan["basis"]
        assert "不升首选" in zhengguan["basis"]

    def test_no_promotion_when_main_qi_is_transparent(self):
        """1985-09-03 08:05：申本气庚透时干 → 中气壬不得越本气。"""
        pattern = _chart("1985-09-03", 8, 5)["pattern"]
        assert pattern["selected"] == "正官格"
        assert [c["weight"] for c in pattern["candidates"]] == [1.0, 0.5, 0.25]
        assert "透于" not in _cand(pattern, "正印格")["basis"]

    def test_single_hidden_branch_is_untouched(self):
        """1990-03-15 卯月（只藏乙）没有中气，规则不参与，候选只有一格。"""
        pattern = _chart("1990-03-15", 8, 30, "female")["pattern"]
        assert [c["pattern"] for c in pattern["candidates"]] == ["七杀格"]
        assert pattern["selected"] == "七杀格"

    @pytest.mark.parametrize("stem_key,label", [("year", "年"), ("month", "月")])
    def test_mid_qi_transparent_at_year_and_month_stem(self, stem_key, label):
        """年干/月干透出也能升首选：由合成四柱直接钉（1152 网格里自然命中只有时干）。"""
        positions = {
            "year": {"gan": "丙", "zhi": "丑", "hide_gan": ["己", "癸", "辛"],
                     "shishen_zhi": ["偏财", "偏印", "七杀"]},
            "month": {"gan": "丙", "zhi": "辰", "hide_gan": ["戊", "乙", "癸"],
                      "shishen_zhi": ["正财", "比肩", "偏印"], "is_month": True},
            "day": {"gan": "乙", "zhi": "卯", "hide_gan": ["乙"],
                    "shishen_zhi": ["比肩"]},
            "time": {"gan": "丙", "zhi": "子", "hide_gan": ["癸"],
                     "shishen_zhi": ["偏印"]},
        }
        # 乙日辰月：本气戊（正财）未透、中气乙（比肩）透出
        positions[stem_key]["gan"] = "乙"
        pattern = pattern_candidates(positions, "乙")
        assert pattern["selected"] == "月令比肩格"
        top = pattern["candidates"][0]
        assert top["weight"] == TRANSPARENT_MID_WEIGHT
        assert f"月支辰中气乙透于{label}干" in top["basis"]


class TestMonthRelationCaveats:
    """月令合冲只写 caveats，不改 selected。"""

    def test_he_does_not_change_selected(self):
        """1985-06-25：午月与日支未、时支未六合；定格仍是本气丁（食神）。"""
        pattern = _chart("1985-06-25", 14, 30)["pattern"]
        assert pattern["selected"] == "食神格"
        he = [c for c in pattern["caveats"] if "六合" in c]
        assert len(he) == 2
        assert "月支午与日支未六合" in he[0]
        assert "月令被合" in he[0]
        assert "定格仍以月支本气/透干为准" in he[0]
        assert "存疑" in he[0]

    def test_chong_does_not_change_selected(self):
        """1997-09-09：酉月被时支卯冲；定格仍是本气辛（正官）。"""
        pattern = _chart("1997-09-09", 6, 30, "female")["pattern"]
        assert pattern["selected"] == "正官格"
        chong = [c for c in pattern["caveats"] if "冲" in c]
        assert len(chong) == 1
        assert "月支酉被时支卯冲" in chong[0]
        assert "月令被冲" in chong[0]
        assert "存疑" in chong[0]

    def test_no_relation_no_caveat(self):
        """1988-12-03 08:00：亥月与年/日/时支无合无冲，也不该触发特殊格 → caveats 空。"""
        pattern = _chart("1988-12-03", 8)["pattern"]
        assert pattern["caveats"] == []


class TestSpecialPatternsAreOnlyHints:
    """从/化/专旺：只报"可能"，不判定、不改 selected。"""

    def test_cong_ge_is_a_hint_not_a_verdict(self):
        """1988-11-17 00:00：丙日无根、帮身 14% → 可能从格，但定格仍是本气七杀。"""
        pattern = _chart("1988-11-17", 0)["pattern"]
        assert pattern["selected"] == "七杀格"
        hints = [c for c in pattern["caveats"] if "从格" in c]
        assert len(hints) == 1
        assert "可能是从格" in hints[0]
        assert "本工具不判" in hints[0]
        assert "就是从格" not in hints[0]

    def test_hua_ge_is_a_hint_not_a_verdict(self):
        """1988-06-17 00:00：癸日与月干戊合（化火）、午月同气 → 可能化格。"""
        pattern = _chart("1988-06-17", 0)["pattern"]
        assert pattern["selected"] == "偏财格"
        hints = [c for c in pattern["caveats"] if "化格" in c]
        assert len(hints) == 1
        assert "日干癸与月干戊相合" in hints[0]
        assert "可能论化格" in hints[0]
        assert "不判合化是否成立" in hints[0]

    def test_zhuanwang_is_a_hint_not_a_verdict(self):
        """1988-09-03 02:00：辛日申月、帮身 80%、不见官杀 → 可能专旺（从革）。"""
        pattern = _chart("1988-09-03", 2)["pattern"]
        assert pattern["selected"] == "月令劫财格"
        hints = [c for c in pattern["caveats"] if "专旺" in c]
        assert len(hints) == 1
        assert "可能论专旺（从革格）" in hints[0]
        assert "本工具不判" in hints[0]


class TestContract:
    """顶层键与类型：只多一个 caveats，其余不动。"""

    @pytest.mark.parametrize("date,hour,minute", [
        ("1990-05-20", 14, 30),
        ("1988-06-17", 14, 0),
        ("1988-09-03", 2, 0),
    ])
    def test_top_level_shape(self, date, hour, minute):
        pattern = _chart(date, hour, minute)["pattern"]
        assert set(pattern) == OLD_TOP_KEYS | {"caveats"}
        assert isinstance(pattern["caveats"], list)
        assert all(isinstance(item, str) and item for item in pattern["caveats"])
        assert isinstance(pattern["selected"], str)
        assert pattern["disputed"] is True
        # selected 仍然恒等于按 weight 排序后的第一名（没有第二套排序真源）
        assert pattern["selected"] == pattern["candidates"][0]["pattern"]

    def test_deterministic(self):
        assert _chart("1988-06-17", 14)["pattern"] == _chart("1988-06-17", 14)["pattern"]
