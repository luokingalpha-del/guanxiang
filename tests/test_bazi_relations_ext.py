"""八字关系网补的两类弱合：半合（含中神）与拱合（缺中神），外加「暗合不做」的记录。

为什么要单独一个文件：`tests/test_bazi_relations.py` 锁的是已上线的八类关系
（五合/相冲/六合/三合/三会/六冲/六害/相刑）的既有语义与措辞，那一份**一行都不该因为
本次扩展而改动**。新增的字段、门槛、以及「暗合为什么不做」的取法分歧，全部记在这份里，
并且用一份"改动前逐字段抄下来的快照"反向确认旧字段没被动过。

口径（本盘选定的那一派，通行读法，未核校原文）：
- 半合 = 三合局只出现两支、缺的不是中神（中神＝旺支＝子午卯酉）；
- 拱合 = 三合局缺的正是中神、另两支俱在（如寅戌拱午）；
- 暗合不做：取法从「藏干穷推 30 对」到「固定四对」不等，无原文可核。

外部 oracle 说明（要诚实）：这两类没有可离线核对的外部实现，也不存在唯一正解。
所以这里验的是**手算能复核的结构**——每条命例都人工推一遍 pair/group/缺支/强弱序，
再拿代码对；而不是"某软件也这么算"。
"""

from __future__ import annotations

import pytest
from lunar_python.util import LunarUtil

from engine.bazi import relations as R

# 天干只为构造四柱而填，不参与地支关系的断言（甲丙戊庚 之间确有干冲，但那是别的键）。
STEMS = "甲丙戊庚"
PILLAR_KEYS = ("year", "month", "day", "time")


def p(gan: str, zhi: str) -> dict:
    return {"gan": gan, "zhi": zhi, "ganzhi": gan + zhi}


def rel(*zhi: str) -> dict:
    """按年→月→日→时依次塞入地支，返回 `relations()` 的完整结果。"""
    assert 0 < len(zhi) <= 4, "四柱最多四个位置"
    return R.relations({PILLAR_KEYS[i]: p(STEMS[i], z) for i, z in enumerate(zhi)})


def rel_pillars(*ganzhi: str) -> dict:
    """按完整干支构柱：干合/干冲会受天干影响，快照回归必须原样给干支。"""
    assert 0 < len(ganzhi) <= 4, "四柱最多四个位置"
    return R.relations({PILLAR_KEYS[i]: p(gz[0], gz[1]) for i, gz in enumerate(ganzhi)})


class TestTableInvariant:
    def test_the_middle_branch_of_every_sanhe_group_is_a_zhongshen(self):
        """半合/拱合的分类完全依赖「三合局中间那位就是中神」。

        表若被改成别的顺序，两类会整体颠倒而**不会报错**——这是典型的静默错，
        所以先把不变量钉住：四条局的中位恰是子午卯酉，且四者各出现一次。
        """
        middle = [group[1] for group in R.ZHI_SANHE]
        assert set(middle) == set("子午卯酉")
        assert len(middle) == len(set(middle)) == 4

    def test_rank_orders_banhe_above_gonghe(self):
        """强弱只给序，不给断语：含中神的必须排在缺中神的前面。"""
        assert R.RANK_BANHE > R.RANK_GONGHE


# (前一支, 后一支, 所属三合局, 缺支, 局五行, 在场的中神)
BANHE_CASES = [
    ("申", "子", "申子辰", "辰", "水", "子"),   # 缺墓库
    ("子", "辰", "申子辰", "申", "水", "子"),   # 缺长生
    ("亥", "卯", "亥卯未", "未", "木", "卯"),
    ("卯", "未", "亥卯未", "亥", "木", "卯"),
    ("寅", "午", "寅午戌", "戌", "火", "午"),
    ("午", "戌", "寅午戌", "寅", "火", "午"),
    ("巳", "酉", "巳酉丑", "丑", "金", "酉"),
    ("酉", "丑", "巳酉丑", "巳", "金", "酉"),
]


@pytest.mark.parametrize("a,b,group,missing,hua,zhong", BANHE_CASES,
                         ids=[c[0] + c[1] for c in BANHE_CASES])
class TestBanHe:
    """半合：三合局缺一支、而缺的不是中神。八条覆盖四局 × 缺长生/缺墓库两侧。"""

    def test_reports_exactly_one_banhe_and_no_gonghe(self, a, b, group, missing, hua, zhong):
        zhi = rel(a, b)["zhi"]
        assert len(zhi["banhe"]) == 1, zhi["banhe"]
        assert zhi["gonghe"] == [], "含中神的一对不该被算成拱合"
        assert zhi["sanhe"] == [], "只有两支，不是三合"

    def test_each_item_says_which_pair_which_group_and_which_branch_is_missing(
            self, a, b, group, missing, hua, zhong):
        item = rel(a, b)["zhi"]["banhe"][0]
        assert item["type"] == "半合"
        assert item["pair"] == a + b
        assert item["group"] == group
        assert item["missing"] == missing
        assert item["hua"] == hua
        assert item["rank"] == R.RANK_BANHE

    def test_strength_sentence_mentions_the_zhongshen_and_the_missing_branch(
            self, a, b, group, missing, hua, zhong):
        """「这意味着多强的合」必须落在文字上，且只描述结构（有中神），不写吉凶。"""
        item = rel(a, b)["zhi"]["banhe"][0]
        assert zhong in item["strength"]
        assert "中神" in item["strength"]
        assert missing in item["text"] and zhong in item["text"]
        for forbid in ("吉", "凶", "大吉", "不成"):
            assert forbid not in item["text"]

    def test_positions_are_labelled_in_pillar_order(self, a, b, group, missing, hua, zhong):
        item = rel(a, b)["zhi"]["banhe"][0]
        assert [(i["label"], i["char"]) for i in item["at"]] == [("年", a), ("月", b)]


# (前一支, 后一支, 所属三合局, 缺的中神, 局五行)
GONGHE_CASES = [
    ("寅", "戌", "寅午戌", "午", "火"),   # 寅戌拱午
    ("亥", "未", "亥卯未", "卯", "木"),   # 亥未拱卯
    ("申", "辰", "申子辰", "子", "水"),   # 申辰拱子
    ("巳", "丑", "巳酉丑", "酉", "金"),   # 巳丑拱酉
]


@pytest.mark.parametrize("a,b,group,missing,hua", GONGHE_CASES,
                         ids=[c[0] + c[1] for c in GONGHE_CASES])
class TestGongHe:
    """拱合：三合局缺的正是中神，两头俱在。这两支本身**不成半合**，别混成一类。"""

    def test_reports_exactly_one_gonghe_and_no_banhe(self, a, b, group, missing, hua):
        zhi = rel(a, b)["zhi"]
        assert len(zhi["gonghe"]) == 1, zhi["gonghe"]
        assert zhi["banhe"] == [], "缺中神的两支不许被算成半合"
        assert zhi["sanhe"] == []

    def test_each_item_says_which_pair_which_group_and_which_zhongshen_is_missing(
            self, a, b, group, missing, hua):
        item = rel(a, b)["zhi"]["gonghe"][0]
        assert item["type"] == "拱合"
        assert item["pair"] == a + b
        assert item["group"] == group
        assert item["missing"] == missing
        assert item["hua"] == hua
        assert item["rank"] == R.RANK_GONGHE

    def test_strength_sentence_is_weaker_than_banhe(self, a, b, group, missing, hua):
        item = rel(a, b)["zhi"]["gonghe"][0]
        assert "中神" in item["strength"] and missing in item["strength"]
        assert "拱" in item["text"] and missing in item["text"]


class TestNegatives:
    def test_one_branch_alone_is_not_a_partial_combination(self):
        """缺两支不算：一支在场连「缺」都谈不上。"""
        zhi = rel("申")["zhi"]
        assert zhi["banhe"] == [] and zhi["gonghe"] == []

    def test_only_the_zhongshen_alone_is_not_a_banhe(self):
        """只有旺支（子）而没有同局另一支，不许出项——这是最容易放水的一条。"""
        zhi = rel("子")["zhi"]
        assert zhi["banhe"] == [] and zhi["gonghe"] == []

    @pytest.mark.parametrize("a,b", [("子", "卯"), ("酉", "未"), ("申", "亥"), ("午", "丑")])
    def test_two_branches_from_different_groups_are_not_paired(self, a, b):
        zhi = rel(a, b)["zhi"]
        assert zhi["banhe"] == [] and zhi["gonghe"] == []

    def test_three_branches_report_sanhe_only_without_double_counting(self):
        """三支齐了报三合；半合/拱合必须同时为空，同一组关系不能报两遍。"""
        zhi = rel("申", "子", "辰")["zhi"]
        assert [i["group"] for i in zhi["sanhe"]] == ["申子辰"]
        assert zhi["banhe"] == [] and zhi["gonghe"] == []

    def test_empty_results_are_lists_not_none(self):
        """「没有」必须是一个空列表：报告与视图都按可迭代处理，None 会直接炸。"""
        zhi = rel("子", "卯")["zhi"]
        for key in ("banhe", "gonghe"):
            assert isinstance(zhi[key], list)
            assert zhi[key] == []

    def test_duplicate_branch_reports_one_item_per_pair(self):
        """两个子加一个申：同支自配不算合，申与每个子各成一对——与六合/六害的配对口径一致。"""
        zhi = rel("子", "子", "申")["zhi"]
        assert [(i["pair"], i["at"][0]["label"]) for i in zhi["banhe"]] == [
            ("子申", "年"), ("子申", "月")]


class TestOutOfScope:
    """不做的必须留记录，而且理由要具体到「取法不同结论就不同」。"""

    def _scope(self) -> list[str]:
        return rel("子")["zhi"]["out_of_scope"]

    def test_scope_list_exists_and_is_not_empty(self):
        scope = self._scope()
        assert isinstance(scope, list) and scope
        assert all(isinstance(s, str) and s for s in scope)

    def test_anhe_entry_exists_with_a_specific_reason(self):
        anhe = [s for s in self._scope() if s.startswith("暗合")]
        assert len(anhe) == 1, "不做暗合必须留且只留一条记录"
        note = anhe[0]
        assert len(note) >= 100, f"理由太短，等于没说：{note}"
        # 具体到两种取法，而不是一句"支持不了"
        assert "藏干" in note and "固定四对" in note
        # 强度要标：没有原文可核的时候不许写成定论
        assert "通行读法" in note and "未核校原文" in note

    @pytest.mark.parametrize("forbid", ["暂不支持", "后续支持", "TODO", "待补", "暂不做"])
    def test_anhe_reason_has_no_empty_placeholder(self, forbid):
        note = next(s for s in self._scope() if s.startswith("暗合"))
        assert forbid not in note

    def test_anhe_pairs_count_quoted_in_the_reason_is_still_true(self):
        """理由里写了「66 对地支里有 30 对成立」——这个数字要能当场复算。

        表来源：引擎的藏干就是 lunar_python 的 `LunarUtil.ZHI_HIDE_GAN`
        （见 engine/bazi/engine.py 里 `get<Pillar>HideGan`）。这里同时校一遍
        「引擎给的藏干 == 这张表」，否则理由引用的表可能已经不是引擎用的那张。
        """
        from engine.bazi.engine import build_bazi_chart

        chart = build_bazi_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
            "gender": "male",
            "time_precision": "L0",
        })
        for key in PILLAR_KEYS:
            pillar = chart["pillars"][key]
            assert pillar["hide_gan"] == LunarUtil.ZHI_HIDE_GAN[pillar["zhi"]]

        zhi = [z for z in LunarUtil.ZHI if z]      # lunar_python 的表首位是空串
        hits = []
        for i in range(len(zhi)):
            for j in range(i + 1, len(zhi)):
                pairs = [(x, y) for x in LunarUtil.ZHI_HIDE_GAN[zhi[i]]
                         for y in LunarUtil.ZHI_HIDE_GAN[zhi[j]]
                         if frozenset(x + y) in R.GAN_HE]
                if pairs:
                    hits.append(zhi[i] + zhi[j])
        assert len(hits) == 30, f"暗合穷推的对数变了（{len(hits)}）：理由里写的 30 已不成立"
        note = next(s for s in self._scope() if s.startswith("暗合"))
        assert "30 对" in note

    def test_banhe_and_gonghe_are_no_longer_listed_as_not_done(self):
        """这两类现在已经算出来了；清单里若还留着"半合、拱合"作不做项，就是自相矛盾的假声明。

        注意只判"有没有这类声明"，不判清单里能不能提到「半合」二字——暗合那条为了讲清
        取法差异，本来就要提到半合。
        """
        scope = self._scope()
        assert not any(s.startswith(("半合", "拱合")) for s in scope)
        assert "半合、拱合" not in "".join(scope)


# ── 旧字段回归 ────────────────────────────────────────────────────────────
# 本文件改动**之前**，用 1990-05-20 14:30（庚午/辛巳/乙酉/癸未）跑 `relations()`
# 得到的原样快照。它是"旧字段逐个未变"的唯一凭据：扩展只许在旁边加键，
# 一旦有人动了旧键的顺序、字段或措辞（那些已经进了报告总览与提示词），这里立刻红。
OLD_SNAPSHOT = {
    "gan": {
        "he": [{
            "type": "五合", "pair": "庚乙", "hua": "金",
            "at": [{"pillar": "year", "label": "年", "char": "庚"},
                   {"pillar": "day", "label": "日", "char": "乙"}],
            "text": "年干庚、日干乙五合，化金",
        }],
        "chong": [{
            "type": "相冲", "pair": "辛乙", "hua": None,
            "at": [{"pillar": "month", "label": "月", "char": "辛"},
                   {"pillar": "day", "label": "日", "char": "乙"}],
            "text": "月干辛、日干乙相冲",
        }],
    },
    "zhi": {
        "liuhe": [{
            "type": "六合", "pair": "午未", "hua": "土",
            "at": [{"pillar": "year", "label": "年", "char": "午"},
                   {"pillar": "time", "label": "时", "char": "未"}],
            "text": "年支午、时支未六合，化土",
        }],
        "sanhe": [],
        "sanhui": [{
            "type": "三会", "group": "巳午未", "hua": "火",
            "at": [{"pillar": "year", "label": "年", "char": "午"},
                   {"pillar": "month", "label": "月", "char": "巳"},
                   {"pillar": "time", "label": "时", "char": "未"}],
            "text": "年支午、月支巳、时支未三会成局，化火",
        }],
        "chong": [],
        "hai": [],
        "xing": [],
    },
}

OLD_ZHI_KEYS = ("liuhe", "sanhe", "sanhui", "chong", "hai", "xing")
NEW_ZHI_KEYS = ("banhe", "gonghe", "out_of_scope")


class TestOldFieldsUnchanged:
    def test_old_four_pillars_snapshot_is_byte_for_byte_the_same(self):
        got = rel_pillars("庚午", "辛巳", "乙酉", "癸未")
        old = {
            "gan": {k: got["gan"][k] for k in ("he", "chong")},
            "zhi": {k: got["zhi"][k] for k in OLD_ZHI_KEYS},
        }
        assert old == OLD_SNAPSHOT

    def test_top_level_keys_are_still_only_gan_and_zhi(self):
        """`set(chart["relations"]) == {"gan","zhi"}` 是已上线的契约（视图/提示词都按此取用）。"""
        assert set(rel("午", "巳", "酉", "未")) == {"gan", "zhi"}

    def test_zhi_gained_exactly_three_keys(self):
        """新增是"另开键"，不是改旧键：多一个少一个都要说清。"""
        got = rel("午", "巳", "酉", "未")
        assert set(got["zhi"]) - set(OLD_ZHI_KEYS) == set(NEW_ZHI_KEYS)
        assert set(got["zhi"]) == set(OLD_ZHI_KEYS) | set(NEW_ZHI_KEYS)

    def test_gan_block_shape_is_untouched(self):
        got = rel("午", "巳", "酉", "未")
        assert tuple(got["gan"]) == ("he", "chong")


class TestChartIntegration:
    def test_1990_chart_reports_the_si_you_half_combination(self):
        """1990-05-20 14:30：月支巳、日支酉 → 巳酉丑缺丑，含中神酉，算半合金。"""
        from engine.bazi.engine import build_bazi_chart

        chart = build_bazi_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
            "gender": "male",
            "time_precision": "L0",
        })
        banhe = chart["relations"]["zhi"]["banhe"]
        assert [(i["pair"], i["missing"], i["hua"]) for i in banhe] == [("巳酉", "丑", "金")]
        assert chart["relations"]["zhi"]["gonghe"] == []

    def test_flatten_view_ignores_the_scope_list_but_shows_the_half_combination(self):
        """列表视图按 zhi 的键逐个拍平：`out_of_scope` 不是关系条目，不能被当成一条画出来。

        这条不测视图的美观，只测"新增键不会把界面弄坏"——`_relations_view` 的
        迭代形状与本次新增键的形状必须对得上。
        """
        from api.viewmodel import bazi_view
        from engine.bazi.engine import build_bazi_chart

        chart = build_bazi_chart({
            "calendar_type": "solar",
            "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
            "gender": "male",
            "time_precision": "L0",
        })
        rows = bazi_view(chart)["relations"]
        kinds = {row["kind"] for row in rows}
        assert "banhe" in kinds
        assert "out_of_scope" not in kinds
        for row in rows:
            assert row["kind_label"] and row["text"]
