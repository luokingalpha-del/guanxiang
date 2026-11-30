"""合盘解读：POST /api/synastry/reading（SSE）。

为什么不复用 /api/reading：那里是"先有槽位、再排盘、再解读"的单人入口，
合盘在请求进来时就能算出结果，状态机是多余的一层；混进去只会多出一条 if 旁路。

为什么**重算**而不是让前端把结果发回来：合盘的全部价值在"这份结果是谁算的"。
信任客户端传来的盘面，等于让模型在别人编的数据上写解读。重算是确定性的
（不读时钟、无随机），代价只有几十毫秒（docs/36）。
"""

from __future__ import annotations

import datetime as _dt
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from api.deps import make_writer
from api.routes.reading import SSE_HEADERS
from api.routes.synastry import _payload
from api.schemas import SynastryIn
from engine.common.errors import describe
from engine.orchestrator import events as ev
from engine.orchestrator.synastry_reading import FOCUS_TEXT, reading_synastry
from engine.synastry import build_synastry

log = logging.getLogger(__name__)

router = APIRouter(tags=["synastry"])


@router.post("/synastry/reading")
def synastry_reading(req: SynastryIn) -> StreamingResponse:
    if req.focus not in FOCUS_TEXT:
        raise HTTPException(status_code=422, detail=f"没有这个解读侧重：{req.focus}")
    payload_a = _payload(req.a, "甲方")
    payload_b = _payload(req.b, "乙方")
    labels = req.labels or ["甲方", "乙方"]
    if len(labels) != 2:
        raise HTTPException(status_code=422, detail="labels 必须是两个标签")

    # 先算完再开流：算不出来（缺出生地之类）应该是一个正常的 JSON 错误，
    # 而不是流里那句假"可以重试"——重试永远不可能成功，缺的是数据。
    result = build_synastry(payload_a, payload_b, labels=(labels[0], labels[1]))

    def stream():
        try:
            for event in reading_synastry(result, writer=make_writer(),
                                          today=_dt.date.today(), focus=req.focus):
                yield event.sse()
        except Exception as exc:      # noqa: BLE001 — 流已开始，只能发事件
            log.exception("synastry reading failed")
            yield ev.error(**describe(exc)).sse()

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers=dict(SSE_HEADERS))
