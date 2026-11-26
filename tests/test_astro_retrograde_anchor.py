"""占星锚点：`逆行` 必须可引。

真实跑测（docs/27）里，模型写了**完全正确**的一句
「土星、天王星、海王星、冥王星四颗逆行[占星.行星.土星.逆行=true]…」，
盘里也真的有 `retrograde` 字段，但白名单里没有这个别名，
于是整份占星报告被判 `path_not_found` → 降级。

这类误报的成因不是"模型编造"，而是"数据有、白名单没有"：
校验器必须把引擎已经算出来的字段都开出来，否则越是知识到位的模型越容易被拦。
"""

from __future__ import annotations

import pytest

from engine.reading.verify import check_anchors


@pytest.fixture(scope="module")
def astro_chart(astro_chart):
    return astro_chart


def test_retrograde_anchor_resolves_for_true(astro_chart):
    retro = [p["name"] for p in astro_chart["planets"] if p.get("retrograde")]
    if not retro:
        pytest.skip("这张盘没有逆行行星，构造不出 true 的用例")
    text = f"逆行：{retro[0]}[占星.行星.{retro[0]}.逆行=true]。"
    assert check_anchors(text, astro_chart) == []


def test_retrograde_anchor_resolves_for_false(astro_chart):
    direct = [p["name"] for p in astro_chart["planets"] if p.get("retrograde") is False]
    assert direct, "测试盘里应当有顺行行星"
    text = f"顺行：{direct[0]}[占星.行星.{direct[0]}.逆行=false]。"
    assert check_anchors(text, astro_chart) == []


def test_wrong_retrograde_value_is_caught(astro_chart):
    """开白名单不等于放弃校验：值写反仍然必须拦。"""
    direct = [p["name"] for p in astro_chart["planets"] if p.get("retrograde") is False]
    text = f"逆行：{direct[0]}[占星.行星.{direct[0]}.逆行=true]。"
    errors = check_anchors(text, astro_chart)
    assert len(errors) == 1
    assert errors[0]["reason"] == "value_mismatch"


def test_lunar_nodes_are_retrograde(astro_chart):
    """交点恒逆行——盘里既然这么存，就必须能引（模型也确实这么写过）。"""
    nodes = astro_chart.get("nodes") or []
    if not nodes:
        pytest.skip("这张盘没有交点")
    node = nodes[0]["name"]
    text = f"交点：[占星.行星.{node}.逆行=true]。"
    assert check_anchors(text, astro_chart) == []
