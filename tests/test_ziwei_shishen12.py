"""博士十二神 / 长生十二神与 iztro 金样本的对齐（`shishen12_golden.json`，195 例 × 12 宫）。

这份金样本原先是个**孤儿**：`gen_shishen12.mjs` 生成了它、`golden.sha256` 锁住了它的
哈希，但没有任何 pytest 读它——`_tools/crosscheck_shishen12.py` 只是个手工脚本，
没人跑就等于没有；而哈希锁只保证"文件没被悄悄改"，**不保证"引擎还跟它对得上"**。
这个文件补的就是后半句：引擎的十二神口径一变，这里立刻红。

字段对应（先说清，不是猜出来的）：
- iztro `palaces[].changsheng12` ↔ 本仓 `chart["palaces"][].changsheng`
  ——两边都是「长生十二神」，一宫一名，按**地支**对齐宫位；
- iztro `palaces[].boshi12` ↔ 本仓 `chart["palaces"][].boshi`（博士十二神）。
  本仓这两个字段由 `engine/ziwei/extras.py` 的 `changsheng12()` / `boshi12()` 按
  五行局起点、禄存起点加阳男阴女顺逆算出，iztro 侧是同一套传统安法。

iztro 的 `timeIndex` 语义（0=早子 0 点、12=晚子 23 点、其余 `2*ti-1`）**不在这里重写**，
直接取 `tests/test_ziwei_alignment.py` 的 `_hour_from_time_index`：同一个映射写两份，
迟早一份会漂（手工脚本 `crosscheck_shishen12.py` 就用了另一套近似映射）。

样本覆盖：15 个出生日 × 13 个时辰序号 × 男女交替 = 195 例、2340 个宫位格。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.ziwei import extras
from engine.ziwei.engine import build_ziwei_chart
from test_ziwei_alignment import _hour_from_time_index

REPO_ROOT = Path(__file__).resolve().parents[1]

# 本模块要读取的全部金样本。`tests/test_golden_manifest.py` 直接 import 这份常量，
# 断言"哈希清单覆盖了测试真正读到的文件"——覆盖率只有这一处真源。
GOLDEN_FILE = REPO_ROOT / "_tools" / "iztro-oracle" / "shishen12_golden.json"
GOLDEN_FILES: tuple[Path, ...] = (GOLDEN_FILE,)

# 缺金样本时**显式 skip 并点名缺哪个文件**，绝不静默通过（与 test_ziwei_alignment 同规矩）。
# 真正的守门人是 test_golden_manifest.py：它不 skip，文件丢了就是红的。
if not GOLDEN_FILE.is_file():
    CASES: list[dict] = []
    pytestmark = pytest.mark.skip(
        reason=f"金样本缺失，无法与 iztro 对齐十二神，缺：{GOLDEN_FILE}；"
               "生成与校验方式见 _tools/iztro-oracle/README.md"
    )
else:
    CASES = json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))

# (本仓字段, iztro 字段, 本仓的十二神名单)。名单同时用来验证"名字没有越出传统那十二个"。
FIELDS = (
    ("changsheng", "changsheng12", extras.CHANGSHENG_12, "长生十二神"),
    ("boshi", "boshi12", extras.BOSHI_12, "博士十二神"),
)


def _payload(case: dict) -> dict:
    """iztro 侧的一例 → 本仓 `build_ziwei_chart` 的入参。

    只喂年月日时与性别：这份金样本的用途就是"同一出生条件下十二神落宫是否一致"，
    多喂别的（真太阳时、出生地）会让差异说不清是口径不同还是输入不同。
    """
    year, month, day = (int(part) for part in case["date"].split("-"))
    return {
        "calendar_type": "solar",
        "birth": {"year": year, "month": month, "day": day,
                  "hour": _hour_from_time_index(int(case["timeIndex"])), "minute": 0},
        # iztro 的 gender 是「男/女」，本仓是 male/female：显式映射，不要靠猜
        "gender": "male" if case["gender"] == "男" else "female",
        "time_precision": "L0",
    }


def _ours(case: dict) -> dict[str, dict]:
    """本仓这一例的十二宫，按**地支**索引（两边唯一稳定的对齐键）。"""
    chart = build_ziwei_chart(_payload(case))
    return {palace["branch"]: palace for palace in chart["palaces"]}


class TestGoldenShape:
    """先钉住金样本自身的形状：它坏了，下面的对齐断言就会"因为没东西可比"而绿。"""

    def test_cases_are_not_empty(self):
        assert len(CASES) >= 100, f"金样本只有 {len(CASES)} 例，覆盖不足"

    def test_every_case_has_twelve_distinct_palaces(self):
        assert CASES
        for case in CASES:
            branches = [palace["branch"] for palace in case["palaces"]]
            assert len(branches) == 12, f"{case['date']}#{case['timeIndex']} 的宫位不是 12 个"
            assert len(set(branches)) == 12, (
                f"{case['date']}#{case['timeIndex']} 的宫位地支有重复：{branches}")

    def test_cases_cover_both_genders_and_all_time_indexes(self):
        assert CASES
        assert {case["gender"] for case in CASES} == {"男", "女"}
        assert {int(case["timeIndex"]) for case in CASES} == set(range(13)), (
            "时辰序号没有覆盖 0–12（含早子/晚子），晚子时那格最容易错")


class TestShishen12Alignment:
    """逐宫比对：2340 个格子里，长生/博士十二神必须与 iztro 逐个相同。"""

    @pytest.mark.parametrize("field,theirs_key,names,label", FIELDS,
                             ids=[item[0] for item in FIELDS])
    def test_matches_iztro(self, field, theirs_key, names, label):
        assert CASES
        mismatches: list[str] = []
        total = 0
        for case in CASES:
            mine = _ours(case)
            for palace in case["palaces"]:
                theirs = palace.get(theirs_key) or None
                got = mine[palace["branch"]].get(field) or None
                total += 1
                if theirs != got:
                    mismatches.append(
                        f"{case['date']} 时支#{case['timeIndex']} {case['gender']} "
                        f"{palace['branch']}宫：iztro={theirs!r} 本仓={got!r}")
        assert total >= len(CASES) * 12, f"只比到 {total} 个宫位格"
        assert not mismatches, (
            f"{label} 与 iztro 不一致 {len(mismatches)}/{total} 处（前 12 条）：\n  "
            + "\n  ".join(mismatches[:12]))

    @pytest.mark.parametrize("field,theirs_key,names,label", FIELDS,
                             ids=[item[0] for item in FIELDS])
    def test_names_stay_inside_the_traditional_twelve(self, field, theirs_key, names, label):
        """本仓产出的名字不许越出传统十二神名单（金样本那边的名字同样要落在名单里）。"""
        assert CASES
        seen = set()
        for case in CASES:
            for palace in _ours(case).values():
                name = palace.get(field)
                assert name in names, f"{label}出现名单外的名字：{name!r}"
                seen.add(name)
            for palace in case["palaces"]:
                name = palace.get(theirs_key) or None
                assert name is None or name in names, (
                    f"金样本里的{label}出现名单外的名字：{name!r}")
        assert seen == set(names), f"{label}没有覆盖全部十二个名字，缺：{sorted(set(names) - seen)}"
