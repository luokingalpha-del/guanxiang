"""塔罗抽牌编排层：唯一合法入口。模型不得绕过本入口"选牌"。"""

from __future__ import annotations

from engine.common.errors import ChartInputError, EngineUnavailableError
from engine.common.ruleset import tarot_ruleset
from engine.tarot import reference as tarot_reference
from engine.tarot.analysis import analyze
from engine.tarot.spreads import positions_for

try:  # 脚本不可用时必须显式失败，而不是降级为模型推算
    from engine.tarot.vendor import tarot_draw as draw
    _DRAW_ERROR: str | None = None
except Exception as exc:  # pragma: no cover
    draw = None  # type: ignore[assignment]
    _DRAW_ERROR = f"{type(exc).__name__}: {exc}"


def build_tarot_draw(payload: dict) -> dict:
    """抽牌 + 统计派生。返回结构契约见需求方案 §4.4.2 / §4.4.3。"""
    if draw is None:
        raise EngineUnavailableError("tarot-draw", f"draw.py 加载失败：{_DRAW_ERROR}")

    if not isinstance(payload, dict):
        raise ChartInputError([{"field": "payload", "message": "payload 必须是对象", "hint": None}])

    spread = payload.get("spread")
    if not spread:
        raise ChartInputError([{
            "field": "spread",
            "message": "必须指定牌阵",
            "hint": "可选：" + " / ".join(draw.SPREADS.keys()),
        }])
    if spread not in draw.SPREADS:
        raise ChartInputError([{
            "field": "spread",
            "message": f"未知牌阵：{spread}",
            "hint": "可选：" + " / ".join(draw.SPREADS.keys()),
        }])

    question = payload.get("question") or ""
    if not isinstance(question, str):
        raise ChartInputError([{"field": "question", "message": "question 必须是字符串", "hint": None}])

    seed = payload.get("seed")
    if seed is not None:
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ChartInputError([{
                "field": "seed",
                "message": "seed 必须是整数（用于复现，不要传字符串）",
                "hint": None,
            }])
        if seed < 0:
            raise ChartInputError([{"field": "seed", "message": "seed 必须非负", "hint": None}])

    time_factor = payload.get("time_factor")
    if time_factor is not None and time_factor not in draw.TIME:
        raise ChartInputError([{
            "field": "time_factor",
            "message": f"time_factor 仅支持 {'/'.join(draw.TIME)}",
            "hint": "morning=火/风，afternoon=水/土，night=大阿卡纳",
        }])

    result = draw.draw_cards(spread, question, seed, time_factor)
    analysis = analyze(result)

    return {
        "chart_source": "engine",
        "ruleset": tarot_ruleset(),
        "reproduce": {
            "seed": result["seed"],
            "time_factor": result["time_factor"],
            "spread": result["spread"],
            "question": result["question"],
            "how": "重跑需同时提供 seed + time_factor + spread + question，否则结果不同",
        },
        "draw": result,
        # 位置语义：这一位在问什么、最常见的读偏。牌阵名在上游抽牌表里，
        # 语义在这里补齐（导入时逐字核对，不会与上游走形）。
        "positions": positions_for(spread),
        "analysis": analysis,
        # 原文（界面用）：每张牌一条 PKT 逐字引文 + 出处 + 同向性档位。
        # 与 `draw.cards` 同序（`reference.texts_for` 保证），界面按位合并。
        # 为什么放在引擎结果里而不是让前端或写手自己去查：只给中文读法不给原文，
        # "这张牌的牌义来自原典"就只是一句宣称（docs/62 §7）。
        "texts": tarot_reference.texts_for(result),
        "warnings": [] if payload.get("time_factor") else [
            "未显式指定 time_factor，脚本按**当前时刻**分档（morning/afternoon/night）；"
            "跨时段复现时会得到不同结果，复现请显式传 time_factor。"
        ],
        "guard": "抽牌结果只能来自本引擎；解读层不得自行选牌、换牌或重排位置。",
    }


def available_spreads() -> dict:
    if draw is None:
        raise EngineUnavailableError("tarot-draw", f"draw.py 加载失败：{_DRAW_ERROR}")
    return {k: v[0] for k, v in draw.SPREADS.items()}
