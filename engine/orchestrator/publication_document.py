"""不可变发表文档：一次封稿，SSE/报告/回放/反馈共用。"""
from __future__ import annotations

import hashlib
from typing import Any

SCHEMA_VERSION = 1


def valid_publication(publication, *, contract: str = "",
                      allow_legacy_status: bool = False) -> bool:
    """Read-only publication validation shared by reporting and feedback."""
    if not isinstance(publication, dict):
        return False
    version = publication.get("schema_version", 1)
    if type(version) is not int or version != 1:
        return False
    insight = publication.get("insight")
    if insight is not None and not isinstance(insight, str):
        return False
    boundary = publication.get("boundary")
    if boundary is not None and (
            not isinstance(boundary, list)
            or any(not isinstance(item, str) for item in boundary)):
        return False
    cards = publication.get("cards")
    if not isinstance(cards, list):
        return False
    effective_term = (contract == "term_v1"
                      or publication.get("contract") == "term_v1")
    statuses = (("source", "inference")
                if effective_term or not allow_legacy_status
                else ("source", "inference", "legacy"))
    seen_ids: set[int] = set()
    for record in cards:
        if not isinstance(record, dict):
            return False
        card_id = record.get("card_id")
        if type(card_id) is not int or card_id < 0 or card_id in seen_ids:
            return False
        seen_ids.add(card_id)
        if record.get("status") not in statuses:
            return False
        payload = record.get("payload")
        if not isinstance(payload, dict) or not payload:
            return False
        for key in ("basis_line", "observe", "tension", "attempt",
                    "tradition", "basis", "judgment_note"):
            value = payload.get(key)
            if value is not None and not isinstance(value, str):
                return False
        for key in ("scenes", "reflect"):
            value = payload.get(key)
            if value is not None and (
                    not isinstance(value, list)
                    or any(not isinstance(item, str) for item in value)):
                return False
        for key in ("published_anchors", "published_judgments"):
            value = record.get(key)
            if value is not None and (
                    not isinstance(value, list)
                    or any(not isinstance(item, str) for item in value)):
                return False
        record_title = record.get("title")
        if record_title is not None and not isinstance(record_title, str):
            return False
        effective_title = record_title if record_title else payload.get("title")
        if effective_title is not None and not isinstance(effective_title, str):
            return False
    return True


def legacy_publishable_cards(cards_doc: dict | None) -> list[tuple[int, dict]]:
    """Old-session cards kept by the shared rule; unpublished indexes are skipped."""
    if not isinstance(cards_doc, dict) or not isinstance(cards_doc.get("cards"), list):
        return []
    return [(index, card) for index, card in enumerate(cards_doc["cards"])
            if isinstance(card, dict)
            and card.get("publication_status") != "unpublished"]


def published_cards_from_plan(plan: dict | None) -> dict[int, dict]:
    """Return only publishable cards for this plan; never fall back past a gate."""
    plan = plan or {}
    publication = plan.get("publication")
    contract = str(plan.get("contract") or "")
    if valid_publication(publication, contract=contract,
                         allow_legacy_status=True):
        cards: dict[int, dict] = {}
        for record in publication.get("cards") or []:
            card_id = record["card_id"]
            payload = record.get("payload") or {}
            cards[card_id] = {
                "index": card_id,
                "title": record.get("title") or payload.get("title") or "",
                "observe": payload.get("observe") or "",
            }
        return cards
    if publication is not None or contract == "term_v1":
        return {}
    return {index: card
            for index, card in legacy_publishable_cards(plan.get("cards_doc"))}


def _fingerprint(card) -> str:
    body = "\n".join([card.title or "", card.main_claim or "", card.observe or "",
                       *(card.scenes or []), card.tension or "", card.attempt or ""])
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:16]


def build_publication(cards, findings_by_index: dict[int, list[dict]], *,
                      contract: str = "", delivered: dict[str, dict] | None = None,
                      insight: str = "", boundary: list[str] | None = None,
                      charts: dict | None = None, scope=None,
                      evaluation_queries: dict | None = None) -> dict[str, Any]:
    """按原序号分配 card_id；只返回状态稳定的记录。"""
    records: list[dict] = []
    unpublished: list[dict] = []
    for index, card in enumerate(cards):
        findings = findings_by_index.get(index) or []
        from engine.orchestrator.publication import project_card
        projected = project_card(card, findings, contract=contract, delivered=delivered,
                                 charts=charts, scope=scope,
                                 evaluation_queries=evaluation_queries)
        stable = {
            "card_id": index,
            "original_index": index,
            "fingerprint": _fingerprint(card),
            "status": projected["status"],
            "reason": projected.get("reason") or "",
        }
        if projected["skip"]:
            stable.update({
                "reason_code": projected["data"].get("reason_code") or "no_valid_anchor",
                "valid_anchor_count": projected["data"].get("valid_anchor_count", 0),
                "invalid_anchor_codes": projected["data"].get("invalid_anchor_codes") or [],
                "blocked": list(projected["data"].get("blocked") or []),
            })
            unpublished.append(stable)
            continue
        data = projected["data"]
        stable.update({
            "publication_status": data.get("publication_status") or projected["status"],
            "title": data.get("title") or "",
            "main_claim": data.get("main_claim") or "",
            "unsupported": bool(data.get("unsupported")),
            "published_anchors": list(data.get("anchors") or []),
            "published_judgments": list(data.get("judgments") or []),
            "payload": data,
        })
        records.append(stable)
    return {
        "schema_version": SCHEMA_VERSION,
        "contract": contract,
        "judgment_snapshot_id": (delivered or {}).get("__snapshot_id__", ""),
        "cards": records,
        "unpublished": unpublished,
        "counts": {"published": len(records), "unpublished": len(unpublished)},
        "available": bool(records),
        "insight": insight,
        "boundary": list(boundary or []),
    }
