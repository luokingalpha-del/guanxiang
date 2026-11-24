"""抽牌端点：POST /api/draw 与 GET /api/draw/{seed}（复现）。

`docs/09`/`docs/10` 都把"展示 seed 与 time_factor 且可复现"列为硬性要求：
没有复现能力的抽牌，等于让模型凭感觉选牌，只是换了个地方发生。
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from api.schemas import DrawOut, DrawRequest
from engine.tarot.engine import build_tarot_draw

router = APIRouter(tags=["draw"])

TIME_FACTORS = ("morning", "afternoon", "night")


def _to_out(chart: dict) -> DrawOut:
    draw = chart.get("draw") or {}
    seed = draw.get("seed")
    time_factor = draw.get("time_factor")
    spread = draw.get("spread")
    question = draw.get("question") or ""
    return DrawOut(
        seed=seed, time_factor=time_factor, spread=spread, question=question,
        cards=draw.get("cards") or [],
        reproduce_url=f"/api/draw/{seed}?spread={spread}"
                      f"&time_factor={time_factor}&question={question}",
    )


@router.post("/draw", response_model=DrawOut)
def draw(req: DrawRequest) -> DrawOut:
    payload: dict = {"spread": req.spread, "question": req.question}
    if req.seed is not None:
        payload["seed"] = req.seed
    if req.time_factor:
        payload["time_factor"] = req.time_factor
    return _to_out(build_tarot_draw(payload))


@router.get("/draw/{seed}", response_model=DrawOut)
def reproduce(
    seed: int,
    spread: str = Query(default="three"),
    time_factor: str = Query(default="morning"),
    question: str = Query(default=""),
) -> DrawOut:
    """同 seed + 同 time_factor + 同牌阵 → 同结果。"""
    if time_factor not in TIME_FACTORS:
        time_factor = "morning"
    return _to_out(build_tarot_draw({
        "spread": spread, "question": question or "复现",
        "seed": seed, "time_factor": time_factor,
    }))
