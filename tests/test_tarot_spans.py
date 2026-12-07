# -*- coding: utf-8 -*-
"""塔罗档位与支撑片段的一致性（`docs/72` 的落地检查）。

为什么要有这一族：P5-71 之前，档位只是 `english_support` 一个词，谁也说不清
"凭什么算部分支持"。P5-72 起每张牌必须带 `support_span`——引文里逐字连续的一段；
指不出来就不许标 partial/strong。**没有片段的档位等于印象分**，这条测试就是堵它。
"""
from __future__ import annotations

import pytest

from engine.tarot import meanings
from engine.tarot import reference


def test_every_card_is_consistent():
    problems = reference.span_problems()
    assert problems == [], "支撑片段与档位不一致：\n" + "\n".join(problems)


def test_strong_and_partial_have_a_span_inside_the_quote():
    """正向：标了支持就必须能指出是哪一句；反向由 `span_problems` 覆盖。"""
    for card in meanings.MEANINGS:
        entry = reference._quotes_index().get(card) or {}
        if entry.get("alignment") != "aligned":
            continue
        if entry.get("english_support") not in ("strong", "partial"):
            continue
        span = reference.support_span(card)
        assert span, card
        assert span in (entry.get("quote") or ""), card


def test_weak_cards_never_carry_a_span():
    """weak 是"原句说的是另一回事"，给它配片段就是自相矛盾。"""
    for card in meanings.MEANINGS:
        entry = reference._quotes_index().get(card) or {}
        if entry.get("english_support") == "weak":
            assert reference.support_span(card) == "", card


@pytest.mark.parametrize("card", ["教皇", "星星", "宝剑皇后", "宝剑Ace", "宝剑九"])
def test_divergent_cards_are_rebuttals_not_supports(card):
    entry = reference._quotes_index().get(card) or {}
    assert entry.get("english_support") == "weak", card
    assert entry.get("support_kind") == "反证", card


def test_adapted_cards_are_marked_self_authored():
    count = 0
    for card in meanings.MEANINGS:
        entry = reference._quotes_index().get(card) or {}
        if entry.get("alignment") == "adapted":
            assert entry.get("support_kind") == "自撰", card
            assert reference.support_span(card) == "", card
            count += 1
    assert count == 19, count


def test_adapted_support_is_not_overwritten_by_the_tier_pass():
    """P5-72 落盘时踩过的坑：按档位回写 `english_support`，把 9 张 adapted 的
    `partial` 一并压成 `weak`，`provenance()` 的 why 文案跟着变成"原句说的是另一回事"。

    非 aligned 牌的 `english_support` 是**校对记录**，不是档位；档位由 alignment 决定。
    这条把 9 / 10 的分布钉住，改它就必须先改这一行。
    """
    counts = {"partial": 0, "weak": 0}
    for card in meanings.MEANINGS:
        entry = reference._quotes_index().get(card) or {}
        if entry.get("alignment") != "adapted":
            continue
        counts[entry.get("english_support")] += 1
    assert counts == {"partial": 9, "weak": 10}, counts
