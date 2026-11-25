"""盘面端点：POST /api/chart。

返回完整盘面 JSON（前端渲染用）。问答事件里的 `chart` 只带摘要，
因为把整张盘塞进每一次 SSE 既浪费带宽，也容易让前端误以为那是"解读数据"。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.deps import get_engines
from api.schemas import ChartOut, ChartRequest
from api.viewmodel import view_for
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
        # 不在这里 try/except：ChartInputError 由 api/main.py 的处理器统一转成
        # 契约形状（code/field/retryable/message/hint）。早先这里自己拼 detail 字符串，
        # 于是 /api/chart 与 /api/reading 对同一件事有两种说法。
        chart = get_engines().build(kind, slots)
        out.append(ChartOut(kind=kind, summary=SUMMARY[kind](chart), chart=chart,
                            view=view_for(kind, chart)))
    return out
