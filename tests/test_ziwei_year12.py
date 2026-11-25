"""将前十二神 / 岁前十二神：口径对账、盘面完整性、锚点与提示词约束。

**为什么这两组值得单独一套测试**：它们只按生年支定，是最容易被误当成"流年神煞"的一组字段。
一旦模型把它写成"今年犯丧门"，报告就废了——而单看数值又没错。所以测试分两层：
口径（数值对不对）与说法（能不能被当成流年）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.reading.prompt_builder import prompt_view
from engine.reading.verify import ZA_YAO_NOT_IN_SCOPE, check_anchors, check_entities
from engine.ziwei import extras
from engine.ziwei.engine import OUT_OF_SCOPE, build_ziwei_chart

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = json.loads((FIXTURES / "ziwei_year12_golden.json").read_text(encoding="utf-8"))

ZHI = extras.ZHI


def _chart(year: int, month: int = 3, day: int = 15, hour: int = 0):
    return build_ziwei_chart({
        "calendar_type": "solar",
        "birth": {"year": year, "month": month, "day": day, "hour": hour, "minute": 0},
        "gender": "male",
        "time_precision": "L0",
    })


def _by_name(chart):
    return {p["name"]: p for p in chart["palaces"]}


# ---------------------------------------------------------------- 口径对账

def test_matches_iztro_oracle_palace_by_palace():
    """iztro 2.6.5（MIT）生成的 24 例 × 12 宫 = 288 宫，逐宫比对，一个都不许差。"""
    mismatches = []
    for case in GOLDEN:
        year = int(case["date"][:4])
        chart = _chart(year, int(case["date"][5:7]), int(case["date"][8:10]))
        got = {p["branch"]: p for p in chart["palaces"]}
        for palace in case["palaces"]:
            branch = palace["branch"]
            for field in ("jiangqian", "suiqian"):
                want = palace[f"{field}12"]
                have = got[branch][field]
                if want != have:
                    mismatches.append((case["date"], branch, field, want, have))
    assert mismatches == [], f"{len(mismatches)} 处不符：{mismatches[:6]}"


def test_oracle_covers_all_twelve_year_branches():
    """样本本身要覆盖 12 个年支——否则"全绿"可能只是样本没覆盖到。"""
    assert {case["yearZhi"] for case in GOLDEN} == set(ZHI)


# ---------------------------------------------------------------- 排布规律

@pytest.mark.parametrize("year_zhi", list(ZHI))
def test_each_palace_carries_exactly_one_of_each_series(year_zhi):
    got_jq = sorted(extras.jiangqian12(year_zhi).values())
    got_sq = sorted(extras.suiqian12(year_zhi).values())
    assert got_jq == sorted(extras.JIANGQIAN_12)
    assert got_sq == sorted(extras.SUIQIAN_12)
    # 12 个宫位索引必须互不相同（不能两颗挤一宫、也不能空一宫）
    assert len(set(extras.jiangqian12(year_zhi))) == 12
    assert len(set(extras.suiqian12(year_zhi))) == 12


@pytest.mark.parametrize("year_zhi", list(ZHI))
def test_jiangxing_sits_on_the_wang_branch_and_suijian_on_the_year_branch(year_zhi):
    """将星落子午卯酉（三合局的旺支）；岁建就压在生年支上。口诀的两条硬约束。"""
    jq = extras.jiangqian12(year_zhi)
    star_branch = next(ZHI[i] for i, name in jq.items() if name == "将星")
    assert star_branch in ("子", "午", "卯", "酉")

    sq = extras.suiqian12(year_zhi)
    jian_branch = next(ZHI[i] for i, name in sq.items() if name == "岁建")
    assert jian_branch == year_zhi


def test_series_ignore_gender_and_hour():
    """只按年支定：换性别、换时辰，两组的排布必须一模一样。"""
    layouts = set()
    for hour in (0, 7, 14, 21):
        for gender in ("male", "female"):
            chart = build_ziwei_chart({
                "calendar_type": "solar",
                "birth": {"year": 1990, "month": 5, "day": 20, "hour": hour, "minute": 0},
                "gender": gender,
                "time_precision": "L0",
            })
            layouts.add(tuple((p["branch"], p["jiangqian"], p["suiqian"]) for p in chart["palaces"]))
    assert len(layouts) == 1


def test_dahao_not_suipo_under_default_convention():
    """中州派把这颗叫「岁破」。本盘走 iztro default，用「大耗」，别两套混写。"""
    assert "大耗" in extras.SUIQIAN_12 and "岁破" not in extras.SUIQIAN_12
    chart = _chart(1990)
    assert chart["ruleset"]["suiqian_12_rule"].endswith("口径）")


# ---------------------------------------------------------------- 声明与门禁

def test_ruleset_declares_both_conventions_and_the_oracle():
    ruleset = _chart(1990)["ruleset"]
    assert "将星" in ruleset["jiangqian_12_rule"]
    assert "岁建" in ruleset["suiqian_12_rule"]
    assert "288" in ruleset["year12_source"]
    assert "只按年支安" in ruleset["jiangqian_12_rule"]


def test_out_of_scope_stops_claiming_they_are_missing():
    joined = " ".join(OUT_OF_SCOPE)
    assert "将前十二神" not in joined and "岁前十二神" not in joined
    # 还缺的那些必须继续老实写着
    assert "流曜" in joined


def test_reject_list_only_keeps_the_two_zhongzhou_stars():
    """龙德/大耗/将星/指背 现在是真字段，绝不能留在"出现即编造"名单里。"""
    assert set(ZA_YAO_NOT_IN_SCOPE) == {"截空", "劫杀"}
    entities = check_entities("岁前有龙德与大耗，将前见指背、将星。", _chart(1990), "ziwei")
    assert entities == []


def test_anchors_resolve_for_both_new_fields():
    chart = _chart(1990)
    ming = _by_name(chart)["命宫"]
    good = (f"命宫将前为{ming['jiangqian']}[紫微.宫.命宫.将前={ming['jiangqian']}]，"
            f"岁前为{ming['suiqian']}[紫微.宫.命宫.岁前={ming['suiqian']}]")
    assert check_anchors(good, chart) == []

    wrong = chart["palaces"][1]
    bad = f"[紫微.宫.命宫.将前={wrong['jiangqian']}]"
    if wrong["jiangqian"] != ming["jiangqian"]:
        assert check_anchors(bad, chart), "锚点值与该宫不符却通过了"


def test_prompt_view_and_system_prompt_both_carry_the_warning():
    chart = _chart(1990)
    palace = prompt_view("ziwei", chart)["palaces"][0]
    assert palace["jiangqian"] and palace["suiqian"]

    from engine.reading.prompt_builder import SYSTEM_PROMPT_FILE, load_system_prompt
    prompt = load_system_prompt(SYSTEM_PROMPT_FILE["ziwei"])
    assert "将前十二神" in prompt and "岁前十二神" in prompt
    assert "只按生年支安" in prompt
    # 旧说法必须消失，否则模型会以为这两组没算
    assert "将前十二神、岁前十二神）一律不许提" not in prompt
