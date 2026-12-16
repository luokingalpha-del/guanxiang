# -*- coding: utf-8 -*-
"""产品回放：只读冻结的 publication，不重算、不读未发表正文。"""
from __future__ import annotations

from engine.orchestrator.publication_document import (legacy_publishable_cards,
                                                       valid_publication)


def _valid_publication(publication, contract: str = "") -> bool:
    """Shared publication gate; legacy status is allowed for old-session replay."""
    return valid_publication(publication, contract=contract,
                             allow_legacy_status=True)


def publication_text(plan: dict | None) -> str:
    """Render the frozen publication as reader-facing markdown."""
    plan = plan or {}
    publication = plan.get("publication")
    contract = str(plan.get("contract") or "")
    if not _valid_publication(publication, contract):
        if publication is not None or contract == "term_v1":
            return "本次没有可发表的解读记录。\n"
        visible = legacy_publishable_cards(plan.get("cards_doc"))
        if not visible:
            return "本次没有可发表的解读记录。\n"
        sanitized = []
        for _index, card in visible:
            if (card.get("publication_status") == "inference"
                    or bool(card.get("unsupported"))):
                sanitized.append({**card, "basis": "", "judgments": [],
                                  "judgment_note": ""})
            else:
                sanitized.append(card)
        cards_doc = plan.get("cards_doc") or {}
        filtered_doc = {**cards_doc, "cards": sanitized}
        filtered_doc.pop("plan", None)
        filtered_doc.pop("plan_direction", None)
        from api.replay import document_text
        return document_text({**plan, "cards_doc": filtered_doc})
    if not publication.get("cards") and not publication.get("unpublished"):
        return "本次没有可发表的解读记录。\n"
    sep = chr(10)
    lines = ["<<<洞察>>>", publication.get("insight") or "", "", "<<<主题>>>"]
    for record in publication.get("cards") or []:
        payload = record.get("payload") or {}
        lines.append("## " + (record.get("title") or payload.get("title") or ""))
        unsupported = bool(record.get("unsupported") or payload.get("unsupported"))
        is_inference = record.get("status") == "inference" or unsupported
        if is_inference:
            lines.append("盘面推读 · 无原典支持")
        if payload.get("basis_line"):
            lines.append("盘面：" + str(payload.get("basis_line")))
        if payload.get("observe"):
            lines.append("观察：" + str(payload.get("observe")))
        for scene in payload.get("scenes") or []:
            lines.append("- " + str(scene))
        if payload.get("tension"):
            lines.append("张力：" + str(payload.get("tension")))
        if payload.get("attempt"):
            lines.append("尝试：" + str(payload.get("attempt")))
        for question in payload.get("reflect") or []:
            lines.append("反思：" + str(question))
        if payload.get("tradition"):
            lines.append("传统：" + str(payload.get("tradition")))
        if (not is_inference and record.get("status") == "source"
                and payload.get("basis")):
            lines.append("依据：" + str(payload.get("basis")))
        lines.append("")
    boundary = publication.get("boundary") or []
    if boundary:
        lines.append("<<<边界>>>")
        lines.extend("- " + str(item) for item in boundary)
    return sep.join(lines).strip() + sep