"""回归快照：冻结「派生结论」的当前取值，防止后续改动悄悄漂移。

注意分工：
- 正确性由 `test_bazi_baseline.py`（儒略日/五鼠遁/五虎遁 独立算法）与
  `test_bazi_boundary.py`（立春分钟级、子时口径、闰月）保证。
- 本文件只做**回归**：五行加权、日主强弱评分、格局、喜用神、大运起运这些
  「规则层」输出没有外部标准答案，但绝不允许无意识地改变。

若确实要改规则，必须先改这里并写清原因（口径版本号一起升）。
"""

from __future__ import annotations

import pytest

from engine.bazi.engine import build_bazi_chart

GOLDEN = {
    "A": {
        "input": (1990, 5, 20, 14, 30, "male"),
        "pillars": {"year": "庚午", "month": "辛巳", "day": "乙酉", "time": "癸未"},
        "shishen_gan": {"year": "正官", "month": "七杀", "day": "日主", "time": "偏印"},
        "nayin": {"year": "路旁土", "month": "白蜡金", "day": "泉中水", "time": "杨柳木"},
        "wuxing_weighted": {"木": 1.25, "火": 3.0, "土": 1.875, "金": 3.75, "水": 1.0},
        "strength": ("身弱", -4.1),
        "pattern": "伤官格",
        "yongshen": (["水", "木"], ["金", "土", "火"]),
        "dayun_direction": "顺行",
        "dayun_first3": ["壬午", "癸未", "甲申"],
        "start_offset": {"years": 5, "months": 6, "days": 20, "hours": 0},
        "start_solar": "1995-12-10 14:30:00",
        "liunian_2026": "丙午",
        "extra": {"taiyuan": "壬申", "minggong": "辛巳", "shengong": "己丑"},
        "xunkong": {"year": "戌亥", "month": "申酉", "day": "午未", "time": "申酉"},
    },
    "B": {
        "input": (1987, 1, 30, 12, 0, "female"),
        "pillars": {"year": "丙寅", "month": "辛丑", "day": "己卯", "time": "庚午"},
        "shishen_gan": {"year": "正印", "month": "食神", "day": "日主", "time": "伤官"},
        "nayin": {"year": "炉中火", "month": "壁上土", "day": "城头土", "time": "路旁土"},
        "wuxing_weighted": {"木": 2.0, "火": 2.5, "土": 3.25, "金": 2.375, "水": 0.75},
        "strength": ("身强", 3.35),
        "pattern": "月令比肩格",
        "yongshen": (["金", "水", "木"], ["土", "火"]),
        "dayun_direction": "逆行",
        "dayun_first3": ["庚子", "己亥", "戊戌"],
        "start_offset": {"years": 8, "months": 1, "days": 0, "hours": 0},
        "start_solar": "1995-02-28 12:00:00",
        "liunian_2026": "丙午",
        "extra": {"taiyuan": "壬辰", "minggong": "戊戌", "shengong": "丙申"},
        "xunkong": {"year": "戌亥", "month": "辰巳", "day": "申酉", "time": "戌亥"},
    },
    "C": {
        "input": (2020, 5, 23, 9, 0, "male"),
        "pillars": {"year": "庚子", "month": "辛巳", "day": "丙寅", "time": "癸巳"},
        "shishen_gan": {"year": "偏财", "month": "正财", "day": "日主", "time": "正官"},
        "nayin": {"year": "壁上土", "month": "白蜡金", "day": "炉中火", "time": "长流水"},
        "wuxing_weighted": {"木": 1.0, "火": 4.0, "土": 0.875, "金": 3.25, "水": 2.0},
        "strength": ("中和", 2.15),
        "pattern": "建禄格",
        "yongshen": (["土", "金"], []),
        "dayun_direction": "顺行",
        "dayun_first3": ["壬午", "癸未", "甲申"],
        "start_offset": {"years": 4, "months": 4, "days": 10, "hours": 0},
        "start_solar": "2024-10-03 09:00:00",
        "liunian_2026": "丙午",
        "extra": {"taiyuan": "壬申", "minggong": "癸未", "shengong": "丁亥"},
        "xunkong": {"year": "辰巳", "month": "申酉", "day": "戌亥", "time": "午未"},
    },
}


def _chart(g):
    y, mo, d, h, mi, gender = g["input"]
    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": y, "month": mo, "day": d, "hour": h, "minute": mi},
        "gender": gender,
        "time_precision": "L0",
        "query_year": 2026,
    })


@pytest.mark.parametrize("key", list(GOLDEN))
def test_golden_pillars_and_shishen(key):
    g, chart = GOLDEN[key], _chart(GOLDEN[key])
    for k in ("year", "month", "day", "time"):
        assert chart["pillars"][k]["ganzhi"] == g["pillars"][k]
        assert chart["pillars"][k]["shishen_gan"] == g["shishen_gan"][k]
        assert chart["pillars"][k]["nayin"] == g["nayin"][k]
        assert chart["pillars"][k]["xunkong"] == g["xunkong"][k]


@pytest.mark.parametrize("key", list(GOLDEN))
def test_golden_wuxing_and_strength(key):
    g, chart = GOLDEN[key], _chart(GOLDEN[key])
    assert chart["wuxing_balance"]["weighted"] == g["wuxing_weighted"]
    verdict, score = g["strength"]
    assert chart["day_master_strength"]["verdict"] == verdict
    assert chart["day_master_strength"]["score"] == pytest.approx(score, abs=1e-6)
    assert chart["day_master_strength"]["disputed"] is True, "强弱评分必须自曝非唯一解"


@pytest.mark.parametrize("key", list(GOLDEN))
def test_golden_pattern_and_yongshen(key):
    g, chart = GOLDEN[key], _chart(GOLDEN[key])
    assert chart["pattern"]["selected"] == g["pattern"]
    assert chart["pattern"]["disputed"] is True
    fav, unfav = g["yongshen"]
    assert chart["yongshen"]["favorable"] == fav
    assert chart["yongshen"]["unfavorable"] == unfav
    assert chart["yongshen"]["disputed"] is True


@pytest.mark.parametrize("key", list(GOLDEN))
def test_golden_dayun(key):
    g, chart = GOLDEN[key], _chart(GOLDEN[key])
    assert chart["dayun"]["direction"] == g["dayun_direction"]
    assert [d["ganzhi"] for d in chart["dayun"]["list"][:3]] == g["dayun_first3"]
    assert chart["dayun"]["start_offset"] == g["start_offset"]
    assert chart["dayun"]["start_solar"] == g["start_solar"]
    assert chart["dayun"]["start_basis"] is not None, "起运必须给出节气依据"


@pytest.mark.parametrize("key", list(GOLDEN))
def test_golden_liunian_and_extra(key):
    g, chart = GOLDEN[key], _chart(GOLDEN[key])
    assert chart["liunian"]["ganzhi"] == g["liunian_2026"]
    for k, v in g["extra"].items():
        assert chart["extra"][k] == v


def test_pattern_does_not_mislabel_lu_as_bi_jian():
    """己日丑月不是禄地，不得标建禄格；丙日巳月是禄地，必须是建禄格。"""
    b = _chart(GOLDEN["B"])
    c = _chart(GOLDEN["C"])
    assert b["pattern"]["selected"] != "建禄格"
    assert c["pattern"]["selected"] == "建禄格"
