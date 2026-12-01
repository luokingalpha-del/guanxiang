"""合盘引擎：两人盘交叉的确定性计算。

这一组测试守四件事，每件都对应一处真实风险：

1. **确定性**：同输入 → 逐字节同输出（不含时间、不用随机）。
   合盘最容易偷偷引入"今天算一次、明天算一次不一样"的东西（大运当前步、流年）。
2. **几何正确**：借"自己跟自己合盘"这个自反样本——太阳对自己的太阳必是 0° 合相；
   地支同支必报"同支"（酉酉还多一条自刑）。这类断言不依赖具体日期，换盘也成立。
3. **缺输入不编**：没有出生地就没有星盘；这时星盘一节必须缺席并写明，
   而不是给个空表让人以为"星盘没问题"。
4. **没有评分**：`score` 恒为 None 且带原因，`absent` 明列不做的东西。
   这是产品承诺，不是实现细节。
"""

from __future__ import annotations

import json

import pytest

from engine.synastry import RULESET, build_synastry

A = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.4,
                   "tz_offset_minutes": 480},
}
B = {
    "calendar_type": "solar",
    "birth": {"year": 1992, "month": 11, "day": 3, "hour": 9, "minute": 10},
    "gender": "female", "time_precision": "L0",
    "birthplace": {"name": "上海", "latitude": 31.2, "longitude": 121.5,
                   "tz_offset_minutes": 480},
}


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class TestDeterminism:
    def test_same_input_same_output(self):
        assert _dump(build_synastry(A, B)) == _dump(build_synastry(A, B))

    def test_output_does_not_depend_on_the_clock(self, monkeypatch):
        """把"现在"改掉，结果必须不变——合盘里不该有 today。"""
        import datetime as dt

        before = _dump(build_synastry(A, B))

        class FrozenDate(dt.date):
            @classmethod
            def today(cls):
                return dt.date(2031, 1, 1)

        monkeypatch.setattr(dt, "date", FrozenDate)
        assert _dump(build_synastry(A, B)) == before

    def test_order_matters(self):
        """A×B 与 B×A 不是同一份结果：日主生克、夫妻宫互看都是**有方向的**。"""
        forward = build_synastry(A, B)["bazi"]["day_master"]["relation"]["code"]
        backward = build_synastry(B, A)["bazi"]["day_master"]["relation"]["code"]
        assert forward == "sheng_me" and backward == "wo_sheng"


@pytest.fixture(scope="module")
def same() -> dict:
    """A 与 A 合盘：几何断言的自反样本（太阳对太阳必 0°）。"""
    return build_synastry(A, dict(A))


class TestGeometry:
    """自反样本上的几何断言——不依赖具体日期，换盘也成立。"""

    def test_sun_conjuncts_itself_exactly(self, same):
        rows = [r for r in same["astro"]["cross_aspects"]
                if r["a_planet"] == "太阳" and r["b_planet"] == "太阳"]
        assert len(rows) == 1
        assert rows[0]["type"] == "合相"
        assert rows[0]["orb"] == 0.0

    def test_cross_aspects_have_no_applying_flag(self, same):
        """跨盘没有入相/出相：两张盘都是静态快照。"""
        assert all(r["applying"] is None for r in same["astro"]["cross_aspects"])

    def test_family_label_matches_the_engine_aspect_names(self, same):
        """相位族必须按引擎的字面标签（合/对/四分＝硬，三/六分＝软）分组。

        写成"刑相/冲相"会让分组静默失效、每一对都落进 other——
        真实的坑见 docs/35 §5。
        """
        for row in same["astro"]["cross_aspects"]:
            expected = "hard" if row["type"] in ("合相", "对分", "四分") else "soft"
            assert row["family"] == expected, row

    def test_same_day_branch_reports_identity(self, same):
        block = same["bazi"]["day_branch"]
        types = [r["type"] for r in block["relations"]]
        assert "同支" in types

    def test_self_relation_is_same_element(self, same):
        assert same["bazi"]["day_master"]["relation"]["code"] == "same"

    def test_aspects_are_sorted_by_orb(self, same):
        orbs = [r["orb"] for r in same["astro"]["cross_aspects"]]
        assert orbs == sorted(orbs)


class TestBranchTables:
    """地支关系直接吃 `engine/bazi/relations.py` 的表，这里只验路由没接错。"""

    @pytest.mark.parametrize("x,y,expected", [
        ("子", "丑", "六合"),
        ("子", "午", "冲"),
        ("子", "未", "害"),
        ("子", "卯", "刑"),
        ("申", "子", "三合"),
        ("酉", "酉", "自刑"),
    ])
    def test_pair_relations(self, x, y, expected):
        from engine.synastry.engine import branch_relations

        types = [r["type"] for r in branch_relations(x, y)]
        assert expected in types

    def test_unrelated_pair_returns_nothing(self):
        from engine.synastry.engine import branch_relations

        assert branch_relations("酉", "未") == []

    def test_empty_branch_is_not_guessed(self):
        from engine.synastry.engine import branch_relations

        assert branch_relations("", "午") == []


class TestYongshenOverlap:
    def test_shared_and_conflicting_elements_are_separated(self):
        yong = build_synastry(A, B)["bazi"]["yongshen"]
        assert set(yong["a"]["favorable"]) and set(yong["b"]["favorable"])
        # 交集与"一方所需正是另一方所忌"是两件不同的事，不能合并成一个集合
        assert not (set(yong["shared_favorable"])
                    & set(yong["a_needs_what_b_avoids"]))
        assert not (set(yong["shared_favorable"])
                    & set(yong["b_needs_what_a_avoids"]))


class TestMissingInputIsDeclared:
    def test_no_birthplace_means_no_astro_and_a_reason(self):
        without = {k: v for k, v in A.items() if k != "birthplace"}
        result = build_synastry(without, B)
        assert "astro" not in result["systems_computed"]
        assert [u["system"] for u in result["unavailable"]] == ["astro"]
        assert result["unavailable"][0]["reason"]          # 不是空字符串
        # 差异表里必须留一行"未计算"（写在 a/b 两列），否则读者会以为这一项没问题
        rows = [row for row in result["differences"] if "未计算" in (row["a"], row["b"])]
        assert rows and "出生地" in rows[0]["note"]

    def test_bazi_and_ziwei_still_compute(self):
        without = {k: v for k, v in A.items() if k != "birthplace"}
        result = build_synastry(without, B)
        assert set(result["systems_computed"]) == {"bazi", "ziwei"}

    def test_kinds_subset_is_respected(self):
        result = build_synastry(A, B, kinds=("bazi",))
        assert result["systems_computed"] == ["bazi"]
        assert "astro" not in result and "ziwei" not in result
        # 差异表照旧成行，只是星盘/紫微行退化成"未计算"
        assert len(result["differences"]) >= 4


class TestNoScore:
    def test_score_is_present_but_null(self):
        result = build_synastry(A, B)
        assert "score" in result
        assert result["score"] is None
        assert result["score_absent_reason"]

    def test_nothing_that_looks_like_a_score_field(self):
        """输出里不许出现评分类**字段**。

        注意不能拿整段 JSON 搜"匹配度"三个字：`absent` 与 `score_absent_reason`
        里本来就写着"匹配度评分不做"——那句话是承诺，不是分数。
        """
        result = build_synastry(A, B)

        def keys(node, out: set[str]) -> None:
            if isinstance(node, dict):
                for key, value in node.items():
                    out.add(key)
                    keys(value, out)
            elif isinstance(node, list):
                for item in node:
                    keys(item, out)

        found: set[str] = set()
        keys(result, found)
        scoring = {k for k in found
                   if any(word in k.lower()
                          for word in ("score", "match", "compat", "percent"))}
        assert scoring == {"score", "score_absent_reason"}

    def test_absent_lists_the_refusals(self):
        absent = build_synastry(A, B)["absent"]
        joined = " ".join(absent)
        assert "匹配度" in joined and "婚期" in joined and "断语" in joined

    def test_ruleset_pins_the_scope(self):
        assert RULESET["engine"] == "synastry-diff"
        # 这是口径改名，不是放宽断言：版本号键全仓统一为 `engine_version`（P2），
        # 旧键 `version` 已删，两个键不许并存（那会变成两份真相）。
        assert RULESET["engine_version"]
        assert "version" not in RULESET
        assert "匹配度" in " ".join(RULESET["not_computed"])


class TestDifferences:
    def test_every_row_has_four_fields(self):
        for row in build_synastry(A, B)["differences"]:
            assert set(row) == {"dimension", "a", "b", "note"}

    def test_dimensions_cover_the_three_systems(self):
        dims = [row["dimension"] for row in build_synastry(A, B)["differences"]]
        assert "日主" in dims and "太阳星座" in dims and "夫妻宫" in dims


class TestZiweiCross:
    def test_spouse_and_soul_are_read_in_both_directions(self):
        pairs = build_synastry(A, B)["ziwei"]["spouse_vs_soul"]
        assert [p["pair"] for p in pairs] == ["A 夫妻宫 × B 命宫", "B 夫妻宫 × A 命宫"]

    def test_mutagen_lookup_only_uses_own_charts(self):
        """四化取各自盘的四化表，不跨盘重排——出现"别人的星在我的盘里化X"就是错的。"""
        for item in build_synastry(A, B)["ziwei"]["mutagens"]:
            assert item["mutagen"] in ("禄", "权", "科", "忌")
            assert item["side"] in ("B 命宫主星在 A 盘", "A 命宫主星在 B 盘")
