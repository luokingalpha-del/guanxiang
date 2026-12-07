# -*- coding: utf-8 -*-
"""内联锚点清理（P1-9）：正文里的 `[星座.太阳.星座=天蝎]` 必须去掉。

依据：评分表里 11/50 样本含方括号锚点，全部集中在塔罗/星座；
「可核对性」打 1–2 分的 8 条里，有 7 条就是这些——读者读到的是半句代码。
"""
from __future__ import annotations

from engine.orchestrator.cards import strip_inline_anchors


def test_anchor_is_removed_and_sentence_stays_readable():
    text = "更容易先收着信息[星座.太阳.星座=天蝎] 再给立场。"
    cleaned = strip_inline_anchors(text)
    assert "[" not in cleaned and "星座." not in cleaned
    assert cleaned.startswith("更容易先收着信息")
    assert "再给立场" in cleaned


def test_plain_text_is_untouched():
    assert strip_inline_anchors("普通一句话，没有锚点。") == "普通一句话，没有锚点。"


def test_empty_brackets_are_cleaned_up():
    cleaned = strip_inline_anchors("关系里更容易先动手查证（）再决定。")
    assert "（）" not in cleaned
