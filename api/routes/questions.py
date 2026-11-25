"""问题卡端点：塔罗入口的"选一个问题"由后端提供。

前端只负责画，不在 TSX 里复制一份文案与牌阵映射——复制就会慢慢走形
（此前编号就是这么分叉的：analysis 用 0 基、meanings 用 1 基）。

响应里同时给三档的标签，前端不用自己写死「单张 / 三张 / 更深一层」。
"""

from __future__ import annotations

from fastapi import APIRouter

from engine.tarot.questions import FOCUS_LABEL, all_cards

router = APIRouter(tags=["tarot"])

# 三档的中文标签：与 engine/tarot/questions.py:TIER_SPREAD 一一对应
TIERS = [
    {"value": "quick", "label": "单张 · 直给", "note": "一张牌，看此刻最紧的那件事"},
    {"value": "standard", "label": "三张 · 过去现在未来", "note": "时间线，看趋势怎么走到现在"},
    {"value": "deep", "label": "更深一层", "note": "按问题自动换牌阵，张数更多"},
]


@router.get("/tarot/questions")
def tarot_questions() -> dict:
    return {
        "cards": all_cards(),
        "tiers": TIERS,
        "focus_order": list(FOCUS_LABEL),
        "focus_label": FOCUS_LABEL,
    }
