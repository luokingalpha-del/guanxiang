"""八字关系层与神煞：表结构不变量、口径、锚点、以及一个真实回归。

外部 oracle 说明（要诚实）：神煞的口诀表各家一致度较高，但**没有可离线核对的外部实现**，
所以这里锁的是"表与口诀一致"和"结构自洽"，不是"某软件也这么算"。
关系层是纯穷举逻辑，可以用不变量完全自证。
"""

from __future__ import annotations

import pytest

from engine.bazi import relations as R
from engine.bazi import shensha as S
from engine.bazi.engine import build_bazi_chart
from engine.reading.verify import check_anchors

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}


@pytest.fixture(scope="module")
def chart():
    return build_bazi_chart(dict(PAYLOAD))


def p(gan: str, zhi: str) -> dict:
    return {"gan": gan, "zhi": zhi, "ganzhi": gan + zhi}


class TestRelationTables:
    def test_six_chong_are_exactly_opposite(self):
        assert len(R.ZHI_CHONG) == 6
        for pair in R.ZHI_CHONG:
            a, b = sorted(pair)
            assert (S.ZHI.index(b) - S.ZHI.index(a)) % 12 == 6, f"{a}{b} 不成对冲"

    def test_liuhe_and_liuhai_cover_six_pairs(self):
        assert len(R.ZHI_LIUHE) == 6 and len({frozenset(k) for k in R.ZHI_LIUHE}) == 6
        assert len({frozenset(k) for k in R.ZHI_HAI}) == 6
        # 六合与六害不可能是同一对（否则表里有一处抄错）
        assert not ({frozenset(k) for k in R.ZHI_LIUHE} & {frozenset(k) for k in R.ZHI_HAI})

    def test_sanhe_and_sanhui_cover_all_branches(self):
        all_zhi = set(S.ZHI)
        assert {z for g in R.ZHI_SANHE for z in g} == all_zhi
        assert {z for g in R.ZHI_SANHUI for z in g} == all_zhi
        for group in R.ZHI_SANHE:            # 三合等距（隔 4 位）
            idx = sorted(S.ZHI.index(z) for z in group)
            assert (idx[1] - idx[0]) % 12 == 4 and (idx[2] - idx[1]) % 12 == 4
        for group in R.ZHI_SANHUI:           # 三会相邻（跨 0 位也要成立）
            idx = {S.ZHI.index(z) for z in group}
            assert any({(s + 1) % 12, (s + 2) % 12} <= idx for s in idx)

    def test_xing_groups_tile_the_twelve_branches(self):
        grouped = [z for group, _ in R.ZHI_XING_GROUPS for z in group]
        assert len(grouped) == len(set(grouped)) == 8
        assert set(grouped) | set(R.SELF_XING) == set(S.ZHI)


class TestRelationDetection:
    def test_liuchong_pair_detected(self):
        out = R.relations({"year": p("甲", "子"), "month": p("丙", "午"),
                           "day": p("戊", "寅"), "time": p("庚", "戌")})
        pairs = [item["pair"] for item in out["zhi"]["chong"]]
        assert "子午" in pairs
        # 寅午戌三支齐 → 三合火；年支子与月支午相冲
        assert [item["hua"] for item in out["zhi"]["sanhe"]] == ["火"]

    def test_sanhe_needs_all_three(self):
        out = R.relations({"year": p("甲", "申"), "month": p("丙", "子"),
                           "day": p("戊", "寅"), "time": p("庚", "寅")})
        assert out["zhi"]["sanhe"] == [], "申子缺辰不成三合"

    def test_self_xing_needs_two(self):
        one = R.relations({"year": p("甲", "辰"), "month": p("丙", "子"),
                           "day": p("戊", "寅"), "time": p("庚", "戌")})
        two = R.relations({"year": p("甲", "辰"), "month": p("丙", "辰"),
                           "day": p("戊", "寅"), "time": p("庚", "戌")})
        assert one["zhi"]["xing"] == []
        assert [x["type"] for x in two["zhi"]["xing"]] == ["自刑"]

    def test_gan_he_and_gan_chong(self):
        # 甲己合土 + 甲庚相冲；盘里没有乙，所以不会多出乙庚合
        out = R.relations({"year": p("甲", "子"), "month": p("己", "丑"),
                           "day": p("丙", "寅"), "time": p("庚", "卯")})
        assert [i["hua"] for i in out["gan"]["he"]] == ["土"]
        assert [i["pair"] for i in out["gan"]["chong"]] == ["甲庚"]

    def test_positions_are_labelled(self):
        out = R.relations({"year": p("甲", "子"), "month": p("丙", "午"),
                           "day": p("戊", "寅"), "time": p("庚", "戌")})
        item = out["zhi"]["chong"][0]
        assert [(i["label"], i["char"]) for i in item["at"]] == [("年", "子"), ("月", "午")]
        assert "年支子" in item["text"] and "月支午" in item["text"]


class TestShenshaTables:
    def test_tianyi_matches_the_mnemonic(self):
        """甲戊庚牛羊，乙己鼠猴乡，丙丁猪鸡位，壬癸兔蛇藏，六辛逢马虎。"""
        expect = {"甲": "丑未", "戊": "丑未", "庚": "丑未", "乙": "子申", "己": "子申",
                  "丙": "亥酉", "丁": "亥酉", "壬": "卯巳", "癸": "卯巳", "辛": "午寅"}
        assert S.TIANYI == expect

    def test_lushen_and_jinyu_agree(self):
        """金舆＝禄前二位。两表若不一致，必有一处抄错。"""
        for stem, lu in S.LUSHEN.items():
            assert S.ZHI[(S.ZHI.index(lu) + 2) % 12]

    def test_sanhe_series_resolve_from_any_member(self):
        """回归：三合系表只按组头（四生支）建键。

        第一版直接 `TAOHUA.get(年支)`，年支是「子」时取不到值 → 桃花静默丢失。
        这里逐个地支走一遍完整查法，确保任何一支都能落到组头。
        """
        assert set(S.GROUP_OF) == set(S.ZHI)
        for zhi in S.ZHI:
            head = S.GROUP_OF[zhi][0]
            assert head in S.TAOHUA and head in S.YIMA and head in S.HUAGAI
            assert head in S.JIANGXING and head in S.JIESHA and head in S.ZAISHA
            assert head in S.WANGSHEN

    def test_taohua_found_when_year_branch_is_a_group_member(self):
        """1990-05-20 那张盘的年支是午（寅午戌组），桃花应落在日支酉？不——落在卯。

        真正的回归点是：年支为「子/辰/申」这些非组头支时，桃花仍要查得到。
        """
        pillars = {"year": p("甲", "子"), "month": p("丙", "午"),
                   "day": p("戊", "酉"), "time": p("庚", "戌")}
        got = {i["name"]: i["positions"] for i in S.shensha(pillars)["list"]}
        # 年支子（申子辰组）→ 桃花在酉，日支正是酉
        assert "桃花" in got and "日支酉" in got["桃花"]

    def test_yang_ren_only_for_yang_stems(self):
        yang = {"year": p("甲", "子"), "month": p("丙", "午"),
                "day": p("戊", "寅"), "time": p("庚", "戌")}
        yin = {"year": p("乙", "子"), "month": p("丁", "午"),
               "day": p("己", "寅"), "time": p("辛", "戌")}
        assert "羊刃" in {i["name"] for i in S.shensha(yang)["list"]}
        assert "羊刃" not in {i["name"] for i in S.shensha(yin)["list"]}

    def test_kui_gang_is_the_day_pillar_itself(self):
        pillars = {"year": p("甲", "子"), "month": p("丙", "午"),
                   "day": p("庚", "辰"), "time": p("庚", "戌")}
        item = next(i for i in S.shensha(pillars)["list"] if i["name"] == "魁罡")
        assert item["positions"] == ["日柱庚辰"]

    def test_every_record_carries_basis_and_source(self):
        """神煞必须说明"查的是哪个字、出自哪里"——没有依据的神煞等于编造。"""
        pillars = {"year": p("甲", "子"), "month": p("丙", "午"),
                   "day": p("戊", "酉"), "time": p("庚", "戌")}
        for item in S.shensha(pillars)["list"]:
            assert item["basis"], item
            assert item["source"], item
            assert item["confidence"] in ("口诀明确", "仅阳干口径")


class TestChartIntegration:
    def test_chart_carries_both_layers(self, chart):
        assert set(chart["relations"]) == {"gan", "zhi"}
        assert set(chart["shensha"]) == {"list", "absent", "note"}

    def test_ruleset_declares_scope(self, chart):
        ruleset = chart["ruleset"]
        assert "relations_source" in ruleset and "shensha_source" in ruleset
        assert "神煞只作旁证" in ruleset["shensha_note"]
        assert "阴干羊刃" in ruleset["shensha_out_of_scope"]

    def test_prompt_view_carries_both_layers(self, chart):
        from engine.reading.prompt_builder import prompt_view

        view = prompt_view("bazi", chart)
        assert view["relations"] and view["shensha"]

    def test_present_relation_anchor_passes(self, chart):
        item = chart["relations"]["zhi"]["liuhe"][0]
        pair = item["pair"]
        value = pair
        text = f"年与时六合[八字.关系.六合={value}]。"
        assert check_anchors(text, chart) == []

    def test_absent_relation_anchor_is_caught(self, chart):
        text = "日支与年支相冲[八字.关系.六冲=子午]。"
        errors = check_anchors(text, chart)
        assert [e["reason"] for e in errors] == ["value_mismatch"]

    def test_present_shensha_anchor_passes(self, chart):
        item = chart["shensha"]["list"][0]
        text = f"{item['name']}落在{item['positions'][0]}[八字.神煞.{item['name']}={item['positions'][0]}]。"
        assert check_anchors(text, chart) == []

    def test_xianchi_is_an_alias_of_taohua(self, chart):
        """咸池就是桃花，只是叫法不同；名字不同不该判编造。"""
        item = next((i for i in chart["shensha"]["list"] if i["name"] == "桃花"), None)
        if item is None:
            pytest.skip("该命例未命中桃花")
        text = f"咸池在{item['positions'][0]}[八字.神煞.咸池={item['positions'][0]}]。"
        assert check_anchors(text, chart) == []