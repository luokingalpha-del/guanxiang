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
import time as _time
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from api.deps import get_engines, make_writer
from api.schemas import ReadingIn
from api.store import get_store
from engine.orchestrator import events as ev
from engine.orchestrator.oneshot import (MODES_SUPPORTED, ReadingRequest, question_text,
                                         reading)
from engine.orchestrator.publication_document import published_cards_from_plan
from engine.reading.feedback import avoid_themes, deeper_themes
from engine.common.errors import ChartInputError, describe
from engine.orchestrator.slots import Slots, city_coords
from engine.knowledge.match_record import EvaluationScope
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
# 判据卡的 `quote` 取自 `sources[].quote`（逐字原文，见 `judgment_cards.card_of`）。
# 重放要能重算出同一张卡，所以这三个键必须跟着落库；`url/revision/retrieved_at/collation`
# 不进来——它们是体积的大头（实测完整 sources 是这一份的 5 倍），重放不需要。
EVIDENCE_SOURCE_FIELDS = ("book", "paragraph", "quote")


@router.post("/reading")
def create_reading(req: ReadingIn) -> StreamingResponse:
    if req.mode not in MODES_SUPPORTED:
        raise HTTPException(status_code=422, detail=f"不支持的入口：{req.mode}")

    # 诊断用：浏览器**原样发来**的 slots。规范化之后缺字段会被填成 null，
    # 光看落库的 slots 分不清"用户没填"和"前端没提交"（用户实测就卡在这一步）。
    log.info("reading request mode=%s focus=%s tier=%s client=%s raw_slots=%s",
             req.mode, req.focus, req.tier, req.client, req.slots)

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
    # 跨方向重复检测（方案 R 收尾）：把同一个 client 最近几次的卡标题按方向收好，
    # 交给引擎比对。只取最近 6 次，太多会把"上个月看过"也算进来。
    recent_titles: dict[str, list[str]] = {}
    for item in history[:6]:
        cards = published_cards_from_plan(item.get("plan"))
        titles = [card.get("title") for card in cards.values()
                  if card.get("title")]
        if titles:
            recent_titles.setdefault(item.get("focus") or "overall", []).extend(titles)
    request = ReadingRequest(mode=req.mode, slots=req.slots,
                             zodiac_sign=req.zodiac_sign, focus=req.focus,
                             question=question, spread=spread,
                             gua=req.gua or {},
                             tier=req.tier,
                             systems=tuple(req.systems) if req.systems else None,
                             avoid=tuple(avoid_themes(history)),
                             deeper=tuple(deeper_themes(history)),
                             recent_titles=recent_titles)

    scope = EvaluationScope(session.id, uuid.uuid4().hex)

    def stream():
        collected: list[ev.Event] = []
        charts: dict = {}
        plan: dict = {}
        first_at: float | None = None
        persisted = False
        started = _time.monotonic()
        try:
            for event in reading(request, writer=make_writer(), engines=get_engines(),
                                 today=_dt.date.today(), charts_out=charts, scope=scope):
                if first_at is None:
                    first_at = _time.monotonic()
                    # 关键诊断：请求到第一帧隔了多久、第一帧是什么。
                    # 用户报"一直在起盘"时，看这一行就知道是没进生成器、还是卡在模型。
                    log.info("reading first event %s after %.3fs (session=%s, mode=%s)",
                             event.type, first_at - started, session.id, req.mode)
                collected.append(event)
                if event.type == ev.DONE:
                    plan = event.data.get("plan") or {}
                    # 先落库再发正式 DONE：发表文档失败时不能假装成功。
                    persisted = _persist(store, session, req, question, spread,
                                         collected, plan, charts)
                    if not persisted:
                        yield ("event: error\ndata: " + json.dumps(
                            {"message": "发表文档保存失败，本次结果未保存"},
                            ensure_ascii=False) + "\n\n")
                        return
                    publication = plan.get("publication") or {}
                    event.data["plan"] = {
                        "mode": plan.get("mode"), "focus": plan.get("focus"),
                        "tier": plan.get("tier"), "charts": plan.get("charts") or [],
                        "available": bool(publication.get("available")),
                        "published": int((publication.get("counts") or {}).get("published") or 0),
                        "unpublished": int((publication.get("counts") or {}).get("unpublished") or 0),
                        "card_diagnostics": plan.get("card_diagnostics") or {},
                    }
                yield event.sse()
        except Exception as exc:      # noqa: BLE001 — 流已开始，只能发事件
            log.exception("reading failed (session=%s, mode=%s, slots=%s)",
                          session.id, req.mode, req.slots)
            yield ("event: error\ndata: "
                   + json.dumps(describe(exc), ensure_ascii=False)
                   + "\n\n")
        finally:
            log.info("reading finished session=%s in %.2fs, events=%d, charts=%s",
                     session.id, _time.monotonic() - started, len(collected),
                     sorted(charts))
            if not persisted:
                _persist(store, session, req, question, spread, collected, plan, charts)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={**SSE_HEADERS, "X-Session-Id": session.id})


def _final_text(events: list[ev.Event]) -> str:
    """把事件流折成**读者实际看到的终稿**：`delta` 追加，`corrected` 整段覆盖。

    为什么必须这么折（docs/78 H1）：`answer._close_segment` 重写一段后发的是
    `ev.corrected(seg, fixed)`，前端 `ReadingView`（`case "corrected"`）拿它**替换整段**；
    而落库早先只累加 `delta`，于是终稿进了 SSE、没进库——
    直播页看到重写后的稿子，刷新后的报告页却是重写前的旧稿（星座/塔罗都实测到）。

    为什么按 `ev.SEGMENTS` 的顺序拼、而不是按到达顺序：
    `answer.stream_answer` 用同一顺序拼出 `joined` 交给整篇级判据（`seg=form`），
    报告页的正文必须与"自检量的那一份"逐字同源；三段式的实际到达顺序本来也是这个顺序
    （结论被暂扣到依据段收齐后才判，`corrected(verdict)` 因此可能排在依据段的 delta 之后）。

    段名不在 `ev.SEGMENTS` 里的文本事件**不落库、只记一条 warning**：
    `ev.delta` / `ev.corrected` 的构造器已经挡掉了未知段名，走到这里说明有人绕过了契约；
    静默吞掉会让报告少一段，所以至少要在日志里留一句。空段不拼（与 `joined` 一致）。
    """
    segments: dict[str, str] = {}
    for event in events:
        if event.type not in (ev.DELTA, ev.CORRECTED):
            continue
        data = event.data if isinstance(event.data, dict) else {}
        seg = str(data.get("seg") or "")
        chunk = data.get("text") or ""
        if seg not in ev.SEGMENTS:
            log.warning("落库忽略未知段名的文本事件 type=%s seg=%r text=%d 字",
                        event.type, seg, len(str(chunk)))
            continue
        if event.type == ev.CORRECTED:
            # 替换语义：重写后的这一段就是终稿，旧的 delta 全部作废
            segments[seg] = str(chunk)
        else:
            segments[seg] = segments.get(seg, "") + str(chunk)
    # 落库前删掉内部 id（`citation:zd.*`）：逐段判据要靠它们报"内部语言"，
    # 所以不在落笔时删；读者看的报告页与导出的正文才需要干净（P1-7 附）。
    from engine.orchestrator.cards import (finalize_text, strip_inline_anchors,
                                           strip_internal_ids)

    return finalize_text("\n".join(
        strip_inline_anchors(strip_internal_ids(segments[seg]))
        for seg in ev.SEGMENTS if segments.get(seg)))


def _persist(store, session, req: ReadingIn, question: str, spread: str,
             collected: list[ev.Event],
             plan: dict, charts: dict) -> bool:
    """落库。失败不影响已经发给用户的内容，只记日志。

    `question`/`spread` 是**解析后**的值（问题卡文案、按档位选出的牌阵），
    不是请求里那两个字段：用卡片时 req.question 可能为空，落空会让历史记录
    和导出的报告只剩时间与牌面。

    正文由 `_final_text(collected)` 现算，不另外维护一份累加变量：
    单份真相就是这条事件流，报告页（`api/routes/report.py` → `api/report.py`）
    读的 `messages.text` 因此与直播页看到的是同一份终稿。
    """
    text = _final_text(collected)
    # 生成失败不该被存成"空的正常解读"（P1-4 修）：模型连接中断时只有 chart 事件，
    # 正文与卡片都没有。以前照样写一条空 assistant 消息，读者刷新后看到空白页，
    # 分不清"没写"和"生成失败"。现在标 SX，并且不写 assistant 消息——
    # 报告页对缺失的答复本来就有"（这条还没答——会话中断了）"的兜底。
    cards_doc = (plan or {}).get("cards_doc") or {}
    has_cards = bool(isinstance(cards_doc, dict) and cards_doc.get("cards"))
    failed = not text.strip() and not has_cards
    try:
        session.state = ev.SX if failed else ev.S5
        session.slots = Slots(**{k: v for k, v in req.slots.items() if k in SLOT_FIELDS})
        session.charts = charts or {}
        session.domain = req.focus
        session.plan = plan or None
        store.save_session(session)
        store.append_message(session.id, "user", question_text(
            ReadingRequest(mode=req.mode, slots=req.slots, zodiac_sign=req.zodiac_sign,
                           focus=req.focus, question=question)),
            events=[{"type": "choice", "data": {"mode": req.mode, "focus": req.focus}}])
        if failed:
            log.warning("reading produced nothing (session=%s, mode=%s, events=%d)",
                        session.id, req.mode, len(collected))
            return True
        store.append_message(session.id, "assistant", text,
                             events=[_stored_event(e, charts) for e in collected
                                     if e.type in STORED_EVENT_TYPES or _is_form_event(e)])
        return True
    except Exception:                 # noqa: BLE001
        log.exception("persist failed for session %s", session.id)
        return False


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

    为什么只存这几个键：`card_of` 读 `text/book/paragraph`，以及 `sources[].quote`
    （判据卡的"原文"就是它）。完整 evidence 还带 `sources[].url/revision/retrieved_at`，
    实测是这一份的 5 倍左右；而**会话的 charts 列本来就存着完整盘面**（含原样 evidence），
    落库事件再存一份只是把同一个事实写两遍——所以只留判据卡真正读的那几格。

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
            sources = evidence.get("sources")
            if isinstance(sources, list):
                item["evidence"]["sources"] = [
                    {key: src[key] for key in EVIDENCE_SOURCE_FIELDS if key in src}
                    for src in sources if isinstance(src, dict)]
    return out


def _month_day(raw) -> tuple[int, int]:
    try:
        parsed = _dt.date.fromisoformat(str(raw or "")[:10])
        return parsed.month, parsed.day
    except ValueError:
        return 0, 0
