"""术语表的两级口径测试。

核心区分（这是踩过坑才立的规矩）：
- 事实级：引擎没算的概念，写出来就是编造 → 进 unknown_entities，要求重写。
- 风格级：概念合法但读者看不懂 → 只记 jargon 提示，不改 ok、不触发重写。

另外必须按体系区分同名词：`文昌` 在八字里是神煞（没算），在紫微里是真实辅星（有）。
"""

from __future__ import annotations

from engine.reading.lexicon import FORBIDDEN, GLOSSARY, scan
from engine.reading.verify import fact_check


class TestScan:
    def test_asserted_fabrication_is_caught(self):
        assert [h["term"] for h in scan("你今年桃花旺，注意感情。", "bazi")["forbidden"]] == ["桃花"]

    def test_quoted_or_negated_term_is_not_a_claim(self):
        for text in ("你问的是「桃花」，本盘没有神煞，无法回答。",
                     "本盘未计算桃花，也不能推算。",
                     "本盘不含行运，也不会替你推算。"):
            assert scan(text, "bazi")["forbidden"] == [], text

    def test_unimplemented_transit_is_caught_per_system(self):
        assert scan("明年流日看看哪天有事。", "bazi")["forbidden"]
        assert scan("看你明年的行运盘。", "astro")["forbidden"]
        # 反过来：八字解读里提"行运"不是本盘的禁词（它属占星推运），
        # 但会落到 glossary 之外——这里只断言不误判为编造
        assert scan("看你明年的行运盘。", "bazi")["forbidden"] == []

    def test_same_word_different_system(self):
        """文昌/华盖：紫微里是真实辅星，八字里是没算的神煞。"""
        assert scan("文昌入命，读书有助力。", "ziwei")["forbidden"] == []
        assert scan("华盖坐命。", "ziwei")["forbidden"] == []
        assert scan("你八字带文昌。", "bazi")["forbidden"]

    def test_jargon_needs_plain_language_within_window(self):
        bare = scan("你伤官见官，今年要小心口舌。", "bazi")["untranslated"]
        assert [h["term"] for h in bare] == ["伤官见官"]
        # 术语在前、白话在后
        assert scan("表达欲强、容易和上级起口角（伤官见官）。", "bazi")["untranslated"] == []
        # 白话在前、术语在后
        assert scan("表达欲强，容易与人起摩擦，也就是伤官见官。", "bazi")["untranslated"] == []

    def test_shared_terms_are_kind_scoped(self):
        """`文昌` 这类词可以两处都在——但必须标清在哪个体系里算禁词、哪个体系里算术语。"""
        for term in set(FORBIDDEN) & set(GLOSSARY):
            assert FORBIDDEN[term].get("kinds"), f"{term} 在禁词表里没标体系"
            assert GLOSSARY[term].get("kinds"), f"{term} 在术语表里没标体系"


class TestFactCheckIntegration:
    def test_fabricated_shensha_fails_fact_check(self, bazi_chart):
        text = "你今年桃花旺[八字.日主.强弱=身弱]。"
        result = fact_check(text, bazi_chart, "bazi")
        assert result.ok is False
        assert result.requires_rewrite is True
        assert any(item["type"] == "unsupported_concept" for item in result.unknown_entities)

    def test_jargon_does_not_force_rewrite(self, bazi_chart):
        """风格问题不该退化成重写：重写预算要留给事实漂移。"""
        text = "你伤官见官，今年要小心口舌[八字.日主.强弱=身弱]。"
        result = fact_check(text, bazi_chart, "bazi")
        assert result.ok is True
        assert result.requires_rewrite is False
        assert [h["term"] for h in result.jargon] == ["伤官见官"]

    def test_jargon_is_reported_in_facts_dict(self, bazi_chart):
        text = "你伤官见官[八字.日主.强弱=身弱]。"
        assert "jargon" in fact_check(text, bazi_chart, "bazi").to_dict()
