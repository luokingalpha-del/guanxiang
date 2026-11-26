"""`大运.list.<n>` 的序号是给人看的，从 1 起算。

真实跑测（docs/27）里模型写「起步运壬午[八字.大运.list.1.干支=壬午]」——
`dayun.list[0]` 确实是壬午，**模型是对的**。但校验器把 `1` 直接当数组下标，
拿 `dayun.list[1]`（癸未）去比，判成「实际为癸未」，于是三份八字报告降级成裸盘面。

这就是最难自查的一类错：不是模型编造，而是校验器自己的坐标错位，
而且错了很久没人发现——因为只有真跑才会有人写下"第 1 步"。
"""

from __future__ import annotations

import pytest

from engine.reading.verify import check_anchors


@pytest.fixture(scope="module")
def bazi_chart(bazi_chart):
    return bazi_chart


def _anchor(chart, step: int, field: str = "干支") -> str:
    return f"[八字.大运.list.{step}.{field}={chart['dayun']['list'][step - 1][field if field == '干支' else 'start_year']}]"


def test_first_step_is_array_index_zero(bazi_chart):
    first = bazi_chart["dayun"]["list"][0]["ganzhi"]
    text = f"- 起步运{first}[八字.大运.list.1.干支={first}]。"
    assert check_anchors(text, bazi_chart) == []


def test_second_step_maps_to_index_one(bazi_chart):
    second = bazi_chart["dayun"]["list"][1]["ganzhi"]
    text = f"- 第二步{second}[八字.大运.list.2.干支={second}]。"
    assert check_anchors(text, bazi_chart) == []


def test_step_zero_is_not_a_thing(bazi_chart):
    first = bazi_chart["dayun"]["list"][0]["ganzhi"]
    errors = check_anchors(f"- [八字.大运.list.0.干支={first}]。", bazi_chart)
    assert [e["reason"] for e in errors] == ["path_not_found"]


def test_shifted_step_is_still_caught(bazi_chart):
    """序号对齐之后，"把第 2 步说成第 1 步"仍然必须拦。"""
    second = bazi_chart["dayun"]["list"][1]["ganzhi"]
    errors = check_anchors(f"- [八字.大运.list.1.干支={second}]。", bazi_chart)
    assert [e["reason"] for e in errors] == ["value_mismatch"]
