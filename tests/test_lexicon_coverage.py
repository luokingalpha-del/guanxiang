"""术语表覆盖率的验收：拿**真实盘面输出**逐个词对表，而不是靠我口头发誓。

做法：真排四张盘（八字/紫微/星盘/塔罗），把所有"会被模型写进解读"的字段值抽出来，
逐个要求它们落进三类之一：

- `GLOSSARY`：黑话，出现必须跟白话（测试还要求 plain 非空、不等于词本身）
- `STRUCTURAL_TERMS`：干支、五行单字、行星、星座这类日常词，刻意不译
- `FORBIDDEN`：引擎没实现的概念

任何词落到三类之外 = 覆盖率有洞，测试失败并点名。
这样"全覆盖"是个可以重跑的事实，不是形容词。
"""

from __future__ import annotations

import pytest

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.reading.lexicon import (
    BRANCHES,
    FORBIDDEN,
    GLOSSARY,
    GROUPS,
    NAYIN_NAMES,
    STEMS,
    STRUCTURAL_TERMS,
    coverage,
    scan,
)
from engine.tarot.engine import build_tarot_draw
from engine.ziwei.engine import build_ziwei_chart

PLACE = {"name": "北京", "latitude": 39.90, "longitude": 116.41, "tz_offset_minutes": 480}
DIGNITY_WORDS = {"庙": "入庙", "旺": "旺相", "落": "落陷", "陷": "落陷", "平": "平宫", "利": "得地"}

BIRTH = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": PLACE,
}


@pytest.fixture(scope="module")
def charts() -> dict:
    return {
        "bazi": build_bazi_chart(dict(BIRTH)),
        "ziwei": build_ziwei_chart(dict(BIRTH)),
        "astro": build_astro_chart(dict(BIRTH)),
        "tarot": build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7}),
    }


def _bazi_terms(chart: dict) -> set[str]:
    out: set[str] = set()
    for pos in ("year", "month", "day", "time"):
        p = chart["pillars"][pos]
        for key in ("shishen_gan", "shishen_zhi", "nayin", "ganzhi"):
            val = p.get(key)
            if isinstance(val, str) and val:
                out.add(val)
        for hidden in p.get("hidden_gan") or []:
            if isinstance(hidden, dict):
                for key in ("gan", "shishen"):
                    if isinstance(hidden.get(key), str):
                        out.add(hidden[key])
    strength = chart.get("strength") or {}
    for key in ("verdict",):
        if isinstance(strength.get(key), str):
            out.add(strength[key])
    pattern = (strength.get("pattern") or {})
    if isinstance(pattern.get("selected"), str):
        out.add(pattern["selected"])
    for item in pattern.get("candidates") or []:
        if isinstance(item, dict) and isinstance(item.get("pattern"), str):
            out.add(item["pattern"])
    for key in ("favorable", "unfavorable"):
        out.update((chart.get("yongshen") or {}).get(key) or [])
    dayun = chart.get("dayun") or {}
    if isinstance(dayun.get("direction"), str):
        out.add(dayun["direction"])
    return out


def _ziwei_terms(chart: dict) -> set[str]:
    out: set[str] = set()
    out.add(chart["core"]["five_elements"])
    # 引擎里四化存的是单字「禄/权/科/忌」，但模型写出来的是「化禄/化权/化科/化忌」；
    # 覆盖率要核的是**读者会看到的词形**，不是内部编码。
    for key in chart["sihua"]:          # sihua = {"禄": "太阳", ...}：键才是四化的类别
        out.add(f"化{key}")
    for palace in chart["palaces"]:
        if isinstance(palace.get("name"), str):
            out.add(palace["name"])
        for key in ("major_stars", "minor_stars", "stars"):
            for star in palace.get(key) or []:
                if isinstance(star, str):
                    out.add(star)
                elif isinstance(star, dict):
                    # 星曜条目是 {name, mutagen}：模型写的是「天同化忌」，不是「忌」
                    if isinstance(star.get("name"), str):
                        out.add(star["name"])
                    if star.get("mutagen"):
                        out.add(f"化{star['mutagen']}")
    return out


def _astro_terms(chart: dict) -> set[str]:
    out: set[str] = set()
    for planet in chart["planets"]:
        out.add(planet["name"])
        out.add(planet["sign"])
        # 同理：尊贵等级内部是单字（庙/旺/落），成文是「入庙/旺相/落陷」
        if planet.get("dignity"):
            out.add(DIGNITY_WORDS.get(planet["dignity"], planet["dignity"]))
    for aspect in chart["aspects"]:
        out.add(aspect["type"])
    out.update(chart["angles"].keys())
    for house in chart["houses"]:
        out.add(f"第{house['index']}宫")
        out.add(house["sign"])
    return out


def _tarot_terms(chart: dict) -> set[str]:
    out: set[str] = set()
    for card in chart["draw"]["cards"]:
        out.add(card["orientation"])
    return out


def _classify(term: str, kind: str | None = None) -> str | None:
    # 干支组合（庚午、乙酉…）是盘面的"值"，和单字干支一样属结构性记号
    if len(term) == 2 and term[0] in STEMS and term[1] in BRANCHES:
        return "STRUCTURAL"
    if term in FORBIDDEN:
        kinds = FORBIDDEN[term]["kinds"]
        if kind and kind not in kinds:
            return STRUCTURAL_TERMS.get(term, "FORBIDDEN_OTHER_KIND")
        return "FORBIDDEN"
    item = GLOSSARY.get(term)
    if item:
        kinds = item.get("kinds")
        if kinds and kind and kind not in kinds:
            return STRUCTURAL_TERMS.get(term, "GLOSSARY_OTHER_KIND")
        return "GLOSSARY"
    if term in STRUCTURAL_TERMS:
        return "STRUCTURAL"
    return None


class TestRealChartCoverage:
    def test_every_bazi_term_is_classified(self, charts):
        missing = sorted(t for t in _bazi_terms(charts["bazi"]) if _classify(t, "bazi") is None)
        assert not missing, f"八字盘里这些词既不在术语表也不算结构性记号：{missing}"

    def test_every_ziwei_term_is_classified(self, charts):
        missing = sorted(t for t in _ziwei_terms(charts["ziwei"]) if _classify(t, "ziwei") is None)
        assert not missing, f"紫微盘里这些词没有归属：{missing}"

    def test_every_astro_term_is_classified(self, charts):
        missing = sorted(t for t in _astro_terms(charts["astro"]) if _classify(t, "astro") is None)
        assert not missing, f"星盘里这些词没有归属：{missing}"

    def test_every_tarot_term_is_classified(self, charts):
        missing = sorted(t for t in _tarot_terms(charts["tarot"]) if _classify(t, "tarot") is None)
        assert not missing, f"塔罗里这些词没有归属：{missing}"


class TestGlossaryQuality:
    def test_every_entry_has_a_real_explanation(self):
        bad = [
            term for term, item in GLOSSARY.items()
            if not item.get("plain") or item["plain"].strip() in ("", term)
            or len(item["plain"]) < 6
        ]
        assert not bad, f"这些词条没有给出真正的白话：{bad}"

    def test_every_entry_states_its_group(self):
        bad = [term for term, item in GLOSSARY.items() if item.get("group") not in GROUPS]
        assert not bad, f"这些词条没标注所属体系：{bad}"

    def test_nayin_names_all_present(self):
        missing = [name for name in NAYIN_NAMES if name not in GLOSSARY]
        assert not missing, f"纳音名漏了：{missing}"

    def test_no_term_is_both_glossary_and_structural_unless_scoped(self):
        """同名词允许跨体系存在，但必须带 `kinds` 说清只在哪个体系里算黑话。"""
        overlap = set(GLOSSARY) & set(STRUCTURAL_TERMS)
        unscoped = sorted(t for t in overlap if not GLOSSARY[t].get("kinds"))
        assert not unscoped, f"这些词既是术语又是日常词、却没标体系：{unscoped}"

    def test_forbidden_overlaps_are_kind_scoped(self):
        overlap = set(FORBIDDEN) & set(GLOSSARY)
        unscoped = sorted(t for t in overlap if not GLOSSARY[t].get("kinds"))
        assert not unscoped, f"既是禁词又是术语、却没标体系：{unscoped}"


class TestScanBehaviour:
    def test_longest_term_wins(self):
        """`伤官见官` 不能连累 `伤官` 一起报，一条黑话只出一条提示。"""
        hits = [h["term"] for h in scan("你伤官见官，今年口舌多。", "bazi")["untranslated"]]
        assert hits == ["伤官见官"]

    def test_explained_term_is_silent(self):
        assert scan("表达欲强、容易顶撞上级（伤官见官）。", "bazi")["untranslated"] == []

    def test_astra_planet_is_not_jargon_but_ziwei_star_is(self):
        assert scan("太阳落第9宫，管远方与信念（第9宫管远方、信念、高等教育）。", "astro")["untranslated"] == []
        assert [h["term"] for h in scan("太阳入命。", "ziwei")["untranslated"]] == ["太阳"]

    def test_coverage_reports_groups(self):
        info = coverage()
        assert info["glossary"] >= 200
        assert set(info["groups"]) == set(GROUPS), (
            f"覆盖表里的分组与 lexicon.GROUPS 不一致：{sorted(info['groups'])}")
        assert "卦" in GROUPS, "卦板块的词条必须自成一组（K5b 靠它分家）"
