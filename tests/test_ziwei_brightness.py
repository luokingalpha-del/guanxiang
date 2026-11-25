"""紫微星曜亮度：七档表 + 口径声明 + "没值就不许编"（docs/14 第 3 条）。

这份测试要守住的是三件不同的事，别混为一谈：

1. **转写没错位**——表是从 iztro 2.6.5 的数据文件抽出来的，抽错了（比如把寅起写成子起）
   整张表会整体平移，而平移后的表看起来同样"合理"。
   所以这里用**不依赖任一流派**的结构性质做哨兵：太阳最亮在午、最暗在子；太阴相反。
2. **覆盖诚实**——八颗辅星没有数据，就必须是空；不许因为"看着应该有"就补一个值。
3. **校验跟着数据走**——有亮度数据的星写错档位要被抓；没数据的星提到亮度要被拦；
   两者不能再用一句"亮度即编造"一刀切。
"""

from __future__ import annotations

import pytest

from api.deps import get_engines
from engine.orchestrator.slots import Slots
from engine.reading.prompt_builder import build_messages, prompt_view
from engine.reading.verify import check_anchors, check_entities
from engine.ziwei import constants as K

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京", calendar_type="solar")
ZHI = "子丑寅卯辰巳午未申酉戌亥"
LEVELS = set(K.BRIGHTNESS_LEVELS) | {K.BRIGHTNESS_NONE}


@pytest.fixture(scope="module")
def chart() -> dict:
    return get_engines().build("ziwei", SLOTS)


def _palace(chart: dict, name: str) -> dict:
    return next(p for p in chart["palaces"] if p["name"] == name)


class TestTableStructure:
    def test_every_row_is_twelve_cells(self):
        bad = {name: len(row) for name, row in K.BRIGHTNESS.items() if len(row) != 12}
        assert bad == {}, f"行宽不是 12：{bad}"

    def test_only_seven_levels_and_blank(self):
        for name, row in K.BRIGHTNESS.items():
            assert set(row) <= LEVELS, f"{name} 出现非法档位：{set(row) - LEVELS}"

    def test_all_fourteen_major_stars_have_a_row(self):
        missing = [s for s in K.MAJOR_STARS if s not in K.BRIGHTNESS]
        assert missing == [], f"主星缺表：{missing}"

    def test_aux_coverage_is_exactly_what_iztro_has(self):
        """有表的辅星 + 不评的辅星，加起来正好是十四辅星——不许两头都占，也不许漏。"""
        have = [s for s in K.MINOR_STARS if s in K.BRIGHTNESS]
        assert sorted(have + list(K.BRIGHTNESS_MISSING_AUX)) == sorted(K.MINOR_STARS)
        assert set(have) & set(K.BRIGHTNESS_MISSING_AUX) == set()


class TestOrientation:
    """哨兵：这两条任何流派都成立，能抓住整表偏移。"""

    def test_sun_brightest_at_wu_darkest_at_zi(self):
        assert K.brightness_of("太阳", "午") in ("庙", "旺")
        assert K.brightness_of("太阳", "子") in ("陷", "不")

    def test_moon_brightest_at_zi_darkest_near_si_wu(self):
        assert K.brightness_of("太阴", "子") in ("庙", "旺")
        assert K.brightness_of("太阴", "午") in ("陷", "不")

    def test_known_cells_match_the_source(self):
        """逐个钉死几格：抄错一位就会红。"""
        assert K.brightness_of("紫微", "午") == "庙"
        assert K.brightness_of("紫微", "子") == "平"
        assert K.brightness_of("天机", "戌") == "利"
        assert K.brightness_of("天梁", "戌") == "庙"

    def test_does_not_depend_on_input_order(self):
        """同一宫无论怎么问，答案一样；且每个宫位都有值（主星）。"""
        values = {b: K.brightness_of("太阳", b) for b in ZHI}
        assert len(values) == 12
        assert all(values.values()), values


class TestChartWiring:
    def test_every_star_carries_a_brightness_field(self, chart):
        for palace in chart["palaces"]:
            for star in palace["major_stars"] + palace["minor_stars"]:
                assert "brightness" in star, star["name"]

    def test_major_stars_all_have_a_value(self, chart):
        blanks = [s["name"] for p in chart["palaces"] for s in p["major_stars"]
                  if not s["brightness"]]
        assert blanks == [], f"主星不该缺亮度：{blanks}"

    def test_aux_without_data_stays_blank(self, chart):
        for palace in chart["palaces"]:
            for star in palace["minor_stars"]:
                if star["name"] in K.BRIGHTNESS_MISSING_AUX:
                    assert star["brightness"] == "", f"{star['name']} 被编出了亮度"

    def test_qingyang_tuoluo_blank_cells(self, chart):
        """擎羊在寅巳申亥、陀罗在卯午酉子 无值；落在这些宫时亮度必须是空。"""
        for palace in chart["palaces"]:
            for star in palace["minor_stars"]:
                if star["name"] == "擎羊" and palace["branch"] in "寅巳申亥":
                    assert star["brightness"] == ""
                if star["name"] == "陀罗" and palace["branch"] in "卯午酉子":
                    assert star["brightness"] == ""

    def test_value_equals_table(self, chart):
        for palace in chart["palaces"]:
            for star in palace["major_stars"] + palace["minor_stars"]:
                assert star["brightness"] == K.brightness_of(star["name"], palace["branch"])


class TestAnchorVerification:
    def test_correct_brightness_passes(self, chart):
        """参考盘：命宫在戌，天机在戌为「利」。"""
        assert check_anchors("[紫微.宫.命宫.亮度.天机=利]", chart) == []

    def test_wrong_level_is_caught(self, chart):
        problems = check_anchors("[紫微.宫.命宫.亮度.天机=陷]", chart)
        assert problems, "写错档位必须被抓"
        assert problems[0]["reason"] == "value_mismatch"

    def test_star_not_in_palace_is_path_error(self, chart):
        """天梁不在财帛，锚它应当报字段不存在，而不是值不匹配。"""
        problems = check_anchors("[紫微.宫.财帛.亮度.天梁=庙]", chart)
        assert problems and problems[0]["reason"] == "path_not_found"

    def test_suggestion_offers_the_brightness_alias(self, chart):
        problems = check_anchors("[紫微.宫.命宫.亮度=庙]", chart)
        assert problems
        assert any("亮度" in s for s in problems[0].get("suggest") or [])


class TestEntityGuard:
    def test_aux_without_data_cannot_be_given_brightness(self, chart):
        unknown = check_entities("左辅落陷，贵人使不上力", chart, "ziwei")
        assert any(u["type"] == "brightness" for u in unknown), unknown

    def test_star_with_data_is_no_longer_blanket_banned(self, chart):
        """有数据的星写亮度不再一律判编造（改由锚点逐格核对）。"""
        assert check_entities("天机在戌为利", chart, "ziwei") == []


class TestPromptAndRuleset:
    def test_prompt_view_has_brightness_map(self, chart):
        view = prompt_view("ziwei", chart)
        for palace in view["palaces"]:
            assert isinstance(palace["brightness"], dict), palace["name"]
        ming = next(p for p in view["palaces"] if p["name"] == "命宫")
        assert ming["brightness"] == {"天机": "利", "天梁": "庙", "铃星": "庙"}

    def test_prompt_view_omits_stars_without_data(self, chart):
        view = prompt_view("ziwei", chart)
        for palace in view["palaces"]:
            for star in palace["major_stars"] + palace["minor_stars"]:
                if star in K.BRIGHTNESS_MISSING_AUX:
                    assert star not in palace["brightness"]

    def test_messages_carry_brightness_and_scale(self, chart):
        body = "\n".join(m.content for m in build_messages("ziwei", chart))
        assert "brightness" in body
        assert "庙" in body and "陷" in body

    def test_ruleset_declares_the_source_and_the_limit(self, chart):
        ruleset = chart["ruleset"]
        assert "iztro" in ruleset["brightness_source"]
        assert ruleset["brightness_scale"].startswith("七档")
        note = ruleset["brightness_note"]
        assert "不代表唯一正确" in note, "口径声明必须写明它不是唯一取法"
        assert "不评" in note

    def test_out_of_scope_no_longer_claims_all_brightness(self, chart):
        joined = "；".join(chart["ruleset"]["out_of_scope"])
        assert "主星与辅星亮度" not in joined, "亮度已部分实现，不能再整体声明未复现"
        assert "亮度" in joined, "剩下没做的部分仍要写清楚"

    def test_degraded_text_shows_brightness_inline(self, chart):
        from engine.reading.pipeline import render_chart_only

        text = render_chart_only("ziwei", chart)
        assert "天机(利)" in text
        assert "本盘不评" not in text          # 未评的星不写档位，也不写占位噪音
        assert "iztro" in text                  # 口径行要露出来


class TestLexicon:
    def test_brightness_terms_are_explained(self):
        from engine.reading.lexicon import GLOSSARY

        for term in ("亮度", "庙旺", "落陷", "得地", "利益"):
            assert term in GLOSSARY, term
            assert GLOSSARY[term]["plain"], term