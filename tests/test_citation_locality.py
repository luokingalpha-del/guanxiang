"""出处造假的闸门：卷次页码一律拦下。

本盘知识库只给到书名与依据档，从不给卷次页码（一条都没核过原文，见 docs/22）。
所以报告里出现 `《…》卷三` 只能是模型想象的。这条测试同时盯住"别误伤"：
「卷起来」「卷面」「传统读法认为」这些都不能被拦。
"""

from __future__ import annotations

from engine.reading.verify import check_citation_locality


class TestCitationLocality:
    def test_book_volume_is_caught(self):
        errors = check_citation_locality("《紫微斗数全书》卷三云：七杀守命多刚强。")
        assert errors and errors[0]["type"] == "fabricated_citation"

    def test_page_number_is_caught(self):
        errors = check_citation_locality("据《三命通会》第 128 页，羊刃主刚。")
        assert errors and errors[0]["type"] == "fabricated_citation"

    def test_volume_with_quote_is_caught(self):
        assert check_citation_locality("卷一曰：命宫无主星者，借对宫。")

    def test_plain_book_name_is_allowed(self):
        """只提书名不算造假——本盘知识库的 book 字段就长这样。"""
        assert check_citation_locality("《紫微斗数全书》这一系里，七杀主刚毅。") == []

    def test_common_words_are_not_flagged(self):
        for text in ("这件事别卷进来。", "卷面整洁是加分项。", "传统读法认为七杀性刚。",
                     "《滴天髓》讲的是气势流通，不是吉凶判词。"):
            assert check_citation_locality(text) == [], text

    def test_fact_check_surfaces_it_as_unknown_entity(self, bazi_chart):
        """要进 unknown_entities——那一栏才会触发重写，jargon 不会。"""
        from engine.reading.verify import fact_check

        result = fact_check("《三命通会》卷三云：魁罡日主性刚。", bazi_chart, "bazi")
        assert not result.ok
        assert any(item["type"] == "fabricated_citation" for item in result.unknown_entities)