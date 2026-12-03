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
from engine.reading.feedback import avoid_themes, deeper_themes
from engine.common.errors import ChartInputError, describe
from engine.orchestrator.slots import Slots, city_coords
from engine.tarot.questions import get_card, spread_for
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

# 落库时要保留的事件类型。
# `segment(seg=form)` 单独列进来（P5-60）：整篇级判据**没有正文 delta**，
# 它一辈子只出现这一次；以前按 CHART/SUGGEST/REPLY 过滤，它随流发完即弃，
# 于是会话里从来没有过这份结论，报告页也就取不到（`api/report.py` 只读得到 messages）。
STORED_EVENT_TYPES = (ev.CHART, ev.SUGGEST, ev.REPLY)
# 判据重放要从 knowledge 条里反查原文（`judgment_cards.card_of` 只读这三个键）。
EVIDENCE_FIELDS = ("text", "book", "paragraph")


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
    if req.mode == "gua":
        # 起卦参数一律原样交给引擎校验：这里只拦"根本没给"和"没说要问什么"。
        # 问什么是硬要求——没有它，任何卦都会滑向"通用运势"，
        # 而那正是板块规范里第一条禁止项。
        if not req.gua:
            raise HTTPException(status_code=422,
                                detail="起卦需要 method 与对应输入（时间/数字/摇卦记录）")
        if not (req.question or "").strip():
            raise HTTPException(status_code=422,
                                detail="起卦要先说清问什么：一卦只回答一件事")
    if req.mode == "zodiac":
        # 月/日两个来源都要试：用户可能直接选了星座（zodiac_sign）而不给生日。
        # 只有给得出日期时才算交界日提示，给不出就不猜。
        month, day = _month_day(req.slots.get("birth_date"))
        if not req.zodiac_sign:
            req.zodiac_sign = zodiac.sign_of(month, day) if month else None
        if not zodiac.facts(req.zodiac_sign or "", month or None, day or None):
            raise HTTPException(status_code=422, detail="星座没认出来，请直接选一个")

    # 塔罗：问题与牌阵都在服务端定，前端不给牌阵。
    # 牌阵由「档位 + 问题卡」唯一决定（engine/tarot/questions.py:spread_for）；
    # 让前端或模型决定，同一张卡两次抽牌就会抽到不同张数。
    question = (req.question or "").strip()
    spread = "three"
    if req.mode == "tarot":
        card = get_card(req.card_id)
        if req.card_id and card is None:
            raise HTTPException(status_code=422,
                                detail=f"问题卡不存在：{req.card_id}，请重新选一张")
        if card is not None:
            question = card.text + (f"（补充：{question}）" if question else "")
        if not question:
            raise HTTPException(status_code=422, detail="先选一张问题卡，或写下一个具体问题")
        spread = spread_for(req.tier, card)

    store = get_store()
    # 每次都新建会话：选择式入口没有"续聊"，复用 id 会让历史互相覆盖。
    # `client` 只用于把同一个人的多次解读串起来（反馈回路），不是账号（docs/32）。
    session = store.create_session(client=req.client)
    store.save_session(session)

    # 校准（docs/47）：把上一轮「不太像 / 想深入」的主题名带进这次生成。
    # 读的是**同一个 client 的历史**（浏览器本地匿名 id），没历史就两个空元组；
    # 空的时候提示词里不出现任何反馈块，等价于"没有个性化"。
    history = store.client_history(req.client) if req.client else []
    request = ReadingRequest(mode=req.mode, slots=req.slots,
                             zodiac_sign=req.zodiac_sign, focus=req.focus,
                             question=question, spread=spread,
                             gua=req.gua or {},
                             tier=req.tier,
                             avoid=tuple(avoid_themes(history)),
                             deeper=tuple(deeper_themes(history)))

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
            _persist(store, session, req, question, spread, collected, text, plan, charts)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={**SSE_HEADERS, "X-Session-Id": session.id})


def _persist(store, session, req: ReadingIn, question: str, spread: str,
             collected: list[ev.Event], text: str,
             plan: dict, charts: dict) -> None:
    """落库。失败不影响已经发给用户的内容，只记日志。

    `question`/`spread` 是**解析后**的值（问题卡文案、按档位选出的牌阵），
    不是请求里那两个字段：用卡片时 req.question 可能为空，落空会让历史记录
    和导出的报告只剩时间与牌面。
    """
    try:
        session.state = ev.S5
        session.slots = Slots(**{k: v for k, v in req.slots.items() if k in SLOT_FIELDS})
        session.charts = charts or {}
        session.domain = req.focus
        session.plan = plan or None
        store.save_session(session)
        store.append_message(session.id, "user", question_text(
            ReadingRequest(mode=req.mode, slots=req.slots, zodiac_sign=req.zodiac_sign,
                           focus=req.focus, question=question)),
            events=[{"type": "choice", "data": {"mode": req.mode, "focus": req.focus}}])
        store.append_message(session.id, "assistant", text,
                             events=[_stored_event(e, charts) for e in collected
                                     if e.type in STORED_EVENT_TYPES or _is_form_event(e)])
    except Exception:                 # noqa: BLE001
        log.exception("persist failed for session %s", session.id)


def _is_form_event(event: ev.Event) -> bool:
    """整篇级自检（`seg=form`）那条 segment 事件。"""
    return event.type == ev.SEGMENT and (event.data or {}).get("seg") == ev.SEG_FORM


def _stored_event(event: ev.Event, charts: dict) -> dict:
    """一条要落库的事件：形状仍是 `{type, data}`，与 SSE 帧逐字段同源。

    只加字段、不改既有字段语义：`chart` 事件额外带一份判据重放所需的
    知识条 `evidence`（见 `_chart_event_data`），其余事件原样落库。
    """
    data = event.data
    if event.type == ev.CHART and isinstance(data, dict):
        data = _chart_event_data(data, (charts or {}).get(data.get("kind")))
    return {"type": event.type, "data": data}


def _chart_event_data(data: dict, chart: dict | None) -> dict:
    """`chart` 事件落库时补齐知识条的 `evidence`（判据重放的唯一缺口）。

    为什么需要：事件里的 `knowledge` 是**展示形状**（`schema.card_view` 的 7 个字段），
    没有 `evidence.text`；而离线重放要 `judgment_cards.card_of` 从 id 反查原文。
    少了它，每条判据都会被重算成 `judgment:unknown_id`（P5-56 实测 c1/c2 各 3 条），
    复核就只能重新起服务采样——那正是本批要消掉的成本。

    为什么只存 `text/book/paragraph` 三个键：`card_of` 只读这三个；完整 evidence
    还带 `sources[].url/revision/quote`，本轮两份真样本实测是这一份的 5.0–5.7 倍，
    而**会话的 charts 列本来就存着完整盘面**（含原样 evidence），落库事件再存一份
    只是把同一个事实写两遍。

    `sihua` 不在这里补：事件里已经有一份展示形状的列表（禄/权/科/忌各一行），
    重放侧按 `{item["kind"]: item["star"]}` 解码即可**无损**还原引擎的 dict
    （`tests/test_p560_*` 逐键对账）。多存一份 dict 等于同一个事实两份真相。

    返回新对象，不原地改事件：这条事件已经发给了浏览器，落库不该回头改它的内容。
    """
    payload = data.get("payload")
    knowledge = payload.get("knowledge") if isinstance(payload, dict) else None
    if not isinstance(knowledge, list) or not knowledge or not isinstance(chart, dict):
        return data
    by_id = {item.get("id"): item for item in chart.get("knowledge") or []
             if isinstance(item, dict) and item.get("id")}
    out = json.loads(json.dumps(data, ensure_ascii=False))
    for item in out["payload"]["knowledge"]:
        source = by_id.get(item.get("id")) or {}
        evidence = source.get("evidence")
        if isinstance(evidence, dict):
            item["evidence"] = {key: evidence[key] for key in EVIDENCE_FIELDS
                                if key in evidence}
    return out


def _month_day(raw) -> tuple[int, int]:
    try:
        parsed = _dt.date.fromisoformat(str(raw or "")[:10])
        return parsed.month, parsed.day
    except ValueError:
        return 0, 0
