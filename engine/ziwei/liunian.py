"""紫微流年盘：流年命宫、流年十二宫、流年四化、斗君、大限定位。

**纯确定性计算**，不含任何 LLM 调用，也不做吉凶判断。

口径声明（每条都写进 ruleset，因为流派差异真实存在）：
- 流年按**农历正月初一**换年（与八字的立春不同，这是两家体系的固有差异，不是 bug）
- 流年命宫 = 流年地支所在宫（太岁宫）
- 流年十二宫以流年命宫起，命→兄→夫→子→财→疾→迁→友→官→田→福→父，逆行
- 流年四化以**流年天干**查四化表，作用于本命星曜（星曜位置不随流年移动）
- 斗君＝太岁宫起正月、逆数至生月，再由该宫起子时顺数至生时
"""

from __future__ import annotations

from datetime import date

from lunar_python import Solar

from engine.common.errors import EngineUnavailableError
from engine.ziwei import extras
from engine.ziwei.constants import MAJOR_STARS, MINOR_STARS, PALACE_NAMES, SIHUA, branch_index

ENGINE_VERSION = "0.1.0"

OUT_OF_SCOPE = (
    "流月 / 流日 / 流时盘（斗君已算出，但只作追溯用，不展开）",
    "小限与童限",
    "大限流曜（运曜）：本版只排流年流曜，运曜按大限干支另算，未做",
)

OUT_OF_SCOPE_CATEGORIES = (
    "流月流日流时盘",
    "小限与童限",
    "大限运曜",
)

DOUJUN_RULE = "太岁宫起正月逆数至生月，再由该宫起子时顺数至生时"
DOUJUN_NOTE = (
    "斗君只用于定位流月起点。本版只做流年，斗君仅作追溯字段，"
    "不参与任何流年结论。流派对斗君数法存在分歧（有文献作「顺数至生月再逆数至生时」），"
    "本实现与 iztro 对齐并已用金样本固定。"
)


def _lunar_of(d: date):
    return Solar.fromYmd(d.year, d.month, d.day).getLunar()


def star_index(chart: dict) -> dict[str, dict]:
    """星曜 → 所在宫（本命星位，不随流年、也不随大限移动）。

    公开给飞星图层（`engine/ziwei/flying.py`）复用：流年四化、大限四化、
    宫干飞化都要回答"这颗星在哪一宫"，三处各写一遍迟早有一处与盘面对不上，
    而对不上的表现是"同一颗星在报告里有两个位置"。
    """
    index: dict[str, dict] = {}
    for p in chart.get("palaces", []):
        for star in p.get("major_stars", []) + p.get("minor_stars", []):
            index.setdefault(star["name"], {
                "palace_name": p["name"],
                "branch": p["branch"],
                "palace_index": p["palace_index"],
                "heavenly_stem": p["heavenly_stem"],
            })
    return index


def daxian_of(chart: dict, nominal_age: int) -> dict | None:
    """虚岁 → 所在大限（区间取盘面 `palaces[].decadal`，不另推起运规则）。"""
    for p in chart.get("palaces", []):
        lo, hi = (p.get("decadal") or {}).get("range") or (None, None)
        if lo is None:
            continue
        if lo <= nominal_age <= hi:
            return {
                "range": [lo, hi],
                "branch": p["branch"],
                "palace_name": p["name"],
                "heavenly_stem": p["heavenly_stem"],
                "palace_index": p["palace_index"],
            }
    return None


def nominal_age_of(chart: dict, target_date: date | None = None) -> int:
    """虚岁 = 目标日的农历年 − 出生农历年 + 1（紫微通行算法：不按生日换岁，正月初一换）。

    之所以单独抽出来：流年盘与大限四化都要用它，两处各写一遍就是两套虚岁。
    """
    target = target_date or date.today()
    return _lunar_of(target).getYear() - chart["calendar"]["lunar"]["year"] + 1


def current_daxian(chart: dict, target_date: date | None = None) -> dict | None:
    """当前大限：今日（或指定日）所在虚岁落回盘面已有的大限区间。

    为什么必须只有这一处判定：本命盘 payload 的 `flying.decadal_sihua`
    与流年盘的 `age.daxian` 说的是同一件事。各算一遍的后果是同一张盘
    出现两个"当前大限"，而报告一旦引用错那个，整段结论都对不上盘。
    """
    return daxian_of(chart, nominal_age_of(chart, target_date))


def attach_liunian(chart: dict, target_date: date | None = None) -> dict:
    """幂等地把流年盘挂到本命盘上（已有 `liunian` 就原样返回）。

    为什么要有这个函数：融合层（`ChartBundle.prepare`）与「三盘合参」的解读路径
    都要补流年。两处各写一遍，迟早分叉成"报告里有流年、解读里没有"。
    """
    if not chart or chart.get("liunian"):
        return chart
    return {**chart, "liunian": build_ziwei_liunian(chart, target_date)}


def build_ziwei_liunian(chart: dict, target_date: date | None = None) -> dict:
    """在既有本命盘上计算某一公历日期所在的流年盘。"""
    if not chart or "palaces" not in chart or not chart.get("calendar"):
        raise EngineUnavailableError("ziwei.liunian", "缺少紫微本命盘，无法计算流年")

    target = target_date or date.today()
    lunar = _lunar_of(target)
    year_ganzhi = lunar.getYearInGanZhi()          # 正月初一换年
    if len(year_ganzhi) != 2:
        raise EngineUnavailableError("ziwei.liunian", f"流年干支异常：{year_ganzhi}")
    year_gan, year_zhi = year_ganzhi[0], year_ganzhi[1]

    by_branch = {p["branch"]: p for p in chart["palaces"]}
    tai_sui = by_branch[year_zhi]
    tai_sui_index = tai_sui["palace_index"]        # 寅 = 0

    # 流年十二宫：以流年命宫为起点，逆排
    palaces = []
    for p in chart["palaces"]:
        name = PALACE_NAMES[(tai_sui_index - p["palace_index"]) % 12]
        palaces.append({
            "palace_index": p["palace_index"],
            "branch": p["branch"],
            "heavenly_stem": p["heavenly_stem"],
            "name": name,
            "natal_name": p["name"],
            "major_stars": [s["name"] for s in p.get("major_stars", [])],
            "minor_stars": [s["name"] for s in p.get("minor_stars", [])],
        })
    palaces.sort(key=lambda x: x["palace_index"])

    # 流年四化：以流年天干查表，落到本命星曜所在宫
    stars = star_index(chart)
    sihua = {"stem": year_gan, "year_ganzhi": year_ganzhi}
    warnings: list[str] = []
    for hua, star in zip(("禄", "权", "科", "忌"), SIHUA[year_gan]):
        where = stars.get(star)
        if where is None:
            warnings.append(f"四化星「{star}」不在本盘星曜表中（口径差异，需人工核对）")
            sihua[hua] = {"star": star, "palace_name": None, "branch": None, "palace_index": None}
        else:
            sihua[hua] = {"star": star, **where}

    # 流曜：只看流年干支（与生年、性别、时辰无关）。
    # 用 dict 而不是 list：锚点要按星名定位（`[紫微.流年.流昌.地支=巳]`），
    # 界面按插入顺序遍历也够用，不必再维护一份并列的列表。
    by_zhi = {p["branch_index"]: p for p in chart["palaces"]}
    flow = {
        name: {
            "branch": by_zhi[idx]["branch"],
            "palace_index": by_zhi[idx]["palace_index"],
            "natal_palace_name": by_zhi[idx]["name"],
        }
        for name, idx in extras.flow_stars(year_gan, year_zhi).items()
    }
    flow_complete = set(flow) == set(extras.FLOW_STARS)

    # 斗君
    hour_index = chart["calendar"]["hour_branch_index"]        # 子 = 0
    month_used = chart["calendar"]["lunar"]["month_used_for_palace"]
    doujun_index = (tai_sui_index + 1 + hour_index - month_used) % 12
    doujun = next(p for p in chart["palaces"] if p["palace_index"] == doujun_index)

    # 虚岁与大限（虚岁公式只在 nominal_age_of 一处）
    nominal_age = nominal_age_of(chart, target)
    daxian = daxian_of(chart, nominal_age)
    if daxian is None:
        warnings.append(f"虚岁 {nominal_age} 未落在任何大限区间内（盘面区间可能不完整）")
    if not flow_complete:
        missing = set(extras.FLOW_STARS) - set(flow)
        warnings.append(f"流曜缺 {len(missing)} 颗：{'、'.join(sorted(missing))}")

    self_check = {
        "palace_count": len(palaces),
        "tai_sui_matches_year_branch": tai_sui["branch"] == year_zhi,
        "sihua_stars_all_found": all(sihua[h].get("branch") for h in ("禄", "权", "科", "忌")),
        "doujun_within_palaces": 0 <= doujun_index < 12,
        "daxian_found": daxian is not None,
        "flow_stars_complete": flow_complete,
    }

    return {
        "chart_source": "engine",
        "ruleset": {
            "engine": "ziwei.liunian",
            "engine_version": ENGINE_VERSION,
            "year_boundary": "lunar_new_year",
            "year_boundary_note": "流年按农历正月初一换年；八字的流年按立春换年，两者在年初可能不同",
            "soul_palace": "流年命宫 = 流年地支所在宫（太岁宫）",
            "palace_order": "命→兄→夫→子→财→疾→迁→友→官→田→福→父，以流年命宫起逆行",
            "sihua_basis": "流年天干四化，作用于本命星曜位置",
            "flow_stars_rule": (
                "流曜只看流年干支：流禄=流年干禄存（流羊/流陀为前后一位），"
                "流魁/流钺=流年干天魁天钺，流昌/流曲=流年干昌曲（另一张表，不用四墓宫），"
                "流马=流年支三合天马，流鸾/流喜=流年支红鸾天喜，年解按流年支"
            ),
            "flow_stars_source": (
                "engine/ziwei/extras.py 自写实现，口径对齐 iztro 2.6.5 default；"
                "已用 60 甲子 × 11 颗 = 660 个落宫逐宫核对，不符 0"
            ),
            "flow_stars_note": (
                "流曜与生年、性别、时辰无关，只随流年干支变；"
                "大限运曜（运昌/运曲等）本版不排，不要与流曜混写"
            ),
            "doujun_rule": DOUJUN_RULE,
            "doujun_note": DOUJUN_NOTE,
            "age_basis": "虚岁 = 流年农历年 − 出生农历年 + 1",
            "calendar_lib": "lunar_python",
            "out_of_scope": list(OUT_OF_SCOPE),
        },
        "target": {
            "solar": target.isoformat(),
            "lunar": lunar.toString(),
            "lunar_year": lunar.getYear(),
            "lunar_month": lunar.getMonth(),
            "year_ganzhi": year_ganzhi,
            "event": "立春" if lunar.getYearInGanZhiExact() != year_ganzhi else "",
        },
        "age": {"nominal": nominal_age, "daxian": daxian},
        "tai_sui": {
            "branch": year_zhi,
            "palace_index": tai_sui_index,
            "natal_palace_name": tai_sui["name"],
            "major_stars": [s["name"] for s in tai_sui.get("major_stars", [])],
            "minor_stars": [s["name"] for s in tai_sui.get("minor_stars", [])],
        },
        "palaces": palaces,
        "sihua": sihua,
        "flow_stars": flow,
        "doujun": {
            "branch": doujun["branch"],
            "palace_index": doujun_index,
            "natal_palace_name": doujun["name"],
        },
        "warnings": warnings,
        "self_check": self_check,
    }
