"""历法与天文基础：儒略日、干支、五行、真太阳时。

口径声明（`ruleset` 会原样引用本模块常量）：

- 日柱采用「儒略日连续 60 甲子」口径：`day_index = (JDN + 49) % 60`。
  该常数已用三个公开万年历锚点交叉验证：
  1900-01-01 = 甲戌(10)、1949-10-01 = 甲子(0)、2000-01-01 = 戊午(54)。
  引擎在每次排盘后会用本模块**独立复算**日柱并与 lunar_python 结果比对
  （见 `engine.bazi.engine` 的 `self_check.day_pillar_jdn_match`）。
- 真太阳时 = 平太阳时（经度修正）+ 均时差（Equation of Time）。
  均时差用低精度近似公式，误差约 ±1 分钟；跨时辰边界时须提示。
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

STEM_WUXING = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
    "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水",
}
BRANCH_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}

WUXING = ("木", "火", "土", "金", "水")
WUXING_SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
WUXING_KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}

# 地支六冲
BRANCH_CHONG = {
    "子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅",
    "卯": "酉", "酉": "卯", "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳",
}
# 地支六合
BRANCH_HE = {
    "子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯",
    "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午",
}

# 时辰支 -> 用于排盘的取整小时（取该时辰的前半段，避开 23 点换日歧义）
BRANCH_SAMPLE_HOUR = {
    "子": 0, "丑": 2, "寅": 4, "卯": 6, "辰": 8, "巳": 10,
    "午": 12, "未": 14, "申": 16, "酉": 18, "戌": 20, "亥": 22,
}

JDN_DAY_OFFSET = 49  # day_index = (JDN + 49) % 60

TIME_PRECISION = ("L0", "L1", "L2", "L3")
TIME_PRECISION_DESC = {
    "L0": "分钟级精确",
    "L1": "仅知时辰（推断）",
    "L2": "仅知早/中/晚等模糊区间",
    "L3": "完全不知出生时辰",
}


def julian_day_number(d: date) -> int:
    """公历日期 -> 儒略日数（noon-based，Fliegel-Van Flandern 算法）。"""
    a = (14 - d.month) // 12
    y = d.year + 4800 - a
    m = d.month + 12 * a - 3
    return d.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def day_cycle_index(d: date) -> int:
    """日期 -> 60 甲子序号（0=甲子）。"""
    return (julian_day_number(d) + JDN_DAY_OFFSET) % 60


def ganzhi_from_index(index: int) -> str:
    i = index % 60
    return STEMS[i % 10] + BRANCHES[i % 12]


def cycle_index(ganzhi: str) -> int:
    """干支 -> 60 甲子序号。"""
    gi = STEMS.index(ganzhi[0])
    bi = BRANCHES.index(ganzhi[1])
    if gi % 2 != bi % 2:
        raise ValueError(f"非法干支（阴阳不配）：{ganzhi}")
    for i in range(60):
        if i % 10 == gi and i % 12 == bi:
            return i
    raise ValueError(f"非法干支：{ganzhi}")


def day_ganzhi_via_jdn(d: date) -> str:
    return ganzhi_from_index(day_cycle_index(d))


def wuxing_of_gan(gan: str) -> str:
    return STEM_WUXING[gan]


def wuxing_of_zhi(zhi: str) -> str:
    return BRANCH_WUXING[zhi]


def relation_to_day_master(day_wuxing: str, other_wuxing: str) -> str:
    """他者五行相对日主的关系。返回 same/sheng_me/wo_sheng/wo_ke/ke_me。"""
    if other_wuxing == day_wuxing:
        return "same"
    if WUXING_SHENG.get(other_wuxing) == day_wuxing:
        return "sheng_me"   # 印
    if WUXING_SHENG.get(day_wuxing) == other_wuxing:
        return "wo_sheng"   # 食伤
    if WUXING_KE.get(day_wuxing) == other_wuxing:
        return "wo_ke"      # 财
    if WUXING_KE.get(other_wuxing) == day_wuxing:
        return "ke_me"      # 官杀
    raise ValueError(f"五行关系异常：{day_wuxing} vs {other_wuxing}")


def equation_of_time_minutes(dt: datetime) -> float:
    """均时差（分钟）。低精度近似，误差约 ±1 分钟。"""
    n = dt.timetuple().tm_yday
    b = 2.0 * math.pi * (n - 81) / 364.0
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def to_true_solar_time(dt: datetime, longitude: float, tz_offset_hours: float) -> tuple[datetime, dict]:
    """平太阳时 + 均时差修正。

    dt 为**当地钟表时间**（不含时区信息，由 tz_offset_hours 描述其时区偏移）。
    """
    lon_minutes = (longitude - tz_offset_hours * 15.0) * 4.0
    eot = equation_of_time_minutes(dt)
    total = lon_minutes + eot
    corrected = dt + timedelta(minutes=total)
    detail = {
        "applied": True,
        "longitude": longitude,
        "tz_offset_hours": tz_offset_hours,
        "longitude_correction_minutes": round(lon_minutes, 3),
        "equation_of_time_minutes": round(eot, 3),
        "total_correction_minutes": round(total, 3),
        "corrected_datetime": corrected.strftime("%Y-%m-%d %H:%M:%S"),
        "accuracy_note": "均时差为低精度近似（±1 分钟），跨时辰边界时结论可能翻转",
    }
    return corrected, detail
