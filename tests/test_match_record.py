# -*- coding: utf-8 -*-
from __future__ import annotations

from engine.knowledge import match as knowledge_match
from engine.knowledge import match_record as mr
from engine.knowledge.match import PredicateError, holds, match
from engine.knowledge.match_record import build_context, snapshot_id
from engine.knowledge.schema import Citation, Rule


def _rule(rule_id="bz.example", when=(("十神干", "month", "偏印"),), system="bazi"):
    return Rule(id=rule_id, system=system, when=when, claim="先找改法",
                counter="硬扛时不成立", citation=Citation(level="cited", text="原文"))


def test_p1a_generates_record_only_from_match():
    chart = {"pillars": {"month": {"shishen_gan": "偏印"}}}
    hit = match(chart, [_rule()])[0]
    record = hit["match_record"]
    assert record["evaluated"] is True
    assert record["trace"][0]["observed"] == "偏印"
    assert record["evaluation_snapshot_id"] and record["evaluation_record_id"]
    assert not hasattr(mr, "build")


def test_cross_chart_cannot_repackage_a_record():
    a = {"pillars": {"month": {"shishen_gan": "偏印"}}}
    b = {"pillars": {"month": {"shishen_gan": "正印"}}}
    assert match(a, [_rule()])
    assert not match(b, [_rule()])
    assert not hasattr(mr, "build")


def test_explicit_wrong_kind_and_iterator_input():
    chart = {"pillars": {"month": {"shishen_gan": "偏印"}}}
    wrong = match(chart, [_rule()], kind="ziwei")
    assert wrong and "match_record" not in wrong[0]
    chinese = match(chart, [_rule()], kind="八字")
    assert chinese and chinese[0]["match_record"]["system"] == "bazi"
    iterator = match(chart, iter([_rule()]))
    assert iterator and iterator[0]["match_record"]["rule_id"] == "bz.example"


def test_unsupported_predicate_keeps_legacy_hit_without_record():
    chart = {"shensha": {"list": [{"name": "天乙贵人"}]}}
    rule = _rule(rule_id="bz.shensha", when=(("神煞", "天乙贵人"),))
    hit = match(chart, [rule])[0]
    assert "match_record" not in hit


def test_ziwei_star_paths_and_empty_vs_invalid_major_stars():
    chart = {"palaces": [{"name": "命宫", "major_stars": [{"name": "紫微"}],
                           "minor_stars": [], "adjective_stars": []}]}
    star_rule = _rule(rule_id="zw.star", system="ziwei",
                      when=(("宫有星", "命宫", "紫微"),))
    record = match(chart, [star_rule])[0]["match_record"]
    refs = record["trace"][0]["field_refs"]
    assert "palaces[命宫].major_stars[].name" in refs

    empty = {"palaces": [{"name": "命宫", "major_stars": []}]}
    empty_rule = _rule(rule_id="zw.empty", system="ziwei",
                       when=(("宫无主星", "命宫"),))
    assert match(empty, [empty_rule])[0]["match_record"]["trace"][0]["field_exists"]
    for bad in (None, False):
        broken = {"palaces": [{"name": "命宫", "major_stars": bad}]}
        assert match(broken, [empty_rule])
        assert "match_record" not in match(broken, [empty_rule])[0]
    for bad in (None, False, [], [None], ["紫微"], [{}]):
        broken = {"palaces": [{"name": "命宫", "major_stars": bad}]}
        hit = match(broken, [empty_rule])
        if bad in (None, False):
            assert hit and "match_record" not in hit[0]
        elif bad == []:
            assert hit and hit[0]["match_record"]["trace"][0]["field_exists"]
        else:
            assert not hit
    nonsense = {"palaces": [{"name": "命宫", "major_stars": "oops"}]}
    assert not match(nonsense, [empty_rule])
    missing = {"palaces": [{"name": "命宫"}]}
    assert match(missing, [empty_rule])
    assert "match_record" not in match(missing, [empty_rule])[0]


def test_p1b_snapshot_is_whitelisted_and_rule_independent():
    chart = {"pillars": {"month": {"shishen_gan": "偏印"},
                                "year": {"shishen_gan": "偏印"}},
             "day_master_strength": {"verdict": "身弱"}, "knowledge": []}
    year_rule = _rule(rule_id="bz.year", when=(("十神干", "year", "偏印"),))
    month_rule = _rule(rule_id="bz.month", when=(("十神干", "month", "偏印"),))
    a = match(chart, [year_rule])[0]["match_record"]["evaluation_snapshot_id"]
    b = match(chart, [month_rule])[0]["match_record"]["evaluation_snapshot_id"]
    assert a == b
    changed = {**chart, "pillars": {**chart["pillars"],
                                    "month": {"shishen_gan": "正印"}}}
    assert match(changed, [year_rule])[0]["match_record"]["evaluation_snapshot_id"] != a
    metadata = {**chart, "knowledge": [{"noise": 1}]}
    assert match(metadata, [year_rule])[0]["match_record"]["evaluation_snapshot_id"] == a
    assert snapshot_id(build_context(chart, "bazi"), "bazi") != snapshot_id(
        build_context(chart, "ziwei"), "ziwei")


def test_p1b_record_is_frozen_against_chart_mutation():
    chart = {"palaces": [{"name": "命宫", "major_stars": [{"name": "紫微"}],
                           "minor_stars": [], "adjective_stars": []}]}
    rule = _rule(rule_id="zw.star", system="ziwei",
                 when=(("宫有星", "命宫", "紫微"),))
    record = match(chart, [rule])[0]["match_record"]
    before = repr(record)
    chart["palaces"][0]["major_stars"].append({"name": "天机"})
    assert repr(record) == before


def test_p1b_field_refs_are_real_and_nested_display_is_excluded():
    chart = {"pillars": {"month": {"shishen_gan": "偏印"}}}
    cn = _rule(rule_id="bz.cn", when=(("十神干", "月", "偏印"),))
    hit = match(chart, [cn])[0]
    assert hit["match_record"]["trace"][0]["field_refs"] == ["pillars[month].shishen_gan"]
    ziwei = {"palaces": [{"name": "命宫", "major_stars": [{"name": "紫微", 'display': 'x'}],
                           "minor_stars": [], "adjective_stars": []}]}
    rule = _rule(rule_id="zw.star", system="ziwei",
                 when=(("宫有星", "命宫", "紫微"),))
    base = match(ziwei, [rule])[0]["match_record"]["evaluation_snapshot_id"]
    ziwei["palaces"][0]["major_stars"][0]["display"] = "changed"
    again = match(ziwei, [rule])[0]["match_record"]["evaluation_snapshot_id"]
    assert base == again


def test_p1b_mutation_during_origin_cannot_change_evaluation(monkeypatch):
    from engine.knowledge import direction
    chart = {"pillars": {"month": {"shishen_gan": "偏印"}}}
    original = direction.payload
    def mutate(rule_id):
        chart["pillars"]["month"]["shishen_gan"] = "正印"
        return original(rule_id)
    monkeypatch.setattr(direction, "payload", mutate)
    hit = match(chart, [_rule()])
    assert hit and hit[0]["match_record"]["trace"][0]["observed"] == "偏印"
    assert hit[0]["match_record"]["evaluation_snapshot_id"] == snapshot_id(
        build_context({"pillars": {"month": {"shishen_gan": "偏印"}}}, "bazi"), "bazi")


def test_p1b_projection_and_snapshot_run_once_per_system(monkeypatch):
    import engine.knowledge.match_record as mr
    from engine.knowledge.match import match as _m
    chart = {"pillars": {"month": {"shishen_gan": "偏印"},
                                "year": {"shishen_gan": "偏印"}}}
    calls = {"context": 0, "snapshot": 0}
    real_context = mr.build_context
    real_snapshot = mr.snapshot_id
    def context(chart, system):
        calls["context"] += 1
        return real_context(chart, system)
    def snapshot(context, system):
        calls["snapshot"] += 1
        return real_snapshot(context, system)
    monkeypatch.setattr(mr, "build_context", context)
    monkeypatch.setattr(mr, "snapshot_id", snapshot)
    chart["shensha"] = {"list": [{"name": "天乙贵人"}]}
    rules = [_rule(rule_id="bz.y", when=(("十神干", "year", "偏印"),)),
             _rule(rule_id="bz.m", when=(("十神干", "month", "偏印"),)),
             _rule(rule_id="bz.mix", when=(("十神干", "month", "偏印"),
                                          ("神煞", "天乙贵人")))]
    hits = _m(chart, rules)
    assert len(hits) == 3 and all("match_record" in hit for hit in hits[:2])
    assert "match_record" not in hits[2]
    assert calls == {"context": 1, "snapshot": 1}
    assert hits[0]["match_record"]["evaluation_snapshot_id"] == hits[1]["match_record"]["evaluation_snapshot_id"]


def test_missing_pillar_vs_existing_pillar_missing_leaf():
    from engine.knowledge.match import PredicateError
    existing = {"pillars": {"month": {"ganzhi": "甲子"}}}
    assert holds(existing, "bazi", ("十神干", "month", "偏印")) is False
    assert not match(existing, [_rule()])
    missing = {"pillars": {"year": {"shishen_gan": "偏印"}}}
    try:
        holds(missing, "bazi", ("十神干", "month", "偏印"))
    except PredicateError:
        pass
    else:
        raise AssertionError("缺柱应保持异常")


def test_unarranged_pillar_matches_head_exception():
    from engine.knowledge.match import PredicateError
    for month in ({}, None):
        chart = {"pillars": {"month": month}}
        try:
            holds(chart, "bazi", ("十神干", "month", "偏印"))
        except PredicateError:
            pass
        else:
            raise AssertionError("未排/空柱应保持异常")
        try:
            match(chart, [_rule()])
        except PredicateError:
            pass
        else:
            raise AssertionError("match 也应在未排/空柱时报错")


def test_unknown_predicate_and_cross_system_still_raise():
    chart = {"pillars": {"month": {"shishen_gan": "偏印"}}}
    try:
        holds(chart, "bazi", ("未知", "x"))
    except PredicateError:
        pass
    else:
        raise AssertionError("未知谓词应报错")
    try:
        holds(chart, "ziwei", ("十神干", "month", "偏印"))
    except PredicateError:
        pass
    else:
        raise AssertionError("跨体系应报错")