"""历法层测试：日柱独立 oracle、真太阳时。

这里的日柱校验**不依赖排盘库**：用儒略日数纯算术推算 60 甲子，
与 lunar_python 的结果交叉比对。两套独立实现一致才算通过。
"""

from __future__ import annotations

from datetime import date, datetime

import pytest
from lunar_python import Solar

from engine.common import calendar as cal


ANCHORS = [
    (date(1900, 1, 1), "甲戌"),
    (date(1949, 10, 1), "甲子"),
    (date(2000, 1, 1), "戊午"),
    (date(2024, 1, 1), "甲子"),
]


@pytest.mark.parametrize("d,expected", ANCHORS)
def test_published_anchors(d: date, expected: str):
    """公开万年历锚点：日柱必须与文献一致。"""
    assert cal.day_ganzhi_via_jdn(d) == expected


@pytest.mark.parametrize("d,expected", ANCHORS)
def test_anchor_matches_lunar_python(d: date, expected: str):
    got = Solar.fromYmd(d.year, d.month, d.day).getLunar().getDayInGanZhi()
    assert got == expected


def test_jdn_offset_is_constant_across_century():
    """1900-2100 采样：JDN 偏移必须恒定（60 甲子连续性）。"""
    offsets = set()
    for year in range(1900, 2101, 7):
        for month, day in ((1, 5), (3, 17), (7, 29), (11, 11)):
            d = date(year, month, day)
            gz = Solar.fromYmd(year, month, day).getLunar().getDayInGanZhi()
            offsets.add((cal.cycle_index(gz) - cal.julian_day_number(d)) % 60)
    assert offsets == {cal.JDN_DAY_OFFSET}, f"偏移不唯一：{sorted(offsets)}"


def test_two_independent_implementations_agree():
    """40 个跨世纪日期：纯算术 vs 排盘库，日柱必须完全一致。"""
    mismatches = []
    for year in range(1905, 2101, 5):
        for month, day in ((2, 28), (6, 15), (12, 3)):
            d = date(year, month, day)
            mine = cal.day_ganzhi_via_jdn(d)
            lib = Solar.fromYmd(year, month, day).getLunar().getDayInGanZhi()
            if mine != lib:
                mismatches.append((d.isoformat(), mine, lib))
    assert not mismatches, f"日柱不一致：{mismatches}"


def test_cycle_index_roundtrip():
    for i in range(60):
        gz = cal.ganzhi_from_index(i)
        assert cal.cycle_index(gz) == i


def test_cycle_index_rejects_invalid_ganzhi():
    with pytest.raises(ValueError):
        cal.cycle_index("甲丑")  # 阳干配阴支，非法


def test_true_solar_time_longitude_correction():
    """北京 116.4°E 在东八区：经度修正应为 (116.4-120)*4 = -14.4 分钟。"""
    dt = datetime(1990, 5, 20, 14, 30)
    corrected, detail = cal.to_true_solar_time(dt, 116.4, 8.0)
    assert detail["longitude_correction_minutes"] == pytest.approx(-14.4, abs=1e-6)
    assert detail["total_correction_minutes"] == pytest.approx(
        -14.4 + detail["equation_of_time_minutes"], abs=1e-6
    )
    delta_min = (corrected - dt).total_seconds() / 60
    # detail 中的数值保留 3 位小数，故容差取 1e-3 分钟
    assert delta_min == pytest.approx(detail["total_correction_minutes"], abs=1e-3)


def test_equation_of_time_within_physical_range():
    """均时差全年应在 -17 ~ +17 分钟之间。"""
    for month in range(1, 13):
        eot = cal.equation_of_time_minutes(datetime(2024, month, 15, 12, 0))
        assert -17.5 <= eot <= 17.5, f"{month} 月均时差异常：{eot}"


def test_wuxing_relations_are_closed():
    """五行生克关系必须对五日主全覆盖，不允许漏项。"""
    for day_wx in cal.WUXING:
        rels = {cal.relation_to_day_master(day_wx, other) for other in cal.WUXING}
        assert rels == {"same", "sheng_me", "wo_sheng", "wo_ke", "ke_me"}
