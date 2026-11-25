"""术语表的两级口径测试。

核心区分（这是踩过坑才立的规矩）：
- 事实级：引擎没算的概念，写出来就是编造 → 进 unknown_entities，要求重写。
- 风格级：概念合法但读者看不懂 → 只记 jargon 提示，不改 ok、不触发重写。

另外必须按体系区分同名词：同名不同体系的事分开判。

**2026-11-25 改**：八字 v2 起按通行口诀排了 19 颗神煞（`engine/bazi/shensha.py`），
原来那张"神煞一律禁"的表逐条变成误报源。现在八字侧只剩 红鸾/天喜（紫微系星曜）
还在禁词表里；神煞"在不在盘上"改由 `verify.check_entities` 拿盘面数据逐颗核对。
"""

from __future__ import annotations

from engine.reading.lexicon import FORBIDDEN, GLOSSARY, scan
from engine.reading.verify import fact_check


class TestScan:
    def test_asserted_fabrication_is_caught(self):
        assert [h["term"] for h in scan("你今年红鸾动，注意感情。", "bazi")["forbidden"]] == ["红鸾"]

    def test_quoted_or_negated_term_is_not_a_claim(self):
        for text in ("你问的是「红鸾」，本盘没有这颗，无法回答。",
                     "本盘不含行运，也不会替你推算。"):
            assert scan(text, "bazi")["forbidden"] == [], text

    def test_unimplemented_transit_is_caught_per_system(self):
        assert scan("明年流日看看哪天有事。", "bazi")["forbidden"]
        assert scan("看你明年的行运盘。", "astro")["forbidden"]
        # 反过来：八字解读里提"行运"不是本盘的禁词（它属占星推运），
        # 但会落到 glossary 之外——这里只断言不误判为编造
        assert scan("看你明年的行运盘。", "bazi")["forbidden"] == []

    def test_same_word_different_system(self):
        """红鸾/天喜：紫微里是真实杂曜，八字里没有这颗。

        2026-11-25 起 `文昌`/`华盖` 在**两个体系里都算了**（八字走神煞，
        紫微走辅星/杂曜），所以它们不能再当"同名不同判"的样本——拿它们做断言会变成空转。
        """
        assert scan("红鸾入命，婚缘早。", "ziwei")["forbidden"] == []
        assert scan("你八字带红鸾。", "bazi")["forbidden"]
        assert scan("你八字带文昌。", "bazi")["forbidden"] == [], \
            "八字已排文昌贵人，不该再判编造"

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
    def test_uncast_star_fails_fact_check(self, bazi_chart):
        """红鸾在八字侧没有这颗——提到就是编造。"""
        text = "你今年红鸾动[八字.日主.强弱=身弱]。"
        result = fact_check(text, bazi_chart, "bazi")
        assert result.ok is False
        assert result.requires_rewrite is True
        assert any(item["type"] == "unsupported_concept" for item in result.unknown_entities)

    def test_absent_shensha_is_caught_by_chart_not_by_word_list(self, bazi_chart):
        """神煞现在由盘面数据判断：算出但没命中的那颗，写了就是编造。

        样本从 `shensha.absent` 里取，而不是写死某个名字——写死会在换命例时变成空转。
        """
        absent = [n for n in bazi_chart["shensha"]["absent"] if n in
                  ("天乙贵人", "天德贵人", "月德贵人", "文昌贵人", "太极贵人",
                   "禄神", "羊刃", "魁罡", "金舆", "天医", "劫煞", "灾煞",
                   "亡神", "孤辰", "寡宿", "将星", "华盖", "驿马")]
        assert absent, "1990-05-20 这张盘应当至少缺一颗严格名单里的神煞"
        name = absent[0]
        result = fact_check(f"你盘上{name}坐命[八字.日主.强弱=身弱]。", bazi_chart, "bazi")
        assert [i["value"] for i in result.unknown_entities] == [name]
        assert result.unknown_entities[0]["type"] == "shensha"

    def test_present_shensha_passes(self, bazi_chart):
        """反方向：真在盘上的神煞，配对的锚点必须放行。否则每份报告都会被重写。"""
        first = bazi_chart["shensha"]["list"][0]
        position = first["positions"][0]
        text = (f"你盘上{first['name']}落在{position}"
                f"[八字.神煞.{first['name']}={position}]。")
        result = fact_check(text, bazi_chart, "bazi")
        assert result.ok is True, result.to_dict()

    def test_plain_word_taohua_is_not_treated_as_fabrication(self, bazi_chart):
        """`桃花` 在口语里是"感情运"，不该因为盘上没有这颗而被判编造。"""
        result = fact_check("你的桃花偏弱[八字.日主.强弱=身弱]。", bazi_chart, "bazi")
        assert result.ok is True, result.to_dict()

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
