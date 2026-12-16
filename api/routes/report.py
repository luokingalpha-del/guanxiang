"""报告端点：GET /api/session/{id}/report?format=md|json。

`md` 下载（前端「导出」按钮），`json` 给前端按四段自行排版。
两版来自同一份结构化结果（`api.report.build_report_sections`），不存在"两种口径"。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse

from api.report import build_report_sections, render_markdown
from api.store import get_store
from engine.orchestrator.summary import SUMMARY

router = APIRouter(tags=["report"])


@router.get("/session/{session_id}/report")
def report(session_id: str, format: str = Query(default="md", pattern="^(md|json)$")):
    store = get_store()
    session = store.load_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    summaries = {}
    for kind, chart in (session.charts or {}).items():
        builder = SUMMARY.get(kind)
        if builder:
            summaries[kind] = builder(chart)

    messages = store.messages(session_id)
    payload = build_report_sections(
        session_id=session.id, slots=session.slots.to_dict(),
        charts=session.charts, summaries=summaries, messages=messages,
        suggestions=(session.plan or {}).get("suggestion_items"),
        # 主题卡文档：报告多一节「主题卡」，行动层由卡上的「尝试」派生（docs/46）
        cards=(session.plan or {}).get("cards_doc"),
        publication=(session.plan or {}).get("publication"),
        contract=str((session.plan or {}).get("contract") or ""),
    )
    if format == "json":
        return {**payload, "markdown": render_markdown(payload),
                "messages": len(messages)}
    return PlainTextResponse(
        render_markdown(payload), media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="report-{session.id}.md"'},
    )
