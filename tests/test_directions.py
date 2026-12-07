# -*- coding: utf-8 -*-
"""方向问题清单（方案 R）的基本约束。

钉三件事：
1. 六个方向各 5–6 条，ID 唯一；
2. 每条都绑了可答字段（没有字段的问题就是新套话）；
3. 性格不再进方向材料——这是"六个方向同一个味"的根。
"""
from __future__ import annotations

from engine.reading import directions
from engine.reading.focus import FOCUS_TOPICS


def test_every_direction_has_five_or_six_questions():
    for focus in ("overall", "career", "love", "money", "academic", "study"):
        items = directions.questions_for(focus)
        assert 5 <= len(items) <= 6, focus
        assert all(item["fields"].strip() for item in items), focus
        assert all(item["question"].strip() for item in items), focus


def test_question_ids_are_unique():
    ids = [item["id"] for items in directions.DIRECTIONS.values() for item in items]
    assert len(ids) == len(set(ids))


def test_brief_mentions_each_question_and_one_anti_pattern():
    brief = directions.brief_for("career")
    assert "C1" in brief and "C6" in brief
    assert "不许这么答" in brief


def test_unknown_direction_gets_nothing():
    assert directions.questions_for("nope") == []
    assert directions.brief_for("") == ""


def test_personality_is_not_a_directional_material():
    for focus in ("career", "love", "money", "academic", "study"):
        assert "性格" not in (FOCUS_TOPICS[focus] or ()), focus
