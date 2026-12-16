# -*- coding: utf-8 -*-
"""P2a2: pair displayed sources with verified segment records only."""
from __future__ import annotations

from engine.knowledge import canon
from engine.knowledge.evidence_registry import verified_bucket


def _text(value) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def _revision(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value.strip().isdecimal():
        return str(int(value.strip()))
    return None


def pair_sources(rule_id: str, sources: list[dict]) -> list[dict]:
    """Only verified records from the fixed controlled registry can authorize."""
    bucket = verified_bucket(rule_id)
    records = bucket.get("records") or []
    out: list[dict] = []
    for source in sources or []:
        if not isinstance(source, dict):
            out.append({"rule_id": rule_id, "matched": False, "eligible": False})
            continue
        book = _text(source.get("book"))
        edition = _text(source.get("edition"))
        revision = _revision(source.get("revision"))
        paragraph = _text(source.get("paragraph"))
        quote = _text(source.get("quote"))
        if not all((book, edition, revision, paragraph, quote)):
            out.append({"rule_id": rule_id, "matched": False, "eligible": False,
                        "book": book, "edition": edition, "paragraph": paragraph})
            continue
        digest = canon.quote_sha256(quote)
        match = next((record for record in records
                      if record.get("rule_id") == rule_id
                      and record.get("book") == book
                      and record.get("edition") == edition
                      and _revision(record.get("revision")) == revision
                      and record.get("paragraph") == paragraph
                      and record.get("quote_sha256") == digest), None)
        out.append({
            "rule_id": rule_id,
            "book": book,
            "edition": edition,
            "revision": revision,
            "paragraph": paragraph,
            "quote_sha256": digest,
            "verdict": match.get("verdict") if match else "",
            "matched": bool(match),
            "eligible": bool(match and match.get("verdict") == "支持"),
            "independent": bool(source.get("independent")),
        })
    return out
