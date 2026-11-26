"""两个把真报告误杀的误报，钉住它们。

误报比漏报更贵：漏报会让人读到一句没依据的话，误报会让**整份报告消失**。
这两个都是真实模型第一轮跑出来的，不是构造的：

1. 免责声明 `本盘未计算的项目：神煞…、流日流月、合盘，均无数据，不能替你推断`
   —— 每个禁词都是在**声明自己没有**，却被判成"使用了未计算的概念"。
2. `日柱：儒略日连续 60 甲子` —— 讲历法口径的惯用语，被判成"编造干支"。
"""

from __future__ import annotations

import pytest

from engine.reading.verify import check_entities

DISCLAIMER = (
    "- **本盘未计算的项目**：神煞（桃花、贵人、驿马、空亡等）、流日流月、行运盘、合盘，"
    "均无数据，不能替你推断。"
)
DISCLAIMER_2 = (
    "- **本盘未计算的项目一律不谈**：神煞（桃花、贵人、驿马、空亡等）、流日、流月、"
    "行运盘、合盘，均不在本盘数据内，不能替你做推断。"
)


@pytest.fixture()
def bazi_chart():
    from engine.bazi.engine import build_bazi_chart

    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                       "tz_offset_minutes": 480},
    })


class TestDisclaimerIsNotUse:
    def test_disclaimer_line_is_not_a_violation(self):
        from engine.reading.lexicon import scan

        for line in (DISCLAIMER, DISCLAIMER_2):
            assert scan(line, "bazi")["forbidden"] == [], f"免责声明被当成使用了：{line}"

    def test_assertive_use_is_still_a_violation(self):
        from engine.reading.lexicon import scan

        terms = [h["term"] for h in scan("流月看这个月该动，合盘也支持我换工作。", "bazi")["forbidden"]]
        assert "流月" in terms and "合盘" in terms, "真该拦的必须拦住"

    def test_disclaimer_does_not_cover_the_next_line(self):
        """免责声明只管它自己那一行，下一行接着断言照样要拦住。"""
        from engine.reading.lexicon import scan

        text = DISCLAIMER + "\n明年流月一到就该签约。"
        terms = [h["term"] for h in scan(text, "bazi")["forbidden"]]
        assert "流月" in terms


class TestCalendarIdiom:
    def test_sixty_jiazi_is_not_an_invented_ganzhi(self, bazi_chart):
        assert check_entities("- 日柱：儒略日连续 60 甲子。", bazi_chart, "bazi") == []

    def test_chinese_numeral_form_also_exempt(self, bazi_chart):
        assert check_entities("六十甲子循环，六十年一轮。", bazi_chart, "bazi") == []

    def test_real_invented_ganzhi_still_caught(self, bazi_chart):
        values = [u["value"] for u in check_entities("明年甲子年大吉。", bazi_chart, "bazi")]
        assert "甲子" in values, "别的语境下仍必须拦住甲子"


class TestOuterPlanetDignity:
    """三王星不判庙旺落陷——但「独落」是宫位描述，不是尊贵判定。

    真实跑测（docs/27）里模型写「第 2 宫：冥王星独落[占星.行星.冥王星.宫位=2]」，
    字面规则把 `独落` 的 `落` 读成"落陷"，整份占星报告被判越界后重写。
    """

    @pytest.fixture()
    def astro_chart(self):
        from engine.astro.engine import build_astro_chart

        return build_astro_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
            "gender": "male", "time_precision": "L0",
            "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                           "tz_offset_minutes": 480},
        })

    @staticmethod
    def _outer(text, chart):
        return [u for u in check_entities(text, chart, "astro") if u["type"] == "outer_dignity"]

    def test_alone_in_house_is_not_dignity(self, astro_chart):
        text = "**第 2 宫**：冥王星独落[占星.行星.冥王星.宫位=2]。"
        assert self._outer(text, astro_chart) == []

    def test_placement_is_not_dignity(self, astro_chart):
        text = "天王星落在水瓶座[占星.行星.天王星.星座=水瓶]。"
        assert self._outer(text, astro_chart) == []

    def test_vigorous_wan_sheng_is_not_dignity(self, astro_chart):
        assert self._outer("天王星旺盛的行动力。", astro_chart) == []

    def test_real_dignity_claims_are_still_caught(self, astro_chart):
        for text in ("海王星入庙，主感受力强。", "冥王星落陷于天蝎座。",
                     "冥王星庙旺，掌控欲强。"):
            assert self._outer(text, astro_chart), f"真该拦的没拦住：{text}"
