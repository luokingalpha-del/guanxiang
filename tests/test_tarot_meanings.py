"""78 张牌牌义底表的测试。

这张表是塔罗解读的地基：缺一张，模型就会用"记忆"补一张。
所以测三件事——覆盖齐、名字对得上、关键词不被写成万能词。
"""

from __future__ import annotations

from collections import Counter

import pytest

from engine.reading.prompt_builder import prompt_view
from engine.tarot import meanings
from engine.tarot.engine import build_tarot_draw
from engine.tarot.meanings import MEANINGS, assertion_of, coverage, describe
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
        """逆位恒 3 个；正位 3 个，**收窄名单**里的牌 2 个。

        收窄只留了一张（圣杯五）：P5-79 试过高塔 / 权杖六 / 圣杯五三张，
        前两张按 `docs/72` §8 的判据回退了（高塔删掉的是唯一出口、权杖六是纯损失）。
        名单在 `meanings.NARROWED_UPRIGHT`。这里不写"1–3 个都行"：那等于把门槛放开，
        以后谁都能悄悄删一个词。名单外的牌少一个就红，名单里的牌多一个也红。
        """
        for card, item in MEANINGS.items():
            expected = 2 if card in meanings.NARROWED_UPRIGHT else 3
            assert len(item["upright"]) == expected, card
            assert len(item["reversed"]) == 3, card

    def test_the_narrowed_list_is_exactly_one_card(self):
        """收窄名单不许悄悄变长：现在只有圣杯五，加牌要先说"从此不再说什么"。"""
        assert len(meanings.NARROWED_UPRIGHT) == 1, sorted(meanings.NARROWED_UPRIGHT)
        assert set(meanings.NARROWED_UPRIGHT) == {"圣杯五"}
        for card in meanings.NARROWED_UPRIGHT:
            assert len(MEANINGS[card]["upright"]) == 2, card
            assert MEANINGS[card]["assertion"], card

    def test_keywords_are_not_interchangeable(self):
        """关键词不能互相顶替：正逆位不能相同，同一词不可大量复用。"""
        for card, item in MEANINGS.items():
            assert item["upright"] != item["reversed"], f"{card} 的正逆位关键词相同"
        counter = Counter()
        for item in MEANINGS.values():
            counter.update(item["upright"] + item["reversed"])
        too_common = {w: n for w, n in counter.items() if n > 4}
        assert not too_common, f"这些关键词出现太多次，等于没给：{too_common}"


class TestAssertion:
    """每张牌那一句断言（判出处档位时被"撑不撑得起"的对象）。

    为什么钉这三条：断言是 `reference.py` 判档位的**唯一对象**，它一旦空、重复或长得
    像解释，档位就又回到"这一轮觉得"——三个关键词并排时的那种裁量会从后门回来。
    """

    def test_every_card_has_one_short_assertion(self):
        for card, item in MEANINGS.items():
            text = item["assertion"]
            assert text and text == text.strip(), card
            assert len(text) <= 30, f"{card} 的断言 {len(text)} 字：{text}"

    def test_assertions_are_not_interchangeable(self):
        """两句一样 = 这两张牌其实没区别，关键词等于白给。"""
        seen: dict[str, str] = {}
        for card, item in MEANINGS.items():
            text = item["assertion"]
            assert text not in seen, f"{card} 与 {seen[text]} 的断言一模一样：{text}"
            seen[text] = card

    def test_unknown_card_raises_instead_of_returning_empty(self):
        with pytest.raises(KeyError):
            assertion_of("不存在的牌")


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
