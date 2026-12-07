# -*- coding: utf-8 -*-
"""深度版与主题卡共用同一套"判断"写法（P1-12，docs/74 P1-6）。

钉三件事：
1. 深度版明说与主题卡同一结构（`术语（白话）→ 所以 → 代价`）；
2. 条长上限与卡片一致（每句 ≤35 字），不再单独用 60 字；
3. 正例不出现"你"（说明书写法对深度版同样生效）。
"""
from __future__ import annotations

from pathlib import Path

PROMPT = Path(__file__).resolve().parents[1] / "engine" / "orchestrator" / "prompts" / "depth_brief.md"


def _text() -> str:
    return PROMPT.read_text(encoding="utf-8")


def test_depth_shares_the_card_structure():
    text = _text()
    assert "同一套" in text and "术语（白话）" in text
    assert "每句 ≤35 字" in text


def test_depth_example_does_not_address_the_reader():
    positives = [line for line in _text().splitlines() if line.strip().startswith("✅")]
    assert positives
    assert [line for line in positives if "你" in line] == []


def test_depth_no_longer_uses_the_old_sixty_char_cap():
    assert "≤60 字" not in _text()
