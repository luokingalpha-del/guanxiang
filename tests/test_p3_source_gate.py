# -*- coding: utf-8 -*-
from __future__ import annotations

from engine.knowledge import rules_for
from engine.knowledge.limited_claims import limited_claim
from engine.knowledge.match_record import BatchEvaluationError, EvaluationScope
from engine.knowledge.match import match
from engine.knowledge.source_support import pair_sources


def _rule():
    return next(rule for rule in rules_for("bazi")
                if rule.id == "bz.ditian.shuaiwang")


def _chong():
    return {"type": "六冲", "pair": "子午",
            "at": [{"pillar": "year", "label": "年支", "char": "子"},
                   {"pillar": "day", "label": "日支", "char": "午"}],
            "text": "年支子与日支午相冲"}


def _chart(verdict="身强", chong=None):
    return {"pillars": {"year": {"zhi": "子", "shishen_gan": "偏印"},
                                "day": {"zhi": "午", "shishen_gan": "正印"}},
            "day_master_strength": {"verdict": verdict},
            "relations": {"zhi": {"chong": [_chong()] if chong is None else chong}}}


def test_p3_single_rule_has_match_record_and_verified_source():
    rule = _rule()
    hit = match(_chart(), [rule])[0]
    record = hit["match_record"]
    assert [item["operator"] for item in record["trace"]] == ["日主旺衰", "关系"]
    assert all(item["ok"] for item in record["trace"])
    assert limited_claim(rule.id) == "旺中有衰者存，不可損也"
    paired = pair_sources(rule.id, rule.citation.to_dict()["sources"])
    assert paired and paired[0]["matched"] and paired[0]["eligible"]


def test_real_bazi_chart_calls_relations_once_and_matches(monkeypatch):
    import engine.bazi.engine as bazi_engine
    from engine.bazi.engine import build_bazi_chart
    calls = {"n": 0}
    original = bazi_engine.relations
    def wrapped(pillars):
        calls["n"] += 1
        return original(pillars)
    monkeypatch.setattr(bazi_engine, "relations", wrapped)
    chart = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026})
    assert calls["n"] == 1
    hit = match(chart, [_rule()])
    assert hit and "match_record" in hit[0]
    assert calls["n"] == 1


def test_p3_chong_table_comes_from_relations_module(monkeypatch):
    from engine.bazi import relations as bazi_relations
    monkeypatch.setattr(bazi_relations, "ZHI_CHONG",
                        tuple(bazi_relations.ZHI_CHONG) + (frozenset("子丑"),))
    chart = _chart(chong=[{**_chong(), "pair": "子丑",
                           "at": [{"pillar": "year", "char": "子"},
                                  {"pillar": "day", "char": "丑"}]}])
    chart["pillars"]["day"]["zhi"] = "丑"
    hit = match(chart, [_rule()])
    assert hit and "match_record" in hit[0]


def test_p3b1_real_build_with_scope_is_one_evaluation(monkeypatch):
    import engine.bazi.engine as bazi_engine
    from engine.bazi.engine import build_bazi_chart
    calls = {"relations": 0, "knowledge": 0}
    original_relations = bazi_engine.relations
    original_match = bazi_engine.knowledge.match_with_batch
    def relations(pillars):
        calls["relations"] += 1
        return original_relations(pillars)
    def match(kind, chart, scope):
        calls["knowledge"] += 1
        return original_match(kind, chart, scope)
    monkeypatch.setattr(bazi_engine, "relations", relations)
    monkeypatch.setattr(bazi_engine.knowledge, "match_with_batch", match)
    chart, batch = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026},
        EvaluationScope("s1", "b1"))
    assert isinstance(chart, dict) and calls == {"relations": 1, "knowledge": 1}
    assert batch.has_rule("bz.ditian.shuaiwang")
    assert not hasattr(batch, "_add")
    old_shape = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0", "query_year": 2026})
    assert isinstance(old_shape, dict)


def test_p3b1_scope_strict_and_no_rule_version_mix():
    from dataclasses import replace
    from engine.knowledge.match import match_with_batch
    rule = _rule()
    for session, batch in ((None, None), (True, "b"), ("", "b"), ("s", " ")):
        try:
            EvaluationScope(session, batch)
        except ValueError:
            pass
        else:
            raise AssertionError("scope must reject non-text/blank ids")
    context = EvaluationScope("s1", "b1")
    hits, batch = match_with_batch(_chart(verdict="身弱"), [rule], scope=context)
    assert not hits and not batch.has_rule(rule.id)
    new_version = replace(rule, when=(("日主旺衰", "身强"),))
    no_hit_version = replace(rule, when=(("日主旺衰", "身弱"),))
    for versions in ([rule, new_version], [rule, no_hit_version], [no_hit_version, rule]):
        try:
            match_with_batch(_chart(), versions,
                             scope=EvaluationScope("s1", "b2"))
        except BatchEvaluationError:
            pass
        else:
            raise AssertionError("same rule two versions must be rejected")


def test_p3b1r_query_is_nonreconstructible_and_isolated():
    from dataclasses import replace
    import copy
    from engine.bazi.engine import build_bazi_chart
    context = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026}, context)
    try:
        replace(batch, _scope=EvaluationScope("s2", "b2"))
    except TypeError:
        pass
    else:
        raise AssertionError("query must not be replaceable")
    audit = batch.audit()
    audit["rules"].append({"rule_id": "fake"})
    audit["session_id"] = "changed"
    assert batch.has_rule("bz.ditian.shuaiwang")
    assert not batch.has_rule("fake")
    # Query is intentionally not copyable via copy.copy; same reference only.
    assert batch.has_rule("bz.ditian.shuaiwang")
    try:
        batch.has_rule = lambda rule_id: True
    except AttributeError:
        pass
    else:
        raise AssertionError("query must be read-only")


def test_p3b2_query_qualifies_exact_claim_and_segment():
    from engine.bazi.engine import build_bazi_chart
    rule = _rule()
    scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026}, scope)
    sources = rule.citation.to_dict()["sources"]
    claim = limited_claim(rule.id)
    assert batch.qualify(rule.id, claim, sources, scope=scope) is True
    assert batch.qualify(rule.id, claim + "加一句", sources, scope=scope) is False
    assert batch.qualify("other.rule", claim, sources, scope=scope) is False
    assert batch.qualify(rule.id, claim, sources,
                         scope=EvaluationScope("s2", "b1")) is False
    assert batch.qualify(rule.id, claim, sources,
                         scope=EvaluationScope("s1", "b2")) is False
    try:
        batch.qualify(rule.id, claim, sources)
    except TypeError:
        pass
    else:
        raise AssertionError("scope is required")
    assert batch.qualify(rule.id, claim, sources, scope=None) is False
    assert batch.qualify(rule.id, claim, sources, scope={"session_id": "s1",
                                                         "batch_id": "b1"}) is False
    class FakeScope(EvaluationScope):
        pass
    assert batch.qualify(rule.id, claim, sources,
                         scope=FakeScope("s1", "b1")) is False
    from engine.knowledge.match import match_with_batch
    weak_scope = EvaluationScope("s1", "b2")
    _, weak_batch = match_with_batch(_chart(verdict="身弱"), [rule],
                                     scope=weak_scope)
    assert weak_batch.qualify(rule.id, claim, sources, scope=weak_scope) is False


def test_p3_relation_display_text_does_not_change_snapshot():
    rule = _rule()
    a = _chart()
    b = _chart()
    b["relations"]["zhi"]["chong"][0]["text"] = "changed display text"
    snap_a = match(a, [rule])[0]["match_record"]["evaluation_snapshot_id"]
    snap_b = match(b, [rule])[0]["match_record"]["evaluation_snapshot_id"]
    assert snap_a == snap_b


def test_p3_negative_chart_has_no_source_proof():
    rule = _rule()
    assert not match(_chart(verdict="身弱"), [rule])
    assert not match(_chart(chong=[]), [rule])
    for bad in (True, "子午", [{}], [{"pair": "子丑", "at": [{"pillar": "year", "char": "子"}]}],
                [{**_chong(), "at": True}],
                [{**_chong(), "at": [_chong()["at"][0], None]}]):
        hit = match(_chart(chong=bad), [rule])
        assert hit and "match_record" not in hit[0]
    assert limited_claim("bz.not.reviewed") is None
