"""星座入口的知识层（`engine/knowledge/rules_zodiac.py`）守门测试。

为什么单独一个文件：这一批在体系上不属于八字/紫微——另一个 board（`zodiac`）、
另一个谓词（`("太阳星座", 星座名)`）、另一套出处（西方占星在本仓没有底本）。
所以 `test_knowledge_sources.py` / `test_knowledge_schema_p41.py` 里那两个钉存量的
加法式（49 + 9 + 3 + 15）**刻意不含它**：那两条守的是命盘条目，改它们等于把两个体系
塞进一个分母。本文件守星座这一批，判据仍是同一套，只是逐条针对这里的事实：

1. **形状**：claim 带代价、counter 带失效条件、每条都能被谓词命中；
2. **不许巴纳姆**：`claim` 必须点名代价（机器判据是 `"代价" in claim`）——
   巴纳姆句（"你外表热情内心敏感"）写不出代价，所以这条能挡住它；
3. **出处**：全部标注式收录（泛称 / `independent=False` / 无段落无引文 / 永不升档），
   且 `counter` 末尾点明「原书未收 / 无底本」；
4. **不许有同向性判定**：没有原典落点的条目若在 `direction.json` 里有一条判定，
   就是替原书认领一句它没说过的话（`docs/67`）。

反证（本仓惯例）：用 `dataclasses.replace` 造"下一个人最容易写出来的坏版本"，
断言它当场红。不改模块常量、不 monkeypatch——被测试改过的常量会漏到下一条测试里，
那正是"测试自己制造假绿"的来源。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from engine import knowledge
from engine.knowledge import direction
from engine.knowledge.match import PredicateError
from engine.knowledge.rules_zodiac import RULES, ZODIAC_TONGXING
from engine.knowledge.schema import (ATTRIBUTION_MARKERS, LEVEL_COMMON,
                                     STATUS_CITED, STATUS_CORROBORATED,
                                     STATUS_RANK, STATUS_VERIFIED,
                                     STRENGTH_CORROBORATE, STRENGTH_MAIN)
from engine.orchestrator.llm_writer import FIELDS, build_payload
from engine.reading.verify import check_anchors
from engine.zodiac import knowledge as zodiac

SIGNS = zodiac.ORDER

# 断语里不许出现的宿命式表述（与 `test_knowledge.py` 同一张清单）。
FATE_WORDS = ("注定", "一定", "必然", "逃不掉", "无法改变", "肯定会", "一生")

# 每条条目必须申报的两件事：代价（不许只讲好处）、出处（无底本必须说出来）。
COST_MARK = "代价"
NO_BASE_MARKS = ("原书未收", "无底本")

# 本批的条数与主题分布。写成加法式而不是一个大数字：数字会随批次漂移，
# 而"哪一批加了几条"是能查的事（`test_knowledge_schema_p41.py` 的注释写了同一个理由）。
#   12 星座 × 2（性格 + 关系）= 24
#   P5-37 又给每个星座补 1 条「工作里会怎样」 = +12
EXPECTED_TOTAL = 12 * 2 + 12
EXPECTED_TOPICS = {"性格", "关系", "事业"}


def _by_sign() -> dict[str, list]:
    out: dict[str, list] = {sign: [] for sign in SIGNS}
    for rule in RULES:
        out[rule.when[0][1]].append(rule)
    return out


def _claim_problems(claim: str) -> list[str]:
    """`claim` 的两条机器判据（巴纳姆护栏）。测试里对真实条目与反例都用它。"""
    problems: list[str] = []
    if not claim.endswith("。"):
        problems.append("claim 没有以句号结尾")
    if COST_MARK not in claim:
        problems.append("claim 没有点名代价：只讲好处的句子就是巴纳姆")
    for word in FATE_WORDS:
        if word in claim:
            problems.append(f"claim 用了宿命式表述：{word}")
    if len(claim) < 20:
        problems.append(f"claim 只有 {len(claim)} 字：短到这种程度基本是口号")
    return problems


class TestShape:
    def test_the_total_is_the_documented_additive_form(self):
        assert len(RULES) == EXPECTED_TOTAL, (
            "星座条目的加式变了：12 星座 × 2（性格、关系）＝ 24，"
            "P5-37 再给每个星座补 1 条工作＝ +12，合计 36。"
            "加条目请改这个加式（加一项），不要换成一个大数字")

    def test_every_sign_is_covered_with_three_topics(self):
        by_sign = _by_sign()
        for sign, rules in by_sign.items():
            topics = {rule.topic for rule in rules}
            assert topics == EXPECTED_TOPICS, (sign, sorted(topics))
            assert len(rules) == 3, (sign, len(rules))

    def test_ids_are_unique_and_namespaced(self):
        ids = [rule.id for rule in RULES]
        assert len(ids) == len(set(ids))
        for rule in RULES:
            assert rule.id.startswith("zd."), rule.id
            assert rule.system == "zodiac", rule.id

    def test_every_claim_names_its_cost(self):
        bad = {rule.id: _claim_problems(rule.claim) for rule in RULES
               if _claim_problems(rule.claim)}
        assert not bad, f"这些条目的 claim 不合格：{bad}"

    def test_every_counter_states_the_failure_condition_and_the_missing_base(self):
        for rule in RULES:
            assert len(rule.counter) >= 8, f"{rule.id} 的反例太短，等于没有反例"
            for mark in NO_BASE_MARKS:
                assert mark in rule.counter, (
                    f"{rule.id} 的 counter 没有点明「{mark}」："
                    "没有底本这件事必须写在条目里，不能留给读者猜")

    def test_topics_come_from_the_existing_vocabulary(self):
        assert {rule.topic for rule in RULES} == EXPECTED_TOPICS

    def test_strength_follows_the_one_position_limit(self):
        """性格＝主证，关系/事业＝旁证。

        太阳星座只有 1 个位置（1/12 精度）：性格底色是它能承载的上限；
        关系至少要月亮＋金星、事业至少要十宫/官禄结构，这条入口里没有这些输入。
        所以"关系与事业只能作旁证"不是保守，是这张表的事实。
        """
        for rule in RULES:
            want = STRENGTH_MAIN if rule.topic == "性格" else STRENGTH_CORROBORATE
            assert rule.strength == want, (rule.id, rule.topic, rule.strength)


class TestPredicate:
    def test_every_when_is_the_sun_sign_predicate(self):
        for rule in RULES:
            assert len(rule.when) == 1, rule.id
            pred = rule.when[0]
            assert pred[0] == "太阳星座", (rule.id, pred)
            assert pred[1] in SIGNS, (rule.id, pred[1])

    def test_no_direction_verdict_was_invented(self):
        """没有原典落点的条目**不许**有同向性判定（`docs/67`）。

        `direction.payload()` 是 `match()` 拼 `origin` 的地方：这里一旦有值，
        报告里就会出现"原典（原文「…」）"——那是一句我们核不到的话。
        """
        judged = {rule.id for rule in RULES if direction.grade_for(rule.id) is not None}
        assert not judged, f"这些星座条目被加了同向性判定：{sorted(judged)}"
        assert direction.validate() == [], "同向性登记表本身必须仍然合法"

    @pytest.mark.parametrize("sign", SIGNS)
    def test_each_sign_hits_exactly_its_own_three(self, sign):
        hits = knowledge.match("zodiac", zodiac.facts(sign))
        assert [hit["id"] for hit in hits] == [f"zd.{_slug(sign)}.{kind}"
                                               for kind in ("temper", "bond", "work")]
        assert all("origin" not in hit for hit in hits), "未判同向的条目不该带 origin"

    def test_hits_do_not_leak_across_signs(self):
        aries = {hit["id"] for hit in knowledge.match("zodiac", zodiac.facts("白羊"))}
        taurus = {hit["id"] for hit in knowledge.match("zodiac", zodiac.facts("金牛"))}
        assert aries and taurus and not (aries & taurus)

    def test_a_chart_that_is_not_a_zodiac_chart_raises(self):
        """缺 `sign` 是"没输入"，不是"不符合"：抛错，不许静默不命中。"""
        with pytest.raises(PredicateError):
            knowledge.match("zodiac", {})


def _slug(sign: str) -> str:
    return {"白羊": "baiyang", "金牛": "jinniu", "双子": "shuangzi", "巨蟹": "juxie",
            "狮子": "shizi", "处女": "chuzi", "天秤": "tiancheng", "天蝎": "tianxie",
            "射手": "sheshou", "摩羯": "mojie", "水瓶": "shuiping",
            "双鱼": "shuangyu"}[sign]


class TestCitation:
    def test_every_citation_is_attributed_common(self):
        for rule in RULES:
            citation = rule.citation
            assert citation.validate() == [], (rule.id, citation.validate())
            assert citation.level == LEVEL_COMMON, rule.id
            assert citation.status == STATUS_CITED, rule.id
            assert citation.verified is False, rule.id
            assert len(citation.sources) == 1, rule.id
            source = citation.sources[0]
            assert source.attributed_common is True, rule.id
            assert source.independent is False, rule.id

    def test_no_source_declares_a_locator(self):
        """泛称没有段落、引文与坐标：给它一个就像把"没有"写成"有"。"""
        for rule in RULES:
            source = rule.citation.sources[0]
            assert source.paragraph == "", rule.id
            assert source.quote == "", rule.id
            assert source.is_canonical is False, rule.id
            assert source.retrieved is False, rule.id
            assert source.lineage == "", rule.id

    def test_book_is_a_generic_phrase_not_a_title(self):
        for rule in RULES:
            book = rule.citation.book
            assert any(marker in book for marker in ATTRIBUTION_MARKERS), (rule.id, book)
            for token in ("卷", "页", "第", "全書", "Christian"):
                assert token not in book, (rule.id, book)

    def test_status_never_climbs(self):
        for rule in RULES:
            assert rule.citation.status not in (STATUS_CORROBORATED, STATUS_VERIFIED), rule.id
            assert STATUS_RANK[rule.citation.status] <= STATUS_RANK[STATUS_CITED], rule.id

    def test_nothing_in_this_board_has_a_page_locator(self):
        """`located_count("zodiac") == 0`，而且这不是缺陷：本仓没有西方占星底本。"""
        assert knowledge.located_count("zodiac") == 0


class TestFalsification:
    """反证：下一个人最容易写出来的坏版本，必须当场红。"""

    def test_a_specific_book_name_is_rejected(self):
        """把泛称换成《Christian Astrology》＝替 Lilly 认领一句我们没核过的话。"""
        from engine.knowledge import sources

        fake = replace(ZODIAC_TONGXING, book="Christian Astrology")
        citation = sources.attributed_common("测试用法的一句话。", fake)
        problems = citation.validate()
        assert any("泛称" in problem for problem in problems), problems

    def test_claiming_independence_is_rejected(self):
        from engine.knowledge import sources

        fake = replace(ZODIAC_TONGXING, independent=True)
        citation = sources.attributed_common("测试用法的一句话。", fake)
        problems = citation.validate()
        assert any("independent" in problem for problem in problems), problems

    def test_giving_the_generic_source_a_paragraph_is_rejected(self):
        """K1 的分子判据只是「paragraph 非空且不等于引文」：补一个段落键就能混进去。"""
        from engine.knowledge import sources

        fake = replace(ZODIAC_TONGXING, paragraph="卷一·白羊")
        citation = sources.attributed_common("测试用法的一句话。", fake)
        problems = citation.validate()
        assert any("段落" in problem for problem in problems), problems

    def test_a_barnum_claim_fails_the_cost_check(self):
        """本文件的护栏必须真的挡得住巴纳姆句，否则 `"代价" in claim` 只是装饰。"""
        barnum = "你外表热情内心敏感，朋友都觉得你很有魅力。"
        assert _claim_problems(barnum), "巴纳姆句居然通过了代价检查"
        real = RULES[0].claim
        assert _claim_problems(real) == []


class TestWiring:
    @pytest.mark.parametrize("sign", SIGNS)
    def test_facts_carry_knowledge(self, sign):
        facts = zodiac.facts(sign)
        assert [item["id"] for item in facts["knowledge"]] == [
            f"zd.{_slug(sign)}.{kind}" for kind in ("temper", "bond", "work")]

    def test_unknown_sign_has_no_facts_at_all(self):
        assert zodiac.facts("雅利安") is None

    def test_hit_carries_the_whole_evidence_shape(self):
        hit = zodiac.facts("白羊")["knowledge"][0]
        for key in ("id", "claim", "counter", "evidence", "strength", "topic", "when"):
            assert key in hit, key

    def test_kb_anchor_resolves_on_the_zodiac_chart(self):
        facts = zodiac.facts("白羊")
        assert check_anchors("先做后问，代价是返工[KB.zd.baiyang.work]。", facts) == []
        wrong = check_anchors("先做后问[KB.zd.jinniu.work]。", facts)
        assert wrong and wrong[0]["reason"] == "kb_not_matched"

    def test_the_writer_whitelist_covers_every_fact_key(self):
        """`FIELDS` 是**过滤器**：漏写一个键不会报错，只会让那一层从材料里消失。"""
        facts = zodiac.facts("白羊", 3, 21)
        assert set(FIELDS["zodiac"]) == set(facts), (
            "zodiac 白名单与事实表的键不一致："
            f"白名单缺 {sorted(set(facts) - set(FIELDS['zodiac']))}，"
            f"多出 {sorted(set(FIELDS['zodiac']) - set(facts))}")

    def test_the_writer_payload_carries_knowledge(self):
        """写手拿到的两份 zodiac 数据都要带 `knowledge`，否则 [KB.] 无法接线。"""
        facts = zodiac.facts("处女")
        payload = build_payload({"kind": "zodiac", "charts": {"zodiac": facts},
                                 "zodiac": facts})
        assert payload["zodiac"]["knowledge"], "ctx['zodiac'] 那份没有知识条目"
        compact = payload["charts"]["zodiac"]
        assert compact["knowledge"], "charts.zodiac 那份没有知识条目"
        ids = [item["id"] for item in compact["knowledge"]]
        assert ids == [item["id"] for item in facts["knowledge"]]
