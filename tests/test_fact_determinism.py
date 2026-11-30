"""事实层确定性：同一输入，同一输出，逐字节。

为什么这条必须是测试而不是"我们觉得它是确定性的"（用户 2026-11-26 第一、七点）
------------------------------------------------------------------------
整个产品的前提是"计算与解读分离"：盘面由确定性 Python 引擎算，模型只负责解读。
如果引擎自己都不确定，那句"盘是准确的、只是解读在变"就是假话。

三种不确定性都要挡住：
1. 时间依赖（`datetime.now()` / `date.today()` 悄悄进盘）——紫微流年就属于这类，
   所以 `build_ziwei_chart` 不附流年，只有 `attach_liunian(chart, date)` 才附。
2. 集合/字典顺序（`set` 迭代、无序遍历宫位）。
3. 浮点格式化抖动。

塔罗按设计是随机的，但必须"给种子就复现"——否则用户复盘时无法还原那一卦。
"""

from __future__ import annotations

import json

import pytest

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.tarot.engine import build_tarot_draw
from engine.ziwei.engine import build_ziwei_chart

BIRTH = {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30}
PAYLOAD = {"calendar_type": "solar", "birth": BIRTH,
           "gender": "male", "time_precision": "L0"}
PLACE = {"name": "北京", "latitude": 39.9, "longitude": 116.41, "tz": "Asia/Shanghai"}


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@pytest.mark.parametrize("builder,payload", [
    (build_bazi_chart, PAYLOAD),
    (build_ziwei_chart, PAYLOAD),
    (build_astro_chart, {**PAYLOAD, "birthplace": PLACE}),
])
def test_three_builds_are_byte_identical(builder, payload):
    runs = [_dump(builder(payload)) for _ in range(3)]
    assert len(set(runs)) == 1, "同一输入三次建盘结果不一致"


def test_ziwei_chart_does_not_carry_a_date_dependent_liunian():
    """流年必须由调用方显式附加，否则同一个盘明天打开就是另一个盘。"""
    chart = build_ziwei_chart(PAYLOAD)
    assert not chart.get("liunian")


def test_tarot_reproduces_with_the_same_seed():
    a = build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 20261126})
    b = build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 20261126})
    assert _dump(a) == _dump(b)


def test_tarot_without_seed_actually_varies():
    """不给种子就该随机——如果两次一样，说明种子逻辑写死了，抽牌是假的。"""
    draws = {_dump(build_tarot_draw({"spread": "three", "question": "要不要换工作"}))
             for _ in range(5)}
    assert len(draws) > 1


def test_astro_reports_its_utc_anchor():
    """时区必须能反推：盘里要写着用的哪个偏移，否则历史夏令时无从核对。"""
    chart = build_astro_chart({**PAYLOAD, "birthplace": PLACE})
    assert chart["input"]["tz_offset_minutes"] == 540      # 1990-05-20 中国夏令时
    assert chart["input"]["utc"].startswith("1990-05-20 05:30")
