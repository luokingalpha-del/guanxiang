# -*- coding: utf-8 -*-
"""方向证据补充（方案 R）：学业/成长缺原典时补「通行说法」。

钉三件事：
1. 补充条目必须 `verbatim=False`、`source` 写明不是原典（读者侧不展示）；
2. 只在原典匹配 < 3 条时补，最多补到 4 条；
3. 每条都带 `counter`（什么情况下不成立）。
"""
from __future__ import annotations

from engine.knowledge.direction_evidence import DIRECTION_EVIDENCE, evidence_for
from engine.reading.judgment_cards import cards_from


def test_each_direction_has_six_entries_with_counter():
    for focus in ("career", "money", "academic", "study"):
        items = evidence_for(focus)
        assert len(items) == 6, focus
        assert all(item.get("counter") for item in items), focus
        assert all(item.get("fields") for item in items), focus


def test_supplement_is_marked_as_non_canonical():
    charts = {"bazi": {"knowledge": []}}
    cards = cards_from(charts, primary="bazi", focus="academic")
    assert cards, "学业方向应该补出证据"
    first = cards[0]
    assert first["verbatim"] is False
    assert first["quote"] == ""
    assert "通行说法" in first["source"]
    assert first["counter"]


def test_no_supplement_for_directions_with_enough_material():
    """整体方向不补：它的材料本来就够。"""
    charts = {"bazi": {"knowledge": []}}
    assert cards_from(charts, primary="bazi", focus="overall") == []


def test_supplement_caps_at_four():
    charts = {"bazi": {"knowledge": []}}
    assert len(cards_from(charts, primary="bazi", focus="study")) == 4


def test_table_ids_are_unique():
    ids = [item["id"] for items in DIRECTION_EVIDENCE.values() for item in items]
    assert len(ids) == len(set(ids))
