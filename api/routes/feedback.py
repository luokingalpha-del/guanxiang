"""反馈端点：`POST /api/feedback`（记一条）+ `GET /api/carryover`（下次先看哪块）。

这是产品里**唯一**允许"因人而异"的地方，所以口径写得比别处更死（docs/32）：

- 反馈只影响**议题顺序**（下次默认选中哪一块），不影响盘面、不影响已生成的正文、
  不影响凶信号的轻重。排序函数 `engine/reading/feedback.py::rank_focus` 只读计数，
  连 chart 都拿不到。
- 没有账户体系：`client` 是浏览器本地生成的匿名 id，换设备/清缓存即断。
  不假装它是用户账号。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from api.schemas import CLIENT_PATTERN, CarryoverOut, FeedbackIn, FeedbackOut
from api.store import FEEDBACK_VERDICTS, get_store
from engine.reading.feedback import carryover
from engine.orchestrator.publication_document import published_cards_from_plan

router = APIRouter(tags=["feedback"])


@router.post("/feedback", response_model=FeedbackOut)
def create_feedback(payload: FeedbackIn) -> FeedbackOut:
    store = get_store()
    session = store.load_session(payload.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    if payload.verdict not in FEEDBACK_VERDICTS:
        raise HTTPException(status_code=422, detail=f"未知的反馈取值：{payload.verdict}")

    if payload.target == "card":
        # 主题卡序号按发表文档校验：未发表/不存在的原序号不能收反馈。
        plan = session.plan or {}
        publication = plan.get("publication")
        contract = str(plan.get("contract") or "")
        if publication is not None or contract == "term_v1":
            published = published_cards_from_plan(plan)
            if payload.item_index not in published:
                raise HTTPException(status_code=422, detail="这张卡没有发表，不能反馈")
        else:
            # 真正无发表文档的旧会话：共享筛选规则，unpublished 视为未发表。
            published = published_cards_from_plan(plan)
            raw_cards = (plan.get("cards_doc") or {}).get("cards") or []
            if payload.item_index not in published:
                if 0 <= payload.item_index < len(raw_cards):
                    raise HTTPException(status_code=422,
                                        detail="这张卡没有发表，不能反馈")
                raise HTTPException(
                    status_code=422,
                    detail=f"这次解读只有 {len(raw_cards)} 张卡，没有第 {payload.item_index + 1} 张")
    else:
        advice = (session.plan or {}).get("suggestion_items") or []
        if payload.item_index >= len(advice):
            raise HTTPException(
                status_code=422,
                detail=f"这次解读只有 {len(advice)} 条建议，没有第 {payload.item_index + 1} 条")

    row = store.save_feedback(payload.session_id, payload.item_index, payload.verdict,
                              client=payload.client, note=(payload.note or None),
                              target=payload.target)
    return FeedbackOut(session_id=payload.session_id, item_index=payload.item_index,
                       verdict=row.get("verdict", payload.verdict),
                       note=row.get("note"), updated_at=row.get("updated_at"))


@router.get("/carryover", response_model=CarryoverOut)
def get_carryover(client: str = Query(pattern=CLIENT_PATTERN),
                  limit: int = Query(default=20, ge=1, le=50)) -> CarryoverOut:
    history = get_store().client_history(client, limit=limit)
    return CarryoverOut(**carryover(history))


@router.get("/session/{session_id}/feedback")
def get_feedback(session_id: str) -> dict:
    """某个会话已有的标记，供报告页恢复按钮状态。

    刻意不并进报告负载：报告是「事实 + 正文」，标记是用户自己的动作记录。
    混在一起会让"盘面与正文不受反馈影响"这条不变量在数据层就不成立。
    """
    store = get_store()
    if store.load_session(session_id) is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    marks = store.feedback(session_id)
    return {"session_id": session_id,
            "marks": {str(index): mark for index, mark in marks.items()}}
