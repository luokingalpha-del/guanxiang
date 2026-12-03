# -*- coding: utf-8 -*-
"""P5-58：八字「格局」六条的守门测试（正官／七杀／正印／正财／偏财／伤官）。

## 为什么单独一份

这批解决的是一个**可量化的缺口**，不是文风问题：真样本实测（`_tools/_scratch/p553/`）
八字原典 0/8 被引，同盘的紫微 5 条被引；八字 32 条里 `topic=事业` **0 条**，
命中的全是偶发神煞。所以这份测试要挡住四类回退：

1. **格又变成没有事业读法**：6 个格必须各有 1 条，且至少一半 `topic=事业`；
2. **引文又变回我们的转写**：判据卡发给写手的是 `citation.text`，
   所以它必须是原典原文的连续子串（`canon.verify_entry` 三方核对）；
3. **格条目又掉出判据卡**：`cards_from()` 每体系只发前 6 条（`MAX_PER_SYSTEM`），
   放在 6 条命中之后等于没写——这条用真盘钉住"格局卡在前 6 张里"；
4. **同向性判定没跟上**：`direction.coverage()` 要求每条有原典落点的条目都判过。

谓词本身的穷举在 `tests/test_knowledge.py::TestBaziPatternPredicate`。
"""

from __future__ import annotations

import pytest

from engine import knowledge
from engine.bazi.engine import build_bazi_chart
from engine.knowledge import canon, direction
from engine.knowledge.provenance import direction_grade
from engine.knowledge.schema import (STATUS_CITED, STRENGTH_CORROBORATE)

# 格名 → (规则 id, topic, 卷次段落)。键与 `engine/bazi/strength.py` 的定格写法一致。
EXPECTED = {
    "正官格": ("bz.geju.zhengguan", "事业", "卷五·论正官"),
    "七杀格": ("bz.geju.qisha", "事业", "卷五·论偏官"),
    "正印格": ("bz.geju.zhengyin", "事业", "卷六·论印绶"),
    "正财格": ("bz.geju.zhengcai", "财务", "卷六·论正财"),
    "偏财格": ("bz.geju.piancai", "财务", "卷六·论偏财"),
    "伤官格": ("bz.geju.shangguan", "事业", "卷六·论伤官"),
}
RULE_IDS = tuple(item[0] for item in EXPECTED.values())

# 6 个真实出生时间（其中 1990-03-15 08:30 是 P5-53 那批真样本用的盘，定格七杀）。
CASES = (
    ("1990-03-15", 8, 30, "female", "七杀格"),
    ("1990-05-20", 14, 30, "male", "伤官格"),
    ("1992-11-03", 9, 10, "female", "正官格"),
    ("1985-06-25", 14, 30, "male", "食神格"),
    ("1997-09-09", 6, 30, "female", "正官格"),
    ("1985-09-03", 8, 5, "male", "正官格"),
)


def _rules(*, only_new: bool = True):
    rules = knowledge.rules_for("bazi")
    return [rule for rule in rules if (rule.id in RULE_IDS) == only_new]


def _rule(rule_id: str):
    return next(rule for rule in _rules() if rule.id == rule_id)


def _chart(date: str, hour: int, minute: int, gender: str) -> dict:
    year, month, day = (int(x) for x in date.split("-"))
    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": year, "month": month, "day": day,
                  "hour": hour, "minute": minute},
        "gender": gender,
        "time_precision": "L0",
        "query_year": 2026,
    })


def _longest_common_run(left: str, right: str) -> str:
    """最长公共子串——用来量"是不是把原句搬来当自己的话"。"""
    best = ""
    previous = [0] * (len(right) + 1)
    for i in range(1, len(left) + 1):
        current = [0] * (len(right) + 1)
        for j in range(1, len(right) + 1):
            if left[i - 1] == right[j - 1]:
                current[j] = previous[j - 1] + 1
                if current[j] > len(best):
                    best = left[i - current[j]:i]
        previous = current
    return best


class TestTable:
    def test_six_ge_each_has_one_rule(self):
        assert len(_rules()) == len(EXPECTED) == 6

    def test_every_pattern_name_is_a_cell_of_the_mapping(self):
        from engine.bazi.strength import PATTERN_BY_SHISHEN

        known = set(PATTERN_BY_SHISHEN.values()) | {"建禄格", "羊刃格"}
        for rule in _rules():
            assert len(rule.when) == 1, rule.id
            assert rule.when[0][0] == "格局", rule.id
            assert rule.when[0][1] in known, rule.id
            assert rule.when[0][1] in EXPECTED, rule.id

    def test_topic_distribution_has_at_least_half_career(self):
        """当前八字侧事业类此前是 0 条；这批一半以上必须落在事业上。"""
        topics = [rule.topic for rule in _rules()]
        assert topics.count("事业") >= 3, topics
        assert topics.count("事业") >= len(topics) / 2, topics
        for pattern, (rule_id, topic, _juan) in EXPECTED.items():
            assert _rule(rule_id).topic == topic, pattern

    def test_every_claim_names_a_cost(self):
        """反巴纳姆的机器判据：写不出代价的句子不配进表。"""
        for rule in _rules():
            assert "代价" in rule.claim, rule.id
            assert rule.claim.endswith("。"), rule.id

    def test_every_counter_states_the_failure_condition(self):
        """`counter` 必须是"什么情况下这条不成立"，不是又夸一遍。"""
        for rule in _rules():
            assert "失效条件" in rule.counter, rule.id
            assert len(rule.counter) >= 40, rule.id

    def test_claim_and_counter_do_not_copy_the_source_sentence(self):
        """原句归 `citation.text`／`Source.quote`，读法要自己写（阈值 8 字）。"""
        for rule in _rules():
            quote = rule.citation.sources[0].quote
            for field_name in ("claim", "counter"):
                run = _longest_common_run(getattr(rule, field_name), quote)
                assert len(run) < 8, (rule.id, field_name, run)


class TestCitation:
    @pytest.mark.parametrize("pattern", sorted(EXPECTED))
    def test_text_is_a_verbatim_clause_of_the_cited_paragraph(self, pattern):
        """`citation.text` 必须是那段原文的连续子串——判据卡把它当原文发出去。"""
        rule_id, _topic, juan = EXPECTED[pattern]
        rule = _rule(rule_id)
        source = rule.citation.sources[0]
        assert source.paragraph == juan, rule.id
        assert rule.citation.text in source.quote, (rule.id, rule.citation.text)
        assert len(rule.citation.text.strip()) >= 8, rule.id

    @pytest.mark.parametrize("pattern", sorted(EXPECTED))
    def test_citation_passes_the_three_way_check(self, pattern):
        """键在索引里 + sha256 对得上 + 引文能在整卷快照里逐字找到。"""
        rule_id, _topic, _juan = EXPECTED[pattern]
        source = _rule(rule_id).citation.sources[0]
        assert canon.verify_entry(source.book, source.paragraph, source.quote) == []

    def test_status_level_and_strength_are_the_declared_ones(self):
        """只有一部书 → `cited`；格只说明结构 → 旁证，不是主证。"""
        for rule in _rules():
            citation = rule.citation
            assert citation.status == STATUS_CITED, rule.id
            assert citation.level == "通行说法", rule.id
            assert citation.verified is False, rule.id
            assert len(citation.sources) == 1, rule.id
            assert citation.validate() == [], (rule.id, citation.validate())
            assert rule.strength == STRENGTH_CORROBORATE, rule.id

    def test_book_name_carries_no_volume(self):
        for rule in _rules():
            for source in rule.citation.sources:
                assert "卷" not in source.book, rule.id


class TestDirection:
    """同向性：这批 6 条全部判过，且判定必须落在它们引的那一段上。"""

    @pytest.mark.parametrize("pattern", sorted(EXPECTED))
    def test_every_rule_is_judged_on_the_cited_paragraph(self, pattern):
        rule_id, _topic, juan = EXPECTED[pattern]
        record = direction.verdict_for(rule_id)
        assert record is not None, f"{rule_id} 没判过：K7 会报缺口"
        assert record["paragraph"] == juan, rule_id
        assert record["verdict"] == direction.VERDICT_WEAK, rule_id
        assert "缺" in record["why"], rule_id

    def test_grades_are_partial_support_not_verbatim(self):
        """判的是「原文支持一半」：档位就该是原典部分支持，不许写成原典直引。"""
        for rule_id in RULE_IDS:
            assert direction_grade(rule_id) == "原典部分支持", rule_id

    def test_registry_validates_clean_and_covers_every_locator(self):
        assert direction.validate() == []
        coverage = direction.coverage()
        assert coverage["missing"] == (), coverage["missing"]
        judged = set(direction.load())
        for rule_id in RULE_IDS:
            assert rule_id in judged, f"{rule_id} 不在登记表里"


class TestRealCharts:
    """6 个真实出生时间：定格命中、引文可核、卡在前 6 张。"""

    @pytest.mark.parametrize("case", CASES)
    def test_real_chart_hits_its_own_pattern(self, case):
        date, hour, minute, gender, pattern = case
        chart = _chart(date, hour, minute, gender)
        assert chart["pattern"]["selected"] == pattern, (date, chart["pattern"])
        hits = [item for item in chart["knowledge"] if item["id"] in RULE_IDS]
        if pattern in EXPECTED:
            assert len(hits) == 1, (date, [item["id"] for item in hits])
            assert hits[0]["id"] == EXPECTED[pattern][0], date
            assert hits[0]["origin"]["verdict"] == direction.VERDICT_WEAK, date
            assert hits[0]["evidence"]["paragraph"] == EXPECTED[pattern][2], date
        else:
            # 食神格没有对应条目：不许硬拿别的格顶（判不出就是判不出）。
            assert hits == [], (date, [item["id"] for item in hits])

    @pytest.mark.parametrize("case", CASES)
    def test_pattern_card_reaches_the_writer(self, case):
        """判据卡每体系上限 6 张：格局卡必须在里面，否则写了等于没写。"""
        from engine.reading.judgment_cards import MAX_PER_SYSTEM, cards_from

        date, hour, minute, gender, pattern = case
        chart = _chart(date, hour, minute, gender)
        cards = cards_from({"bazi": chart})
        assert len(cards) <= MAX_PER_SYSTEM
        ids = [card["id"] for card in cards]
        if pattern in EXPECTED:
            assert EXPECTED[pattern][0] in ids, (date, pattern, ids)
        else:
            assert not any(ident in RULE_IDS for ident in ids), (date, ids)

    def test_all_six_rules_are_reachable_on_real_charts(self):
        """6 个格都要能在一批真实日期上被定格选中，不能有死条目。"""
        seen: set[str] = set()
        for year in (1988, 1990):
            for month in range(1, 13):
                for day in (5, 15, 25):
                    chart = build_bazi_chart({
                        "calendar_type": "solar",
                        "birth": {"year": year, "month": month, "day": day,
                                  "hour": 12, "minute": 0},
                        "gender": "male", "time_precision": "L0"})
                    seen.update(item["id"] for item in chart["knowledge"]
                                if item["id"] in RULE_IDS)
        assert seen == set(RULE_IDS), sorted(set(RULE_IDS) - seen)
