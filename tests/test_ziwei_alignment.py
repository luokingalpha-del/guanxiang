"""紫微斗数与 iztro 金样本的字段级对齐测试。

金样本来源：iztro 2.6.5（MIT）在 Node 侧生成，仅作**测试期 oracle**，不进运行时。
生成脚本：`_tools/iztro-oracle/gen_golden.mjs`；产物 `_tools/iztro-oracle/ziwei_golden.json`
与 `tests/fixtures/ziwei_golden.json` 字节一致，两者都已入库，sha256 见
`_tools/iztro-oracle/golden.sha256`（说明见同目录 README.md）。

对齐范围（v1，已在 ruleset.out_of_scope 里声明不复现的部分不参与比对）：
- 农历日期（含闰月标记）
- 命宫支 / 身宫支 / 五行局 / 命主 / 身主 / 紫微落宫
- 十二宫的宫干、支、宫名、身宫标记、来因宫标记
- 十四主星与十四辅星的落宫 + 生年四化
- 大限区间与顺逆

比对失败时报出**具体字段**与差异值，而不是只给一个百分比。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.ziwei.engine import build_ziwei_chart

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"

# 本模块要读取的全部金样本。`tests/test_golden_manifest.py` 直接 import 这份常量
# 来断言"校验清单覆盖了测试真正用到的文件"——覆盖率只有这一处真源，不硬编码两份。
GOLDEN_FILE = FIXTURES / "ziwei_golden.json"
GOLDEN_FILES: tuple[Path, ...] = (GOLDEN_FILE,)


def _rel(path: Path) -> str:
    """仓库内相对路径（posix 风格），用于跳过理由里点名具体文件。"""
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:  # 不在仓库内时退回绝对路径，理由照样可读
        return str(path)


MISSING_GOLDEN: tuple[Path, ...] = tuple(p for p in GOLDEN_FILES if not p.is_file())

# 缺金样本时**显式 skip 并点名缺哪个文件**，绝不静默通过。
# 改前行为：模块级 read_text 直接抛 FileNotFoundError → 整份模块 collection error，
# 信息是"某个文件没找到"，既没说清是金样本、也没给生成方式。
# 真正的守门人是 tests/test_golden_manifest.py：它断言清单里每个文件都存在，
# 所以金样本被误删/被悄悄改时，那里仍然是红的，不会变成一片绿。
if MISSING_GOLDEN:
    GOLDEN: list[dict] = []
    pytestmark = pytest.mark.skip(
        reason="金样本缺失，无法与 iztro oracle 对齐，缺："
        + "、".join(_rel(p) for p in MISSING_GOLDEN)
        + "；生成与校验方式见 _tools/iztro-oracle/README.md"
    )
else:
    GOLDEN = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))["cases"]

ZIWEI_IDX = {c["input"]["solarDate"] + str(c["input"]["timeIndex"]): i for i, c in enumerate(GOLDEN)}


def _hour_from_time_index(ti: int) -> int:
    """iztro 的 timeIndex -> 小时。0=早子(0点)，12=晚子(23点)，其余 2*ti-1。"""
    if ti == 0:
        return 0
    if ti == 12:
        return 23
    return 2 * ti - 1


def _payload(case: dict) -> dict:
    date = case["input"]["solarDate"]
    y, m, d = (int(x) for x in date.split("-"))
    ti = case["input"]["timeIndex"]
    return {
        "calendar_type": "solar",
        "birth": {"year": y, "month": m, "day": d, "hour": _hour_from_time_index(ti), "minute": 0},
        "gender": "male" if case["input"]["gender"] == "男" else "female",
        "time_precision": "L0",
        "options": {"leap_month_rule": "as_next_month" if case["input"]["fixLeap"] else "as_same_month"},
    }


def _ids():
    return [f"{c['input']['solarDate']}|ti{c['input']['timeIndex']}|{c['input']['gender']}"
            f"{'|nofix' if not c['input']['fixLeap'] else ''}" for c in GOLDEN]


def _diff(chart: dict, case: dict) -> list[str]:
    """逐字段比对，返回人可读的差异清单。"""
    out: list[str] = []

    g_lunar = case["lunar"]
    c_lunar = chart["calendar"]["lunar"]
    if (c_lunar["year"], c_lunar["month"], c_lunar["day"], c_lunar["is_leap"]) != (
            g_lunar["lunarYear"], g_lunar["lunarMonth"], g_lunar["lunarDay"], g_lunar["isLeap"]):
        out.append(f"农历 {c_lunar} != 金样本 {g_lunar}")

    core = chart["core"]
    for mine, theirs, label in (
        (core["soul_branch"], case["soulBranch"], "命宫支"),
        (core["body_branch"], case["bodyBranch"], "身宫支"),
        (core["five_elements"], case["fiveElements"], "五行局"),
        (core["soul_star"], case["soulStar"], "命主"),
        (core["body_star"], case["bodyStar"], "身主"),
    ):
        if mine != theirs:
            out.append(f"{label} {mine} != {theirs}")

    # 紫微落宫：金样本里带紫微主星的宫
    g_ziwei = next(p["branch"] for p in case["palaces"] if any(s["name"] == "紫微" for s in p["majors"]))
    if core["ziwei_branch"] != g_ziwei:
        out.append(f"紫微落宫 {core['ziwei_branch']} != {g_ziwei}")

    by_branch = {p["branch"]: p for p in chart["palaces"]}
    for gp in case["palaces"]:
        mp = by_branch.get(gp["branch"])
        if mp is None:
            out.append(f"缺宫位 {gp['branch']}")
            continue
        where = f"{gp['branch']}宫"
        if mp["name"] != gp["name"]:
            out.append(f"{where}名 {mp['name']} != {gp['name']}")
        if mp["heavenly_stem"] != gp["stem"]:
            out.append(f"{where}宫干 {mp['heavenly_stem']} != {gp['stem']}")
        if mp["is_body_palace"] != gp["isBodyPalace"]:
            out.append(f"{where}身宫标记不符")
        if mp["is_original_palace"] != gp["isOriginalPalace"]:
            out.append(f"{where}来因宫标记不符")

        mine_major = {s["name"]: s["mutagen"] for s in mp["major_stars"]}
        gold_major = {s["name"]: s["mutagen"] for s in gp["majors"]}
        if set(mine_major) != set(gold_major):
            out.append(f"{where}主星 {sorted(mine_major)} != {sorted(gold_major)}")
        elif mine_major != gold_major:
            out.append(f"{where}四化 {mine_major} != {gold_major}")

        mine_minor = {s["name"]: s["mutagen"] for s in mp["minor_stars"]}
        gold_minor = {s["name"]: s["mutagen"] for s in gp["minors"]}
        if set(mine_minor) != set(gold_minor):
            out.append(f"{where}辅星 {sorted(mine_minor)} != {sorted(gold_minor)}")
        elif mine_minor != gold_minor:
            out.append(f"{where}辅星四化 {mine_minor} != {gold_minor}")

        if mp["decadal"]["range"] != gp["decadal"]["range"]:
            out.append(f"{where}大限 {mp['decadal']['range']} != {gp['decadal']['range']}")

    return out


class TestGoldenCoverage:
    def test_enough_cases(self):
        assert len(GOLDEN) >= 100, "金样本不足 100 例"

    def test_covers_all_five_elements_classes(self):
        assert len({c["fiveElements"] for c in GOLDEN}) == 5

    def test_covers_all_twelve_ziwei_positions(self):
        positions = {
            next(p["branch"] for p in c["palaces"] if any(s["name"] == "紫微" for s in p["majors"]))
            for c in GOLDEN
        }
        assert len(positions) == 12

    def test_covers_all_thirteen_time_indexes(self):
        assert len({c["input"]["timeIndex"] for c in GOLDEN}) == 13


@pytest.mark.parametrize("case", GOLDEN, ids=_ids())
def test_field_level_alignment(case):
    chart = build_ziwei_chart(_payload(case))
    diffs = _diff(chart, case)
    assert diffs == [], (
        f"与 iztro 金样本不一致（{case['input']['solarDate']} "
        f"ti={case['input']['timeIndex']} {case['input']['gender']}）：\n  " + "\n  ".join(diffs[:12])
    )


def test_overall_alignment_rate_is_total():
    """一次性汇总：确认没有任何一例被漏比。"""
    failed = 0
    for case in GOLDEN:
        if _diff(build_ziwei_chart(_payload(case)), case):
            failed += 1
    assert failed == 0, f"{failed}/{len(GOLDEN)} 例存在差异"
