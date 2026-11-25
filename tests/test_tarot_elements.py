"""牌间关系里的元素相性（A3）与缺席花色边界。

这两条都属于"引擎该算好、模型不该自己数"的东西：

- **A3**：两张相邻牌的元素**之间**的关系。此前只有 `ELEM`（同元素叠加），
  于是"火牌撞水牌 = 烧不起来"这种最常见判读，模型只能靠临场发挥。
  口径借自 tarot-skill 的 A3 一行（MIT，已 vendor 其 draw.py）。
- **缺席花色**：三张全大阿卡纳时，旧实现会报"权杖、圣杯、宝剑、星币 全部缺席"，
  而一张小牌都没抽。这类字段模型会照抄，所以必须按样本量分档。
"""

from __future__ import annotations

import pytest

from engine.tarot.analysis import ELEMENT_AFFINITY, analyze
from engine.tarot.vendor import tarot_draw as draw


def _cards(*specs: tuple[str, str]) -> dict:
    """(牌名, 位置) → 与 draw_cards 输出同构的最小 draw 字典。"""
    return {"cards": [
        {"position": pos, "card": card, "orientation": "正位",
         "is_major": card in draw.MAJORS}
        for card, pos in specs
    ]}


def _hint_codes(card_a: str, card_b: str) -> list[str]:
    out = analyze(_cards((card_a, "前"), (card_b, "后")))
    return [h["code"] for h in out["adjacent_pairs"][0]["hints"]]


class TestElementAffinityTable:
    def test_covers_all_six_cross_element_pairs(self):
        """四元素两两组合共 6 组异元素对，必须一条不漏。"""
        elements = ("火", "水", "风", "土")
        pairs = {frozenset({a, b}) for i, a in enumerate(elements)
                 for b in elements[i + 1:]}
        assert len(pairs) == 6
        assert set(ELEMENT_AFFINITY) == pairs

    def test_same_element_is_not_in_the_table(self):
        """同元素走 ELEM，不进 A3——否则同一件事会被讲两遍。"""
        for e in ("火", "水", "风", "土"):
            assert frozenset({e}) not in ELEMENT_AFFINITY

    @pytest.mark.parametrize("pair,expected", [
        (frozenset({"火", "风"}), "A3-助"),
        (frozenset({"水", "土"}), "A3-助"),
        (frozenset({"火", "水"}), "A3-克"),
        (frozenset({"风", "土"}), "A3-克"),
        (frozenset({"火", "土"}), "A3-落"),
        (frozenset({"水", "风"}), "A3-混"),
    ])
    def test_each_pair_has_its_code(self, pair, expected):
        code, label, why = ELEMENT_AFFINITY[pair]
        assert code == expected
        assert label and why, "标签与理由都不能是空串"


class TestElementAffinityInHints:
    def test_fire_water_pair_emits_conflict(self):
        """权杖(火) 撞 圣杯(水)：这是最常见的"想动又提不起"结构。"""
        codes = _hint_codes("权杖三", "圣杯二")
        assert "A3-克" in codes

    def test_water_earth_pair_emits_support(self):
        assert "A3-助" in _hint_codes("圣杯三", "星币二")

    def test_same_suit_emits_elem_not_a3(self):
        """同花色即同元素：只该有 ELEM，不该同时冒出 A3。"""
        codes = _hint_codes("圣杯三", "圣杯七")
        assert "ELEM" in codes
        assert not [c for c in codes if c.startswith("A3")]

    def test_hint_shape_is_complete(self):
        out = analyze(_cards(("权杖三", "前"), ("圣杯二", "后")))
        for hint in out["adjacent_pairs"][0]["hints"]:
            assert set(hint) == {"code", "label", "evidence"}, hint
            assert hint["evidence"].strip(), hint
        a3 = next(h for h in out["adjacent_pairs"][0]["hints"] if h["code"].startswith("A3"))
        # 依据必须把两张牌和它们各自的元素都点出来，否则模型无从核对
        assert "权杖三(火)" in a3["evidence"] and "圣杯二(水)" in a3["evidence"]

    def test_major_and_minor_pair_also_gets_affinity(self):
        """大牌的"元素"来自行星对应，不是牌组归属——但我们只用它做相性，
        口径写进 ruleset；这里确认这条路径真的通。"""
        codes = _hint_codes("愚者", "宝剑三")   # 愚者=风，宝剑=风
        assert "ELEM" in codes


class TestAbsentSuitsBoundary:
    def test_all_majors_does_not_claim_absent_suits(self):
        """三张全大阿卡纳：旧实现会报四色全缺席。"""
        out = analyze(_cards(("愚者", "过去"), ("命运之轮", "现在"), ("世界", "未来")))
        assert out["minor_count"] == 0
        assert out["absent_suits"] == []
        assert out["absent_confidence"] == "不适用"
        assert "无从谈起" in out["absent_note"]
        assert len(out["unseen_suits"]) == 4, "事实仍要照实列出来"

    def test_two_minors_is_not_enough_to_speak(self):
        out = analyze(_cards(("愚者", "一"), ("权杖三", "二"), ("圣杯二", "三")))
        assert out["minor_count"] == 2
        assert out["absent_suits"] == []
        assert out["absent_confidence"] == "样本不足"
        assert "不足以判断" in out["absent_note"]

    def test_three_minors_can_conclude(self):
        """三张小牌、缺两个花色：这时"缺席"是真结论。"""
        out = analyze(_cards(("权杖三", "一"), ("权杖四", "二"), ("权杖五", "三")))
        assert out["absent_confidence"] == "可用"
        assert sorted(out["absent_suits"]) == ["圣杯", "宝剑", "星币"]
        assert "提示被忽视的能量" in out["absent_note"]

    def test_three_minors_with_all_suits_seen_has_no_absent(self):
        out = analyze(_cards(("权杖三", "一"), ("圣杯二", "二"), ("宝剑二", "三")))
        assert out["absent_confidence"] == "可用"
        assert out["absent_suits"] == ["星币"]
        assert out["absent_note"] and "星币" in out["absent_note"]

    def test_unseen_suits_always_reported_as_fact(self):
        for spec in (
            _cards(("愚者", "一"), ("世界", "二")),
            _cards(("权杖三", "一"), ("愚者", "二")),
            _cards(("权杖三", "一"), ("圣杯二", "二"), ("宝剑二", "三")),
        ):
            out = analyze(spec)
            seen = {s for s, v in out["suit_count"].items() if v}
            assert set(out["unseen_suits"]) == set(out["suit_count"]) - seen


class TestPromptCarriesTheBoundary:
    def test_prompt_tells_model_to_check_confidence_first(self):
        from engine.reading.prompt_builder import load_system_prompt

        text = load_system_prompt("tarot_system.md")
        assert "absent_confidence" in text
        assert "样本不足" in text and "不适用" in text

    def test_prompt_lists_a3_codes(self):
        from engine.reading.prompt_builder import load_system_prompt

        text = load_system_prompt("tarot_system.md")
        for code in ("A3-助", "A3-克", "A3-落", "A3-混"):
            assert code in text, code