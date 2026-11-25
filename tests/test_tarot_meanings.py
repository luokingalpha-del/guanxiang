"""78 张牌牌义底表的测试。

这张表是塔罗解读的地基：缺一张，模型就会用"记忆"补一张。
所以测三件事——覆盖齐、名字对得上、关键词不被写成万能词。
"""

from __future__ import annotations

from collections import Counter

from engine.reading.prompt_builder import prompt_view
from engine.tarot.engine import build_tarot_draw
from engine.tarot.meanings import MEANINGS, coverage, describe
from engine.tarot.taxonomy import COURT_RANKS, MAJOR_NUMBER
from engine.tarot.vendor import tarot_draw as draw


class TestCoverage:
    def test_all_78_cards_described(self):
        info = coverage()
        assert info["total"] == 78
        assert info["described"] == 78
        assert info["empty"] == []

    def test_names_match_draw_table(self):
        """牌义表的键必须和抽牌表逐字一致，否则 describe 会静默返回空。"""
        assert set(MEANINGS) == set(draw.CARDS)

    def test_metadata_derives_from_draw_table(self):
        majors = [c for c in draw.CARDS if c in draw.MAJORS]
        for card in majors:
            assert MEANINGS[card]["arcana"] == "大阿卡纳"
            # 韦特原编号 0–21：愚者=0、世界=21。此前这里断言的是 index+1（1–22），
            # 与 analysis 的 0 基口径矛盾，见 engine/tarot/taxonomy.py 的说明。
            assert MEANINGS[card]["number"] == MAJOR_NUMBER[card]
            assert MEANINGS[card]["element"] == draw.ELEMENTS[card]
        assert MEANINGS["愚者"]["number"] == 0
        assert MEANINGS["世界"]["number"] == 21
        for card, item in MEANINGS.items():
            if item["arcana"] != "小阿卡纳":
                continue
            assert item["suit"] in draw.SUITS
            if item.get("court"):
                # 宫廷牌没有数序：带 court、不带 number
                assert "number" not in item, card
                assert item["court"] in COURT_RANKS
            else:
                assert 1 <= item["number"] <= 10, card


class TestKeywords:
    def test_every_card_has_both_orientations(self):
        for card, item in MEANINGS.items():
            assert len(item["upright"]) == 3, card
            assert len(item["reversed"]) == 3, card

    def test_keywords_are_not_interchangeable(self):
        """关键词不能互相顶替：正逆位不能相同，同一词不可大量复用。"""
        for card, item in MEANINGS.items():
            assert item["upright"] != item["reversed"], f"{card} 的正逆位关键词相同"
        counter = Counter()
        for item in MEANINGS.values():
            counter.update(item["upright"] + item["reversed"])
        too_common = {w: n for w, n in counter.items() if n > 4}
        assert not too_common, f"这些关键词出现太多次，等于没给：{too_common}"


class TestDescribe:
    def test_upright_and_reversed_differ(self):
        up = describe("宝剑三", "正位")
        rev = describe("宝剑三", "逆位")
        assert up["keywords"] != rev["keywords"]
        assert up["element"] == "风" and up["suit"] == "宝剑" and up["number"] == 3

    def test_unknown_card_is_flagged_not_invented(self):
        got = describe("不存在的牌", "正位")
        assert got["keywords"] == [] and "不得自行编造" in got["note"]


class TestPromptView:
    def test_meanings_ride_along_with_the_draw(self):
        chart = build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7})
        view = prompt_view("tarot", chart)
        assert len(view["meanings"]) == 3
        drawn = [c["card"] for c in chart["draw"]["cards"]]
        assert [m["card"] for m in view["meanings"]] == drawn
        for item in view["meanings"]:
            assert item["keywords"], "每张牌都必须带关键词，否则模型只能自由发挥"
            assert item["orientation"] in ("正位", "逆位")
