# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engine.knowledge import canon, direction
from engine.knowledge.source_support import pair_sources
from engine.knowledge.evidence_registry import verified_bucket

BOOK = "三命通會"


def _fixture(tmp_path, monkeypatch):
    canon_dir = tmp_path / "canon"
    snap_dir = canon_dir / "snapshots" / "sanming-tonghui"
    snap_dir.mkdir(parents=True)
    entries = {
        "篇一": {"juan": "卷一", "revision": 7, "quote": "甲乙丙丁",
                 "sha256": canon.quote_sha256("甲乙丙丁")},
        "篇二": {"juan": "卷一", "revision": 8, "quote": "戊己庚辛",
                 "sha256": canon.quote_sha256("戊己庚辛")},
    }
    index = {"book": BOOK, "slug": "sanming-tonghui", "edition": "审定版",
             "entries": entries}
    index_path = canon_dir / "sanming-tonghui.json"
    index_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    (snap_dir / "卷一.txt").write_text("甲乙丙丁戊己庚辛", encoding="utf-8")
    monkeypatch.setattr(canon, "CANON_DIR", canon_dir)
    monkeypatch.setattr(canon, "SNAPSHOT_DIR", canon_dir / "snapshots")
    return tmp_path, index_path, snap_dir / "卷一.txt"


def _row(paragraph="篇一", quote="甲乙丙丁", revision=7, verdict="支持"):
    return {"rule_id": "bz.x", "book": BOOK, "edition": "审定版",
            "revision": revision, "paragraph": paragraph, "quote": quote,
            "quote_sha256": canon.quote_sha256(quote), "verdict": verdict,
            "why": "原文支持" if verdict == "支持" else "缺一环",
            "doubt": "仍待复核", "anchor": quote,
            "judged_by": "独立审定人", "judged_at": "2026-12-15",
            "index_sha256": hashlib.sha256(_fixture.index_path.read_bytes()).hexdigest(),
            "snapshot_sha256": hashlib.sha256(_fixture.snapshot_path.read_bytes()).hexdigest()}


def _registry(root, rows):
    path = root / "registry.json"
    path.write_text(json.dumps({"verdicts": {"bz.x": rows}}, ensure_ascii=False), encoding="utf-8")
    direction.DIRECTION_PATH = path
    return path


@pytest.fixture()
def temp_canon(tmp_path, monkeypatch):
    root, index_path, snapshot_path = _fixture(tmp_path, monkeypatch)
    old_direction = direction.DIRECTION_PATH
    _fixture.index_path = index_path
    _fixture.snapshot_path = snapshot_path
    yield root
    direction.DIRECTION_PATH = old_direction


def _source(paragraph="篇一", quote="甲乙丙丁", revision=7, edition="审定版"):
    return {"book": BOOK, "edition": edition, "revision": revision,
            "paragraph": paragraph, "quote": quote, "independent": True}


def test_pairing_uses_verified_bucket_and_keeps_both_segments(temp_canon):
    rows = [_row(), _row(paragraph="篇二", quote="戊己庚辛", revision=8, verdict="反向")]
    path = _registry(temp_canon, rows)
    paired = pair_sources("bz.x", [_source(), _source("篇二", "戊己庚辛", 8)])
    assert [item["verdict"] for item in paired] == ["支持", "反向"]
    assert paired[0]["eligible"] is True and paired[1]["eligible"] is False
    assert paired[0]["independent"] is True


def test_unverified_source_or_self_reported_verdict_never_matches(temp_canon):
    path = _registry(temp_canon, [_row()])
    for source in [_source(revision=8), _source(edition="别本"),
                   _source(paragraph="篇二"), _source(quote="甲乙丙丁改"),
                   {"book": BOOK, "paragraph": "篇一", "verdict": "支持"}]:
        out = pair_sources("bz.x", [source])[0]
        assert out["matched"] is False and out["eligible"] is False
    other_rule = pair_sources("bz.y", [_source()])[0]
    assert other_rule["matched"] is False


def test_p2b_real_reviewed_record_pairs_through_public_entry():
    record = verified_bucket("bz.ditian.shuaiwang")["records"][0]
    source = {"book": record["book"], "edition": record["edition"],
              "revision": int(record["revision"]), "paragraph": record["paragraph"],
              "quote": record["quote"]}
    out = pair_sources("bz.ditian.shuaiwang", [source])[0]
    assert out["matched"] is True and out["eligible"] is True


def test_duplicate_conflict_or_expired_slot_blocks_pairing(temp_canon):
    good = _row(paragraph="篇二", quote="戊己庚辛", revision=8)
    for rows in ([_row(), _row()], [_row(), _row(verdict="反向")],
                 [_row(), {**_row(), "quote": "甲乙丙丁改"}]):
        path = _registry(temp_canon, rows + [good])
        paired = pair_sources("bz.x", [_source(), _source("篇二", "戊己庚辛", 8)])
        assert paired[0]["matched"] is False
        assert paired[1]["eligible"] is True


def test_raw_records_parameter_is_gone():
    import inspect

    assert "records" not in inspect.signature(pair_sources).parameters
    assert "registry_path" not in inspect.signature(pair_sources).parameters
