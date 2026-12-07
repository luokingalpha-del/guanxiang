# -*- coding: utf-8 -*-
"""`docs/71-覆盖矩阵.md` 是生成的：文档必须与生成器重算的结果逐字节一致。

为什么要这条测试：矩阵是排期依据，手改一个格子就会让"先做哪条线"悄悄失真。
与 `test_ruleset_cards.py` 的幂等测试同一个理由——产物可复现，比对才有意义。
"""
from __future__ import annotations

import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "_tools"))

import coverage_matrix  # noqa: E402


def _generated() -> str:
    lines, payload = coverage_matrix.render()
    assert payload, "矩阵载荷不该是空的"
    return "\n".join(lines) + "\n"


def test_doc_is_byte_identical_to_the_generator():
    path = os.path.join(ROOT, "docs", "71-覆盖矩阵.md")
    actual = io.open(path, encoding="utf-8", newline="").read()
    assert actual == _generated(), (
        "docs/71 与生成器不一致：跑 `python _tools/coverage_matrix.py` 重生成，别手改")


def test_every_cell_is_one_of_the_known_tiers():
    _, payload = coverage_matrix.render()
    known = set(coverage_matrix.RANK)
    for key, value in payload.items():
        tier = value[0]
        assert tier in known, (key, tier)
        size = value[1]
        assert isinstance(size, int) and size >= 0, (key, size)


def test_astro_only_reaches_the_locator_tier():
    """星盘（P5-81 起，P5-83 补到 18 条）全部挂 Tetrabiblos 键、同向性全判「弱支持」。

    所以它有内容的格子只能是「有落点」——不许是「多源互证」（单版本，没有第二来源），
    也不许是「通行说法」（它确实挂了逐字引文）。学业/健康仍必须是「无」：
    这两格没有条目，别为了整齐去填。
    """
    _, payload = coverage_matrix.render()
    for column in coverage_matrix.COLUMNS:
        tier = payload[f"星盘|{column}"][0]
        if column in ("学业", "健康"):
            assert tier == "无", (column, tier)
        else:
            assert tier == "有落点", (column, tier)


def test_zodiac_never_claims_a_locator():
    """星座没有底本：它有内容的格子只能是「通行说法」或「无」。"""
    _, payload = coverage_matrix.render()
    for column in coverage_matrix.COLUMNS:
        assert payload[f"星座|{column}"][0] in ("通行说法", "无"), column
