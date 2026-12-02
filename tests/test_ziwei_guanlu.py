# -*- coding: utf-8 -*-
"""P5-35 紫微官禄宫判据：让事业方向也有原典材料可用。

## 这批解决的问题（Fact）

本机实测：`bazi.knowledge` 10 条、`ziwei.knowledge` **1 条**、`astro` **0 条**。
用户点的第一个方向是事业，而紫微的规则只覆盖「命宫主星」——事业方向能用的判据只有那 1 条。
写手等于没有紫微的原典材料。

## 测试守的是什么

1. **覆盖存在**：官禄宫十四主星各有一条规则（不然某颗星在官禄就等于没材料）。
2. **真的会命中**：拿真盘跑，该命中就命中；空宫走另一条。
3. **分档不许美化**：原文直言官禄的三条（廉貞/巨門/天相）才是「主证」，
   其余只论星性的必须是「旁证」。这条是这批最容易做假的地方——
   把 14 条一律标主证，账面立刻好看，但那是拿星性冒充官禄断语。
4. **同向性必须已判**：有原典落点就得判过（docs/67），判过才有档位可言。
"""

from __future__ import annotations

import datetime as dt

import pytest

from api.deps import get_engines
from engine import knowledge
from engine.knowledge import direction
from engine.knowledge.schema import STRENGTH_CORROBORATE, STRENGTH_MAIN
from engine.orchestrator.oneshot import ReadingRequest, _charts_of

STARS = ("紫微", "天机", "太阳", "武曲", "天同", "廉贞", "天府", "太阴",
         "贪狼", "巨门", "天相", "天梁", "七杀", "破军")

# 原文**直言官禄**的三条，与只论星性的十一条分开。判据见各自的 counter。
LITERAL = {"zw.lianzhen.guanlu", "zw.jumen.guanlu", "zw.tianxiang.guanlu"}


def _guanlu_rules():
    return [rule for rule in knowledge.rules_for("ziwei")
            if rule.id.endswith(".guanlu")]


def _chart(slots: dict) -> dict:
    engines = get_engines()
    return _charts_of(ReadingRequest(mode="chart", slots=slots), engines,
                      dt.date(2026, 12, 2))["ziwei"]


# 官禄宫有主星(七杀) / 官禄宫空宫，两张真盘
WITH_STAR = {"birth_date": "1990-05-17", "hour": 14, "minute": 30,
             "time_precision": "L0", "gender": "female", "birthplace": "杭州",
             "calendar_type": "solar"}
EMPTY = {"birth_date": "1985-09-03", "hour": 8, "minute": 5,
         "time_precision": "L0", "gender": "male", "birthplace": "北京",
         "calendar_type": "solar"}


class TestCoverage:
    def test_every_main_star_has_a_career_rule(self):
        got = {rule.when[0][2] for rule in _guanlu_rules() if rule.when[0][0] == "宫有星"}
        assert got == set(STARS), f"官禄宫缺这几颗星的材料：{set(STARS) - got}"

    def test_every_career_rule_points_at_the_career_palace(self):
        for rule in _guanlu_rules():
            assert rule.when[0][1] == "官禄", rule.id

    def test_career_rules_are_tagged_as_career(self):
        # 分方向渲染靠 topic；写错就落不进事业那一栏
        for rule in _guanlu_rules():
            assert rule.topic == "事业", rule.id


class TestGradingIsNotBeautified:
    def test_only_the_literal_three_are_main_evidence(self):
        main = {rule.id for rule in _guanlu_rules() if rule.strength == STRENGTH_MAIN}
        assert main == LITERAL, (
            "原文只论星性的那几条不许标「主证」——那是拿星性冒充官禄断语")

    def test_the_rest_are_corroborating_only(self):
        rest = [rule for rule in _guanlu_rules() if rule.id not in LITERAL]
        assert rest, "分组空了说明规则表变了"
        for rule in rest:
            assert rule.strength == STRENGTH_CORROBORATE, rule.id

    def test_non_literal_rules_admit_the_gap_in_counter(self):
        """只论星性的条目必须在 counter 里点明「原文没讲官禄宫」这件事。"""
        for rule in _guanlu_rules():
            if rule.id in LITERAL or rule.when[0][0] != "宫有星":
                continue
            assert "官禄" in rule.counter or "原文" in rule.counter, (
                f"{rule.id}: counter 没有交代这层落差")


class TestDirectionIsJudged:
    def test_every_career_rule_with_a_locator_is_judged(self):
        for rule in _guanlu_rules():
            if not rule.citation.sources[0].is_canonical:
                continue          # 空宫那条是本工具推演，没有落点要判
            record = direction.verdict_for(rule.id) or {}
            assert record.get("verdict") in direction.VERDICTS, f"{rule.id} 没判同向性"
            assert record.get("anchor"), f"{rule.id} 的判定没有锚句"

    def test_weak_verdicts_say_what_is_missing(self):
        for rule in _guanlu_rules():
            if not rule.citation.sources[0].is_canonical:
                continue
            for record in direction._as_records(direction.load().get(rule.id) or []):
                if record.get("verdict") == direction.VERDICT_WEAK:
                    assert "缺" in record["why"], rule.id


class TestItActuallyFires:
    def test_a_chart_with_a_career_star_gets_that_rule(self):
        chart = _chart(WITH_STAR)
        ids = {item["id"] for item in chart.get("knowledge") or []}
        assert "zw.qisha.guanlu" in ids, ids

    def test_an_empty_career_palace_gets_the_derived_rule(self):
        chart = _chart(EMPTY)
        ids = {item["id"] for item in chart.get("knowledge") or []}
        assert "zw.kong.palace.guanlu" in ids, ids

    def test_the_empty_palace_rule_declares_it_is_derived(self):
        """空宫取对宫是**本盘结构事实**，不是典籍原文——出处必须老实说是推演。"""
        rule = next(r for r in _guanlu_rules() if r.id == "zw.kong.palace.guanlu")
        source = rule.citation.sources[0]
        assert not source.is_canonical
        assert "不是典籍原文" in rule.citation.sources[0].book or not source.paragraph

    @pytest.mark.parametrize("slots", [WITH_STAR, EMPTY])
    def test_career_material_is_no_longer_thin(self, slots):
        """两张盘至少各有一条与事业相关的判据可用（此前是 0–1 条）。"""
        chart = _chart(slots)
        career = [item for item in chart.get("knowledge") or []
                  if (item.get("topic") or "") == "事业"]
        assert career, [item.get("id") for item in chart.get("knowledge") or []]
