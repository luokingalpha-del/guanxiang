# -*- coding: utf-8 -*-
"""P2a1 trusted reading of version-bound direction records."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from engine.knowledge import canon, direction


def _strict_text(value) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _revision(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value.strip().isdecimal():
        return str(int(value.strip()))
    return None


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _record_problem(record, bucket_rule_id: str) -> tuple[str, str]:
    if not isinstance(record, dict):
        return "invalid", "record is not an object"
    if "rule_id" in record:
        explicit = _strict_text(record.get("rule_id"))
        if explicit is None:
            return "invalid", "explicit rule_id is empty or non-text"
        if explicit != bucket_rule_id:
            return "invalid", "explicit rule_id conflicts with bucket key"
    edition = _strict_text(record.get("edition"))
    revision = _revision(record.get("revision"))
    if edition is None and revision is None:
        return "no_version", "record has no edition/revision binding"
    if edition is None or revision is None:
        return "invalid", "edition/revision is invalid"
    required = {}
    for key in ("book", "paragraph", "quote", "quote_sha256", "verdict",
                "judged_by", "judged_at", "why", "doubt", "anchor",
                "snapshot_sha256", "index_sha256"):
        value = _strict_text(record.get(key))
        if value is None:
            return "invalid", f"{key} is empty or non-text"
        required[key] = value
    if not _norm(required["quote"]):
        return "invalid", "empty quote"
    if required["verdict"] not in direction.VERDICTS:
        return "invalid", "unknown verdict"
    if required["verdict"] == "弱支持" and "缺" not in required["why"]:
        return "invalid", "weak support lacks missing link"
    anchor = _norm(required["anchor"])
    if len(anchor) < 4 or anchor not in _norm(required["quote"]):
        return "invalid", "anchor missing or not inside quote"
    return "", ""


def _read_index(book: str):
    try:
        path = canon.index_path(book)
    except KeyError:
        return None, "", "corpus_missing", "unknown book"
    if not path.is_file():
        return None, "", "corpus_missing", "canon index missing"
    try:
        data = path.read_bytes()
    except OSError:
        return None, "", "corpus_missing", "canon index unreadable"
    try:
        index = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None, "", "corpus_missing", "canon index is not valid JSON"
    if not isinstance(index, dict):
        return None, "", "corpus_missing", "canon index is not an object"
    return index, hashlib.sha256(data).hexdigest(), "", ""


def _verify_record(record: dict, rule_id: str) -> tuple[str, str]:
    book = _strict_text(record.get("book"))
    index, index_hash, code, reason = _read_index(book)
    if code:
        return code, reason
    if _strict_text(index.get("book")) != book:
        return "invalid", "index book mismatch"
    if _strict_text(index.get("edition")) != _strict_text(record.get("edition")):
        return "invalid", "edition mismatch"
    entries = index.get("entries")
    if not isinstance(entries, dict):
        return "corpus_missing", "index entries is not an object"
    entry = entries.get(_strict_text(record.get("paragraph")))
    if not isinstance(entry, dict):
        return "corpus_missing", "paragraph missing in index"
    if _revision(entry.get("revision")) != _revision(record.get("revision")):
        return "invalid", "paragraph revision mismatch"
    quote = _strict_text(record.get("quote"))
    digest = canon.quote_sha256(quote)
    if digest != _strict_text(record.get("quote_sha256")):
        return "invalid", "quote hash mismatch"
    if _strict_text(entry.get("sha256")) != digest:
        return "invalid", "index quote hash mismatch"
    juan = _strict_text(entry.get("juan"))
    if juan is None:
        return "corpus_missing", "index paragraph has no juan"
    try:
        snapshot_path = canon.snapshot_path(book, juan)
    except KeyError:
        return "corpus_missing", "unknown book snapshot"
    if not snapshot_path.is_file():
        return "corpus_missing", "volume snapshot missing"
    try:
        snap_bytes = snapshot_path.read_bytes()
    except OSError:
        return "corpus_missing", "volume snapshot unreadable"
    if hashlib.sha256(snap_bytes).hexdigest() != _strict_text(record.get("snapshot_sha256")):
        return "corpus_missing", "volume snapshot hash mismatch"
    if index_hash != _strict_text(record.get("index_sha256")):
        return "invalid", "index snapshot hash mismatch"
    try:
        snap_text = snap_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return "corpus_missing", "snapshot is not text"
    if _norm(quote) not in _norm(snap_text):
        return "corpus_missing", "quote not in captured snapshot"
    return "", ""


def verified_bucket(rule_id: str, *, registry_path: str | Path | None = None) -> dict:
    """Return verified segment records for one rule; never accepts raw records."""
    rule_id = _strict_text(rule_id) or ""
    path = Path(registry_path) if registry_path is not None else direction.DIRECTION_PATH
    if not rule_id:
        return {"rule_id": rule_id, "state": "invalid", "records": [], "rejected": []}
    if not path.is_file():
        return {"rule_id": rule_id, "state": "no_registry", "records": [], "rejected": []}
    try:
        data = path.read_bytes()
    except OSError:
        return {"rule_id": rule_id, "state": "invalid", "records": [],
                "rejected": [{"index": None, "code": "registry_unreadable",
                              "reason": "registry file is not readable"}]}
    try:
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"rule_id": rule_id, "state": "invalid", "records": [],
                "rejected": [{"index": None, "code": "invalid_json",
                              "reason": "registry is not valid JSON"}]}
    if not isinstance(raw, dict) or not isinstance(raw.get("verdicts"), dict):
        return {"rule_id": rule_id, "state": "invalid", "records": [], "rejected": []}
    rows = raw["verdicts"].get(rule_id)
    if rows is None:
        return {"rule_id": rule_id, "state": "no_registry", "records": [], "rejected": []}
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or not rows:
        return {"rule_id": rule_id, "state": "invalid", "records": [], "rejected": []}
    slots: dict[tuple, list[tuple[int, dict]]] = {}
    rejected: list[dict] = []
    for index, record in enumerate(rows):
        if not isinstance(record, dict):
            rejected.append({"index": index, "code": "invalid", "reason": "record is not an object"})
            continue
        book = _strict_text(record.get("book")) or ""
        edition = _strict_text(record.get("edition")) or ""
        revision = _revision(record.get("revision")) or ""
        paragraph = _strict_text(record.get("paragraph")) or ""
        if not edition or not revision:
            code = "no_version" if not edition and not revision else "invalid"
            rejected.append({"index": index, "code": code, "reason": "missing edition/revision"})
            continue
        slot = (book, edition, revision, paragraph)
        if not all((book, paragraph)):
            rejected.append({"index": index, "code": "invalid", "reason": "empty slot identity"})
            continue
        slots.setdefault(slot, []).append((index, record))
    records: list[dict] = []
    for slot, entries in slots.items():
        if len(entries) > 1:
            verdicts = {_strict_text(record.get("verdict")) for _, record in entries}
            code = "conflict" if len(verdicts) > 1 else "duplicate"
            for index, _ in entries:
                rejected.append({"index": index, "code": code, "reason": "same slot is not unique"})
            continue
        index, record = entries[0]
        code, reason = _record_problem(record, rule_id)
        if not code:
            code, reason = _verify_record(record, rule_id)
        if code:
            rejected.append({"index": index, "code": code, "reason": reason})
            continue
        records.append({
            "rule_id": rule_id,
            "book": _strict_text(record.get("book")),
            "edition": _strict_text(record.get("edition")),
            "revision": _revision(record.get("revision")),
            "paragraph": _strict_text(record.get("paragraph")),
            "quote": _strict_text(record.get("quote")),
            "quote_sha256": _strict_text(record.get("quote_sha256")),
            "verdict": _strict_text(record.get("verdict")),
            "why": _strict_text(record.get("why")),
            "judged_by": _strict_text(record.get("judged_by")),
            "judged_at": _strict_text(record.get("judged_at")),
            "doubt": _strict_text(record.get("doubt")),
            "anchor": _strict_text(record.get("anchor")),
            "snapshot_sha256": _strict_text(record.get("snapshot_sha256")),
            "index_sha256": _strict_text(record.get("index_sha256")),
        })
    state = "ok" if records and not rejected else ("partial" if records else (rejected[0]["code"] if rejected else "invalid"))
    return {"rule_id": rule_id, "state": state, "records": records, "rejected": rejected}
