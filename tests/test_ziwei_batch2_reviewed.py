# -*- coding: utf-8 -*-
"""Stage 4 batch 2: wuqu source rule + five user-reviewed weak-support rules."""
from __future__ import annotations

import copy

from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.knowledge import direction, limited_claims as lc, rules_for
from engine.knowledge.evidence_registry import verified_bucket
from engine.knowledge.match_record import EvaluationScope, rule_version
from engine.knowledge.source_support import pair_sources
from engine.orchestrator.replay import RealEngines
from engine.reading.judgment_cards import MAX_PER_SYSTEM, cards_from
from engine.ziwei.engine import build_ziwei_chart

APPROVED = {
    "zw.wuqu.caibo": {
        "claim": "武曲丰足",
        "rule_version": "d0ddb3c8954c5a96",
        "revision": "1963110",
        "paragraph": "卷二·五财帛·武曲",
        "quote_sha256": "b8ec0a820ff0083b60f21e5aa37f78d3127a0cf0ef05c63be68e744238ef78be",
        "birth": {"year": 1990, "month": 1, "day": 2, "hour": 12, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.财帛.主星=武曲,七杀]",
    },
}
WEAK = {
    "zw.huoxing.caibo": {
        "birth": {"year": 1990, "month": 1, "day": 1, "hour": 6, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.财帛.主星=巨门]",
        "quote_anchor": "火星独守横发横破",
        "http_claim": "火星独守横发横破",
    },
    "zw.tianfu.fuqi": {
        "birth": {"year": 1990, "month": 1, "day": 4, "hour": 0, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.夫妻.主星=天府]",
        "quote_anchor": "天府相生宠爱夫主贵",
        "http_claim": "晚娶得谐老",
    },
    "zw.tianji.jie": {
        "birth": {"year": 1990, "month": 1, "day": 6, "hour": 12, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.疾厄.主星=天机,太阴]",
        "quote_anchor": "天机襁褓多灾",
        "http_claim": "天机襁褓多灾",
    },
    "zw.taiyang.jie": {
        "birth": {"year": 1990, "month": 1, "day": 1, "hour": 18, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.疾厄.主星=太阳]",
        "quote_anchor": "太阳头风",
        "http_claim": "太阳头风",
    },
    "zw.qisha.jie": {
        "birth": {"year": 1990, "month": 1, "day": 6, "hour": 6, "minute": 0,
                  "gender": "male"},
        "anchor": "[紫微.宫.疾厄.主星=紫微,七杀]",
        "quote_anchor": "七杀幼年多灾",
        "http_claim": "七杀幼年多灾",
    },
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
                    "systems": systems, "client": "batch2client",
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


def test_verified_bucket_and_pair_sources_for_wuqu():
    rule_id = "zw.wuqu.caibo"
    spec = APPROVED[rule_id]
    rule = _rule(rule_id)
    assert rule_version(rule) == spec["rule_version"] == "d0ddb3c8954c5a96"
    assert lc.LIMITED_CLAIMS[rule_id] == spec["claim"] == "武曲丰足"
    reviewed = lc.REVIEWED[rule_id]
    assert reviewed["rule_version"] == spec["rule_version"]
    assert reviewed["system"] == "ziwei"
    assert reviewed["segment"] == {
        "book": "紫微斗數全書",
        "edition": "维基文库电子本，未与影印本对校",
        "revision": "1963110",
        "paragraph": "卷二·五财帛·武曲",
        "quote_sha256": "b8ec0a820ff0083b60f21e5aa37f78d3127a0cf0ef05c63be68e744238ef78be",
    }
    assert set(lc.LIMITED_CLAIMS) == set(lc.REVIEWED)
    bucket = verified_bucket(rule_id)
    assert bucket["state"] == "ok", bucket
    records = bucket["records"] or []
    assert len(records) == 1
    record = records[0]
    assert record["judged_by"] == "用户本人"
    assert record["judged_at"] == "2026-12-16"
    assert record["verdict"] == "支持"
    assert record["anchor"] == "武曲丰足"
    paired = pair_sources(rule_id, rule.citation.to_dict()["sources"])
    assert paired and paired[0]["matched"] is True
    assert paired[0]["eligible"] is True
    assert paired[0]["verdict"] == "支持"


def test_wuqu_qualify_positive_and_all_negatives():
    scope = EvaluationScope("s1", "b1")
    birth = APPROVED["zw.wuqu.caibo"]["birth"]
    chart, batch = build_ziwei_chart(_payload(birth), scope=scope)
    sources = _sources(chart, "zw.wuqu.caibo")
    claim = "武曲丰足"
    assert batch.qualify("zw.wuqu.caibo", claim, sources,
                         scope=scope, system="ziwei") is True
    full_quote = sources[0]["quote"]
    for wrong in ("武曲丰足。", "化吉有巨万家资", full_quote):
        assert batch.qualify("zw.wuqu.caibo", wrong, sources,
                             scope=scope, system="ziwei") is False
    modified = copy.deepcopy(sources)
    modified[0]["quote"] = modified[0]["quote"] + "改"
    assert batch.qualify("zw.wuqu.caibo", claim, modified,
                         scope=scope, system="ziwei") is False
    for key, value in (("edition", "别本"), ("paragraph", "别段")):
        modified = copy.deepcopy(sources)
        modified[0][key] = value
        assert batch.qualify("zw.wuqu.caibo", claim, modified,
                             scope=scope, system="ziwei") is False
    for other in (EvaluationScope("s2", "b1"),
                  EvaluationScope("s1", "b2")):
        assert batch.qualify("zw.wuqu.caibo", claim, sources,
                             scope=other, system="ziwei") is False
    assert batch.qualify("zw.wuqu.caibo", claim, sources,
                         scope=scope, system="bazi") is False


def test_wuqu_cards_from_prioritized_and_keeps_stats():
    chart = build_ziwei_chart(_payload(APPROVED["zw.wuqu.caibo"]["birth"]))
    stats: dict = {}
    cards = cards_from({"ziwei": chart}, stats=stats)
    card = next(item for item in cards if item.get("id") == "zw.wuqu.caibo")
    assert card["limited_claim"] == "武曲丰足"
    assert len(cards) <= MAX_PER_SYSTEM
    assert stats["by_system"]["ziwei"] == len(cards)
    assert stats["total"] == len(cards)
    assert set(stats["dropped"]) <= {"ziwei"}
    assert all(count > 0 for count in stats["dropped"].values())
    if stats["dropped"].get("ziwei"):
        assert stats["by_system"]["ziwei"] == MAX_PER_SYSTEM


def test_http_wuqu_source_both_systems_and_wrong_claim_inference(monkeypatch):
    spec = APPROVED["zw.wuqu.caibo"]
    for systems in (["ziwei"], ["bazi", "ziwei"]):
        result = _http_reading(monkeypatch, systems=systems, birth=spec["birth"],
                               rule_id="zw.wuqu.caibo", claim=spec["claim"],
                               anchor=spec["anchor"])
        cards = next(section for section in result["report"]["sections"]
                     if section["id"] == "cards")
        item = cards["items"][0]
        assert item["publication_status"] == "source", (systems, item)
        assert item["source_claim"] == spec["claim"]
        assert ("**原典支持**：「" + spec["claim"] + "」") in result["md"]
    wrong = _http_reading(monkeypatch, systems=["ziwei"], birth=spec["birth"],
                          rule_id="zw.wuqu.caibo", claim="化吉有巨万家资",
                          anchor=spec["anchor"])
    cards = next(section for section in wrong["report"]["sections"]
                 if section["id"] == "cards")
    item = cards["items"][0]
    assert item["publication_status"] == "inference"
    assert item["basis"] == "" and item["judgments"] == []
    assert "source_claim" not in item
    assert "**原典支持**" not in wrong["md"]


def test_weak_rules_have_no_source_authority():
    for rule_id, spec in WEAK.items():
        assert rule_id not in lc.LIMITED_CLAIMS
        assert rule_id not in lc.REVIEWED
        assert lc.limited_claim(rule_id) is None
        bucket = verified_bucket(rule_id)
        assert bucket["state"] == "ok", (rule_id, bucket)
        records = bucket["records"] or []
        assert len(records) == 1
        record = records[0]
        assert record["verdict"] == "弱支持"
        assert record["judged_by"] == "用户本人"
        assert record["judged_at"] == "2026-12-16"
        assert record["anchor"] == spec["quote_anchor"]
        assert "缺" in record["why"]
        paired = pair_sources(rule_id, _rule(rule_id).citation.to_dict()["sources"])
        assert paired and paired[0]["matched"] is True
        assert paired[0]["verdict"] == "弱支持"
        assert paired[0]["eligible"] is False


def test_weak_rules_qualify_false():
    scope = EvaluationScope("s1", "b1")
    for rule_id, spec in WEAK.items():
        chart, batch = build_ziwei_chart(_payload(spec["birth"]), scope=scope)
        sources = _sources(chart, rule_id)
        assert batch.qualify(rule_id, spec["http_claim"], sources,
                             scope=scope, system="ziwei") is False


def test_weak_rules_http_stay_inference(monkeypatch):
    for rule_id, spec in WEAK.items():
        result = _http_reading(monkeypatch, systems=["ziwei"],
                               birth=spec["birth"], rule_id=rule_id,
                               claim=spec["http_claim"], anchor=spec["anchor"])
        cards = next(section for section in result["report"]["sections"]
                     if section["id"] == "cards")
        item = cards["items"][0]
        assert item["publication_status"] == "inference", (rule_id, item)
        assert item["basis"] == "" and item["judgments"] == []
        assert "source_claim" not in item
        assert "**原典支持**" not in result["md"]


def test_all_89_ziwei_rules_only_five_limited_and_direction_valid():
    ziwei_rules = rules_for("ziwei")
    assert len(ziwei_rules) == 89
    ids = {rule.id for rule in ziwei_rules}
    approved = {"zw.tianfu.caibo", "zw.tianji.caibo",
                "zw.tianxiang.guanlu", "zw.lianzhen.guanlu",
                "zw.wuqu.caibo"}
    limited = {rule_id for rule_id in ids if rule_id in lc.LIMITED_CLAIMS}
    reviewed = {rule_id for rule_id in ids if rule_id in lc.REVIEWED}
    assert limited == approved
    assert reviewed == approved
    assert len(ids - approved) == 84
    for rule_id in ids - approved:
        assert rule_id not in lc.LIMITED_CLAIMS
        assert rule_id not in lc.REVIEWED
    assert direction.validate() == []
