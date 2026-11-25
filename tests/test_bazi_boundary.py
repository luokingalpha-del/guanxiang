"""边界与门禁测试：立春分钟级换柱、子时口径、闰月、不确定性分档、追问门禁、核对模式。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from lunar_python import Solar

from engine.bazi.engine import build_bazi_chart
from engine.common.birth import BirthInput, normalize
from engine.common import calendar as cal
from engine.common.errors import ChartInputError


def _payload(y, mo, d, h, mi, gender="male", **extra):
    p = {
        "calendar_type": "solar",
        "birth": {"year": y, "month": mo, "day": d, "hour": h, "minute": mi},
        "gender": gender,
        "time_precision": "L0",
    }
    p.update(extra)
    return p


def _find_lichun_minute(year: int) -> str:
    """在 2 月 3-6 日之间二分，找出年柱切换的那一分钟（用于断言引擎口径一致）。

    原来是逐分钟线性扫描（最多 5760 次 `getLunar()`，实测每个年份 18-28 秒，
    四个参数化用例就要 75 秒以上，占全量测试一半时长）。年柱在这段窗口里只切换一次，
    所以二分与扫描找到的是同一分钟；返回的立春时刻仍取自 `getPrevJieQi`，两者一致。
    四个年份的结果与旧实现逐字相同（1985-02-04 05:11:47 / 1990-02-04 10:14:00 /
    2000-02-04 20:40:24 / 2024-02-04 16:27:07）。
    """
    def ganzhi(dt: datetime) -> str:
        return (Solar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0)
                .getLunar().getYearInGanZhiByLiChun())

    lo = datetime(year, 2, 3, 0, 0)
    hi = datetime(year, 2, 6, 23, 59)
    gz_lo = ganzhi(lo)
    if gz_lo == ganzhi(hi):
        raise AssertionError(f"{year} 年 2/3-2/6 窗口内年柱没有切换：{gz_lo}")
    while (hi - lo) > timedelta(minutes=1):
        mid = (lo + (hi - lo) / 2).replace(second=0, microsecond=0)
        if ganzhi(mid) == gz_lo:
            lo = mid
        else:
            hi = mid
    lu = Solar.fromYmdHms(hi.year, hi.month, hi.day, hi.hour, hi.minute, 0).getLunar()
    return lu.getPrevJieQi(True).getSolar().toYmdHms()


@pytest.mark.parametrize("year", [1985, 1990, 2000, 2024])
def test_lichun_switch_is_minute_precise(year):
    """立春前一年柱，立春后新年柱；月份同时换（寅月）。"""
    lichun = _find_lichun_minute(year)
    y, mo, d = (int(x) for x in lichun.split(" ")[0].split("-"))
    h, mi = (int(x) for x in lichun.split(" ")[1].split(":")[:2])

    before = build_bazi_chart(_payload(y, mo, d, h, mi - 1))
    after = build_bazi_chart(_payload(y, mo, d, h, mi + 1))

    assert before["pillars"]["year"]["ganzhi"] != after["pillars"]["year"]["ganzhi"], lichun
    assert after["pillars"]["month"]["zhi"] == "寅", "立春后应进入寅月"
    assert before["pillars"]["month"]["zhi"] == "丑", "立春前应为丑月"
    assert after["pillars"]["year"]["ganzhi"] == cal.ganzhi_from_index((y - 1984) % 60)
    assert before["pillars"]["year"]["ganzhi"] == cal.ganzhi_from_index((y - 1 - 1984) % 60)


def test_lichun_1990_known_timestamp():
    """1990 立春 = 02-04 10:14（实测值，作回归锚点）。"""
    assert _find_lichun_minute(1990) == "1990-02-04 10:14:00"
    before = build_bazi_chart(_payload(1990, 2, 4, 10, 13))
    after = build_bazi_chart(_payload(1990, 2, 4, 10, 15))
    assert before["pillars"]["year"]["ganzhi"] == "己巳"
    assert after["pillars"]["year"]["ganzhi"] == "庚午"


class TestLateZiRule:
    """23:00 之后的两种换日口径。"""

    def test_same_day_keeps_current_day_pillar(self):
        chart = build_bazi_chart(_payload(1990, 5, 20, 23, 30, options={"late_zi_rule": "same_day"}))
        assert chart["pillars"]["day"]["ganzhi"] == "乙酉"
        assert chart["pillars"]["time"]["ganzhi"] == "戊子"
        assert chart["ruleset"]["late_zi_rule"] == "same_day"

    def test_next_day_moves_day_pillar(self):
        chart = build_bazi_chart(_payload(1990, 5, 20, 23, 30, options={"late_zi_rule": "next_day"}))
        assert chart["pillars"]["day"]["ganzhi"] == "丙戌"
        assert chart["pillars"]["time"]["ganzhi"] == "戊子"
        assert chart["self_check"]["day_pillar_jdn_match"] is True

    def test_before_23_both_rules_identical(self):
        a = build_bazi_chart(_payload(1990, 5, 20, 22, 30, options={"late_zi_rule": "same_day"}))
        b = build_bazi_chart(_payload(1990, 5, 20, 22, 30, options={"late_zi_rule": "next_day"}))
        assert a["pillars"]["day"]["ganzhi"] == b["pillars"]["day"]["ganzhi"] == "乙酉"
        assert a["pillars"]["time"]["ganzhi"] == b["pillars"]["time"]["ganzhi"] == "丁亥"

    def test_early_zi_is_not_rolled_twice(self):
        """00:30 属于当日，两种口径都不得再往后跳一天。"""
        a = build_bazi_chart(_payload(1990, 5, 21, 0, 30, options={"late_zi_rule": "same_day"}))
        b = build_bazi_chart(_payload(1990, 5, 21, 0, 30, options={"late_zi_rule": "next_day"}))
        assert a["pillars"]["day"]["ganzhi"] == b["pillars"]["day"]["ganzhi"] == "丙戌"

    def test_warning_present_for_late_zi(self):
        chart = build_bazi_chart(_payload(1990, 5, 20, 23, 30))
        assert any("夜子时" in w for w in chart["warnings"])


def test_leap_month_lunar_input_converts_to_solar():
    chart = build_bazi_chart({
        "calendar_type": "lunar",
        "birth": {"year": 2020, "month": 4, "day": 1, "hour": 9, "minute": 0, "is_leap_month": True},
        "gender": "male",
        "time_precision": "L0",
    })
    assert chart["normalized_input"]["civil_datetime"].startswith("2020-05-23")
    assert chart["calendar"]["is_leap_month"] is True
    assert any("闰" in w for w in chart["warnings"])


def test_year_boundary_divergence_between_lichun_and_new_year_is_declared():
    """立春与正月初一之间的生日：两套换年口径不同，必须显式提示而非静默。"""
    chart = build_bazi_chart(_payload(1987, 1, 30, 12, 0))
    assert chart["calendar"]["year_ganzhi_by_lichun"] != chart["calendar"]["year_ganzhi_by_lunar_newyear"]
    assert any("口径差异" in w for w in chart["warnings"])


class TestUncertainty:
    def test_l2_produces_candidates_and_marks_unknown(self):
        chart = build_bazi_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20},
            "gender": "female",
            "time_precision": "L2",
            "hour_branch_hint": ["卯", "辰"],
        })
        u = chart["uncertainty"]
        assert u["level"] == "L2"
        assert len(u["candidates"]) == 2
        assert {c["branch"] for c in u["candidates"]} == {"卯", "辰"}
        assert all(c["hour_pillar"] for c in u["candidates"])
        assert chart["pillars"]["time"]["known"] is False
        assert u["affected_conclusions"]

    def test_l3_keeps_three_pillars_and_drops_hour(self):
        chart = build_bazi_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20},
            "gender": "male",
            "time_precision": "L3",
        })
        assert chart["pillars"]["time"]["known"] is False
        assert chart["pillars"]["time"]["ganzhi"] is None
        assert chart["pillars"]["day"]["ganzhi"] == cal.day_ganzhi_via_jdn(__import__("datetime").date(1990, 5, 20))
        assert chart["uncertainty"]["level"] == "L3"
        assert any("23:00" in w for w in chart["warnings"])

    def test_l1_marks_inferred_hour(self):
        chart = build_bazi_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20, "hour": 8, "minute": 0},
            "gender": "male",
            "time_precision": "L1",
        })
        assert chart["pillars"]["time"]["known"] is True
        assert any("推断" in w for w in chart["warnings"])


class TestInputGate:
    """「先追问、再排盘」的代码级门禁。"""

    def test_missing_gender_blocks(self):
        with pytest.raises(ChartInputError) as ei:
            build_bazi_chart({"birth": {"year": 1990, "month": 5, "day": 20, "hour": 14}})
        assert any(p["field"] == "gender" for p in ei.value.problems)

    def test_missing_hour_at_l0_blocks(self):
        with pytest.raises(ChartInputError) as ei:
            build_bazi_chart({"birth": {"year": 1990, "month": 5, "day": 20},
                              "gender": "male", "time_precision": "L0"})
        assert any(p["field"] == "birth.hour" for p in ei.value.problems)

    def test_l2_without_hint_blocks(self):
        with pytest.raises(ChartInputError):
            build_bazi_chart({"birth": {"year": 1990, "month": 5, "day": 20},
                              "gender": "male", "time_precision": "L2"})

    def test_true_solar_time_without_longitude_blocks(self):
        with pytest.raises(ChartInputError) as ei:
            build_bazi_chart(_payload(1990, 5, 20, 14, 30, options={"true_solar_time": True}))
        assert any(p["field"] == "birthplace.longitude" for p in ei.value.problems)

    def test_invalid_late_zi_rule_blocks(self):
        with pytest.raises(ChartInputError) as ei:
            build_bazi_chart(_payload(1990, 5, 20, 14, 30, options={"late_zi_rule": "xxx"}))
        assert any("late_zi_rule" in p["field"] for p in ei.value.problems)

    def test_invalid_lunar_date_blocks_with_hint(self):
        with pytest.raises(ChartInputError) as ei:
            build_bazi_chart({
                "calendar_type": "lunar",
                "birth": {"year": 2021, "month": 4, "day": 1, "hour": 9, "is_leap_month": True},
                "gender": "male",
            })
        assert "闰月" in ei.value.problems[0]["hint"] or "农历" in ei.value.problems[0]["message"]


class TestTrueSolarTime:
    def test_applies_correction_and_records_detail(self):
        chart = build_bazi_chart(_payload(
            1990, 5, 20, 14, 30,
            birthplace={"city": "北京", "longitude": 116.4, "latitude": 39.9},
            options={"true_solar_time": True},
        ))
        st = chart["solar_time"]
        assert st["applied"] is True
        assert st["longitude_correction_minutes"] == pytest.approx(-14.4, abs=1e-6)
        assert chart["ruleset"]["true_solar_time"] is True
        assert st["corrected_datetime"] != "1990-05-20 14:30:00"

    def test_correction_can_flip_hour_branch_at_boundary(self):
        """经度校正在时辰边界附近必须真的能改变结论（否则等于没做）。"""
        # 东经 90°（东八区）经度修正 = (90-120)*4 = -120 分钟
        chart = build_bazi_chart(_payload(
            1990, 5, 20, 3, 30,
            birthplace={"longitude": 90.0, "latitude": 30.0},
            options={"true_solar_time": True},
        ))
        assert chart["pillars"]["time"]["zhi"] == "丑", chart["pillars"]["time"]


class TestProvidedChartVerification:
    """G3：有现成命盘时优先核对，不重算覆盖。"""

    def test_consistent_provided_chart_is_adopted(self):
        chart = build_bazi_chart(_payload(1990, 5, 20, 14, 30, provided_chart={
            "year": "庚午", "month": "辛巳", "day": "乙酉", "time": "癸未",
        }))
        v = chart["verification"]
        assert v["consistent"] is True
        assert v["diffs"] == []
        assert chart["chart_source"] == "user_provided"

    def test_inconsistent_provided_chart_is_not_silently_overwritten(self):
        chart = build_bazi_chart(_payload(1990, 5, 20, 14, 30, provided_chart={
            "year": "己巳", "month": "辛巳", "day": "乙酉", "time": "癸未",
        }))
        v = chart["verification"]
        assert v["consistent"] is False
        assert len(v["diffs"]) == 1
        assert v["diffs"][0]["position"] == "年柱"
        assert v["diffs"][0]["likely_causes"]
        assert chart["chart_source"] == "engine"


def test_normalize_reports_all_problems_at_once():
    """追问要一次问够：多个缺口应合并返回，而不是挤牙膏。"""
    with pytest.raises(ChartInputError) as ei:
        normalize({"birth": {"year": 1990}, "time_precision": "L0"})
    fields = {p["field"] for p in ei.value.problems}
    assert {"birth.month", "birth.day", "gender", "birth.hour"} <= fields
