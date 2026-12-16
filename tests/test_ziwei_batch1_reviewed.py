# -*- coding: utf-8 -*-
"""Stage 4 batch 1: four user-reviewed ziwei source rules."""
from __future__ import annotations

import copy
import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.knowledge import limited_claims as lc
from engine.knowledge import rules_for
from engine.knowledge.evidence_registry import verified_bucket
from engine.knowledge.match_record import EvaluationScope, rule_version
from engine.knowledge.source_support import pair_sources
from engine.orchestrator.replay import RealEngines
from engine.reading.judgment_cards import MAX_PER_SYSTEM, cards_from
from engine.ziwei.engine import build_ziwei_chart

APPROVED = {
    "zw.tianfu.caibo": {
        "claim": "天府富足",
        "rule_version": "544d461daa5ca2cb",
        "revision": "1963110",
        "paragraph": "卷二·五财帛·天府",
        "quote_sha256": "d87d84c5c896fe956d939c9f897c0463421e1d128cc5c0ceb05e48266850b45d",
        "birth": {"year": 1990, "month": 1, "day": 3, "hour": 6, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.财帛.主星=武曲,天府]",
    },
    "zw.tianji.caibo": {
        "claim": "天机劳心费力生财",
        "rule_version": "9ee4a0edac5f4e75",
        "revision": "1963110",
        "paragraph": "卷二·五财帛·天机",
        "quote_sha256": "75e8668febc054924a7dfa85c057f64458f6e42a60a6703069a3c7f2808b3556",
        "birth": {"year": 1990, "month": 1, "day": 4, "hour": 6, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.财帛.主星=天机]",
    },
    "zw.tianxiang.guanlu": {
        "claim": "官祿得之則顯榮",
        "rule_version": "60ba1f48850f5e18",
        "revision": "13706661",
        "paragraph": "卷一·問天相星所主若何？",
        "quote_sha256": "2e24db0b17a1dd439503076aaf29c825a561085a01b0c1cd267ae5d91ca545b7",
        "birth": {"year": 1990, "month": 1, "day": 1, "hour": 0, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.官禄.主星=天相]",
    },
    "zw.lianzhen.guanlu": {
        "claim": "在官祿有威權",
        "rule_version": "d025427e32ccc425",
        "revision": "13706661",
        "paragraph": "卷一·問廉貞所主若何？",
        "quote_sha256": "22715de0e61b7c5da29590680fb54958956a57990a1a6c37a070a16c8afdcdd2",
        "birth": {"year": 1990, "month": 1, "day": 2, "hour": 12, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.官禄.主星=廉贞,贪狼]",
    },
}
DEFERRED = {
    "zw.wuqu.caibo": {"birth": {"year": 1990, "month": 1, "day": 2,
                                "hour": 12, "minute": 0, "gender": "male"},
                       "anchor": "[紫微.宫.财帛.主星=武曲,七杀]"},
    "zw.huoxing.caibo": {"birth": {"year": 1990, "month": 1, "day": 1,
                                   "hour": 6, "minute": 0, "gender": "male"},
                         "anchor": "[紫微.宫.财帛.主星=巨门]"},
    "zw.tianfu.fuqi": {"birth": {"year": 1990, "month": 1, "day": 1,
                                 "hour": 18, "minute": 0, "gender": "male"},
                       "anchor": "[紫微.宫.夫妻.主星=紫微,天府]"},
    "zw.tianji.jie": {"birth": {"year": 1990, "month": 1, "day": 6,
                                "hour": 12, "minute": 0, "gender": "male"},
                      "anchor": "[紫微.宫.疾厄.主星=天机,太阴]"},
    "zw.taiyang.jie": {"birth": {"year": 1990, "month": 1, "day": 1,
                                 "hour": 18, "minute": 0, "gender": "male"},
                       "anchor": "[紫微.宫.疾厄.主星=太阳]"},
    "zw.qisha.jie": {"birth": {"year": 1990, "month": 1, "day": 6,
                               "hour": 6, "minute": 0, "gender": "male"},
                     "anchor": "[紫微.宫.疾厄.主星=紫微,七杀]"},
}


def _rule(rule_id: str):
    for rule in rules_for("ziwei"):
        if rule.id == rule_id:
            return rule
    raise AssertionError(rule_id)


def _payload(birth: dict) -> dict:
    return {
        "calendar_type": "solar",
        "birth": {"year": birth["year"], "month": birth["month"],
                  "day": birth["day"], "hour": birth["hour"],
                  "minute": birth["minute"]},
        "gender": birth["gender"],
        "time_precision": "L0",
    }


def _slots(birth: dict) -> dict:
    return {
        "birth_date": f"{birth['year']:04d}-{birth['month']:02d}-{birth['day']:02d}",
        "hour": birth["hour"], "minute": birth["minute"],
        "time_precision": "L0", "gender": birth["gender"],
        "birthplace": "北京", "calendar_type": "solar",
    }


def _sources(chart: dict, rule_id: str) -> list[dict]:
    hit = next(item for item in chart.get("knowledge") or []
               if item.get("id") == rule_id)
    return copy.deepcopy((hit.get("evidence") or {}).get("sources") or [])


class _CardWriter:
    name = "stub"

    def __init__(self, rule_id: str, claim: str, anchor: str):
        self.rule_id = rule_id
        self.claim = claim
        self.anchor = anchor

    def stream_cards(self, ctx):
        from engine.orchestrator.llm_writer import build_payload
        build_payload(ctx)
        yield (
            "<<<洞察>>>\n一句洞察。\n\n<<<主题>>>\n"
            "## 天府\n主命题：" + self.rule_id + "\n"
            "金句：先看条件再动\n"
            "盘面：命宫星曜，所以先看条件。\n"
            "观察：先确认条件，再决定下一步。\n"
            "场景：\n- 换工作前先核对依据。\n"
            "张力：稳一点，代价是慢一点。\n"
            "尝试：先改一小步。\n反思：最想保住哪一点？\n"
            "传统：传统说法。\n"
            "依据：" + self.anchor + " 原文「" + self.claim + "」\n"
        )


def _http_reading(monkeypatch, *, systems: list[str], birth: dict,
                  rule_id: str, claim: str, anchor: str) -> dict:
    from api.routes import reading as reading_route
    store = Store(":memory:")
    set_store(store)
    monkeypatch.setattr(reading_route, "get_engines", lambda: RealEngines())
    monkeypatch.setattr(reading_route, "make_writer",
                        lambda: _CardWriter(rule_id, claim, anchor))
    try:
        with TestClient(create_app()) as client:
            with client.stream("POST", "/api/reading", json={
                    "mode": "chart", "focus": "overall", "tier": "standard",
                    "systems": systems, "client": "batch1client",
                    "slots": _slots(birth)}) as response:
                assert response.status_code == 200, response.text
                session_id = response.headers["x-session-id"]
                sse = response.read().decode("utf-8")
            assert "event: done" in sse
            report = client.get(f"/api/session/{session_id}/report",
                                params={"format": "json"}).json()
            md = client.get(f"/api/session/{session_id}/report",
                            params={"format": "md"})
            assert md.status_code == 200
            return {"sse": sse, "report": report, "md": md.text}
    finally:
        set_store(None)


def test_verified_bucket_and_pair_sources_for_four_rules():
    for rule_id, spec in APPROVED.items():
        rule = _rule(rule_id)
        assert rule_version(rule) == spec["rule_version"]
        assert lc.REVIEWED[rule_id]["rule_version"] == spec["rule_version"]
        assert lc.REVIEWED[rule_id]["system"] == "ziwei"
        assert lc.REVIEWED[rule_id]["segment"]["revision"] == spec["revision"]
        assert lc.REVIEWED[rule_id]["segment"]["paragraph"] == spec["paragraph"]
        assert lc.REVIEWED[rule_id]["segment"]["quote_sha256"] == spec["quote_sha256"]
        bucket = verified_bucket(rule_id)
        assert bucket["state"] == "ok", (rule_id, bucket)
        records = bucket["records"] or []
        assert len(records) == 1
        record = records[0]
        assert record["judged_by"] == "用户本人"
        assert record["judged_at"] == "2026-12-16"
        assert record["verdict"] == "支持"
        paired = pair_sources(rule_id, rule.citation.to_dict()["sources"])
        assert paired and paired[0]["eligible"] is True


def test_build_ziwei_chart_scope_qualify_positive_and_negative():
    scope = EvaluationScope("s1", "b1")
    for rule_id, spec in APPROVED.items():
        chart, batch = build_ziwei_chart(_payload(spec["birth"]), scope=scope)
        sources = _sources(chart, rule_id)
        assert batch.qualify(rule_id, spec["claim"], sources,
                             scope=scope, system="ziwei") is True
        wrong_claims = [spec["claim"] + "。"]
        if rule_id == "zw.tianji.caibo":
            wrong_claims.extend([
                "机关巧计生外财",
                "天机劳心费力生财，巨门同闹中求取，天梁同机关巧计生外财，太阴同陷宫成败，加羊陀火铃空劫一生有成有败。",
            ])
        for claim in wrong_claims:
            assert batch.qualify(rule_id, claim, sources,
                                 scope=scope, system="ziwei") is False
        modified = copy.deepcopy(sources)
        modified[0]["quote"] = modified[0]["quote"] + "改"
        assert batch.qualify(rule_id, spec["claim"], modified,
                             scope=scope, system="ziwei") is False
        for key, value in (("edition", "别本"), ("paragraph", "别段")):
            modified = copy.deepcopy(sources)
            modified[0][key] = value
            assert batch.qualify(rule_id, spec["claim"], modified,
                                 scope=scope, system="ziwei") is False
        for other in (EvaluationScope("s2", "b1"),
                      EvaluationScope("s1", "b2")):
            assert batch.qualify(rule_id, spec["claim"], sources,
                                 scope=other, system="ziwei") is False
        assert batch.qualify(rule_id, spec["claim"], sources,
                             scope=scope, system="bazi") is False


def test_six_deferred_rules_have_no_source_authority():
    scope = EvaluationScope("s1", "b1")
    for rule_id, spec in DEFERRED.items():
        assert rule_id not in lc.LIMITED_CLAIMS
        assert rule_id not in lc.REVIEWED
        assert lc.limited_claim(rule_id) is None
        assert (verified_bucket(rule_id)["records"] or []) == []
        chart, batch = build_ziwei_chart(_payload(spec["birth"]), scope=scope)
        hits = [item for item in chart.get("knowledge") or []
                if item.get("id") == rule_id]
        assert hits, rule_id
        sources = (hits[0].get("evidence") or {}).get("sources") or []
        assert batch.qualify(rule_id, "任何说法", sources,
                             scope=scope, system="ziwei") is False


def test_cards_from_prioritizes_reviewed_rule_and_keeps_stats():
    for rule_id, spec in APPROVED.items():
        chart = build_ziwei_chart(_payload(spec["birth"]))
        stats: dict = {}
        cards = cards_from({"ziwei": chart}, stats=stats)
        card = next(item for item in cards if item.get("id") == rule_id)
        assert card["limited_claim"] == spec["claim"]
        assert len(cards) <= MAX_PER_SYSTEM
        assert stats["by_system"]["ziwei"] == len(cards)
        assert stats["total"] == len(cards)
        assert set(stats["dropped"]) <= {"ziwei"}
        assert all(count > 0 for count in stats["dropped"].values())
        if stats["dropped"].get("ziwei"):
            assert stats["by_system"]["ziwei"] == MAX_PER_SYSTEM


def test_http_real_reviewed_source_for_four_rules(monkeypatch):
    for rule_id, spec in APPROVED.items():
        result = _http_reading(monkeypatch, systems=["ziwei"],
                               birth=spec["birth"], rule_id=rule_id,
                               claim=spec["claim"], anchor=spec["anchor"])
        cards = next(section for section in result["report"]["sections"]
                     if section["id"] == "cards")
        item = cards["items"][0]
        assert item["publication_status"] == "source", (rule_id, item)
        assert item["source_claim"] == spec["claim"]
        assert ("**原典支持**：「" + spec["claim"] + "」") in result["md"]
    spec = APPROVED["zw.tianji.caibo"]
    both = _http_reading(monkeypatch, systems=["bazi", "ziwei"],
                         birth=spec["birth"], rule_id="zw.tianji.caibo",
                         claim=spec["claim"], anchor=spec["anchor"])
    cards = next(section for section in both["report"]["sections"]
                 if section["id"] == "cards")
    assert cards["items"][0]["publication_status"] == "source"
    assert cards["items"][0]["source_claim"] == spec["claim"]
    assert ("**原典支持**：「" + spec["claim"] + "」") in both["md"]


def test_http_wrong_claim_and_unreviewed_rule_stay_inference(monkeypatch):
    spec = APPROVED["zw.tianfu.caibo"]
    wrong = _http_reading(monkeypatch, systems=["ziwei"],
                          birth=spec["birth"], rule_id="zw.tianfu.caibo",
                          claim=spec["claim"] + "。", anchor=spec["anchor"])
    cards = next(section for section in wrong["report"]["sections"]
                 if section["id"] == "cards")
    item = cards["items"][0]
    assert item["publication_status"] == "inference"
    assert item["basis"] == "" and item["judgments"] == []
    assert "source_claim" not in item
    assert "**原典支持**" not in wrong["md"]
    for rule_id, claim, anchor in (
            ("zw.huoxing.caibo", "火星", DEFERRED["zw.huoxing.caibo"]["anchor"]),
            ("zw.wuqu.caibo", "武曲", DEFERRED["zw.wuqu.caibo"]["anchor"])):
        result = _http_reading(
            monkeypatch, systems=["ziwei"],
            birth=DEFERRED[rule_id]["birth"], rule_id=rule_id,
            claim=claim, anchor=anchor)
        cards = next(section for section in result["report"]["sections"]
                     if section["id"] == "cards")
        item = cards["items"][0]
        assert item["publication_status"] == "inference"
        assert item["basis"] == "" and item["judgments"] == []
        assert "source_claim" not in item
        assert "**原典支持**" not in result["md"]
