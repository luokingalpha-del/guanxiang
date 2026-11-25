"""流曜（流昌/流曲/流魁/流钺/流禄/流羊/流陀/流马/流鸾/流喜/年解）。

**为什么值得单独一套测试**：流曜是紫微里唯一一组"只看流年干支、与命主本身无关"的星。
它最容易出的错不是算错宫位，而是**被当成命主的固有属性**（"你本来就有流昌"），
或者被和本命的天魁天钺混为一谈（"你命宫天魁" vs "今年流魁在命宫"）。
所以测试分两层：落宫对不对（对 iztro 660 个落宫），以及口径有没有写清。
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from engine.reading.verify import (FLOW_STAR_NAMES, ZIWEI_ALIASES, check_anchors)
from engine.ziwei import extras
from engine.ziwei.constants import ZHI, branch_index
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.liunian import OUT_OF_SCOPE, build_ziwei_liunian

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = json.loads((FIXTURES / "ziwei_flow_golden.json").read_text(encoding="utf-8"))

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}


@pytest.fixture(scope="module")
def chart():
    return build_ziwei_chart(dict(PAYLOAD))


def _liunian(chart, target=date(2026, 6, 1)):
    return build_ziwei_liunian(chart, target)


# ---------------------------------------------------------------- 口径对账

def test_matches_iztro_oracle_for_all_sixty_years():
    """60 甲子 × 11 颗 = 660 个落宫，逐宫比对。干支必须全覆盖，否则"全绿"没意义。"""
    assert {case["yearGanzhi"] for case in GOLDEN} == {
        g + z for g in "甲乙丙丁戊己庚辛壬癸" for z in ZHI if (ord(g) + ord(z)) % 2 == 0
    } or len({case["yearGanzhi"] for case in GOLDEN}) == 60

    mismatches = []
    for case in GOLDEN:
        gan, zhi = case["yearGanzhi"][0], case["yearGanzhi"][1]
        got = {name: ZHI[idx] for name, idx in extras.flow_stars(gan, zhi).items()}
        for item in case["stars"]:
            if got.get(item["name"]) != item["branch"]:
                mismatches.append((case["yearGanzhi"], item["name"],
                                   item["branch"], got.get(item["name"])))
    assert mismatches == [], f"{len(mismatches)} 处不符：{mismatches[:6]}"


def test_flow_names_in_verify_match_the_engine():
    """`verify.py` 里重列了一份星名（不反向依赖排盘模块），两份必须一致。"""
    assert tuple(FLOW_STAR_NAMES) == extras.FLOW_STARS


@pytest.mark.parametrize("gan", list("甲乙丙丁戊己庚辛壬癸"))
def test_lucun_yang_tuo_are_three_adjacent_palaces(gan):
    """流禄/流羊/流陀永远相邻：羊在禄前一位、陀在后一位。这条能在没有 oracle 时自检。"""
    flow = extras.flow_stars(gan, "子")
    assert flow["流羊"] == (flow["流禄"] + 1) % 12
    assert flow["流陀"] == (flow["流禄"] - 1) % 12


@pytest.mark.parametrize("stem", list("甲乙丙丁戊己庚辛壬癸"))
def test_chang_qu_never_land_on_the_four_graves(stem):
    """口诀「不用四墓宫」：流昌/流曲不落辰戌丑未。这是张表最容易被抄错的地方。"""
    graves = {branch_index(z) for z in "辰戌丑未"}
    flow = extras.flow_stars(stem, "子")
    assert flow["流昌"] not in graves
    assert flow["流曲"] not in graves


def test_only_the_year_ganzhi_matters(chart):
    """流曜与生年、性别、时辰无关：换一张本命盘，同一流年的流曜落宫完全一样。"""
    other = build_ziwei_chart({**PAYLOAD,
                               "birth": {"year": 1972, "month": 1, "day": 15,
                                         "hour": 3, "minute": 0},
                               "gender": "female"})
    a = _liunian(chart)["flow_stars"]
    b = _liunian(other)["flow_stars"]
    assert a == b


# ---------------------------------------------------------------- 盘面接线

def test_liunian_carries_eleven_flow_stars_with_positions(chart):
    liu = _liunian(chart)
    flow = liu["flow_stars"]
    assert set(flow) == set(extras.FLOW_STARS)
    assert liu["self_check"]["flow_stars_complete"] is True
    names = {p["name"] for p in chart["palaces"]}
    for name, pos in flow.items():
        assert pos["branch"] in ZHI, name
        assert pos["natal_palace_name"] in names, name
        assert 0 <= pos["palace_index"] < 12


def test_flow_stars_do_not_leak_into_the_natal_chart(chart):
    """流曜不是本命星：除了「年解」，其余十颗在本命盘的星表里一颗都不该出现。

    「年解」是**同名不同物**：本命侧它是 38 杂曜之一（按生年支安），流年侧它是流曜
    （按流年支安）。两套都在盘上，读的时候必须说清是哪一套——这里把这条差异钉住。
    """
    natal = {s["name"] for p in chart["palaces"]
             for key in ("major_stars", "minor_stars", "adjective_stars")
             for s in p.get(key, [])}
    assert natal & (set(extras.FLOW_STARS) - {"年解"}) == set()
    assert "年解" in natal, "年解本来就该同时出现在本命杂曜里"


def test_out_of_scope_stops_claiming_flow_stars_are_missing():
    joined = " ".join(OUT_OF_SCOPE)
    assert not any(item.startswith("流曜") for item in OUT_OF_SCOPE), \
        "流曜已排，不该再有一条以「流曜」开头的缺口声明"
    assert "运曜" in joined, "大限运曜确实没做，必须继续写着"


# ---------------------------------------------------------------- 锚点

def test_anchors_resolve_for_every_flow_star(chart):
    liu = _liunian(chart)
    parts = []
    for name, pos in liu["flow_stars"].items():
        parts.append(f"{name}在{pos['branch']}[紫微.流年.{name}.地支={pos['branch']}]")
        parts.append(f"{name}落{pos['natal_palace_name']}"
                     f"[紫微.流年.{name}.所在宫={pos['natal_palace_name']}]")
    assert check_anchors("，".join(parts), {**chart, "liunian": liu}) == []


def test_wrong_flow_star_anchor_is_caught(chart):
    liu = _liunian(chart)
    right = liu["flow_stars"]["流昌"]["branch"]
    wrong = next(z for z in ZHI if z != right)
    errors = check_anchors(f"[紫微.流年.流昌.地支={wrong}]", {**chart, "liunian": liu})
    assert errors, "写错落宫的流曜锚点必须被判不一致"


def test_alias_table_exposes_both_fields_for_all_eleven():
    keys = set(ZIWEI_ALIASES)
    for name in FLOW_STAR_NAMES:
        assert f"流年.{name}.地支" in keys
        assert f"流年.{name}.所在宫" in keys


# ---------------------------------------------------------------- 提示词

def test_system_prompt_describes_flow_stars_and_their_scope():
    from engine.reading.prompt_builder import SYSTEM_PROMPT_FILE, load_system_prompt

    prompt = load_system_prompt(SYSTEM_PROMPT_FILE["ziwei"])
    assert "流昌" in prompt and "年解" in prompt
    assert "只随流年干支变" in prompt
    assert "运曜" in prompt, "必须点明大限运曜不排，否则模型会把运昌当流昌写"
    # 旧口径「不能谈流年」必须已经改掉，否则与锚点白名单自相矛盾
    assert "不能谈流年/流月/流日盘" not in prompt
