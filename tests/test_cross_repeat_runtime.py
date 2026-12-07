# -*- coding: utf-8 -*-
"""跨方向重复接入产线（方案 R 收尾）。

钉两件事：
1. `_cross_repeat_findings` 只在"别的方向已经出现过同一句"时报；
2. 报的是 advisory，且带上出现过的方向名——读者看到的是"又是这句"，不是"写错了"。
"""
from __future__ import annotations

from engine.orchestrator.answer import _cross_repeat_findings


def test_reports_a_claim_seen_in_another_direction():
    findings = _cross_repeat_findings(
        ["伤官格：先改方案，再谈执行"],
        {"love": ["伤官格：先改方案，再谈执行"]},
        "career",
    )
    assert len(findings) == 1
    assert findings[0]["kind"] == "focus:cross_repeat"
    assert findings[0]["severity"] == "advisory"
    assert "love" in findings[0]["reason"]


def test_same_direction_history_is_not_a_cross_repeat():
    findings = _cross_repeat_findings(
        ["伤官格：先改方案，再谈执行"],
        {"career": ["伤官格：先改方案，再谈执行"]},
        "career",
    )
    assert findings == []


def test_history_only_duplicates_are_not_reported_again():
    """历史里两个别的方向重复过，不该在第三次解读里再报一遍（P5-128 实测）。"""
    findings = _cross_repeat_findings(
        ["怎么吸收：先搭骨架"],
        {"career": ["钱从哪进：靠关系"], "money": ["钱从哪进：按月"]},
        "academic",
    )
    assert findings == []


def test_no_history_means_no_check():
    assert _cross_repeat_findings(["x：y"], {}, "career") == []
    assert _cross_repeat_findings([], {"love": ["a：b"]}, "career") == []
