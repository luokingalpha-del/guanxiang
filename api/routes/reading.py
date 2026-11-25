"""选择式解读端点：POST /api/reading → `text/event-stream`。

三条入口（`mode`）：`chart` 要生辰、`zodiac` 只要月日、`tarot` 只要一个问题。
**没有问答**：不会出现 `reply/ask/chips` 事件，前端也就不需要输入框接话。

删掉对话状态机之后，持久化改由这里负责（原先在 `routes/chat.py`）：
一次解读落成「一句来由 + 一段结果」，导出报告才有内容可拼。
"""

from __future__ import annotations

import datetime as _dt
import json
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from api.deps import get_engines, make_writer
from api.schemas import ReadingIn
from api.store import get_store
from engine.orchestrator import events as ev
from engine.orchestrator.oneshot import (MODES_SUPPORTED, ReadingRequest, question_text,
                                         reading)
from engine.common.errors import ChartInputError, describe
from engine.orchestrator.slots import Slots, city_coords
from engine.zodiac import knowledge as zodiac

router = APIRouter(tags=["reading"])
log = logging.getLogger("api.reading")

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}
SLOT_FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
               "birthplace", "calendar_type")


@router.post("/reading")
def create_reading(req: ReadingIn) -> StreamingResponse:
    if req.mode not in MODES_SUPPORTED:
        raise HTTPException(status_code=422, detail=f"不支持的入口：{req.mode}")

    if req.mode == "chart":
        if not req.slots.get("birth_date") or not req.slots.get("gender"):
            raise HTTPException(status_code=422,
                                detail="排三盘需要出生日期与性别；缺了不猜")
        # 出生地在开流之前就要确认：西方本命盘没有经纬度就没有上升点与宫位，
        # 只能算八字紫微——那不是用户点「三盘合参」时想要的东西。
        # 拦住之后由 api/main.py 的处理器转成契约（code=place_unknown, field=birthplace），
        # 用户拿到的是一句话+一个 hint，而不是流里那句假「可以重试」。
        place = city_coords(req.slots.get("birthplace"))
        if place is None:
            city = (req.slots.get("birthplace") or "").strip()
            raise ChartInputError([{
                "field": "birthplace",
                "message": (f"出生地「{city}」查不到可用坐标（经纬度）" if city
                            else "三盘合参需要出生地：西方本命盘要靠经纬度定上升与宫位"),
                "hint": "换一个城市名试试" if city else "填出生城市，或选只看太阳星座",
            }])
    if req.mode == "zodiac":
        if not req.zodiac_sign:
            month, day = _month_day(req.slots.get("birth_date"))
            req.zodiac_sign = zodiac.sign_of(month, day) if month else None
        if not zodiac.facts(req.zodiac_sign or ""):
            raise HTTPException(status_code=422, detail="星座没认出来，请直接选一个")
    if req.mode == "tarot" and not (req.question or "").strip():
        raise HTTPException(status_code=422, detail="抽牌前先写下一个具体问题")

    store = get_store()
    # 每次都新建会话：选择式入口没有"续聊"，复用 id 会让历史互相覆盖
    session = store.create_session()
    store.save_session(session)

    request = ReadingRequest(mode=req.mode, slots=req.slots,
                             zodiac_sign=req.zodiac_sign, focus=req.focus,
                             question=req.question, spread=req.spread,
                             tier=req.tier)

    def stream():
        collected: list[ev.Event] = []
        charts: dict = {}
        text = ""
        plan: dict = {}
        try:
            for event in reading(request, writer=make_writer(), engines=get_engines(),
                                 today=_dt.date.today(), charts_out=charts):
                collected.append(event)
                if event.type == ev.DONE:
                    plan = event.data.get("plan") or {}
                if event.type == ev.DELTA:
                    text += event.data.get("text", "")
                yield event.sse()
        except Exception as exc:      # noqa: BLE001 — 流已开始，只能发事件
            log.exception("reading failed")
            yield ("event: error\ndata: "
                   + json.dumps(describe(exc), ensure_ascii=False)
                   + "\n\n")
        finally:
            _persist(store, session, req, collected, text, plan, charts)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={**SSE_HEADERS, "X-Session-Id": session.id})


def _persist(store, session, req: ReadingIn, collected: list[ev.Event], text: str,
             plan: dict, charts: dict) -> None:
    """落库。失败不影响已经发给用户的内容，只记日志。"""
    try:
        session.state = ev.S5
        session.slots = Slots(**{k: v for k, v in req.slots.items() if k in SLOT_FIELDS})
        session.charts = charts or {}
        session.domain = req.focus
        session.plan = plan or None
        store.save_session(session)
        store.append_message(session.id, "user", question_text(
            ReadingRequest(mode=req.mode, slots=req.slots, zodiac_sign=req.zodiac_sign,
                           focus=req.focus, question=req.question)),
            events=[{"type": "choice", "data": {"mode": req.mode, "focus": req.focus}}])
        store.append_message(session.id, "assistant", text,
                             events=[e.to_dict() for e in collected
                                     if e.type in (ev.CHART, ev.SUGGEST, ev.REPLY)])
    except Exception:                 # noqa: BLE001
        log.exception("persist failed for session %s", session.id)


def _month_day(raw) -> tuple[int, int]:
    try:
        parsed = _dt.date.fromisoformat(str(raw or "")[:10])
        return parsed.month, parsed.day
    except ValueError:
        return 0, 0
