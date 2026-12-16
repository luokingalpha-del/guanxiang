# -*- coding: utf-8 -*-
"""Stage 5B: bazi liuhe/shensha controlled predicates and reviewed claims."""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.bazi import shensha as bazi_shensha
from engine.bazi.engine import build_bazi_chart
from engine.knowledge import direction, limited_claims as lc, rules_for
from engine.knowledge.evidence_registry import verified_bucket
from engine.knowledge.match import PredicateError, holds, match, match_with_batch
from engine.knowledge.match import _evaluate_supported
from engine.knowledge.match_record import (SYSTEM_VERSIONS, EvaluationScope,
                                            build_context, snapshot_id)
from engine.knowledge.schema import Citation, Rule
from engine.knowledge.source_support import pair_sources
from engine.orchestrator.cards import Card
from engine.orchestrator.publication import project_card
from engine.orchestrator.replay import RealEngines
from engine.reading.judgment_cards import cards_from

TIANDE_BIRTH = {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30,
                "gender": "male"}
TONGGUAN_BIRTH = {"year": 1988, "month": 1, "day": 17, "hour": 12, "minute": 0,
                  "gender": "male"}
SHUAIWANG_BIRTH = {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0,
                   "gender": "male"}
TIANDE_ANCHOR = "[八字.日支=酉]"
TONGGUAN_ANCHOR = "[八字.日支=未]"


def _rule(rule_id: str):
    return next(rule for rule in rules_for("bazi") if rule.id == rule_id)


def _payload(birth: dict) -> dict:
    return {
        "calendar_type": "solar",
        "birth": {"year": birth["year"], "month": birth["month"],
                  "day": birth["day"], "hour": birth["hour"],
                  "minute": birth["minute"]},
        "gender": birth["gender"],
        "time_precision": "L0",
        "query_year": 2026,
    }


def _slots(birth: dict) -> dict:
    return {
        "birth_date": f"{birth['year']:04d}-{birth['month']:02d}-{birth['day']:02d}",
        "hour": birth["hour"], "minute": birth["minute"],
        "time_precision": "L0", "gender": birth["gender"],
        "birthplace": "北京", "calendar_type": "solar",
        "is_leap_month": False,
    }


def _sources(chart: dict, rule_id: str) -> list[dict]:
    hit = next(item for item in chart.get("knowledge") or []
               if item.get("id") == rule_id)
    return copy.deepcopy((hit.get("evidence") or {}).get("sources") or [])


def _context_chart() -> dict:
    return {
        "pillars": {
            "year": {"gan": "甲", "zhi": "子", "ganzhi": "甲子",
                     "shishen_gan": "偏印"},
            "month": {"gan": "乙", "zhi": "丑", "ganzhi": "乙丑",
                      "shishen_gan": "正印"},
            "day": {"gan": "丙", "zhi": "午", "ganzhi": "丙午",
                    "shishen_gan": "日主"},
            "time": {"gan": "丁", "zhi": "卯", "ganzhi": "丁卯",
                     "shishen_gan": "比肩"},
        },
        "relations": {"zhi": {
            "chong": [{"type": "六冲", "pair": "子午", "text": "display",
                       "at": [{"pillar": "year", "label": "年", "char": "子"},
                              {"pillar": "day", "label": "日", "char": "午"}]}],
            "liuhe": [{"type": "六合", "pair": "子丑", "hua": "土",
                       "text": "display",
                       "at": [{"pillar": "year", "label": "年", "char": "子"},
                              {"pillar": "month", "label": "月", "char": "丑"}]}],
        }},
        "shensha": {
            "list": [{
                "name": "天乙贵人", "basis": "日干甲",
                "at": [{"pillar": "month", "label": "月", "unit": "支",
                        "char": "丑"}],
                "positions": ["月支丑"], "source": "通行口诀",
                "confidence": "口诀明确",
            }],
            "note": "display note",
            "absent": ["文昌贵人"],
        },
    }


def _liuhe_chart(pair: str, at, pillars: dict) -> dict:
    return {
        "pillars": pillars,
        "relations": {"zhi": {"liuhe": [
            {"type": "六合", "pair": pair, "at": at, "text": "display"}
        ]}},
    }


class _CardWriter:
    name = "stub"

    def __init__(self, rule_id: str, claim: str, anchor: str):
        self.rule_id = rule_id
        self.claim = claim
        self.anchor = anchor

    def stream_cards(self, ctx):
        from engine.orchestrator.llm_writer import build_payload
        build_payload(ctx)
        title = "天德" if self.rule_id == "bz.tiande" else "通关"
        yield (
            "<<<洞察>>>\n一句洞察。\n\n<<<主题>>>\n"
            f"## {title}\n主命题：{self.rule_id}\n"
            "金句：先看条件再动\n"
            "盘面：先看神煞与关系。\n"
            "观察：先确认条件，再决定下一步。\n"
            "场景：\n- 遇到事情先核对依据。\n"
            "张力：稳一点，代价是慢一点。\n"
            "尝试：先改一小步。\n反思：最想保住哪一点？\n"
            "传统：传统说法。\n"
            f"依据：{self.anchor} 原文「{self.claim}」\n"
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
                    "systems": systems, "slots": _slots(birth)}) as response:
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


def _assert_tiande_fails_closed(chart: dict) -> None:
    rule = _rule("bz.tiande")
    scope = EvaluationScope("s1", "b1")
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("神煞", "天德贵人"))
    assert result is not None
    assert result[1]["field_exists"] is False
    hits, batch = match_with_batch(chart, [rule], scope=scope)
    assert hits and "match_record" not in hits[0]
    assert not batch.has_rule("bz.tiande")
    sources = _sources(chart, "bz.tiande")
    assert batch.qualify("bz.tiande", "能回凶作善", sources,
                         scope=scope, system="bazi") is False
    card = Card(title="天德", anchors=[TIANDE_ANCHOR],
                main_claim="bz.tiande", basis="原文「能回凶作善」")
    projected = project_card(
        card, [], contract="term_v1",
        delivered={rule.id: rule.citation.to_dict()},
        charts={"bazi": chart}, scope=scope,
        evaluation_queries={"bazi": batch})
    assert projected["status"] == "inference"
    assert projected["data"]["publication_status"] == "inference"


def _assert_liuhe_fails_closed(chart: dict) -> None:
    rule = _rule("bz.liuhe.zhizhi")
    scope = EvaluationScope("s1", "b1")
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("关系", "六合"))
    assert result is not None
    assert result[1]["field_exists"] is False
    hits, batch = match_with_batch(chart, [rule], scope=scope)
    assert hits and "match_record" not in hits[0]
    assert not batch.has_rule("bz.liuhe.zhizhi")


def test_system_versions_are_bumped_for_bazi_only():
    assert SYSTEM_VERSIONS == {"bazi": 3, "ziwei": 1}


def test_build_context_projects_gan_ganzhi_liuhe_and_shensha():
    context = build_context(_context_chart(), "bazi")
    assert context["pillars"]["year"]["gan"] == "甲"
    assert context["pillars"]["year"]["ganzhi"] == "甲子"
    assert context["relations"]["zhi"] == {
        "chong": [{"type": "六冲", "pair": "子午",
                   "at": [{"pillar": "year", "char": "子"},
                          {"pillar": "day", "char": "午"}]}],
        "liuhe": [{"type": "六合", "pair": "子丑",
                   "at": [{"pillar": "year", "char": "子"},
                          {"pillar": "month", "char": "丑"}]}],
    }
    assert context["shensha"] == {
        "list": [{"name": "天乙贵人",
                  "at": [{"pillar": "month", "unit": "支", "char": "丑"}]}]
    }


def test_snapshot_tracks_liuhe_and_shensha_list_but_ignores_display_fields():
    base = _context_chart()
    base_snapshot = snapshot_id(build_context(base, "bazi"), "bazi")

    changed = copy.deepcopy(base)
    changed["relations"]["zhi"]["liuhe"][0]["pair"] = "子寅"
    assert snapshot_id(build_context(changed, "bazi"), "bazi") != base_snapshot

    changed = copy.deepcopy(base)
    changed["shensha"]["list"][0]["name"] = "天德贵人"
    assert snapshot_id(build_context(changed, "bazi"), "bazi") != base_snapshot

    changed = copy.deepcopy(base)
    changed["shensha"]["list"][0]["at"][0]["char"] = "午"
    assert snapshot_id(build_context(changed, "bazi"), "bazi") != base_snapshot

    display = copy.deepcopy(base)
    display["shensha"]["note"] = "changed note"
    display["shensha"]["absent"] = ["changed absent"]
    item = display["shensha"]["list"][0]
    item["basis"] = "changed basis"
    item["positions"] = ["changed position"]
    item["source"] = "changed source"
    item["confidence"] = "changed confidence"
    item["at"][0]["label"] = "changed label"
    assert snapshot_id(build_context(display, "bazi"), "bazi") == base_snapshot


@pytest.mark.parametrize("pair,at,pillars", [
    ("子寅", [{"pillar": "year", "char": "子"},
              {"pillar": "day", "char": "寅"}],
     {"year": {"zhi": "子"}, "day": {"zhi": "寅"}}),
    ("子丑", [{"pillar": "year", "char": "子"},
              {"pillar": "day", "char": "丑"}],
     {"year": {"zhi": "子"}, "day": {"zhi": "午"}}),
    ("子丑", [{"pillar": "year", "char": "子"},
              {"pillar": "year", "char": "丑"}],
     {"year": {"zhi": "子"}, "month": {"zhi": "丑"}}),
    ("子丑", "not-a-list",
     {"year": {"zhi": "子"}, "month": {"zhi": "丑"}}),
    ("子丑", [{"pillar": "year", "char": "子"}],
     {"year": {"zhi": "子"}, "month": {"zhi": "丑"}}),
])
def test_tampered_liuhe_never_produces_match_record(pair, at, pillars):
    chart = _liuhe_chart(pair, at, pillars)
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("关系", "六合"))
    assert result is not None
    assert result[0] is True
    assert result[1]["field_exists"] is False
    hits = match(chart, [_rule("bz.liuhe.zhizhi")])
    assert hits and "match_record" not in hits[0]


def test_fabricated_tiande_is_rejected_by_recomputation():
    real = build_bazi_chart(_payload(SHUAIWANG_BIRTH))
    real_names = [item.get("name")
                  for item in bazi_shensha.shensha(real["pillars"])["list"]]
    assert "天德贵人" not in real_names
    chart = {
        "pillars": copy.deepcopy(real["pillars"]),
        "shensha": {"list": [{
            "name": "天德贵人",
            "at": [{"pillar": "month", "unit": "支", "char": "丑"}],
        }]},
    }
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("神煞", "天德贵人"))
    assert result is not None
    assert result[0] is True
    assert result[1]["field_exists"] is False
    hits = match(chart, [_rule("bz.tiande")])
    assert hits and "match_record" not in hits[0]


def test_tiande_wrong_at_char_has_no_match_record():
    chart = build_bazi_chart(_payload(TIANDE_BIRTH))
    item = next(item for item in chart["shensha"]["list"]
                if item.get("name") == "天德贵人")
    item["at"][0]["char"] = "错"
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("神煞", "天德贵人"))
    assert result is not None
    assert result[0] is True
    assert result[1]["field_exists"] is False
    hits = match(chart, [_rule("bz.tiande")])
    assert hits and "match_record" not in hits[0]


def test_unknown_shensha_name_returns_ok_false_and_no_record():
    real = build_bazi_chart(_payload(SHUAIWANG_BIRTH))
    chart = {
        "pillars": copy.deepcopy(real["pillars"]),
        "shensha": {"list": [{
            "name": "未知星",
            "at": [{"pillar": "month", "unit": "支", "char": "丑"}],
        }]},
    }
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("神煞", "未知星"))
    assert result is not None
    assert result[0] is False
    assert result[1]["field_exists"] is False
    rule = Rule(id="bz.fake.star", system="bazi",
                when=(("神煞", "未知星"),), claim="x", counter="y",
                citation=Citation(level="cited", text="原文"))
    assert not match(chart, [rule])


def test_malformed_month_zhi_in_shensha_fails_closed_without_record():
    real = build_bazi_chart(_payload(SHUAIWANG_BIRTH))
    pillars = copy.deepcopy(real["pillars"])
    pillars["month"]["zhi"] = "假"
    chart = {
        "pillars": pillars,
        "shensha": {"list": [{
            "name": "天德贵人",
            "at": [{"pillar": "month", "unit": "支", "char": "假"}],
        }]},
    }
    rule = _rule("bz.tiande")
    scope = EvaluationScope("s1", "b1")
    hits, batch = match_with_batch(chart, [rule], scope=scope)
    assert hits and "match_record" not in hits[0]
    assert not batch.has_rule("bz.tiande")
    assert batch.qualify(rule.id, lc.LIMITED_CLAIMS[rule.id],
                         rule.citation.to_dict()["sources"],
                         scope=scope, system="bazi") is False


@pytest.mark.parametrize("name,mutate", [
    ("time.zhi", lambda chart: chart["pillars"]["time"].__setitem__("zhi", "假")),
    ("day.ganzhi", lambda chart: chart["pillars"]["day"].__setitem__("ganzhi", {})),
    ("day.gan", lambda chart: chart["pillars"]["day"].__setitem__("gan", "假")),
    ("half-empty time", lambda chart: chart["pillars"].__setitem__(
        "time", {"gan": "癸", "zhi": None, "ganzhi": None})),
])
def test_malformed_tiande_charts_fail_closed_and_project_inference(name, mutate):
    chart = build_bazi_chart(_payload(TIANDE_BIRTH))
    mutate(chart)
    rule = _rule("bz.tiande")
    scope = EvaluationScope("s1", "b1")
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("神煞", "天德贵人"))
    assert result is not None
    assert result[1]["field_exists"] is False, name
    hits, batch = match_with_batch(chart, [rule], scope=scope)
    assert hits and "match_record" not in hits[0], name
    assert not batch.has_rule("bz.tiande"), name
    sources = _sources(chart, "bz.tiande")
    assert batch.qualify("bz.tiande", "能回凶作善", sources,
                         scope=scope, system="bazi") is False, name
    card = Card(title="天德", anchors=[TIANDE_ANCHOR],
                main_claim="bz.tiande", basis="原文「能回凶作善」")
    projected = project_card(
        card, [], contract="term_v1",
        delivered={rule.id: rule.citation.to_dict()},
        charts={"bazi": chart}, scope=scope,
        evaluation_queries={"bazi": batch})
    assert projected["status"] == "inference", (name, projected)
    assert projected["data"]["publication_status"] == "inference", name


def test_kuigang_ganzhi_mismatch_has_no_match_record():
    chart = build_bazi_chart(_payload(SHUAIWANG_BIRTH))
    assert chart["pillars"]["day"]["ganzhi"] == "戊子"
    chart["pillars"]["day"]["ganzhi"] = "庚辰"
    chart["shensha"]["list"].append({
        "name": "魁罡",
        "at": [{"pillar": "day", "unit": "柱", "char": "庚辰"}],
    })
    result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                 ("神煞", "魁罡"))
    assert result is not None
    assert result[1]["field_exists"] is False
    hits, batch = match_with_batch(chart, [_rule("bz.kuigang")],
                                   scope=EvaluationScope("s1", "b1"))
    assert hits and "match_record" not in hits[0]
    assert not batch.has_rule("bz.kuigang")


def test_malformed_nonendpoint_pillar_breaks_both_relation_rules():
    chart = build_bazi_chart(_payload(SHUAIWANG_BIRTH))
    chart["pillars"]["year"]["zhi"] = "假"
    for kind in ("六合", "六冲"):
        result = _evaluate_supported(build_context(chart, "bazi"), "bazi",
                                     ("关系", kind))
        assert result is not None
        assert result[1]["field_exists"] is False, kind
    hits, batch = match_with_batch(
        chart, [_rule("bz.liuhe.zhizhi"), _rule("bz.ditian.tongguan")],
        scope=EvaluationScope("s1", "b1"))
    assert {hit["id"] for hit in hits} == {"bz.liuhe.zhizhi", "bz.ditian.tongguan"}
    assert all("match_record" not in hit for hit in hits)
    assert not batch.has_rule("bz.liuhe.zhizhi")
    assert not batch.has_rule("bz.ditian.tongguan")


def test_l3_unarranged_time_keeps_tiande_match_record():
    payload = _payload(TIANDE_BIRTH)
    payload["time_precision"] = "L3"
    scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart(payload, scope)
    time = chart["pillars"]["time"]
    assert time.get("known") is False
    assert all(time.get(field) is None for field in ("gan", "zhi", "ganzhi"))
    tiande = next(item for item in chart["shensha"]["list"]
                  if item.get("name") == "天德贵人")
    assert tiande["at"][0]["pillar"] == "month"
    assert tiande["at"][0]["unit"] == "干"
    hit = next(item for item in chart["knowledge"]
               if item.get("id") == "bz.tiande")
    record = hit["match_record"]
    assert record["trace"][0]["field_refs"] == ["shensha.list"]
    assert record["trace"][0]["field_exists"] is True
    assert record["trace"][0]["ok"] is True
    assert batch.has_rule("bz.tiande")
    sources = _sources(chart, "bz.tiande")
    assert batch.qualify("bz.tiande", "能回凶作善", sources,
                         scope=scope, system="bazi") is True


@pytest.mark.parametrize("time_pillar", [
    "bad",
    ["未"],
    {"bogus": 1},
    {},
    None,
    {"gan": "癸", "zhi": None, "ganzhi": None},
    {"known": True, "gan": None, "zhi": None, "ganzhi": None},
    {"gan": None, "zhi": None, "ganzhi": None},
], ids=["string", "list", "wrong-key", "empty-object", "none",
        "half-empty", "known-true", "missing-known"])
def test_malformed_time_shapes_fail_closed_and_project_inference(time_pillar):
    chart = build_bazi_chart(_payload(TIANDE_BIRTH))
    chart["pillars"]["time"] = time_pillar
    _assert_tiande_fails_closed(chart)


def test_liuhe_endpoint_component_conflict_has_no_match_record():
    chart = build_bazi_chart(_payload(TONGGUAN_BIRTH))
    assert chart["pillars"]["day"]["zhi"] == "未"
    chart["pillars"]["day"].pop("gan", None)
    chart["pillars"]["day"]["ganzhi"] = "甲子"
    _assert_liuhe_fails_closed(chart)


@pytest.mark.parametrize("year_pillar", [
    {"gan": "甲", "ganzhi": "乙丑"},
    {"bogus": 1},
], ids=["component-conflict", "bogus"])
def test_liuhe_nonendpoint_component_conflict_has_no_match_record(year_pillar):
    chart = build_bazi_chart(_payload(SHUAIWANG_BIRTH))
    chart["pillars"]["year"] = year_pillar
    _assert_liuhe_fails_closed(chart)


def test_malformed_pillar_raises_for_ctx_predicates():
    with pytest.raises(PredicateError, match="该柱不存在或未排"):
        holds({"pillars": {"month": ["未"]}}, "bazi",
              ("十神干", "month", "偏印"))


def test_shensha_predicate_is_bazi_only():
    with pytest.raises(PredicateError, match="神煞谓词只用于八字"):
        holds({}, "ziwei", ("神煞", "天德贵人"))


def test_tiande_source_authority_and_real_chart():
    scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart(_payload(TIANDE_BIRTH), scope)
    rule = _rule("bz.tiande")
    sources = _sources(chart, "bz.tiande")
    assert batch.qualify("bz.tiande", "能回凶作善", sources,
                         scope=scope, system="bazi") is True
    for wrong in ("能回凶", "回凶作善", sources[0]["quote"]):
        assert batch.qualify("bz.tiande", wrong, sources,
                             scope=scope, system="bazi") is False

    modified = copy.deepcopy(sources)
    modified[0]["quote"] += "改"
    assert batch.qualify("bz.tiande", "能回凶作善", modified,
                         scope=scope, system="bazi") is False
    modified = copy.deepcopy(sources)
    modified[0]["edition"] = "别本"
    assert batch.qualify("bz.tiande", "能回凶作善", modified,
                         scope=scope, system="bazi") is False
    for other in (EvaluationScope("s2", "b1"),
                  EvaluationScope("s1", "b2")):
        assert batch.qualify("bz.tiande", "能回凶作善", sources,
                             scope=other, system="bazi") is False
    assert batch.qualify("bz.tiande", "能回凶作善", sources,
                         scope=scope, system="ziwei") is False

    bucket = verified_bucket("bz.tiande")
    assert bucket["state"] == "ok"
    records = bucket["records"] or []
    assert len(records) == 1
    record = records[0]
    assert record["verdict"] == "支持"
    assert record["judged_by"] == "用户本人"
    assert record["judged_at"] == "2026-12-16"
    assert record["anchor"] == "能回凶作善"
    assert record["book"] == "三命通會"
    assert str(record["revision"]) == "2184219"
    paired = pair_sources("bz.tiande", rule.citation.to_dict()["sources"])
    assert paired and paired[0]["matched"] is True
    assert paired[0]["eligible"] is True

    assert lc.LIMITED_CLAIMS["bz.tiande"] == "能回凶作善"
    reviewed = lc.REVIEWED["bz.tiande"]
    assert reviewed["rule_version"] == "d1e3c58b6901d201"
    assert reviewed["system"] == "bazi"
    assert reviewed["segment"] == {
        "book": "三命通會",
        "edition": "维基文库电子本，未与影印本对校",
        "revision": "2184219",
        "paragraph": "卷三·论天月德（天德）",
        "quote_sha256": "1f0bb8ec077453d749037e3809994d992cad4c8da6b69eab0da46c096a98661b",
    }

    hit = next(item for item in chart["knowledge"]
               if item.get("id") == "bz.tiande")
    assert hit["match_record"]["trace"][0]["field_refs"] == ["shensha.list"]
    cards = cards_from({"bazi": chart}, primary="bazi", stats={}, focus="overall")
    card = next(item for item in cards if item.get("id") == "bz.tiande")
    assert card["limited_claim"] == "能回凶作善"


def test_tiande_http_source_both_systems(monkeypatch):
    for systems in (["bazi"], ["bazi", "ziwei"]):
        result = _http_reading(monkeypatch, systems=systems, birth=TIANDE_BIRTH,
                               rule_id="bz.tiande", claim="能回凶作善",
                               anchor=TIANDE_ANCHOR)
        cards = next(section for section in result["report"]["sections"]
                     if section["id"] == "cards")
        item = next(card for card in cards["items"]
                    if card.get("main_claim") == "bz.tiande")
        assert item["publication_status"] == "source", (systems, item)
        assert item["source_claim"] == "能回凶作善"
        assert "**原典支持**：「能回凶作善」" in result["md"]


def test_tongguan_weak_support_and_match_record():
    scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart(_payload(TONGGUAN_BIRTH), scope)
    hit = next(item for item in chart["knowledge"]
               if item.get("id") == "bz.ditian.tongguan")
    record = hit["match_record"]
    assert [(trace["operator"], trace["field_refs"],
             trace["field_exists"], trace["ok"])
            for trace in record["trace"]] == [
        ("关系", ["relations.zhi.chong"], True, True),
        ("关系", ["relations.zhi.liuhe"], True, True),
    ]

    bucket = verified_bucket("bz.ditian.tongguan")
    assert bucket["state"] == "ok"
    records = bucket["records"] or []
    assert len(records) == 2
    assert [item["verdict"] for item in records] == ["弱支持", "弱支持"]
    assert all(item["judged_by"] == "用户本人" for item in records)
    assert all(item["judged_at"] == "2026-12-16" for item in records)
    assert "bz.ditian.tongguan" not in lc.LIMITED_CLAIMS
    assert "bz.ditian.tongguan" not in lc.REVIEWED
    paired = pair_sources("bz.ditian.tongguan",
                          _rule("bz.ditian.tongguan").citation.to_dict()["sources"])
    assert len(paired) == 2
    assert all(item["matched"] is True for item in paired)
    assert all(item["eligible"] is False for item in paired)
    assert all(item["verdict"] == "弱支持" for item in paired)

    sources = _sources(chart, "bz.ditian.tongguan")
    assert batch.qualify("bz.ditian.tongguan", "乃為通關，關通則滿局皆順遂矣",
                         sources, scope=scope, system="bazi") is False


def test_tongguan_http_stays_inference(monkeypatch):
    result = _http_reading(monkeypatch, systems=["bazi"], birth=TONGGUAN_BIRTH,
                           rule_id="bz.ditian.tongguan",
                           claim="乃為通關，關通則滿局皆順遂矣",
                           anchor=TONGGUAN_ANCHOR)
    cards = next(section for section in result["report"]["sections"]
                 if section["id"] == "cards")
    item = next(card for card in cards["items"]
                if card.get("main_claim") == "bz.ditian.tongguan")
    assert item["publication_status"] == "inference"
    assert item["basis"] == "" and item["judgments"] == []
    assert "source_claim" not in item
    assert "**原典支持**" not in result["md"]


def test_shuaiwang_still_source_and_only_two_bazi_rules_are_limited():
    scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart(_payload(SHUAIWANG_BIRTH), scope)
    sources = _sources(chart, "bz.ditian.shuaiwang")
    assert batch.qualify("bz.ditian.shuaiwang", "旺中有衰者存，不可損也",
                         sources, scope=scope, system="bazi") is True
    bucket = verified_bucket("bz.ditian.shuaiwang")
    assert bucket["state"] == "ok"
    assert (bucket["records"] or [])[0]["verdict"] == "支持"

    bazi_ids = {rule.id for rule in rules_for("bazi")}
    limited = {rule_id for rule_id in bazi_ids
               if rule_id in lc.LIMITED_CLAIMS}
    reviewed = {rule_id for rule_id in bazi_ids
                if rule_id in lc.REVIEWED}
    assert limited == {"bz.ditian.shuaiwang", "bz.tiande"}
    assert reviewed == {"bz.ditian.shuaiwang", "bz.tiande"}
    assert direction.validate() == []
