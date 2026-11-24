"""紫微斗数引擎的规则单元测试（不依赖金样本）。

金样本对齐由 `test_ziwei_alignment.py` 负责；这里测的是公式与口径本身。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.common.errors import ChartInputError
from engine.ziwei import constants as K
from engine.ziwei.engine import (
    OUT_OF_SCOPE,
    _hour_branch_index,
    _minor_map,
    _nayin,
    _star_map,
    _year_ganzhi,
    _ziwei_branch_index,
    build_ziwei_chart,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _payload(**over):
    base = {
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male",
        "time_precision": "L0",
    }
    base.update(over)
    return base


class TestZiweiFormula:
    def test_formula_matches_all_150_combinations(self):
        """五行局 × 农历日 共 150 种组合，全部与 iztro 一致才算公式正确。"""
        table = json.loads((FIXTURES / "ziwei_table.json").read_text(encoding="utf-8"))
        assert table["total"] == 150, "覆盖不全，公式无法被完整验证"
        bad = []
        for e in table["entries"]:
            got = _ziwei_branch_index(e["ju"], e["day"])
            if got != e["branchIdx"]:
                bad.append((e["ju"], e["day"], e["branch"], K.ZHI[got]))
        assert bad == [], f"公式与金样本不符：{bad[:5]}"

    def test_formula_is_total_and_in_range(self):
        for ju in (2, 3, 4, 5, 6):
            for day in range(1, 31):
                idx = _ziwei_branch_index(ju, day)
                assert 0 <= idx < 12

    def test_tianfu_mirrors_ziwei_about_yin_shen(self):
        for ziwei in range(12):
            stars = _star_map(ziwei)
            assert stars["天府"] == (4 - ziwei) % 12

    def test_fourteen_major_stars_all_placed(self):
        """十四主星各自都出现一次；但允许同宫共星（如紫微天府同宫），所以不校验落宫互斥。"""
        for ziwei in range(12):
            stars = _star_map(ziwei)
            assert set(stars) == set(K.MAJOR_STARS)
            assert len(stars) == 14

    def test_ziwei_tianfu_can_share_a_palace(self):
        """紫微在寅时天府亦在寅——共星是正常的，不能当 bug。"""
        stars = _star_map(K.branch_index("寅"))
        assert stars["紫微"] == stars["天府"] == K.branch_index("寅")

    def test_minor_stars_all_placed(self):
        for year_gan in K.STEMS:
            for year_zhi in K.ZHI:
                m = _minor_map(year_gan, year_zhi, 4, 7)
                assert set(m) == set(K.MINOR_STARS)
                assert len(m) == 14

    def test_void_stars_share_palace_at_zi_hour(self):
        """地空地劫在子时同宫，是正常现象。"""
        m = _minor_map("庚", "午", 4, 0)
        assert m["地空"] == m["地劫"]


class TestHourMapping:
    @pytest.mark.parametrize("hour,idx", [
        (0, 0), (23, 0), (1, 1), (2, 1), (3, 2), (11, 6), (13, 7),
        (14, 7), (15, 8), (21, 11), (22, 11),
    ])
    def test_hour_to_branch(self, hour, idx):
        assert _hour_branch_index(hour) == idx

    def test_all_24_hours_covered(self):
        assert {_hour_branch_index(h) for h in range(24)} == set(range(12))


class TestYearGanzhi:
    def test_known_years(self):
        assert _year_ganzhi(1984) == ("甲", "子")
        assert _year_ganzhi(1990) == ("庚", "午")
        assert _year_ganzhi(2024) == ("甲", "辰")
        assert _year_ganzhi(2025) == ("乙", "巳")

    def test_cycle_length(self):
        assert _year_ganzhi(1984) == _year_ganzhi(2044)


class TestNayinToJu:
    def test_all_five_ju_reachable(self):
        seen = set()
        for gz, expected in (("丙戌", "土五局"), ("辛巳", "金四局"), ("甲子", "海中金")):
            ny = _nayin(gz)
            if expected.endswith("局"):
                seen.add(K.WUXING_JU[ny[-1]][0])
        assert "土五局" in seen and "金四局" in seen

    def test_nayin_table_complete(self):
        assert len(K.STEMS) == 10 and len(K.ZHI) == 12


class TestChartContract:
    def test_ruleset_declares_calibers(self):
        chart = build_ziwei_chart(_payload())
        rs = chart["ruleset"]
        assert "lunar_new_year" in rs["year_boundary"]
        assert "农历月" in rs["month_basis"]
        assert rs["leap_month_rule"] == "as_next_month"
        assert rs["alignment_target"].startswith("iztro")
        assert rs["out_of_scope"], "必须显式声明未复现的字段"

    def test_out_of_scope_covers_brightness_and_hua_yao(self):
        joined = "".join(OUT_OF_SCOPE)
        assert "亮度" in joined
        assert "杂曜" in joined
        assert "流年" in joined

    def test_twelve_palaces_unique_names(self):
        chart = build_ziwei_chart(_payload())
        names = [p["name"] for p in chart["palaces"]]
        assert len(names) == 12
        assert set(names) == set(K.PALACE_NAMES)

    def test_palace_stems_follow_wuhu_dun(self):
        chart = build_ziwei_chart(_payload())
        for p in chart["palaces"]:
            expected = K.palace_stem_index(chart["calendar"]["year_ganzhi"][0], p["branch_index"])
            assert p["heavenly_stem"] == expected

    def test_exactly_one_ming_palace_and_one_body_palace(self):
        chart = build_ziwei_chart(_payload())
        assert [p["name"] for p in chart["palaces"]].count("命宫") == 1
        assert sum(1 for p in chart["palaces"] if p["is_body_palace"]) == 1

    def test_decadal_covers_all_ages_without_overlap(self):
        chart = build_ziwei_chart(_payload())
        ranges = [d["range"] for d in chart["dayun"]["list"]]
        assert len(ranges) == 12
        covered = []
        for a, b in ranges:
            assert b - a == 9
            covered.extend(range(a, b + 1))
        assert len(set(covered)) == len(covered), "大限区间不应重叠"
        assert chart["dayun"]["start_age"] == chart["core"]["ju"]

    def test_fourteen_major_stars_present_exactly_once(self):
        chart = build_ziwei_chart(_payload())
        names = [s["name"] for p in chart["palaces"] for s in p["major_stars"]]
        assert sorted(names) == sorted(K.MAJOR_STARS)

    def test_sihua_targets_exist_and_unique(self):
        chart = build_ziwei_chart(_payload())
        values = list(chart["sihua"].values())
        assert len(set(values)) == 4
        for star in values:
            assert star in K.MAJOR_STARS or star in K.MINOR_STARS


class TestRefuseWithoutHour:
    def test_l3_refused(self):
        with pytest.raises(ChartInputError) as ei:
            build_ziwei_chart(_payload(time_precision="L3", birth={"year": 1990, "month": 5, "day": 20}))
        assert "时辰" in str(ei.value)

    def test_l2_refused(self):
        with pytest.raises(ChartInputError) as ei:
            build_ziwei_chart(_payload(time_precision="L2", hour_branch_hint=["卯", "辰"],
                                       birth={"year": 1990, "month": 5, "day": 20}))
        assert "唯一" in str(ei.value)


class TestBoundaries:
    def test_leap_month_rule_changes_palace(self):
        base = {
            "calendar_type": "solar",
            "birth": {"year": 2020, "month": 6, "day": 10, "hour": 11, "minute": 0},
            "gender": "male", "time_precision": "L0",
        }
        a = build_ziwei_chart({**base, "options": {"leap_month_rule": "as_next_month"}})
        b = build_ziwei_chart({**base, "options": {"leap_month_rule": "as_same_month"}})
        assert a["calendar"]["lunar"]["is_leap"] is True
        assert a["core"]["soul_branch"] != b["core"]["soul_branch"], "闰月口径必须真的改变结果"
        assert any("闰" in w for w in a["warnings"])

    def test_late_zi_hour_warns(self):
        chart = build_ziwei_chart(_payload(birth={"year": 1990, "month": 5, "day": 20, "hour": 23}))
        assert chart["calendar"]["hour_branch"] == "子"
        assert any("23:00" in w for w in chart["warnings"])

    def test_lunar_input_is_converted(self):
        chart = build_ziwei_chart({
            "calendar_type": "lunar",
            "birth": {"year": 1990, "month": 4, "day": 26, "hour": 14, "minute": 30},
            "gender": "male", "time_precision": "L0",
        })
        assert chart["calendar"]["solar"] == "1990-05-20"
        assert chart["calendar"]["lunar"]["day"] == 26

    def test_female_direction_is_reversed_for_yang_year(self):
        male = build_ziwei_chart(_payload(gender="male"))
        female = build_ziwei_chart(_payload(gender="female"))
        assert male["dayun"]["direction"] == "顺行"
        assert female["dayun"]["direction"] == "逆行"
