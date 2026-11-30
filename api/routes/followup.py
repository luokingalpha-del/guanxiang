"""追问端点：POST /api/followup（JSON，不流式）。

**为什么单独一个端点，而不是复用 `/api/reading`**：

- `/api/reading` 每次新建会话（选择式入口没有续聊）。追问是同一张盘的第二句话，
  必须复用同一份 slots 与同一批盘，否则「今年哪几个月最要紧」会被当成一次新解读，
  重排四层、重写一遍盘面。
- 追问**不追加四层契约**（见 `llm_writer._followup_prompt`）：读者问一句
  「那我该怎么办」，不该收到一篇推演。答案固定 2–4 句。
- 不流式：2–4 句大约 3–6 秒，等它一次说完比逐字蹦更省事；
  真慢到要流式，再升级成 SSE 也不影响这个契约。

盘不存库、按 slots 现排：排盘实测 40–70 ms（`_tools/probe_chart_speed.py`），
比重建一份"盘面快照表"更不容易和引擎漂。
"""

from __future__ import annotations

import datetime as _dt
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from api.deps import get_engines, make_writer
from api.store import get_store
from engine.common.errors import EngineUnavailableError, describe
from engine.orchestrator.slots import Slots
from engine.reading.verify import ANCHOR_RE, check_anchors

router = APIRouter(tags=["followup"])
log = logging.getLogger("api.followup")

SLOT_FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
               "birthplace", "calendar_type", "is_leap_month")


class FollowupIn(BaseModel):
    session_id: str = Field(min_length=4, max_length=64)
    question: str = Field(min_length=2, max_length=120,
                          description="一句话追问；超长的属于新解读，不属于追问")


class FollowupOut(BaseModel):
    answer: str
    question: str
    anchor_errors: list[str] = Field(
        default_factory=list,
        description="锚点没对上的个数（只提示，不拦回答）：空表示每个引用都能在盘里找到")


def _context(session, charts: dict) -> dict:
    """与首轮同一份盘、同一份出生信息，只把问题换掉、把 deep 关掉。"""
    return {
        "kind": "bazi",
        "kind_label": "命盘",
        "secondary": [kind for kind in charts if kind != "bazi"],
        "intent": {"domain": session.domain or "overall", "action": "advice",
                   "confidence": 1.0},
        "slots": session.slots.to_dict(),
        "charts": charts,
        "user_text": "",
        "today": _dt.date.today().isoformat(),
        "mode": "chat",
        "deep": False,          # 追问只要 2–4 句：四层契约会让它写满一整篇
    }


@router.post("/followup", response_model=FollowupOut)
def followup(req: FollowupIn) -> FollowupOut:
    store = get_store()
    session = store.load_session(req.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在，请重新起盘")

    slots = Slots(**{k: v for k, v in session.slots.to_dict().items() if k in SLOT_FIELDS})
    if not slots.birth_date or not slots.gender:
        raise HTTPException(status_code=422, detail="这个会话没有可用的出生信息")

    engines = get_engines()
    charts = {kind: engines.build(kind, slots) for kind in ("bazi", "ziwei", "astro")}
    charts["ziwei"] = engines.liunian(charts["ziwei"], _dt.date.today().year)

    ctx = _context(session, charts)
    ctx["user_text"] = req.question

    writer = make_writer()
    try:
        answer = writer.answer(ctx)
    except EngineUnavailableError as exc:
        raise HTTPException(status_code=503, detail=describe(exc)) from exc

    if not answer.strip():
        # 空回答不能当答案发出去：宁可说"这次没答上来"，也不显示一片空白
        raise HTTPException(status_code=502, detail="模型这次没有给出回答，可以再问一次")

    try:
        store.append_message(session.id, "user", req.question,
                             events=[{"type": "followup", "data": {"session": session.id}}])
        store.append_message(session.id, "assistant", answer,
                             events=[{"type": "followup_answer", "data": {}}])
    except Exception:                      # noqa: BLE001 — 落库失败不影响回答
        log.exception("followup persist failed")

    return FollowupOut(answer=answer, question=req.question,
                       anchor_errors=_anchor_problems(answer, charts))


def _anchor_problems(text: str, charts: dict) -> list[str]:
    """把回答了但引用对不上的锚点标出来。

    只提示、不改写：追问只有 2–4 句，重写一次的代价是把整句换掉，
    而用户要的是"你刚才说的那句"——标出来让他自己判断更诚实。
    """
    problems: list[str] = []
    for match in ANCHOR_RE.finditer(text):
        prefix = match.group(1)
        kind = {"八字": "bazi", "紫微": "ziwei", "星盘": "astro",
                "占星": "astro"}.get(prefix)
        chart = charts.get(kind) if kind else None
        if chart is None:
            continue
        for error in check_anchors(match.group(0), chart):
            if error.get("reason") and error["reason"] != "ok":
                problems.append(match.group(0))
    return sorted(set(problems))
