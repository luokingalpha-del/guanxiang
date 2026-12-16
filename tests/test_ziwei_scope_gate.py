# -*- coding: utf-8 -*-
"""Stage 3: ziwei joins the scoped evaluation and source-publication gate."""
from __future__ import annotations

import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.bazi.engine import build_bazi_chart
from engine.knowledge import canon, rules_for
from engine.knowledge import limited_claims as lc
from engine.knowledge import source_support as ss
from engine.knowledge.match_record import (EvaluationScope, SYSTEM_VERSIONS,
    _EvaluationQuery, build_context, rule_version, snapshot_id)
from engine.orchestrator.cards import Card
from engine.orchestrator.publication import project_card
from engine.orchestrator.replay import RealEngines, ScriptedEngines
from engine.orchestrator.slots import Slots
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.liunian import attach_liunian

ZIWEI_RULE = "zw.tianji.ming"
ZIWEI_CLAIM = "有靈機應變之志"
BAZI_RULE = "bz.ditian.shuaiwang"
BAZI_CLAIM = "旺中有衰者存，不可損也"
ZIWEI_ANCHOR = "[紫微.宫.命宫.主星=天机,天梁]"
BAZI_ANCHOR = "[八字.日支=子]"
ZIWEI_PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}
BAZI_PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
    "gender": "male",
    "time_precision": "L0",
}
ZIWEI_SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
               "time_precision": "L0", "gender": "male", "birthplace": "北京",
               "calendar_type": "solar"}
BAZI_SLOTS = {"birth_date": "1988-02-03", "hour": 12, "minute": 0,
              "time_precision": "L0", "gender": "male", "birthplace": "北京",
              "calendar_type": "solar"}


def _rule(rule_id: str):
    for rule in rules_for("bazi") + rules_for("ziwei"):
        if rule.id == rule_id:
            return rule
    raise AssertionError(rule_id)


def _card(rule_id: str, claim: str, anchor: str) -> Card:
    return Card(
        title="天机",
        takeaway="先看条件再动",
        observe="先确认条件，再决定下一步。",
        scenes=["换工作前先核对依据。"],
        tension="稳一点，代价是慢一点。",
        attempt="先改一小步。",
        reflect=["最想保住哪一点？"],
        tradition="传统说法",
        basis_line="命宫天机，所以先看条件。",
        anchors=[anchor],
        main_claim=rule_id,
        basis="原文「" + claim + "」",
    )


@pytest.fixture
def ziwei_registration(monkeypatch):
    rule = _rule(ZIWEI_RULE)
    sources = rule.citation.to_dict()["sources"]
    source = sources[0]
    segment = {
        "book": source["book"],
        "edition": source["edition"],
        "revision": str(source["revision"]),
        "paragraph": source["paragraph"],
        "quote_sha256": canon.quote_sha256(source["quote"]),
    }
    reviewed = {**lc.REVIEWED, ZIWEI_RULE: {
        "rule_version": rule_version(rule),
        "system": "ziwei",
        "segment": segment,
    }}
    claims = {**lc.LIMITED_CLAIMS, ZIWEI_RULE: ZIWEI_CLAIM}
    original_pair = ss.pair_sources

    def fake_pair(rule_id: str, pairs: list[dict]) -> list[dict]:
        if rule_id != ZIWEI_RULE:
            return original_pair(rule_id, pairs)
        out = []
        for item in pairs or []:
            if not isinstance(item, dict):
                out.append({"rule_id": rule_id, "matched": False, "eligible": False})
                continue
            quote = item.get("quote")
            digest = canon.quote_sha256(quote) if isinstance(quote, str) and quote else ""
            ok = (str(item.get("book")) == segment["book"]
                  and str(item.get("edition")) == segment["edition"]
                  and str(item.get("revision")) == segment["revision"]
                  and str(item.get("paragraph")) == segment["paragraph"]
                  and digest == segment["quote_sha256"])
            out.append({**segment, "rule_id": rule_id, "matched": ok,
                        "eligible": ok, "verdict": "支持" if ok else "",
                        "independent": bool(item.get("independent"))})
        return out

    monkeypatch.setattr(lc, "REVIEWED", reviewed)
    monkeypatch.setattr(lc, "LIMITED_CLAIMS", claims)
    monkeypatch.setattr(ss, "pair_sources", fake_pair)
    return {"rule": rule, "sources": sources, "segment": segment}


class _RuleCardWriter:
    name = "stub"

    def __init__(self, rule_id: str = ZIWEI_RULE, claim: str = ZIWEI_CLAIM,
                 anchor: str = ZIWEI_ANCHOR):
        self.rule_id = rule_id
        self.claim = claim
        self.anchor = anchor

    def stream_cards(self, ctx):
        from engine.orchestrator.llm_writer import build_payload
        build_payload(ctx)
        yield (
            "<<<洞察>>>\n一句洞察。\n\n<<<主题>>>\n"
            "## 天机\n主命题：" + self.rule_id + "\n"
            "金句：先看条件再动\n"
            "盘面：命宫天机，所以先看条件。\n"
            "观察：先确认条件，再决定下一步。\n"
            "场景：\n- 换工作前先核对依据。\n"
            "张力：稳一点，代价是慢一点。\n"
            "尝试：先改一小步。\n反思：最想保住哪一点？\n"
            "传统：传统说法。\n"
            "依据：" + self.anchor + " 原文「" + self.claim + "」\n"
        )


def _run_reading(monkeypatch, *, systems, writer, slots=None) -> dict:
    from api.routes import reading as reading_route
    store = Store(":memory:")
    set_store(store)
    monkeypatch.setattr(reading_route, "get_engines", lambda: RealEngines())
    monkeypatch.setattr(reading_route, "make_writer", lambda: writer)
    try:
        with TestClient(create_app()) as client:
            with client.stream("POST", "/api/reading", json={
                "mode": "chart", "focus": "overall", "tier": "standard",
                "systems": list(systems), "client": "ziweiclient",
                "slots": slots or ZIWEI_SLOTS}) as response:
                assert response.status_code == 200, response.text
                session_id = response.headers["x-session-id"]
                sse = response.read().decode("utf-8")
            assert "event: done" in sse
            report = client.get(f"/api/session/{session_id}/report",
                                params={"format": "json"}).json()
            markdown = client.get(f"/api/session/{session_id}/report",
                                  params={"format": "md"})
            assert markdown.status_code == 200
            plan = store.load_session(session_id).plan
        return {"sse": sse, "report": report, "md": markdown.text,
                "plan": plan, "session_id": session_id}
    finally:
        set_store(None)


def test_ziwei_engine_scope_returns_query(monkeypatch):
    import engine.ziwei.engine as ziwei_engine
    calls = {"match": 0, "batch": 0}
    original_match = ziwei_engine.knowledge.match
    original_batch = ziwei_engine.knowledge.match_with_batch

    def match(kind, chart):
        calls["match"] += 1
        return original_match(kind, chart)

    def match_batch(kind, chart, scope):
        calls["batch"] += 1
        return original_batch(kind, chart, scope)

    monkeypatch.setattr(ziwei_engine.knowledge, "match", match)
    monkeypatch.setattr(ziwei_engine.knowledge, "match_with_batch", match_batch)
    chart = build_ziwei_chart(dict(ZIWEI_PAYLOAD))
    assert isinstance(chart, dict)
    assert calls == {"match": 1, "batch": 0}
    chart2, query = build_ziwei_chart(dict(ZIWEI_PAYLOAD),
                                      EvaluationScope("s1", "b1"))
    assert isinstance(chart2, dict)
    assert isinstance(query, _EvaluationQuery)
    assert calls == {"match": 1, "batch": 1}


def test_real_engines_ziwei_scope_passes_options():
    slots = Slots(birth_date="1990-05-20", hour=14, minute=30,
                  time_precision="L0", gender="male", birthplace="北京")
    scope = EvaluationScope("s1", "b1")
    chart, query = RealEngines().build_with_scope(
        "ziwei", slots, scope=scope, options={"flying_sihua": True})
    assert isinstance(query, _EvaluationQuery)
    assert "flying" in chart
    fake_chart, fake_query = ScriptedEngines().build_with_scope(
        "ziwei", slots, scope=scope, options={"flying_sihua": True})
    assert isinstance(fake_chart, dict)
    assert fake_query is None


def test_liunian_does_not_change_ziwei_snapshot():
    chart = build_ziwei_chart(dict(ZIWEI_PAYLOAD))
    before = snapshot_id(build_context(chart, "ziwei"), "ziwei")
    with_liunian = attach_liunian(chart, dt.date(2026, 12, 16))
    after = snapshot_id(build_context(with_liunian, "ziwei"), "ziwei")
    assert before == after
    assert SYSTEM_VERSIONS["ziwei"] == 1


def test_http_ziwei_source_positive_for_both_system_modes(monkeypatch,
                                                            ziwei_registration):
    for systems in (["ziwei"], ["bazi", "ziwei"]):
        result = _run_reading(monkeypatch, systems=systems,
                              writer=_RuleCardWriter())
        assert '"publication_status":"source"' in result["sse"], systems
        assert ('"source_claim":"' + ZIWEI_CLAIM + '"') in result["sse"], systems
        cards = next(section for section in result["report"]["sections"]
                     if section["id"] == "cards")
        item = cards["items"][0]
        assert item["publication_status"] == "source", (systems, item)
        assert item["source_claim"] == ZIWEI_CLAIM
        assert ("**原典支持**：「" + ZIWEI_CLAIM + "」") in result["md"]


def test_ziwei_cross_scope_blocked(ziwei_registration):
    scope = EvaluationScope("s1", "b1")
    chart, query = build_ziwei_chart(dict(ZIWEI_PAYLOAD), scope=scope)
    sources = ziwei_registration["sources"]
    assert query.qualify(ZIWEI_RULE, ZIWEI_CLAIM, sources,
                         scope=scope, system="ziwei") is True
    for other in (EvaluationScope("s2", "b1"), EvaluationScope("s1", "b2")):
        assert query.qualify(ZIWEI_RULE, ZIWEI_CLAIM, sources,
                             scope=other, system="ziwei") is False
        projected = project_card(
            _card(ZIWEI_RULE, ZIWEI_CLAIM, ZIWEI_ANCHOR), [],
            contract="term_v1", delivered={ZIWEI_RULE: {}},
            charts={"ziwei": chart}, scope=other,
            evaluation_queries={"ziwei": query})
        assert projected["status"] == "inference"


def test_cross_system_queries_cannot_authorize(ziwei_registration):
    scope = EvaluationScope("s1", "b1")
    ziwei_chart, ziwei_query = build_ziwei_chart(dict(ZIWEI_PAYLOAD), scope=scope)
    bazi_chart, bazi_query = build_bazi_chart(dict(BAZI_PAYLOAD), scope=scope)
    ziwei_sources = ziwei_registration["sources"]
    bazi_sources = _rule(BAZI_RULE).citation.to_dict()["sources"]
    assert bazi_query.qualify(ZIWEI_RULE, ZIWEI_CLAIM, ziwei_sources,
                              scope=scope, system="ziwei") is False
    assert ziwei_query.qualify(BAZI_RULE, BAZI_CLAIM, bazi_sources,
                               scope=scope, system="bazi") is False
    first = project_card(
        _card(ZIWEI_RULE, ZIWEI_CLAIM, ZIWEI_ANCHOR), [],
        contract="term_v1", delivered={ZIWEI_RULE: {}},
        charts={"ziwei": ziwei_chart}, scope=scope,
        evaluation_queries={"ziwei": bazi_query})
    assert first["status"] == "inference"
    second = project_card(
        _card(BAZI_RULE, BAZI_CLAIM, BAZI_ANCHOR), [],
        contract="term_v1", delivered={BAZI_RULE: {}},
        charts={"bazi": bazi_chart}, scope=scope,
        evaluation_queries={"bazi": ziwei_query})
    assert second["status"] == "inference"
    hybrid = dict(bazi_chart)
    hybrid["knowledge"] = ziwei_chart["knowledge"]
    third = project_card(
        _card(ZIWEI_RULE, ZIWEI_CLAIM, BAZI_ANCHOR), [],
        contract="term_v1", delivered={ZIWEI_RULE: {}},
        charts={"bazi": hybrid}, scope=scope,
        evaluation_queries={"bazi": ziwei_query})
    assert third["status"] == "inference"


def test_systems_filter_blocks_other_system_source(monkeypatch,
                                                    ziwei_registration):
    bazi_result = _run_reading(
        monkeypatch, systems=["bazi"], slots=BAZI_SLOTS,
        writer=_RuleCardWriter(ZIWEI_RULE, ZIWEI_CLAIM, BAZI_ANCHOR))
    bazi_cards = next(section for section in bazi_result["report"]["sections"]
                      if section["id"] == "cards")
    bazi_item = bazi_cards["items"][0]
    assert bazi_item["publication_status"] == "inference"
    assert "source_claim" not in bazi_item
    ziwei_result = _run_reading(
        monkeypatch, systems=["ziwei"], slots=ZIWEI_SLOTS,
        writer=_RuleCardWriter(BAZI_RULE, BAZI_CLAIM, ZIWEI_ANCHOR))
    ziwei_cards = next(section for section in ziwei_result["report"]["sections"]
                       if section["id"] == "cards")
    ziwei_item = ziwei_cards["items"][0]
    assert ziwei_item["publication_status"] == "inference"
    assert "source_claim" not in ziwei_item


def test_ziwei_unmatched_rule_and_old_version_rejected(ziwei_registration):
    scope = EvaluationScope("s1", "b1")
    chart, query = build_ziwei_chart(dict(ZIWEI_PAYLOAD), scope=scope)
    other_payload = {
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male",
        "time_precision": "L0",
    }
    other_chart, other_query = build_ziwei_chart(other_payload, scope=scope)
    sources = ziwei_registration["sources"]
    assert query.qualify(ZIWEI_RULE, ZIWEI_CLAIM, sources,
                         scope=scope, system="ziwei") is True
    assert other_query.qualify(ZIWEI_RULE, ZIWEI_CLAIM, sources,
                               scope=scope, system="ziwei") is False
    unmatched = project_card(
        _card(ZIWEI_RULE, ZIWEI_CLAIM, "[紫微.宫.命宫.主星=天府]"), [],
        contract="term_v1", delivered={ZIWEI_RULE: {}},
        charts={"ziwei": other_chart}, scope=scope,
        evaluation_queries={"ziwei": other_query})
    assert unmatched["status"] == "inference"
    stale = dict(lc.REVIEWED[ZIWEI_RULE])
    stale["rule_version"] = "stale-rule-version"
    lc.REVIEWED[ZIWEI_RULE] = stale
    assert query.qualify(ZIWEI_RULE, ZIWEI_CLAIM, sources,
                         scope=scope, system="ziwei") is False
    stale_projection = project_card(
        _card(ZIWEI_RULE, ZIWEI_CLAIM, ZIWEI_ANCHOR), [],
        contract="term_v1", delivered={ZIWEI_RULE: {}},
        charts={"ziwei": chart}, scope=scope,
        evaluation_queries={"ziwei": query})
    assert stale_projection["status"] == "inference"


def test_http_ziwei_single_eval_and_no_scope_leak(monkeypatch,
                                                   ziwei_registration):
    import engine.bazi.engine as bazi_engine
    import engine.ziwei.engine as ziwei_engine
    calls = {"build_bazi": 0, "build_ziwei": 0,
             "match_bazi": 0, "match_ziwei": 0}
    original_bazi_build = bazi_engine.build_bazi_chart
    original_ziwei_build = ziwei_engine.build_ziwei_chart
    original_match = ziwei_engine.knowledge.match_with_batch

    def build_bazi(payload, scope=None):
        calls["build_bazi"] += 1
        return original_bazi_build(payload, scope=scope)

    def build_ziwei(payload, scope=None):
        calls["build_ziwei"] += 1
        return original_ziwei_build(payload, scope=scope)

    def match(kind, chart, scope):
        if kind == "bazi":
            calls["match_bazi"] += 1
        elif kind == "ziwei":
            calls["match_ziwei"] += 1
        return original_match(kind, chart, scope)

    monkeypatch.setattr(bazi_engine, "build_bazi_chart", build_bazi)
    monkeypatch.setattr(ziwei_engine, "build_ziwei_chart", build_ziwei)
    monkeypatch.setattr(ziwei_engine.knowledge, "match_with_batch", match)
    expectations = (
        (["ziwei"], {"build_bazi": 0, "build_ziwei": 1,
                     "match_bazi": 0, "match_ziwei": 1}),
        (["bazi", "ziwei"], {"build_bazi": 1, "build_ziwei": 1,
                             "match_bazi": 1, "match_ziwei": 1}),
    )
    for systems, expected in expectations:
        for key in calls:
            calls[key] = 0
        result = _run_reading(monkeypatch, systems=systems,
                              writer=_RuleCardWriter())
        assert calls == expected, (systems, calls)
        assert sum(calls[key] for key in ("match_bazi", "match_ziwei")) == (
            1 if systems == ["ziwei"] else 2), (systems, calls)
        plan_text = json.dumps(result["plan"], ensure_ascii=False, default=str)
        report_text = json.dumps(result["report"], ensure_ascii=False,
                                 default=str)
        for text in (result["sse"], result["md"], plan_text, report_text):
            assert "batch_id" not in text
            assert "EvaluationScope" not in text
            assert "_EvaluationQuery" not in text


def test_production_ziwei_has_no_premature_source():
    approved = {"zw.tianfu.caibo", "zw.tianji.caibo",
                "zw.tianxiang.guanlu", "zw.lianzhen.guanlu",
                "zw.wuqu.caibo"}
    reviewed_ziwei = {rule_id for rule_id, entry in lc.REVIEWED.items()
                      if entry.get("system") == "ziwei"}
    limited_ziwei = {rule_id for rule_id in lc.LIMITED_CLAIMS
                     if rule_id.startswith("zw.")}
    assert reviewed_ziwei == approved
    assert limited_ziwei == approved
