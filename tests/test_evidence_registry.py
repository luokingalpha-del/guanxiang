# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engine.knowledge import canon
from engine.knowledge.evidence_registry import verified_bucket


BOOK = "三命通會"


def _write_index(root: Path, entries: dict, edition: str = "审定版") -> tuple[Path, Path]:
    canon_dir = root / "canon"
    snapshot_dir = canon_dir / "snapshots" / "sanming-tonghui"
    snapshot_dir.mkdir(parents=True)
    index = {"book": BOOK, "slug": "sanming-tonghui", "edition": edition,
             "entries": entries}
    index_path = canon_dir / "sanming-tonghui.json"
    index_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    for juan in {entry["juan"] for entry in entries.values()}:
        text = "".join(entry["quote"] for entry in entries.values()
                       if entry["juan"] == juan)
        (snapshot_dir / (juan + ".txt")).write_text(text, encoding="utf-8")
    return canon_dir, snapshot_dir


def _row(root: Path, *, rule_id: str = "bz.x", paragraph: str = "篇一",
         quote: str = "甲乙丙丁", anchor: str | None = None,
         verdict: str = "支持",
         edition: str = "审定版", revision: int = 7,
         explicit_rule: str | None = None) -> dict:
    canon_dir = root / "canon"
    index_path = canon_dir / "sanming-tonghui.json"
    snapshot_path = canon_dir / "snapshots" / "sanming-tonghui" / "卷一.txt"
    return {
        "rule_id": explicit_rule if explicit_rule is not None else rule_id,
        "book": BOOK, "edition": edition, "revision": revision,
        "paragraph": paragraph, "quote": quote,
        "anchor": anchor if anchor is not None else quote,
        "doubt": "仍待复核",
        "quote_sha256": canon.quote_sha256(quote), "verdict": verdict,
        "why": "原文支持" if verdict == "支持" else "缺一环",
        "judged_by": "独立审定人", "judged_at": "2026-12-15",
        "index_sha256": hashlib.sha256(index_path.read_bytes()).hexdigest(),
        "snapshot_sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
    }


@pytest.fixture()
def temp_canon(tmp_path, monkeypatch):
    quote_a, quote_b = "甲乙丙丁", "戊己庚辛"
    entries = {
        "篇一": {"juan": "卷一", "revision": 7, "quote": quote_a,
                 "sha256": canon.quote_sha256(quote_a)},
        "篇二": {"juan": "卷一", "revision": 8, "quote": quote_b,
                 "sha256": canon.quote_sha256(quote_b)},
    }
    canon_dir, _ = _write_index(tmp_path, entries)
    monkeypatch.setattr(canon, "CANON_DIR", canon_dir)
    monkeypatch.setattr(canon, "SNAPSHOT_DIR", canon_dir / "snapshots")
    return tmp_path


def _registry(root: Path, rows: list[dict], rule_id: str = "bz.x") -> Path:
    path = root / "registry.json"
    path.write_text(json.dumps({"verdicts": {rule_id: rows}}, ensure_ascii=False),
                    encoding="utf-8")
    return path


def test_verified_bucket_keeps_one_support_and_one_reverse(temp_canon):
    path = _registry(temp_canon, [_row(temp_canon, verdict="支持"),
                                  _row(temp_canon, paragraph="篇二", quote="戊己庚辛",
                                       revision=8, verdict="反向")])
    out = verified_bucket("bz.x", registry_path=path)
    assert out["state"] == "ok"
    assert [item["verdict"] for item in out["records"]] == ["支持", "反向"]


def test_verified_bucket_rejects_bad_identity_and_bad_version(temp_canon):
    base = _row(temp_canon)
    cases = [
        {**base, "book": " "},
        {**base, "edition": " "},
        {**base, "quote": " "},
        {**base, "paragraph": ""},
        {**base, "revision": True},
        {**base, "explicit_rule": "bz.other"},
        {**base, "edition": "共同伪造版"},
        {**base, "revision": 8},
        {**base, "paragraph": "篇二"},
        {**base, "quote": "甲句改"},
        {**base, "quote_sha256": "0" * 64},
        {**base, "index_sha256": "0" * 64},
        {**base, "snapshot_sha256": "0" * 64},
    ]
    for case in cases:
        record = {k: v for k, v in case.items() if k != "explicit_rule"}
        if "explicit_rule" in case:
            record["rule_id"] = case["explicit_rule"]
        out = verified_bucket("bz.x", registry_path=_registry(temp_canon, [record]))
        assert out["records"] == [], case

    legacy = {k: v for k, v in base.items() if k not in ("edition", "revision")}
    assert verified_bucket("bz.x", registry_path=_registry(temp_canon, [legacy]))["records"] == []


def test_malformed_registry_shapes_and_metadata_do_not_crash(temp_canon):
    base = _row(temp_canon)
    bad_rows = [
        {**base, "judged_by": True},
        {**base, "judged_at": {}},
        {**base, "doubt": ""},
        {**base, "anchor": "不在引文"},
        {**base, "revision": "²"},
        {**base, "book": "未知书"},
    ]
    for row in bad_rows:
        out = verified_bucket("bz.x", registry_path=_registry(temp_canon, [row]))
        assert out["records"] == [], row
    for raw in ("[]", json.dumps({"verdicts": []}), json.dumps({"verdicts": "bad"})):
        path = temp_canon / "bad.json"
        path.write_text(raw, encoding="utf-8")
        out = verified_bucket("bz.x", registry_path=path)
        assert out["records"] == []
    one = temp_canon / "one.json"
    one.write_text(json.dumps({"verdicts": {"bz.x": base}}, ensure_ascii=False), encoding="utf-8")
    out = verified_bucket("bz.x", registry_path=one)
    assert out["records"] and out["records"][0]["verdict"] == "支持"


def test_bad_index_structure_is_rejected_without_crash(temp_canon):
    base = _row(temp_canon)
    path = _registry(temp_canon, [base])
    index_path = canon.index_path(BOOK)
    for raw in (["not-an-index"],
                {"book": BOOK, "edition": "审定版", "entries": []},
                {"book": BOOK, "edition": "审定版",
                 "entries": {"篇一": {"revision": 7, "quote": "甲乙丙丁",
                                     "sha256": canon.quote_sha256("甲乙丙丁")}}}):
        index_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        out = verified_bucket("bz.x", registry_path=path)
        assert out["records"] == [], raw


def test_bad_registry_json_is_invalid_not_missing(temp_canon):
    path = temp_canon / "bad.json"
    path.write_text("{not-json", encoding="utf-8")
    out = verified_bucket("bz.x", registry_path=path)
    assert out["state"] == "invalid"
    assert out["rejected"][0]["code"] == "invalid_json"
    missing = verified_bucket("bz.x", registry_path=temp_canon / "absent.json")
    assert missing["state"] == "no_registry"


def test_unreadable_registry_or_snapshot_is_structured(temp_canon, monkeypatch):
    base = _row(temp_canon)
    path = _registry(temp_canon, [base])
    original = Path.read_bytes
    def boom(self):
        if self == path:
            raise PermissionError("denied")
        return original(self)
    monkeypatch.setattr(Path, "read_bytes", boom)
    out = verified_bucket("bz.x", registry_path=path)
    assert out["state"] == "invalid"
    assert out["rejected"][0]["code"] == "registry_unreadable"
    monkeypatch.setattr(Path, "read_bytes", original)
    snapshot = canon.snapshot_path(BOOK, "卷一")
    def snapshot_boom(self):
        if self == snapshot:
            raise PermissionError("denied")
        return original(self)
    monkeypatch.setattr(Path, "read_bytes", snapshot_boom)
    out = verified_bucket("bz.x", registry_path=path)
    assert out["records"] == []
    assert out["state"] == "corpus_missing"


def test_legacy_repo_registry_has_no_verified_records():
    out = verified_bucket("bz.bijian.rizhi")
    assert out["records"] == []


def test_p2b_real_reviewed_record_is_verified():
    out = verified_bucket("bz.ditian.shuaiwang")
    assert out["state"] == "ok"
    assert len(out["records"]) == 1
    record = out["records"][0]
    assert record["judged_by"] == "用户本人"
    assert record["judged_at"] == "2026-12-15"
    assert record["verdict"] == "支持"
    assert record["revision"] == "844360"


def test_duplicate_or_conflict_blocks_only_that_slot(temp_canon):
    good = _row(temp_canon, paragraph="篇二", quote="戊己庚辛", revision=8)
    dup = [_row(temp_canon, verdict="支持"), _row(temp_canon, verdict="支持"), good]
    out = verified_bucket("bz.x", registry_path=_registry(temp_canon, dup))
    assert [item["paragraph"] for item in out["records"]] == ["篇二"]
    assert {item["code"] for item in out["rejected"]} == {"duplicate"}

    conflict = [_row(temp_canon, verdict="支持"), _row(temp_canon, verdict="反向"), good]
    out = verified_bucket("bz.x", registry_path=_registry(temp_canon, conflict))
    assert [item["paragraph"] for item in out["records"]] == ["篇二"]
    assert {item["code"] for item in out["rejected"]} == {"conflict"}

    expired = [_row(temp_canon), {**_row(temp_canon), "quote": "甲句改"}, good]
    out = verified_bucket("bz.x", registry_path=_registry(temp_canon, expired))
    assert [item["paragraph"] for item in out["records"]] == ["篇二"]
    assert out["rejected"]


def test_canon_json_indices_are_canonical_lf():
    paths = sorted(canon.CANON_DIR.glob("*.json"))
    assert paths
    for path in paths:
        assert b"\r\n" not in path.read_bytes(), path.name
