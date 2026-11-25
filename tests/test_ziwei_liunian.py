"""紫微流年盘：iztro 金样本对齐 + 口径边界 + 结构不变量。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from engine.common.errors import EngineUnavailableError
from engine.ziwei.constants import PALACE_NAMES
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.liunian import (
    DOUJUN_NOTE,
    OUT_OF_SCOPE,
    build_ziwei_liunian,
)
from lunar_python import Solar

GOLDEN = Path(__file__).parent / "fixtures" / "ziwei_liunian_golden.json"

HOUR = {0: 0, 1: 2, 2: 4, 3: 6, 4: 8, 5: 10, 6: 12, 7: 14, 8: 16, 9: 18, 10: 20, 11: 22, 12: 23}


def _natal(record: dict) -> dict:
    y, m, d = (int(x) for x in record["solar"].split("-"))
    return build_ziwei_chart({
        "calendar_type": "solar",
        "birth": {"year": y, "month": m, "day": d, "hour": HOUR[record["timeIndex"]],
                  "minute": 30},
        "gender": record["gender"],
        "time_precision": "L0",
    })


@pytest.fixture(scope="module")
def golden() -> list[dict]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))["records"]


@pytest.fixture(scope="module")
def natal_charts(golden) -> dict:
    cache: dict = {}
    for record in golden:
        key = (record["solar"], record["timeIndex"], record["gender"])
        if key not in cache:
            cache[key] = _natal(record)
    return cache


class TestGoldenAlignment:
    """120 组（12 组出生数据 × 10 个流年），五个维度全部字段级对齐 iztro。"""

    def test_liunian_year_ganzhi(self, golden, natal_charts):
        for r in golden:
            chart = natal_charts[(r["solar"], r["timeIndex"], r["gender"])]
            ln = build_ziwei_liunian(chart, date.fromisoformat(r["target"]))
            assert ln["target"]["year_ganzhi"] == r["yearly_stem"] + r["yearly_branch"], (
                f"{r['solar']}@{r['target']} 流年干支应为 "
                f"{r['yearly_stem'] + r['yearly_branch']}，实际 {ln['target']['year_ganzhi']}")

    def test_tai_sui_palace_index(self, golden, natal_charts):
        for r in golden:
            chart = natal_charts[(r["solar"], r["timeIndex"], r["gender"])]
            ln = build_ziwei_liunian(chart, date.fromisoformat(r["target"]))
            assert ln["tai_sui"]["palace_index"] == r["yearly_index"], (
                f"{r['solar']}@{r['target']} 流年命宫应为 {r['yearly_index']}，"
                f"实际 {ln['tai_sui']['palace_index']}")

    def test_twelve_palace_names(self, golden, natal_charts):
        for r in golden:
            chart = natal_charts[(r["solar"], r["timeIndex"], r["gender"])]
            ln = build_ziwei_liunian(chart, date.fromisoformat(r["target"]))
            assert [p["name"] for p in ln["palaces"]] == r["yearly_palace_names"], (
                f"{r['solar']}@{r['target']} 流年十二宫名不一致")

    def test_liunian_sihua(self, golden, natal_charts):
        for r in golden:
            chart = natal_charts[(r["solar"], r["timeIndex"], r["gender"])]
            ln = build_ziwei_liunian(chart, date.fromisoformat(r["target"]))
            mine = [ln["sihua"][h]["star"] for h in ("禄", "权", "科", "忌")]
            assert mine == r["yearly_mutagen"], (
                f"{r['solar']}@{r['target']} 流年四化应为 {r['yearly_mutagen']}，实际 {mine}")

    def test_doujun_index(self, golden, natal_charts):
        """斗君用「流月宫位 − 农历月 + 1」从 iztro 的 monthly.index 反推后比对。"""
        for r in golden:
            chart = natal_charts[(r["solar"], r["timeIndex"], r["gender"])]
            target = date.fromisoformat(r["target"])
            ln = build_ziwei_liunian(chart, target)
            lunar_month = abs(Solar.fromYmd(target.year, target.month, target.day)
                              .getLunar().getMonth())
            derived = (r["monthly_index"] - lunar_month + 1) % 12
            assert ln["doujun"]["palace_index"] == derived, (
                f"{r['solar']}@{r['target']} 斗君应为 {derived}，"
                f"实际 {ln['doujun']['palace_index']}")


class TestStructure:
    def test_tai_sui_is_year_branch_palace(self, ziwei_chart):
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        branch = next(p["branch"] for p in ziwei_chart["palaces"]
                      if p["palace_index"] == ln["tai_sui"]["palace_index"])
        assert branch == ln["tai_sui"]["branch"] == ln["target"]["year_ganzhi"][1]

    def test_twelve_names_unique_and_complete(self, ziwei_chart):
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        names = [p["name"] for p in ln["palaces"]]
        assert len(names) == 12
        assert sorted(names) == sorted(PALACE_NAMES)
        soul = next(p for p in ln["palaces"] if p["name"] == "命宫")
        assert soul["palace_index"] == ln["tai_sui"]["palace_index"]

    def test_sihua_stars_exist_in_natal_chart(self, ziwei_chart):
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        placements = {}
        for p in ziwei_chart["palaces"]:
            for s in p["major_stars"] + p["minor_stars"]:
                placements[s["name"]] = p["branch"]
        for hua in ("禄", "权", "科", "忌"):
            item = ln["sihua"][hua]
            assert placements[item["star"]] == item["branch"]

    def test_sihua_four_stars_distinct(self, ziwei_chart):
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        stars = [ln["sihua"][h]["star"] for h in ("禄", "权", "科", "忌")]
        assert len(set(stars)) == 4

    def test_nominal_age_and_daxian(self, ziwei_chart):
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        assert ln["age"]["nominal"] == 2026 - 1990 + 1
        daxian = ln["age"]["daxian"]
        assert daxian is not None
        lo, hi = daxian["range"]
        assert lo <= ln["age"]["nominal"] <= hi

    def test_self_check_all_true(self, ziwei_chart):
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        sc = ln["self_check"]
        assert sc["palace_count"] == 12
        assert sc["tai_sui_matches_year_branch"] is True
        assert sc["sihua_stars_all_found"] is True
        assert sc["doujun_within_palaces"] is True
        assert sc["daxian_found"] is True
        assert ln["warnings"] == []

    def test_deterministic(self, ziwei_chart):
        a = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        b = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        assert a == b

    def test_doujun_independent_formula(self, ziwei_chart):
        """独立算式复核：斗君 = 太岁宫 + 1 + 时支序 − 生月。"""
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        tai = ln["tai_sui"]["palace_index"]
        hour = ziwei_chart["calendar"]["hour_branch_index"]
        month = ziwei_chart["calendar"]["lunar"]["month_used_for_palace"]
        assert ln["doujun"]["palace_index"] == (tai + 1 + hour - month) % 12

    def test_tai_sui_advances_one_per_year(self, ziwei_chart):
        a = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
        b = build_ziwei_liunian(ziwei_chart, date(2027, 6, 1))
        assert (b["tai_sui"]["palace_index"] - a["tai_sui"]["palace_index"]) % 12 == 1


class TestYearBoundary:
    """流年按农历正月初一换年 —— 与八字的立春不同，这是必须显式声明的产品差异。"""

    def test_before_lunar_new_year_keeps_old_year(self, ziwei_chart):
        # 2026-02-10：立春（2/4）已过，但农历仍是腊月廿三 → 紫微流年仍是乙巳
        ln = build_ziwei_liunian(ziwei_chart, date(2026, 2, 10))
        assert ln["target"]["year_ganzhi"] == "乙巳"

    def test_lunar_new_year_day_flips(self, ziwei_chart):
        old = build_ziwei_liunian(ziwei_chart, date(2026, 2, 16))
        new = build_ziwei_liunian(ziwei_chart, date(2026, 2, 17))
        assert old["target"]["year_ganzhi"] == "乙巳"
        assert new["target"]["year_ganzhi"] == "丙午"

    def test_diverges_from_lichun_boundary(self, ziwei_chart):
        """2026-02-10：立春已过（八字算丙午），农历未到正月初一（紫微算乙巳）。"""
        target = date(2026, 2, 10)
        lunar = Solar.fromYmd(target.year, target.month, target.day).getLunar()
        assert lunar.getYearInGanZhiByLiChun() == "丙午"
        assert lunar.getYearInGanZhi() == "乙巳"
        assert build_ziwei_liunian(ziwei_chart, target)["target"]["year_ganzhi"] == "乙巳"

    def test_boundary_declared_in_ruleset(self, ziwei_chart):
        ruleset = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))["ruleset"]
        assert ruleset["year_boundary"] == "lunar_new_year"
        assert "立春" in ruleset["year_boundary_note"]


class TestDeclaredScope:
    def test_out_of_scope_listed(self, ziwei_chart):
        ruleset = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))["ruleset"]
        assert ruleset["out_of_scope"] == list(OUT_OF_SCOPE)
        joined = "".join(OUT_OF_SCOPE)
        # 流曜与将前/岁前十二神已补（见 tests/test_ziwei_flow.py、test_ziwei_year12.py），
        # 这里只锁"仍然没做"的那几项。
        for item in ("流月", "小限", "运曜"):
            assert item in joined
        assert "十二神" not in joined, "流年神煞（将前/岁前）已排，不该再声明为缺口"

    def test_doujun_disagreement_declared(self, ziwei_chart):
        ruleset = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))["ruleset"]
        assert "流派" in ruleset["doujun_note"]
        assert DOUJUN_NOTE == ruleset["doujun_note"]

    def test_no_llm_import(self):
        import engine.ziwei.liunian as mod
        source = Path(mod.__file__).read_text(encoding="utf-8")
        for banned in ("engine.llm", "openai", "urllib", "requests"):
            assert banned not in source


class TestRejection:
    def test_empty_chart_rejected(self):
        with pytest.raises(EngineUnavailableError, match="缺少紫微本命盘"):
            build_ziwei_liunian({})

    def test_chart_without_palaces_rejected(self):
        with pytest.raises(EngineUnavailableError):
            build_ziwei_liunian({"calendar": {"lunar": {"year": 1990}}})

    def test_bazi_chart_rejected(self, bazi_chart):
        with pytest.raises(EngineUnavailableError):
            build_ziwei_liunian(bazi_chart)
