"""盘面端点：POST /api/chart。

返回完整盘面 JSON（前端渲染用）。问答事件里的 `chart` 只带摘要，
因为把整张盘塞进每一次 SSE 既浪费带宽，也容易让前端误以为那是"解读数据"。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.deps import get_engines
from api.schemas import ChartOut, ChartRequest
from api.viewmodel import view_for
from engine.common.errors import ChartInputError
from engine.orchestrator.slots import Slots
from engine.orchestrator.summary import SUMMARY

router = APIRouter(tags=["chart"])

FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
          "birthplace", "calendar_type")


@router.post("/chart", response_model=list[ChartOut])
def build_charts(req: ChartRequest) -> list[ChartOut]:
    slots = Slots(**{k: v for k, v in req.slots.items() if k in FIELDS})
    if not slots.birth_date or not slots.gender:
        raise HTTPException(status_code=422,
                            detail="缺出生日期或性别；排盘不做猜测")
    out: list[ChartOut] = []
    for kind in req.kinds:
        try:
            chart = get_engines().build(kind, slots)
        except ChartInputError as exc:
            # 出生地查不到坐标属于「输入不足」，不是引擎故障：422 + 一句能照着做的话。
            # 消息里同时保留「坐标」与「经纬度」两个词——前者是代码口径，后者是用户语言。
            raise HTTPException(status_code=422, detail=_detail_of(exc)) from exc
        out.append(ChartOut(kind=kind, summary=SUMMARY[kind](chart), chart=chart,
                            view=view_for(kind, chart)))
    return out


def _detail_of(exc: ChartInputError) -> str:
    parts = []
    for problem in exc.problems:
        text = problem.get("message", "")
        hint = problem.get("hint")
        parts.append(f"{text}（{hint}）" if hint else text)
    return "；".join(parts) or str(exc)
