"""会话端点：新建 / 拉全量 / 删除。

无账户体系：id 由前端 localStorage 持有。`GET` 返回全量消息，用于刷新恢复。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.schemas import MessageOut, SessionCreate, SessionDetail, SessionOut
from api.store import get_store

router = APIRouter(tags=["session"])


def _to_out(session) -> SessionOut:
    return SessionOut(id=session.id, state=session.state,
                      slots=session.slots.to_dict(),
                      charts=sorted(session.charts), domain=session.domain)


@router.post("/session", response_model=SessionOut)
def create_session(payload: SessionCreate | None = None) -> SessionOut:
    store = get_store()
    session = store.create_session(client=(payload.client if payload else None))
    store.save_session(session)
    return _to_out(session)


@router.get("/session/{session_id}", response_model=SessionDetail)
def get_session(session_id: str) -> SessionDetail:
    store = get_store()
    session = store.load_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    out = _to_out(session)
    return SessionDetail(**out.model_dump(),
                         messages=[MessageOut(**m) for m in store.messages(session_id)])


@router.delete("/session/{session_id}")
def delete_session(session_id: str) -> dict:
    if not get_store().delete_session(session_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"deleted": session_id}
