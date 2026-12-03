"""知识库条目的守门测试。

守的不是"内容对不对"（那需要原书，见 docs/22），而是这四件能机器判的事：

1. **形状合规**：每条都有 claim / counter / citation，且依据分档合法。
2. **不许假装核过原文**：`verified` 全为 False，`book` 里不许出现卷次页码。
   这不是偷懒——写得出"某书某卷"却核不到，才是真正的编造。
3. **谓词不是死代码**：每个 `when` 的宫名/星名/十神/神煞/关系类型都必须在真实取值域里。
   本项目已经因为"表键取不到值"静默丢过一层数据（三合系神煞），所以这条必须机器查。
4. **每条都能被真实盘命中**：跑一张 1152 盘的网格，任何一条从未命中就是死条目。
   第一版就是靠这条抓出「天魁天钺同宫」——那两颗星永远相差六位，永远不可能同宫。
"""

from __future__ import annotations

import re

import pytest

from engine import knowledge
from engine.bazi.shensha import SHENSHA_NAMES
from engine.knowledge import canon
from engine.knowledge.match import STRENGTH_VERDICTS, PredicateError, holds
from engine.knowledge.schema import (COLLATION_ELECTRONIC, COLLATION_PRINT,
                                     LEVELS, STATUS_VERIFIED, STRENGTHS)
from engine.reading.prompt_builder import prompt_view
from engine.reading.verify import check_anchors
from engine.ziwei import constants as ZK
from engine.ziwei.extras import ADJECTIVE_NAMES

SHISHEN = {"比肩", "劫财", "食神", "伤官", "正财", "偏财",
           "正官", "七杀", "正印", "偏印", "日主"}
PILLARS = {"year", "month", "day", "time", "年", "月", "日", "时"}
RELATION_KINDS = {"六合", "三合", "三会", "六冲", "六害", "刑", "五合", "天干相冲"}

ZIWEI_STARS = set(ZK.MAJOR_STARS) | set(ZK.MINOR_STARS) | set(ADJECTIVE_NAMES)


def _rules():
    return knowledge.rules_for("ziwei") + knowledge.rules_for("bazi")


class TestSchema:
    def test_every_rule_is_complete(self):
        for rule in _rules():
            assert rule.claim and rule.claim.endswith("。"), rule.id
            assert len(rule.counter) >= 8, f"{rule.id} 的反例太短，等于没有反例"
            assert rule.citation.text, rule.id
            assert rule.strength in STRENGTHS, rule.id
            assert rule.citation.level in LEVELS, rule.id
            assert rule.when, f"{rule.id} 没有条件，会天天命中"

    def test_ids_are_unique_and_namespaced(self):
        ids = [rule.id for rule in _rules()]
        assert len(ids) == len(set(ids))
        for rule in _rules():
            assert rule.id.startswith("zw.") or rule.id.startswith("bz."), rule.id
            assert rule.system in ("ziwei", "bazi")

    def test_nobody_claims_to_have_verified_the_source(self):
        """依据栏的诚实性：`影印本` 这一档只在真核过的地方出现，且必须能逐字复核。

        P3 时这条写的是"一条都不许标 verified"，因为那时全部只有书名。
        P4 起允许 verified（决策 1：电子本可算），但**只能是電子本**——
        声称核过影印本等于声称我们手里有扫描件，而那时我们确实没有。
        **P5-11 起情况变了**：七卷明刊本的页面影印已经在手（IA `20260506_20260506_1217`），
        也有了第一处人工逐字核对（天刑，n36 右半页，docs/66）。所以判据从"一律不许"
        改成"**有转录、有核对记录、能复核**才许"，并且**点名**哪条允许：

        ① `edition` 必须写明「人工逐字核對」；② 必须能凭 `paragraph` 的分页键在影印快照里
        找到这段引文，而且是**同一行内的连续子串**（人工转录跨行拼接＝自己编了一句原文）；
        ③ 允许携带影印本的条目 id **钉死在这里**，新增一条必须改这个常量——
        否则"核过影印本"会像当年的 verified 一样，被顺手打开就再也关不上。
        """
        allowed_print_ids = {"zw.tianxing.ming"}
        seen_print_ids: set[str] = set()
        for rule in _rules():
            for source in rule.citation.sources:
                if source.collation != COLLATION_PRINT:
                    continue
                seen_print_ids.add(rule.id)
                assert rule.id in allowed_print_ids, \
                    f"{rule.id} 挂了影印本来源，但不在点名清单里：先补核对记录（docs/66）再改这里"
                assert "人工逐字核對" in source.edition, rule.id
                page = source.paragraph.split("·", 1)[0]
                raw = canon.read_snapshot(source.book, page)
                quote = re.sub(r"\s+", "", source.quote)
                lines = [re.sub(r"\s+", "", line) for line in raw.splitlines()]
                assert any(quote in line for line in lines), \
                    f"{rule.id} 的影印引文不在 {source.book}/{page} 的任何一行里（或跨行拼接）"
            assert rule.citation.validate() == [], rule.id
            if rule.citation.status == STATUS_VERIFIED:
                # 只看独立来源：口诀汇编没有校勘对象，它的 collation 本就为空；
                # 真正需要回答"你核的是影印本还是电子本"的，是那几本典籍。
                # **影印本也进这个白名单**：它比電子本更硬，不是更软。
                assert all(source.collation in (COLLATION_ELECTRONIC, COLLATION_PRINT)
                           for source in rule.citation.sources if source.independent), \
                    f"{rule.id} 升了 verified，但独立来源既不是電子本也不是影印本"
            for token in ("卷", "页", "第"):
                assert token not in rule.citation.book, \
                    f"{rule.id} 的书名带了卷次页码：{rule.citation.book}"
        assert seen_print_ids == allowed_print_ids, \
            f"点名清单与实际不符：清单 {sorted(allowed_print_ids)}，实际 {sorted(seen_print_ids)}"

    def test_claims_do_not_promise_fate(self):
        """断语里不许出现宿命式表述（与提示词的巴纳姆禁令一致）。"""
        banned = ("注定", "一定", "必然", "逃不掉", "无法改变", "肯定会", "一生")
        for rule in _rules():
            for word in banned:
                assert word not in rule.claim, f"{rule.id} 用了宿命式表述：{word}"

    def test_evidence_levels_are_declared(self):
        stats = knowledge.stats()
        assert stats["ziwei"]["total"] >= 20
        assert stats["bazi"]["total"] >= 15
        # 口诀档只给"表就是由这句推出来的、且找不到原典落点"的条目。
        # P5-1 把 6 条神煞（天乙/驿马/华盖/孤辰/桃花/天德）从口诀档迁到了「通行说法 + 原典落点」，
        # 口诀退回 counter（起法仍在，只是不再冒充出处），于是这一档从 8 条掉到 2 条。
        # P5-12 再把 `bz.yangren` 挂到卷三〈论羊刃〉，就只剩 `bz.kuigang` 一条——
        # 魁罡那段的原文是「論魁罡」专条，但本盘的口诀表（庚辰/壬辰/戊戌/庚戌…）与原文列法
        # 尚未逐字对上，所以留它在口诀档，等下一次核完再迁。
        # **判据由"至少 5 条"改成点名**：数字下限只会随批次漂移，点名才挡得住
        # "为了让下限成立而把某条留在口诀档"这种反向操作。
        assert {rule.id for rule in _rules()
                if rule.citation.level == "口诀"} == {"bz.kuigang"}


class TestPredicates:
    def test_every_predicate_is_wellformed(self):
        for rule in _rules():
            for pred in rule.when:
                name = pred[0]
                if name == "宫有星":
                    assert len(pred) == 3, rule.id
                    assert pred[1] in ZK.PALACE_NAMES, f"{rule.id} 宫名写错：{pred[1]}"
                    assert pred[2] in ZIWEI_STARS, f"{rule.id} 星名写错：{pred[2]}"
                elif name == "宫无主星":
                    assert len(pred) == 2 and pred[1] in ZK.PALACE_NAMES, rule.id
                elif name in ("十神干", "十神支"):
                    assert len(pred) == 3, rule.id
                    assert pred[1] in PILLARS, f"{rule.id} 柱名写错：{pred[1]}"
                    assert pred[2] in SHISHEN, f"{rule.id} 十神写错：{pred[2]}"
                elif name == "神煞":
                    assert len(pred) == 2, rule.id
                    assert pred[1] in SHENSHA_NAMES, f"{rule.id} 神煞名写错：{pred[1]}"
                elif name == "关系":
                    assert len(pred) == 2 and pred[1] in RELATION_KINDS, rule.id
                elif name in ("三合五行", "三会五行"):
                    assert len(pred) == 2 and pred[1] in "金木水火土", rule.id
                elif name == "日主旺衰":
                    assert len(pred) == 2, rule.id
                    assert pred[1] in STRENGTH_VERDICTS, f"{rule.id} 旺衰取值写错：{pred[1]}"
                elif name == "格局":
                    # 取值域从引擎取，不在测试里另抄一份（抄一份就是两份真源）。
                    from engine.bazi.strength import PATTERN_BY_SHISHEN

                    assert len(pred) == 2, rule.id
                    known = set(PATTERN_BY_SHISHEN.values()) | {"建禄格", "羊刃格"}
                    assert pred[1] in known, f"{rule.id} 格名写错：{pred[1]}"
                else:
                    raise AssertionError(f"{rule.id} 用了未知谓词：{name}")

    def test_unknown_predicate_raises_instead_of_silently_missing(self):
        """谓词写错必须炸，不许静默返回 False——静默失败是本项目的老毛病。"""
        with pytest.raises(PredicateError):
            holds({}, "ziwei", ("宫里有星", "命宫", "七杀"))

    def test_unknown_star_raises(self):
        with pytest.raises(PredicateError):
            holds({"palaces": [{"name": "命宫", "major_stars": []}], "pillars": {}},
                  "ziwei", ("宫没有星", "命宫"))


class TestBaziStrengthPredicate:
    """`日主旺衰` 谓词：三个取值都要能命中**和**不命中，坏写法必须炸。

    这是 `match.py` 开头那句"加谓词的成本是它必须能被测试穷举"的兑现。
    为什么要单独一个类：这个谓词读的是 `engine/bazi/strength.py` 的判定，
    而那个判定是**本工具的简化**（支持/耗泄加权求和划线），不是原书的"旺中有衰"。
    所以除了穷举，还要有一条证明"盘上没算过就抛错，不当成不命中"。
    """

    @staticmethod
    def _chart(verdict: str) -> dict:
        return {
            "pillars": {"year": {"gan": "甲"}, "month": {"gan": "丙"},
                        "day": {"gan": "戊"}, "time": {"gan": "庚"}},
            "day_master_strength": {"verdict": verdict},
        }

    @pytest.mark.parametrize("verdict", STRENGTH_VERDICTS)
    def test_each_verdict_hits_itself_and_misses_the_others(self, verdict):
        chart = self._chart(verdict)
        assert holds(chart, "bazi", ("日主旺衰", verdict)) is True
        for other in STRENGTH_VERDICTS:
            if other != verdict:
                assert holds(chart, "bazi", ("日主旺衰", other)) is False

    def test_a_value_the_engine_cannot_produce_raises(self):
        """「极旺」这类取值 `strength.py` 不会产出：写了就炸，不许静默不命中。"""
        with pytest.raises(PredicateError):
            holds(self._chart("身强"), "bazi", ("日主旺衰", "极旺"))

    def test_missing_strength_is_an_error_not_a_miss(self):
        """盘上没算过旺衰时必须抛错。返回 False 会让"没算"悄悄变成"不符合"。"""
        with pytest.raises(PredicateError):
            holds({"pillars": {"year": {"gan": "甲"}}}, "bazi", ("日主旺衰", "身强"))

    def test_it_refuses_non_bazi_systems(self):
        with pytest.raises(PredicateError):
            holds({"day_master_strength": {"verdict": "身强"}}, "ziwei", ("日主旺衰", "身强"))


class TestZodiacSignPredicate:
    """`太阳星座` 谓词：命中、不命中、写错都炸（P5-37 加，星座入口的知识层）。

    为什么这个谓词值得单独穷举：星座入口的"盘"只有一张事实表，用户只给了太阳星座
    （没有出生时刻），所以"命中"这件事的全部信息就是 `sign` 这一个字段——
    它一旦静默返回 False，那批 36 条会**集体**不命中而没有人报错，
    正是 `match.py` 开头写的那个坑（三合系神煞、术语表都栽在这上面）。
    """

    @staticmethod
    def _chart(sign: str) -> dict:
        return {"sign": sign}

    def test_the_same_sign_hits(self):
        assert holds(self._chart("白羊"), "zodiac", ("太阳星座", "白羊")) is True

    @pytest.mark.parametrize("other", ["金牛", "处女", "双鱼"])
    def test_another_sign_misses(self, other):
        assert holds(self._chart("白羊"), "zodiac", ("太阳星座", other)) is False

    def test_a_sign_the_table_does_not_have_raises(self):
        """「蛇夫」是真实存在却被通行星座表排除的第十三个：写了就炸。"""
        with pytest.raises(PredicateError):
            holds(self._chart("蛇夫"), "zodiac", ("太阳星座", "蛇夫"))

    def test_missing_sign_is_an_error_not_a_miss(self):
        """没有 sign 说明这张盘不是星座入口：抛错，不许把"缺输入"当成"不符合"。"""
        with pytest.raises(PredicateError):
            holds({}, "zodiac", ("太阳星座", "白羊"))

    def test_empty_sign_is_an_error_not_a_miss(self):
        with pytest.raises(PredicateError):
            holds({"sign": ""}, "zodiac", ("太阳星座", "白羊"))

    def test_it_refuses_non_zodiac_systems(self):
        with pytest.raises(PredicateError):
            holds({"sign": "白羊"}, "bazi", ("太阳星座", "白羊"))


class TestBaziPatternPredicate:
    """`格局` 谓词（P5-58）：只认 `pattern.selected`（月令定格），坏输入必须炸。

    为什么单独穷举：这批 6 条是八字侧**第一批** topic=事业 的条目。谓词若静默失效，
    事业方向又回到"只有紫微有材料"的状态，而报告不会报错——正是 `match.py` 开头
    写的那个坑（三合系神煞、术语表都栽在这上面）。
    """

    @staticmethod
    def _chart(selected: str, candidates=()) -> dict:
        return {"pattern": {"selected": selected,
                            "candidates": [{"pattern": name} for name in candidates]}}

    def test_hits_itself_and_misses_others(self):
        chart = self._chart("七杀格", ("七杀格",))
        assert holds(chart, "bazi", ("格局", "七杀格")) is True
        assert holds(chart, "bazi", ("格局", "正官格")) is False

    def test_candidates_do_not_count_as_the_selected_pattern(self):
        """中气/余气的候选不是定格：写在 candidates 里也不能命中。

        这是本谓词的判据边界，所以单独钉住：把候选算成格，一张盘就能同时是
        伤官格＋正官格＋正财格，而本工具没有做「中气透干方成格」的判定。
        """
        chart = self._chart("伤官格", ("伤官格", "正官格", "正财格"))
        assert holds(chart, "bazi", ("格局", "伤官格")) is True
        assert holds(chart, "bazi", ("格局", "正官格")) is False
        assert holds(chart, "bazi", ("格局", "正财格")) is False

    def test_a_pattern_name_the_engine_cannot_produce_raises(self):
        with pytest.raises(PredicateError):
            holds(self._chart("七杀格"), "bazi", ("格局", "从杀格"))

    def test_missing_selected_is_an_error_not_a_miss(self):
        with pytest.raises(PredicateError):
            holds({"pattern": {"candidates": []}}, "bazi", ("格局", "七杀格"))

    def test_unknown_selected_raises(self):
        with pytest.raises(PredicateError):
            holds(self._chart("从财格"), "bazi", ("格局", "七杀格"))

    def test_it_refuses_non_bazi_systems(self):
        with pytest.raises(PredicateError):
            holds(self._chart("七杀格"), "ziwei", ("格局", "七杀格"))


class TestStarFacts:
    def test_tiankui_and_tianyue_are_never_in_the_same_palace(self):
        """天魁/天钺永远相差六位，所以"魁钺同宫"是不可能的。

        第一版知识库里有一条 `天魁+天钺同守命宫`——那是照教科书写出来的臆造结构，
        覆盖测试立刻判它死条目。这条断言把结论钉住。
        """
        for gan in ZK.STEMS:
            kui = ZK.TIANKUI[gan] if hasattr(ZK, "TIANKUI") else None
            if kui is None:
                pytest.skip("常量表未导出，见 engine/ziwei/extras.py")
            yue = ZK.TIANYUE[gan]
            gap = (ZK.ZHI.index(yue) - ZK.ZHI.index(kui)) % 12
            assert gap == 6, f"{gan} 年魁钺不相对：{kui}/{yue}"


def _coverage_hits() -> dict:
    """跑一张 1152 盘的网格，统计每条规则被命中多少次。

    网格必须覆盖全部 12 个时辰序号与至少 2 个年份——原因见
    `_tools/probe_kb_coverage.py` 顶部的说明（月系星只按生月安，
    只有固定时辰才进得了命宫；单一年份会把三合类条目压成零命中）。
    """
    from engine.bazi.engine import build_bazi_chart
    from engine.ziwei.engine import build_ziwei_chart

    out = {"ziwei": {}, "bazi": {}}
    for year in (1988, 1990):
        for month in range(1, 13):
            for day in (3, 17):
                for hour in range(0, 24, 2):
                    for gender in ("male", "female"):
                        payload = {"calendar_type": "solar",
                                   "birth": {"year": year, "month": month,
                                             "day": day, "hour": hour,
                                             "minute": 0},
                                   "gender": gender, "time_precision": "L0"}
                        for kind, chart in (
                            ("ziwei", build_ziwei_chart(dict(payload))),
                            ("bazi", build_bazi_chart(dict(payload))),
                        ):
                            for hit in chart["knowledge"]:
                                out[kind][hit["id"]] = out[kind].get(hit["id"], 0) + 1
    return out


@pytest.mark.slow
def test_no_dead_rule():
    """任何一条从未命中就是死条目。"""
    hits = _coverage_hits()
    dead = []
    for kind in ("ziwei", "bazi"):
        for rule in knowledge.rules_for(kind):
            if not hits[kind].get(rule.id):
                dead.append(f"{kind}:{rule.id}")
    assert not dead, ("这些条目在 1152 张真实盘里从未命中（条件写错或结构不存在）：\n"
                      + "\n".join(dead))


class TestIntegration:
    def test_chart_carries_knowledge(self, ziwei_chart, bazi_chart):
        assert isinstance(ziwei_chart.get("knowledge"), list)
        assert isinstance(bazi_chart.get("knowledge"), list)

    def test_prompt_view_carries_knowledge(self, ziwei_chart, bazi_chart):
        assert prompt_view("ziwei", ziwei_chart)["knowledge"]
        assert prompt_view("bazi", bazi_chart)["knowledge"]

    def test_matched_id_is_citable(self, ziwei_chart):
        hit = ziwei_chart["knowledge"][0]
        assert check_anchors(f"这句话有据[KB.{hit['id']}]。", ziwei_chart) == []

    def test_unmatched_id_is_rejected(self, ziwei_chart):
        errors = check_anchors("这句话有据[KB.zw.qisha.ming]", ziwei_chart)
        if any(item["id"] == "zw.qisha.ming" for item in ziwei_chart["knowledge"]):
            pytest.skip("这张盘命宫正好是七杀，换个不命中的条目才能测")
        assert errors and errors[0]["reason"] == "kb_not_matched"

    def test_hit_shape_is_complete(self, bazi_chart):
        for hit in bazi_chart["knowledge"]:
            for key in ("id", "claim", "counter", "evidence", "strength", "topic", "when"):
                assert key in hit, (hit.get("id"), key)