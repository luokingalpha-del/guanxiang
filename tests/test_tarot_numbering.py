"""编号口径：韦特原编号 0–21，且两处必须一致。

这条测试存在的理由是**曾经不一致**：`analysis` 用 0 基（对位牌判定要
`愚者0 + 世界21 == 21`），`meanings` 用 `index+1`（世界=22）。
同一份 JSON 两套编号，模型照抄就会写出「世界第 22 号」。

所以这里同时钉三件事：
1. 大阿卡纳 0–21（外部依据：韦特 1910 把愚者排在 0）；
2. 两处口径逐一相等（内部一致性）；
3. 宫廷牌不编号、小牌 1–10（否则「11 号牌」会被当成真编号）。
"""

from __future__ import annotations

from engine.tarot.analysis import MAJOR_NUMBER
from engine.tarot.meanings import describe
from engine.tarot.taxonomy import (
    COURT_RANKS,
    card_number,
    court_rank,
    is_court,
    rank_of,
    suit_of,
)
from engine.tarot.vendor import tarot_draw as draw


class TestMajorNumbering:
    def test_fool_is_zero_and_world_is_twenty_one(self):
        assert MAJOR_NUMBER["愚者"] == 0
        assert MAJOR_NUMBER["魔术师"] == 1
        assert MAJOR_NUMBER["世界"] == 21

    def test_range_is_contiguous_zero_to_twenty_one(self):
        assert sorted(MAJOR_NUMBER.values()) == list(range(22))

    def test_pair_axis_still_works_under_zero_base(self):
        """B1「对位牌」靠 0 基：愚者(0)+世界(21)=21。"""
        assert MAJOR_NUMBER["愚者"] + MAJOR_NUMBER["世界"] == 21
        assert MAJOR_NUMBER["魔术师"] + MAJOR_NUMBER["审判"] == 21


class TestTwoSourcesAgree:
    def test_every_major_agrees_between_analysis_and_meanings(self):
        mismatched = {
            card: (analysis_no, describe(card, "正位").get("number"))
            for card, analysis_no in MAJOR_NUMBER.items()
            if describe(card, "正位").get("number") != analysis_no
        }
        assert mismatched == {}, f"两处编号不一致：{mismatched}"

    def test_all_22_checked_not_a_sample(self):
        """22 张全部核一遍——上次的错就是「整体平移一位」，抽样测不出来。"""
        assert len(MAJOR_NUMBER) == 22
        for card in draw.MAJORS:
            assert describe(card, "正位")["number"] == MAJOR_NUMBER[card], card


class TestMinorNumbering:
    def test_ace_to_ten_are_one_to_ten(self):
        for suit in draw.SUITS:
            assert card_number(f"{suit}Ace") == 1
            assert card_number(f"{suit}五") == 5
            assert card_number(f"{suit}十") == 10

    def test_court_cards_have_no_number(self):
        for suit in draw.SUITS:
            for rank in COURT_RANKS:
                card = f"{suit}{rank}"
                assert card_number(card) is None, card
                assert is_court(card) is True
                assert court_rank(card) == rank

    def test_describe_omits_number_for_court_cards(self):
        """JSON 里不能出现 number:null —— 模型会把它写成「第 null 号」。"""
        item = describe("权杖侍从", "正位")
        assert "number" not in item
        assert item["court"] == "侍从"
        assert item["keywords"], "去掉编号不能把关键词也丢了"

    def test_describe_keeps_number_for_numbered_minor(self):
        assert describe("宝剑三", "正位")["number"] == 3


class TestTaxonomyBasics:
    def test_suit_and_rank_of_major_is_none(self):
        assert suit_of("愚者") is None
        assert rank_of("愚者") is None
        assert is_court("愚者") is False

    def test_unknown_card_is_none_not_zero(self):
        """未知牌不能返回 0（0 是愚者的合法编号，混起来就查不出来）。"""
        assert card_number("不存在的牌") is None
        assert court_rank("不存在的牌") is None