"""紫微「宫干飞星四化」与「大限四化」——**可选图层**，默认关闭。

## 为什么做成图层而不是直接改进主盘

1. **两套读法共用同一批星曜，但结论不等价。** 三合派（本盘默认口径）读的是
   *生年四化落在哪一宫*；飞星派读的是 *某宫宫干把四化飞到哪一宫*。
   混进同一份 payload 之后，下游（提示词、报告、校验层）就无法回答
   "廉贞忌在仆役，是生年给的还是命宫飞去的"——而这恰恰是两派吵起来的那个点。
   所以拿 `options["flying_sihua"]` 把第二套读法挡在开关后面：不开启时它一个键都不出现。

2. **主盘有金样本逐字段锁着。** `tests/test_ziwei_alignment.py` 用 iztro 2.6.5 的
   135 项样本比对生年四化与大限；新增顶层键就改变默认 payload。图层默认关是
   唯一能让"新增能力"与"既有对齐"同时成立的做法。

## 表的出处：不引入第二套四化表

四化表就是 `constants.SIHUA`，与生年四化**同源同表**（年干、宫干共用一张
10 天干 × 4 化的表，口径对齐 iztro 2.6.5）。另立一张"飞星派专用四化表"等于换派别，
而换派别需要出处；本轮没有核到任何原书影印，所以不换——宁可少一个功能，不多一个编出来的事实。

## 边界（写进 ruleset，报告必须跟着写）

- 本图层不判吉凶，只回答"哪一宫的宫干，把哪颗星，化到哪一宫去"。
- 星曜落宫一律读盘面已有字段（主星 + 辅星），不重算安星：重算一处，就是两处真相。
- 杂曜不参与四化（与主盘 `mutagen_scope` 同一句口径）。
"""

from __future__ import annotations

from datetime import date

from engine.common.errors import EngineUnavailableError
from engine.ziwei import constants as K
from engine.ziwei.liunian import (current_daxian, daxian_of, nominal_age_of,
                                  star_index)

# 四化的固定顺序：与 `constants.SIHUA` 的元组顺序一致（禄、权、科、忌）。
HUA_ORDER = ("禄", "权", "科", "忌")


def _require_chart(chart: dict) -> None:
    """缺要素时**明确报错**，不返回一张看着像结果空盘。

    与 `liunian.build_ziwei_liunian` 同一份契约：本图层是挂在本命盘上的，
    没盘就没有"宫干"，硬算只会得出十二宫全空的假结果，而假结果会被写进报告。
    """
    if not chart or "palaces" not in chart or not chart.get("calendar"):
        raise EngineUnavailableError("ziwei.flying", "缺少紫微本命盘，无法计算宫干飞化")


# 开启图层时追加到 ruleset 的口径键。
# 为什么放在本模块而不是 engine.py：这些话说的是图层自己的事，
# 与三合派主盘的口径分开放，读代码的人不用在两处拼一个完整口径。
RULESET = {
    "flying_sihua_layer": (
        "图层：宫干飞星四化 + 大限四化。默认关：不传 options.flying_sihua=true 时，"
        "payload 里没有任何 flying 键、本节口径键也不出现；开启后只是**追加**一层，"
        "不改动三合派任何既有字段（生年四化仍只有一份，见 sihua）。"
    ),
    "flying_sihua_table": (
        "四化表与生年四化同源同表：constants.SIHUA（10 天干 × 4 化，年干与宫干共用，"
        "对齐 iztro 2.6.5）。本图层不引入第二套四化表——换表等于换派别且无出处。"
    ),
    "flying_sihua_sect": (
        "派别：飞星（宫干飞化）。与三合派混排的边界：三合派看生年四化落宫，"
        "飞星派看宫干把四化飞去哪一宫；两者共用同一批星曜位置，"
        "但不得把飞化结果并入生年四化那一套断语，报告里必须分别标注"
        "「生年四化」与「宫干飞化」，且不得用飞化结果替代生年四化。"
    ),
    "flying_sihua_decadal": (
        "大限四化＝该大限所在宫的宫干起四化，落到本命星曜所在宫（星不随限移动）。"
        "默认取「今日」虚岁所属大限，判据与流年盘同一个函数"
        "（engine/ziwei/liunian.current_daxian：虚岁=农历年差+1，落回盘面 decadal 区间）；"
        "也可用 decadal_sihua(chart, limit=虚岁|[起,止]) 锁定某一限。"
        "因此不传 limit 时该键随日期变化，复现报告须同时记下生成日期或改用 limit。"
    ),
    "flying_sihua_note": (
        "未核校：①「自化」在本图层只作几何标记——所化之星落回起化本宫即为 true，"
        "未区分离心自化/向心自化，也未据此判吉凶；"
        "②各派在「飞化是否兼看对宫、是否叠加流年宫干」上分歧，本图层只做"
        "本命宫干与大限宫干两层，流年宫干飞化未做；"
        "③落宫名按本命盘十二宫取，不按大限十二宫重排。"
    ),
}


def _hua_map(palace: dict, index: dict[str, dict]) -> dict:
    """某宫的宫干 → 四化 → 四颗星各自落在哪一宫。

    查不到落宫时写 null 而不是猜一个宫：`constants.SIHUA` 里每一颗星都在本盘
    主星/辅星之列（有测试守着），真出现查不到就说明盘面残缺，这时报空比报错宫诚实。
    """
    stem = palace["heavenly_stem"]
    out: dict[str, dict] = {}
    for hua, star in zip(HUA_ORDER, K.SIHUA[stem]):
        where = index.get(star)
        if where is None:
            out[hua] = {
                "star": star,
                "palace_name": None,
                "palace_index": None,
                "branch": None,
                "self_hua": False,
            }
        else:
            out[hua] = {
                "star": star,
                "palace_name": where["palace_name"],
                "palace_index": where["palace_index"],
                "branch": where["branch"],
                # 自化：化出的星落回起化的那一宫（飞星派最常被追问的一项）。
                # 这里只标几何事实，不解释吉凶。
                "self_hua": where["palace_index"] == palace["palace_index"],
            }
    return out


def palace_sihua(chart: dict) -> dict:
    """十二宫逐宫的宫干飞星四化：宫名、宫干、四化 → 星名 → 落到哪一宫。

    顺序按 `palace_index`（0=寅宫）排，与主盘 `palaces` 的呈现顺序一致，
    这样报告里"从官禄宫往下数"能和盘面对得上。
    """
    _require_chart(chart)
    index = star_index(chart)
    palaces: list[dict] = []
    missing: list[str] = []
    for p in sorted(chart.get("palaces", []), key=lambda x: x["palace_index"]):
        sihua = _hua_map(p, index)
        for hua, item in sihua.items():
            if item["palace_name"] is None:
                missing.append(f"{p['name']}（{p['heavenly_stem']}）{hua}：{item['star']}")
        palaces.append({
            "name": p["name"],
            "branch": p["branch"],
            "palace_index": p["palace_index"],
            "heavenly_stem": p["heavenly_stem"],
            "sihua": sihua,
        })
    return {"palaces": palaces, "missing_stars": missing}


def _locate_by_range(chart: dict, lo: int, hi: int) -> dict | None:
    """按大限区间找宫：区间来自盘面 `decadal.range`，不另推一套起运规则。"""
    for p in chart.get("palaces", []):
        if (p.get("decadal") or {}).get("range") == [lo, hi]:
            return {
                "range": [lo, hi],
                "branch": p["branch"],
                "palace_name": p["name"],
                "heavenly_stem": p["heavenly_stem"],
                "palace_index": p["palace_index"],
            }
    return None


def decadal_sihua(chart: dict, limit=None) -> dict:
    """大限四化：取大限所在宫的宫干起四化，指向四颗星在本命盘上的落宫。

    `limit` 的三种用法（取法是选择，所以三种都写明，而不是让调用方猜）：
    - 不给（None）：取「今日」虚岁所属大限，判据与流年盘同一函数
      （`liunian.current_daxian`）。不自己写一套虚岁与起运规则，
      否则同一张盘会出现两个"当前大限"。
    - 给 int：按虚岁定位大限（复现旧报告用）。
    - 给 `[起, 止]`：直接指定盘面上的某个大限区间（最可复现）。

    找不到大限时返回 `palace: None` 并附 warning，不抛错：
    起运前的虚岁属童限，主盘本来就没排（见 engine.OUT_OF_SCOPE），
    那是"本盘不算"，不是"算不出来"。
    """
    _require_chart(chart)
    warnings: list[str] = []
    index = star_index(chart)

    if limit is None:
        today = date.today()
        age = nominal_age_of(chart, today)
        daxian = current_daxian(chart, today)
        how = {"mode": "current", "target_date": today.isoformat(), "nominal_age": age}
    elif isinstance(limit, int):
        age = limit
        daxian = daxian_of(chart, age)
        how = {"mode": "nominal_age", "target_date": None, "nominal_age": age}
    elif isinstance(limit, (list, tuple)) and len(limit) == 2:
        lo, hi = int(limit[0]), int(limit[1])
        daxian = _locate_by_range(chart, lo, hi)
        how = {"mode": "range", "target_date": None, "nominal_age": None}
        if daxian is None:
            warnings.append(
                f"大限区间 [{lo}, {hi}] 不在本盘 decadal 区间内（请用盘面已有的区间）")
    else:
        raise TypeError("limit 只接受 None / 虚岁(int) / [起, 止]（两元素列表或元组）")

    if daxian is None:
        if limit is None or isinstance(limit, int):
            warnings.append(
                f"虚岁 {how['nominal_age']} 未落在任何大限区间内"
                "（起运前属童限，本盘不排），大限四化无从取宫干")
        return {
            "limit": {**how, "range": None},
            "palace": None,
            "sihua": {},
            "warnings": warnings,
        }

    # 大限宫的宫干：取盘面 `palaces[i].heavenly_stem`（与 dayun.list 同一字段来源）。
    palace = next(p for p in chart["palaces"] if p["palace_index"] == daxian["palace_index"])
    return {
        "limit": {**how, "range": list(daxian["range"])},
        "palace": {
            "name": palace["name"],
            "branch": palace["branch"],
            "palace_index": palace["palace_index"],
            "heavenly_stem": palace["heavenly_stem"],
        },
        "sihua": _hua_map(palace, index),
        "warnings": warnings,
    }
