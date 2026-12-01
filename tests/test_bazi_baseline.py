"""八字基准用例：**独立算法校验**（不依赖排盘库的正确答案）。

校验手段：
- 日柱：儒略日 60 甲子纯算术（`engine.common.calendar.day_ganzhi_via_jdn`）
- 时柱：五鼠遁（本文件独立实现，按日干推子时干）
- 月干：五虎遁（本文件独立实现，按年干推寅月干）
- 年柱：1984=甲子 的 60 循环算术（避开立春窗口的用例才断言）
- 大运顺逆：阳男/阴女顺、阴男/阳女逆

这些是真正的「参考实现」对照；`test_bazi_golden.py` 则是回归快照，二者职责不同。
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from engine.bazi.engine import build_bazi_chart
from engine.common import calendar as cal

STEMS = cal.STEMS
BRANCHES = cal.BRANCHES

CASES = [
    # (年, 月, 日, 时, 分, 性别, 备注)
    (1900, 1, 1, 12, 0, "male", "库支持的最早边界"),
    (1925, 2, 19, 7, 0, "female", "乙丑年春节"),
    (1949, 10, 1, 15, 0, "male", "甲子日锚点"),
    (1960, 3, 15, 8, 30, "female", "常规"),
    (1970, 7, 1, 0, 30, "male", "早子时"),
    (1975, 11, 20, 20, 20, "female", "常规"),
    (1980, 12, 31, 23, 45, "male", "夜子时边界"),
    (1984, 2, 2, 12, 0, "female", "甲子年立春前"),
    (1984, 2, 5, 12, 0, "male", "甲子年立春后"),
    (1986, 6, 1, 12, 0, "female", "中国夏令时年份"),
    (1988, 8, 8, 8, 8, "male", "叠数"),
    (1990, 5, 20, 14, 30, "male", "本次开发主用例"),
    (1991, 9, 10, 23, 10, "female", "夜子时"),
    (1995, 2, 14, 6, 0, "male", "情人节"),
    (1999, 12, 31, 23, 30, "female", "跨年夜子时"),
    (2000, 2, 29, 10, 0, "male", "闰日"),
    (2001, 1, 24, 18, 0, "female", "辛巳年春节"),
    (2005, 11, 11, 11, 11, "male", "叠数"),
    (2008, 8, 8, 20, 8, "female", "奥运开幕"),
    (2010, 6, 30, 21, 0, "male", "常规"),
    (2012, 2, 29, 12, 0, "female", "闰日"),
    (2015, 4, 5, 4, 30, "male", "清明"),
    (2018, 2, 16, 13, 0, "female", "戊戌年春节"),
    (2020, 5, 23, 9, 0, "male", "闰四月"),
    (2020, 6, 21, 16, 0, "female", "夏至"),
    (2022, 2, 4, 12, 0, "male", "立春当日"),
    (2023, 8, 8, 3, 0, "female", "立秋"),
    (2024, 2, 4, 17, 0, "male", "甲辰立春"),
    (2025, 2, 3, 22, 10, "female", "立春前夜"),
    (2025, 2, 4, 0, 30, "male", "立春当日凌晨"),
    (2026, 11, 23, 15, 29, "female", "今日"),
    (2030, 12, 25, 22, 0, "male", "常规"),
    (2035, 1, 15, 5, 0, "female", "小寒后"),
]


def _payload(y, mo, d, h, mi, gender):
    return {
        "calendar_type": "solar",
        "birth": {"year": y, "month": mo, "day": d, "hour": h, "minute": mi},
        "gender": gender,
        "time_precision": "L0",
    }


def _wu_shu_dun_hour_gan(day_gan: str, hour_zhi: str) -> str:
    """五鼠遁：甲己还加甲，乙庚丙作初，丙辛从戊起，丁壬庚子居，戊癸壬子。"""
    start = (STEMS.index(day_gan) % 5) * 2 % 10
    return STEMS[(start + BRANCHES.index(hour_zhi)) % 10]


def _wu_hu_dun_month_gan(year_gan: str, month_zhi: str) -> str:
    """五虎遁：甲己之年丙作首…（寅月起算）。"""
    start = ((STEMS.index(year_gan) % 5) * 2 + 2) % 10
    offset = (BRANCHES.index(month_zhi) - BRANCHES.index("寅")) % 12
    return STEMS[(start + offset) % 10]


def _year_ganzhi_arithmetic(year: int, after_lichun: bool) -> str:
    """1984 为甲子年；立春后取当年，立春前取上一年。"""
    y = year if after_lichun else year - 1
    return cal.ganzhi_from_index((y - 1984) % 60)


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]:02d}-{c[2]:02d}T{c[3]:02d}{c[4]:02d}" for c in CASES])
def test_day_pillar_matches_julian_day(case):
    y, mo, d, h, mi, gender, note = case
    chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
    rule = chart["ruleset"]["late_zi_rule"]
    effective = date(y, mo, d)
    if h >= 23 and rule == "next_day":
        effective += timedelta(days=1)
    assert chart["pillars"]["day"]["ganzhi"] == cal.day_ganzhi_via_jdn(effective), note


def test_engine_self_check_passes_for_all_cases():
    for case in CASES:
        y, mo, d, h, mi, gender, note = case
        chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
        assert chart["self_check"]["day_pillar_jdn_match"] is True, (note, chart["self_check"])
        assert chart["self_check"]["day_pillar_from_jdn"] == chart["self_check"]["day_pillar_from_engine"]


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]:02d}-{c[2]:02d}T{c[3]:02d}{c[4]:02d}" for c in CASES])
def test_hour_pillar_matches_wu_shu_dun(case):
    """时干必须由「排盘所用日干」按五鼠遁推出。

    口径：23:00 后进入子时，时干按**次日**日干起子（夜子时与换日派皆如此）。
    """
    y, mo, d, h, mi, gender, note = case
    chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
    hour = chart["pillars"]["time"]
    day = chart["pillars"]["day"]

    base_day = date(y, mo, d) + timedelta(days=1) if h >= 23 else date(y, mo, d)
    base_gan = cal.day_ganzhi_via_jdn(base_day)[0]

    expected = _wu_shu_dun_hour_gan(base_gan, hour["zhi"])
    assert hour["gan"] == expected, (
        note, f"日柱{day['ganzhi']} 时支{hour['zhi']} → 期望 {expected}{hour['zhi']}，实得 {hour['ganzhi']}"
    )


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]:02d}-{c[2]:02d}" for c in CASES])
def test_month_gan_matches_wu_hu_dun(case):
    y, mo, d, h, mi, gender, note = case
    chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
    year = chart["pillars"]["year"]
    month = chart["pillars"]["month"]
    expected = _wu_hu_dun_month_gan(year["gan"], month["zhi"])
    assert month["gan"] == expected, (note, month["ganzhi"], expected)


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]:02d}-{c[2]:02d}" for c in CASES])
def test_year_pillar_matches_cycle_arithmetic_outside_lichun_window(case):
    """避开 2 月 1-10 日的立春窗口后，年柱可纯算术校验。"""
    y, mo, d, h, mi, gender, note = case
    if mo == 2 and 1 <= d <= 10:
        pytest.skip("落在立春窗口内，由 test_bazi_boundary 专项校验")
    chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
    after_lichun = (mo, d) >= (2, 6)
    assert chart["pillars"]["year"]["ganzhi"] == _year_ganzhi_arithmetic(y, after_lichun), note


@pytest.mark.parametrize("case", CASES, ids=[f"{c[0]}-{c[1]:02d}-{c[2]:02d}" for c in CASES])
def test_dayun_direction_follows_yinyang_rule(case):
    y, mo, d, h, mi, gender, note = case
    chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
    year_gan = chart["pillars"]["year"]["gan"]
    yang_year = STEMS.index(year_gan) % 2 == 0
    expected = "顺行" if (yang_year and gender == "male") or ((not yang_year) and gender == "female") else "逆行"
    assert chart["dayun"]["direction"] == expected, (note, chart["dayun"]["direction_basis"])


def test_shishen_and_nayin_present_for_all_cases():
    for case in CASES:
        y, mo, d, h, mi, gender, note = case
        chart = build_bazi_chart(_payload(y, mo, d, h, mi, gender))
        p = chart["pillars"]
        assert p["day"]["shishen_gan"] == "日主"
        for key in ("year", "month", "day", "time"):
            assert p[key]["nayin"], (note, key)
            assert p[key]["hide_gan"], (note, key)
        assert chart["wuxing_balance"]["raw"], note
        assert len(chart["dayun"]["list"]) >= 8, note


def test_dayun_start_offset_is_consistent_with_start_solar():
    """起运偏移与起运公历时间必须自洽（同一份声明不能自相矛盾）。"""
    chart = build_bazi_chart(_payload(1990, 5, 20, 14, 30, "male"))
    off = chart["dayun"]["start_offset"]
    assert off["years"] >= 0 and off["months"] < 12 and off["days"] < 31
    assert chart["dayun"]["start_solar"].startswith(str(1990 + off["years"]))


def test_ruleset_declares_all_required_caliber():
    chart = build_bazi_chart(_payload(1990, 5, 20, 14, 30, "male"))
    rs = chart["ruleset"]
    # `version` → `engine_version` 是口径改名（P2 全仓统一），不是放宽断言：
    # 同时断言旧键已不存在，防止"两个键并存"变成两份真相。
    for key in ("engine", "engine_version", "year_boundary", "month_boundary",
                "late_zi_rule", "true_solar_time", "day_pillar_policy"):
        assert key in rs, key
    assert "version" not in rs
    assert rs["year_boundary"] == "lichun"
    assert rs["month_boundary"] == "solar_term"
    assert "lunar_new_year" not in rs["year_boundary"]
