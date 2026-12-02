# -*- coding: utf-8 -*-
"""P5-43 取用三法：`agrees` 改成"各法主用神是否重合"，以及界面上那句话跟着改。

## 这一批在修什么（Fact）

`engine/bazi/strength.py::yongshen_variants` 的旧判据是"各法候选**集合**是否相等"。
扶抑给 2–3 个五行、调候给 1 个、通关给 1 个，集合**永不相等**，于是旧
`agrees=True` 实际只等价于"只有扶抑一法出了候选"——它没说任何关于一致的事。
界面因此只能降级成「已出的取法一致」（`summary.AGREES_LINE` 的旧文案）。
根子在引擎，所以这一批先改判据、再改文案。

新判据：**各法主用神是否重合**。主用神 = `favorable[0]`（`strength.primary_of`），
理由是 `favorable` 有序且顺序与同一候选 `basis` 那句话的先后一致。

## 测试要钉的三类盘 + 一句文案（都用真盘现算，不手搭字典）

1. 多法出候选且主用神**相同** → `agrees=True` + `agree_on` 有值；
   其中要挑一张"候选集合相差很大"的（身强 3 个 vs 调候 1 个），
   钉住新判据的**代价**：一致只是主用神一致。
2. 多法出候选且主用神**不同** → `agrees=False`、`agree_on=None`、`divergence` 两法都在。
3. 只有一法出候选 → `agrees=True` 但那是**空真**，界面上不许说成"一致"。
4. 日主判**中和** → 扶抑自己写着"不显急需之用神"，界面不许把名义上的第一个说成
   "主用神一致"（同一屏上不许自相矛盾）。

另钉两条口径不变量：
- 通关一出，扶抑身弱的主用神恒为同一个印 → 通关**从不**与扶抑在主用神上相反
  （旧判据把这一类误报成了分歧，是这次翻转的主因）；
- `primary_of` 的顺序不是我们另定的：`favorable[0]` 必须出现在 `basis` 里，
  且早于 `favorable[1]`——「有序」这个理由是这条断言的来源，不是注释里的空话。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.bazi.engine import build_bazi_chart               # noqa: E402
from engine.bazi.strength import primary_of                  # noqa: E402
from engine.orchestrator import summary as sm                # noqa: E402

# ── 六个真盘（覆盖冬/夏/春秋，见 docs/68 §4 与 P5-43 交付表）──────────────────
# 冬·子月·中和：扶抑火/土 与 调候火 —— 主用神相同（旧判据判成 False）
WINTER_NEUTRAL = (1990, 12, 15, 12)
# 冬·丑月·身弱：扶抑水/木 与 调候火 —— 主用神不同（真分歧）
WINTER_WEAK = (1992, 1, 20, 14)
# 夏·午月·身弱：扶抑水/木 与 调候水 —— 主用神相同（金水日主身弱，印=水）
SUMMER_WEAK = (1978, 6, 11, 11)
# 夏·午月·中和：扶抑火/土 与 调候水 —— 主用神不同（docs/68 点名的分歧盘）
SUMMER_NEUTRAL = (1985, 6, 25, 14)
# 春·寅月·身弱：扶抑火/土 与 通关火 —— 通关与扶抑同取一个印（旧判据误报分歧）
SPRING_TONGGUAN = (2001, 2, 14, 5)
# 秋·酉月·中和：春秋不作调候论、也不触发通关 —— 只有扶抑一法
AUTUMN_ONLY = (1990, 9, 18, 14)
# 冬·子月·身强：扶抑火/土/金 与 调候火 —— 主用神同而候选表相差最大（代价样本）
WINTER_STRONG = (1978, 12, 19, 11)


def _chart(spec: tuple[int, int, int, int]) -> dict:
    year, month, day, hour = spec
    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": year, "month": month, "day": day, "hour": hour, "minute": 0},
        "gender": "male",
        "time_precision": "L0",
        "query_year": 2026,
    })


def _by_method(chart: dict) -> dict[str, dict]:
    return {c["method"]: c for c in chart["yongshen"]["candidates"]}


def _sets(candidates: list[dict]) -> set[tuple[str, ...]]:
    return {tuple(sorted(c["favorable"])) for c in candidates}


class TestTheNewCriterionOnRealCharts:
    def test_the_old_criterion_would_have_said_no_on_a_genuinely_agreeing_chart(self):
        """多法出候选 + 主用神相同：新 `agrees=True`，而旧判据（集合相等）是 False。

        这条同时钉住"新旧确实不是同一件事"：候选集合仍是两个不同的集合
        （扶抑 2 个 vs 调候 1 个），旧判据因此必然判不一致——正是被修掉的缺陷。
        """
        chart = _chart(SUMMER_WEAK)
        candidates = chart["yongshen"]["candidates"]
        assert len(candidates) == 2, "这张盘要出两法候选，否则测的还是单法空真"
        assert len(_sets(candidates)) == 2, "候选集合本身必须仍不相等（旧判据= False）"
        assert chart["yongshen"]["agrees"] is True
        assert chart["yongshen"]["agree_on"] == "水"
        assert {c["method"]: primary_of(c) for c in candidates} == {"扶抑": "水", "调候": "水"}
        assert chart["yongshen"]["divergence"] == "", "主用神重合就不该再写分歧句"

    def test_agreement_is_about_the_primary_not_the_whole_candidate_list(self):
        """代价样本：身强扶抑给 3 个、调候只给 1 个，主用神同 → 仍然 `agrees=True`。

        这条不掩盖代价，而是把它钉在数据上：一致只在第一个五行上成立。
        """
        chart = _chart(WINTER_STRONG)
        candidates = chart["yongshen"]["candidates"]
        methods = {c["method"]: c["favorable"] for c in candidates}
        assert methods["扶抑"] == ["火", "土", "金"], methods
        assert methods["调候"] == ["火"], methods
        assert len(_sets(candidates)) == 2
        assert chart["yongshen"]["agrees"] is True
        assert chart["yongshen"]["agree_on"] == "火"

    def test_a_different_primary_still_diverges_and_names_both_methods(self):
        """多法出候选 + 主用神不同：`agrees=False`、`agree_on=None`、分歧句照旧逐法写。"""
        chart = _chart(WINTER_WEAK)
        ys = chart["yongshen"]
        assert {c["method"]: primary_of(c) for c in ys["candidates"]} == {
            "扶抑": "水", "调候": "火"}
        assert ys["agrees"] is False
        assert ys["agree_on"] is None
        assert "扶抑" in ys["divergence"] and "调候" in ys["divergence"]
        assert ys["divergence"].count("取") >= 2

    def test_the_summer_diverging_sample_still_diverges(self):
        """分歧样本没被新判据放过：火/土 vs 水 仍是 False（别为了好看把分歧也吃掉）。"""
        ys = _chart(SUMMER_NEUTRAL)["yongshen"]
        assert ys["agrees"] is False and ys["agree_on"] is None
        assert ys["divergence"]


class TestOneMethodIsVacuouslyTrue:
    def test_single_method_is_true_and_that_means_nothing(self):
        """只有一法出候选：`agrees=True` 是空真，所以界面上必须写成"只有一法"。"""
        chart = _chart(AUTUMN_ONLY)
        ys = chart["yongshen"]
        assert [c["method"] for c in ys["candidates"]] == ["扶抑"]
        assert ys["agrees"] is True
        assert ys["agree_on"] == primary_of(ys["candidates"][0])
        note = sm.yongshen_methods(chart)["verdict_note"]
        assert note == sm.SINGLE_METHOD_LINE.format(method="扶抑")
        assert "主用神一致" not in note, "一法出候选不许说成主用神一致"


class TestTheSentenceOnScreen:
    @pytest.mark.parametrize("spec, expected", [
        (SUMMER_WEAK, "扶抑、调候"),
        (SPRING_TONGGUAN, "扶抑、通关"),
    ])
    def test_a_real_agreement_is_said_with_the_shared_element(self, spec, expected):
        """多法主用神重合且日主非中和：可以说一致，但必须点名元素并交代次要候选不同。"""
        chart = _chart(spec)
        block = sm.yongshen_methods(chart)
        agree_on = chart["yongshen"]["agree_on"]
        assert block["verdict_note"] == sm.AGREES_LINE.format(
            methods=expected, on=agree_on)
        assert "主用神一致" in block["verdict_note"]
        assert "次要候选" in block["verdict_note"], "一致只是主用神一致，必须写明"
        assert block["divergence"] == ""

    def test_a_neutral_day_master_does_not_get_the_agreement_sentence(self):
        """中和：引擎 `agrees=True`，但扶抑自己写着"不显急需之用神"，界面不许说一致。

        同一屏上扶抑那行的依据与脚注不许互相打脸，所以这一档单独一句、并且明说不算一致。
        """
        chart = _chart(WINTER_NEUTRAL)
        assert chart["day_master_strength"]["verdict"] == "中和"
        assert chart["yongshen"]["agrees"] is True
        block = sm.yongshen_methods(chart)
        assert block["verdict_note"] == sm.NEUTRAL_VERDICT_LINE.format(
            methods="扶抑、调候", on="火")
        assert block["verdict_note"] != sm.AGREES_LINE.format(
            methods="扶抑、调候", on="火")
        assert "算作「主用神一致」" in block["verdict_note"], "必须明说这一档不算一致"
        assert block["divergence"] == ""

    def test_the_diverging_chart_keeps_the_untouchable_product_line(self):
        """有分歧时那句口径逐字不动（P5-41 立的规矩，本批一个字都没改）。"""
        block = sm.yongshen_methods(_chart(WINTER_WEAK))
        assert block["verdict_note"] == sm.VERDICT_LINE
        assert block["verdict_note"] == "谁主谁从是流派主张，本报告不替你裁定。"
        for banned in ("综合", "建议", "最终", "推荐", "应当", "应该"):
            assert banned not in block["verdict_note"], banned


class TestTongguanNeverContradictsFuyi:
    def test_the_tongguan_pair_always_shares_the_primary(self):
        """口径不变量：通关只在身弱成立，而扶抑身弱先取印 —— 这两法的第一个恒相同。

        所以分歧**只可能来自调候**；旧判据把扶抑与通关也判成"有分歧"，引擎于是往
        「边界」补一句不存在的分歧，这是本批翻转里最大的一类（扫网格 220/1152）。
        注意这条只钉"两者之间不相反"：三法同时出候选时，`agrees` 仍可能因为调候
        不同而为 False——那才是真分歧，不许一并翻成一致。
        """
        hits = 0
        three_way = 0
        for year in (1978, 1985, 1990, 1994, 2001, 2005):
            for month in (2, 3, 4, 5, 6, 7, 11, 12):
                for day in (3, 11, 19, 27):
                    chart = _chart((year, month, day, 11))
                    by = _by_method(chart)
                    if "通关" not in by:
                        continue
                    hits += 1
                    assert primary_of(by["扶抑"]) == primary_of(by["通关"]), (
                        year, month, day, by["扶抑"], by["通关"])
                    if "调候" in by:
                        three_way += 1
                        # 调候同向时才全盘一致；不同向时仍判分歧（没被这条不变量吃掉）
                        same = primary_of(by["调候"]) == primary_of(by["扶抑"])
                        assert chart["yongshen"]["agrees"] is same, (year, month, day)
                    else:
                        assert chart["yongshen"]["agrees"] is True, (year, month, day)
        assert hits >= 20, f"样本里只命中 {hits} 张通关盘，这条断言就没在测什么"
        assert three_way >= 1, "样本里要有一张三法齐出的盘，否则上面那半条分支没跑到"


class TestPrimaryIsTheFirstDeclaredElement:
    def test_the_first_favorable_is_the_first_one_in_the_basis_sentence(self):
        """`primary_of` 的"有序"理由是 **Fact**，不是注释里的空话：逐盘核顺序。

        只在 `basis` 里「取…」那段之后核：身弱的 basis 开头就是「日主木偏弱」，
        日主那个字（木）比「取印（水）」还早出现，直接 `find` 整句会把顺序核反
        ——这条断言第一版就是这么红的，所以定位到"取"之后的那一段。
        """
        checked = 0
        for spec in (WINTER_NEUTRAL, WINTER_WEAK, SUMMER_WEAK, SUMMER_NEUTRAL,
                     SPRING_TONGGUAN, AUTUMN_ONLY, WINTER_STRONG):
            for cand in _chart(spec)["yongshen"]["candidates"]:
                favorable, basis = cand["favorable"], cand["basis"]
                assert favorable and basis
                assert primary_of(cand) == favorable[0]
                if len(favorable) > 1:
                    tail = basis[basis.rfind("取"):]
                    positions = [tail.find(w) for w in favorable]
                    assert all(p >= 0 for p in positions), (favorable, tail)
                    assert positions == sorted(positions), (
                        f"{cand['method']} 的 favorable 顺序与 basis 句子不一致："
                        f"{favorable} / {tail}")
                checked += 1
        assert checked >= 8, f"只核了 {checked} 个候选，样本不够"
