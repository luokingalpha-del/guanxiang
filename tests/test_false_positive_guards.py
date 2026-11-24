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
