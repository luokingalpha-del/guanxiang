# -*- coding: utf-8 -*-
"""两遍生成：第一遍卡片、第二遍洞察（P5-117，用户选两次生成）。

钉两件事：
1. `LLMWriter.insight()` 会把**已写好的卡片标题**放进提示词——不回喂，模型就没法避开；
2. 提示词里明确要求「术语不能与任何一张卡相同」。
"""
from __future__ import annotations

from engine.orchestrator.llm_writer import LLMWriter


class _Provider:
    name = "stub"

    def __init__(self) -> None:
        self.messages: list = []
        self.temperature = None

    def stream(self, messages, *, temperature=0.0, max_tokens=0, meta=None):
        self.messages = list(messages)
        self.temperature = temperature
        yield "官杀两透："
        yield "外来的要求先被接成对自己的要求。"


def _ctx() -> dict:
    return {"charts": {"bazi": {"pillars": {}}}, "user_text": "关系", "focus": "love"}


def test_insight_feeds_card_titles_back():
    provider = _Provider()
    text = LLMWriter(provider).insight(_ctx(), ["夫妻宫太阳化禄：明处得利", "日支七杀：靠近先设防"])
    assert text.startswith("官杀两透")
    system = provider.messages[0].content
    assert "夫妻宫太阳化禄：明处得利" in system
    assert "日支七杀：靠近先设防" in system
    assert "不能与" in system and "术语" in system


def test_insight_is_one_sentence_without_markers():
    provider = _Provider()
    text = LLMWriter(provider).insight(_ctx(), [])
    assert "<<<" not in text and ">>>" not in text


def test_repeated_terms_are_detected_for_the_rewrite():
    """洞察句提到某张卡的术语 → 命中；换一套词 → 不命中（P1-1）。"""
    from engine.orchestrator.cards import repeated_card_terms

    titles = ["夫妻宫太阳化禄：明处得利"]
    assert repeated_card_terms("太阳：关系须先公开确认", titles) == ["夫妻宫太阳化禄"]
    assert repeated_card_terms("官杀两透：外来的要求先被接成自己的", titles) == []


def test_avoid_terms_are_written_into_the_prompt():
    provider = _Provider()
    LLMWriter(provider).insight(_ctx(), ["夫妻宫太阳化禄：明处得利"], avoid=["夫妻宫太阳化禄"])
    system = provider.messages[0].content
    assert "必须换掉" in system and "夫妻宫太阳化禄" in system
