# -*- coding: utf-8 -*-
"""方向问题判据（方案 R 第二步）：卡片必须答本方向的问题。

两条：
- `focus:no_question`：标题对不上任何一条必答问题（通用卡）；
- `cross_repeat`：同一句断语出现在 ≥2 个方向（同质化探针）。
"""
from __future__ import annotations

from engine.orchestrator.cards import Card, check_card
from engine.reading.directions import cross_repeat, match_question


def test_question_matching_finds_the_right_id():
    assert match_question("位置从哪来：伤官格的手艺与规矩对撞", "career") == "C1"
    assert match_question("谁在评价、按什么评价：官禄空宫", "career") == "C2"


def test_unrelated_title_matches_nothing():
    assert match_question("夫妻宫太阳化禄：明处确认", "career") is None
    assert match_question("", "career") is None


def test_card_with_generic_title_is_flagged():
    card = Card(title="你是一个有分寸的人", observe="x")
    kinds = {f["kind"] for f in check_card(card, {}, focus="career")}
    assert "focus:no_question" in kinds


def test_card_answering_a_question_is_not_flagged():
    card = Card(title="位置从哪来：官禄空宫，靠机会推", observe="x")
    kinds = {f["kind"] for f in check_card(card, {}, focus="career")}
    assert "focus:no_question" not in kinds


def test_cross_repeat_detects_the_same_claim_in_two_directions():
    hits = cross_repeat({
        "career": ["伤官格：先改方案，再谈执行"],
        "love": ["伤官格：先改方案，再谈执行"],
        "money": ["正财在月令：收入走固定入口"],
    })
    assert len(hits) == 1
    head, tail, focuses = hits[0]
    assert head == "伤官格" and "先改方案" in tail
    assert set(focuses) == {"career", "love"}
