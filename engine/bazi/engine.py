"""八字确定性排盘引擎。

设计红线：
1. 本模块只做**可判定的换算与查表**，不做任何解释性判断之外的推测。
2. 任何结论都必须能指回具体字段（`factors` / `basis` / `evidence`）。
3. 信息不足时**抛 ChartInputError**，由上层转成追问；绝不静默补默认值。

外部依赖：`lunar_python`（MIT）负责农历/节气/干支/十神/藏干/纳音/大运。
日柱另有**独立复算**（儒略日 60 甲子）做自检，见 `self_check.day_pillar_jdn_match`。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from lunar_python import Solar

from engine.bazi import strength as st
from engine.bazi.relations import relations
from engine.bazi.shensha import shensha
from engine import knowledge
# 真太阳时是**八字与紫微共用**的一份判定，实现放在 engine/common/birth.py，
# 免得两个体系各写一遍、迟早漂成两套结果。
from engine.common.birth import (BirthInput, ChartInputError, corrected_datetime,
                                 normalize, resolve_true_solar_time, solar_time_facts,
                                 solar_time_warning)
from engine.common import calendar as cal
from engine.common.ruleset import LATE_ZI_RULES, bazi_ruleset

POSITIONS = ("year", "month", "day", "time")
POSITION_LABEL = {"year": "年柱", "month": "月柱", "day": "日柱", "time": "时柱"}

# 时柱缺失时受影响的结论清单（L2/L3 复用）
TIME_DEPENDENT_CONCLUSIONS = [
    "时柱（子女宫 / 晚年运 / 时干十神）",
    "日主强弱评分的时支部分",
    "以时柱参与的格局判定",
    "流年流月触发点的精细判断",
]
TIME_INDEPENDENT_CONCLUSIONS = [
    "年柱 / 月柱 / 日柱本身",
    "日主五行与日干十神关系",
    "大运顺逆与起运时间（由节气与年干阴阳决定）",
    "月令格局的主气判定",
]

PROVIDED_DIFF_CAUSES = [
    "23:00 后子时的换日口径不同（夜子时 vs 换日派）",
    "真太阳时未校正 / 使用了不同经度",
    "时区或历史夏令时（中国 1986-1991）处理不同",
    "农历闰月归属口径不同",
    "农历/公历填反",
]


# ---------------------------------------------------------------- 基础设施

def _make_eightchar(dt: datetime, sect: int):
    solar = Solar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0)
    lunar = solar.getLunar()
    ec = lunar.getEightChar()
    ec.setSect(sect)
    return solar, lunar, ec


def _pillar(ec, key: str) -> dict:
    g = getattr(ec, f"get{key.capitalize()}Gan")()
    z = getattr(ec, f"get{key.capitalize()}Zhi")()
    return {
        "ganzhi": getattr(ec, f"get{key.capitalize()}")(),
        "gan": g,
        "zhi": z,
        "gan_wuxing": cal.wuxing_of_gan(g),
        "zhi_wuxing": cal.wuxing_of_zhi(z),
        "shishen_gan": getattr(ec, f"get{key.capitalize()}ShiShenGan")(),
        "shishen_zhi": list(getattr(ec, f"get{key.capitalize()}ShiShenZhi")() or []),
        "hide_gan": list(getattr(ec, f"get{key.capitalize()}HideGan")() or []),
        "nayin": getattr(ec, f"get{key.capitalize()}NaYin")(),
        "dishi": getattr(ec, f"get{key.capitalize()}DiShi")(),
        "xunkong": getattr(ec, f"get{key.capitalize()}XunKong")(),
        "is_month": key == "month",
    }


def _jieqi_basis(lunar, forward: bool) -> dict | None:
    try:
        jq = lunar.getNextJieQi(True) if forward else lunar.getPrevJieQi(True)
        if jq is None:
            return None
        return {
            "name": jq.getName(),
            "datetime": jq.getSolar().toYmdHms(),
            "direction": "下一个节" if forward else "上一个节",
        }
    except Exception:  # pragma: no cover - 图书馆边界差异时不应阻断排盘
        return None


def _dayun(ec, bi: BirthInput, lunar) -> dict:
    yun = ec.getYun(bi.gender_code())
    forward = bool(yun.isForward())
    items = []
    for i, d in enumerate(yun.getDaYun()):
        if i == 0:
            continue  # 起运前的小运区间，无干支
        items.append({
            "index": i,
            "ganzhi": d.getGanZhi(),
            "start_age": d.getStartAge(),
            "end_age": d.getEndAge(),
            "start_year": d.getStartYear(),
            "end_year": d.getEndYear(),
        })
    return {
        "direction": "顺行" if forward else "逆行",
        "direction_basis": (
            f"{'阳' if bi.gender == 'male' else '阴'}年"
            f"{'男' if bi.gender == 'male' else '女'} → {'顺' if forward else '逆'}排"
        ),
        "start_offset": {
            "years": yun.getStartYear(), "months": yun.getStartMonth(),
            "days": yun.getStartDay(), "hours": yun.getStartHour(),
        },
        "start_solar": yun.getStartSolar().toYmdHms(),
        "start_basis": _jieqi_basis(lunar, forward),
        "list": items,
    }


def _with_current_step(dayun: dict, year: int) -> dict:
    """给大运补一个 `current`：查询年落在哪一步。

    没有它，模型想写"当前走乙酉大运"就只能锚 `大运.方向=顺行`（值不在句子里），
    于是被判"锚点只是盖章"——真实报告里就是这么被打回重写的。
    `list` 保留原样，`current` 只是同一份数据的一次定位，不新增推演。
    """
    step = None
    for item in dayun.get("list") or []:
        if item.get("start_year") is not None and item.get("end_year") is not None:
            if item["start_year"] <= year <= item["end_year"]:
                step = dict(item)
                break
    return {**dayun, "current": step or {}, "current_basis": f"按 {year} 年定位"}


def _liunian(year: int, pillars: dict) -> dict:
    lunar = Solar.fromYmd(year, 6, 1).getLunar()  # 6 月必在立春之后，年干支已定
    gz = lunar.getYearInGanZhiByLiChun()
    zhi = gz[1]
    relations = []
    for key in POSITIONS:
        p = pillars.get(key) or {}
        if not p.get("zhi"):
            continue
        if cal.BRANCH_CHONG.get(zhi) == p["zhi"]:
            relations.append({"type": "冲", "position": POSITION_LABEL[key], "branch": p["zhi"]})
        if cal.BRANCH_HE.get(zhi) == p["zhi"]:
            relations.append({"type": "合", "position": POSITION_LABEL[key], "branch": p["zhi"]})
    # 关系类型单列一份标量数组：`relations` 是结构化列表，不能当锚点值，
    # 但"丙午年与时柱未合"这类判断需要锚，否则只能写无源断言。
    types: list[str] = []
    for rel in relations:
        if rel["type"] not in types:
            types.append(rel["type"])
    return {"year": year, "ganzhi": gz, "relations": relations, "relation_types": types}


# ---------------------------------------------------------------- 单次排盘




def _compute(bi: BirthInput, hour: int, minute: int) -> dict:
    dt = datetime(bi.year, bi.month, bi.day, hour, minute)
    solar_detail = {"applied": False, "corrected_datetime": dt.strftime("%Y-%m-%d %H:%M:%S")}

    dt, solar_detail = corrected_datetime(bi, dt)

    rule = LATE_ZI_RULES[bi.options["late_zi_rule"]]
    solar, lunar, ec = _make_eightchar(dt, rule["sect"])

    pillars = {k: _pillar(ec, k) for k in POSITIONS}
    pillars["day"]["day_master"] = pillars["day"]["gan"]
    pillars["day"]["day_master_wuxing"] = pillars["day"]["gan_wuxing"]

    # 自检：日柱与儒略日 60 甲子独立复算一致
    effective_day = dt.date()
    if hour >= 23 and bi.options["late_zi_rule"] == "next_day":
        effective_day = effective_day + timedelta(days=1)
    jdn_ganzhi = cal.day_ganzhi_via_jdn(effective_day)
    self_check = {
        "day_pillar_jdn_match": jdn_ganzhi == pillars["day"]["ganzhi"],
        "day_pillar_from_jdn": jdn_ganzhi,
        "day_pillar_from_engine": pillars["day"]["ganzhi"],
        "effective_day_date": effective_day.isoformat(),
        "jdn": cal.julian_day_number(effective_day),
    }

    positions_for_rules = {k: pillars[k] for k in POSITIONS}
    balance = st.wuxing_balance(list(positions_for_rules.values()), pillars["day"]["gan_wuxing"])
    strength = st.day_master_strength(positions_for_rules, pillars["day"]["gan"])
    pattern = st.pattern_candidates(positions_for_rules, pillars["day"]["gan"])
    ys = st.yongshen(strength, pillars["day"]["gan_wuxing"],
                     balance=balance, month_zhi=pillars["month"]["zhi"])

    return {
        "solar_time": solar_detail,
        "calendar": {
            "lunar_text": lunar.toString(),
            "lunar_year": lunar.getYear(),
            "lunar_month": lunar.getMonth(),          # 负数表示闰月
            "lunar_day": lunar.getDay(),
            "is_leap_month": lunar.getMonth() < 0,
            "year_ganzhi_by_lichun": lunar.getYearInGanZhiByLiChun(),
            "year_ganzhi_by_lunar_newyear": lunar.getYearInGanZhi(),
            "prev_jieqi": _jieqi_basis(lunar, False),
            "next_jieqi": _jieqi_basis(lunar, True),
        },
        "civil_datetime": datetime(bi.year, bi.month, bi.day, hour, minute).strftime("%Y-%m-%d %H:%M"),
        "pillars": pillars,
        "wuxing_balance": balance,
        "day_master_strength": strength,
        "pattern": pattern,
        "yongshen": ys,
        "dayun": _dayun(ec, bi, lunar),
        "self_check": self_check,
        "taiyuan": ec.getTaiYuan(),
        "minggong": ec.getMingGong(),
        "shengong": ec.getShenGong(),
    }


def _compact(core: dict) -> dict:
    """候选盘精简视图（L2 用）。"""
    p = core["pillars"]["time"]
    return {
        "hour_pillar": p["ganzhi"],
        "hour_shishen_gan": p["shishen_gan"],
        "day_pillar": core["pillars"]["day"]["ganzhi"],
        "day_master_strength": core["day_master_strength"]["verdict"],
        "pattern_selected": core["pattern"]["selected"],
    }


def _verify_provided(provided: dict | None, pillars: dict) -> dict | None:
    """G3：有现成命盘时优先核对，不覆盖。"""
    if not provided:
        return None
    mapping = {
        "year": provided.get("year") or provided.get("year_pillar"),
        "month": provided.get("month") or provided.get("month_pillar"),
        "day": provided.get("day") or provided.get("day_pillar"),
        "time": provided.get("time") or provided.get("hour") or provided.get("time_pillar"),
    }
    diffs = []
    checked = []
    for key, given in mapping.items():
        if not given:
            continue
        gz = str(given).strip()
        computed = (pillars.get(key) or {}).get("ganzhi")
        checked.append(key)
        if computed and gz != computed:
            diffs.append({
                "position": POSITION_LABEL[key],
                "provided": gz,
                "computed": computed,
                "likely_causes": PROVIDED_DIFF_CAUSES,
            })
    return {
        "checked_positions": [POSITION_LABEL[k] for k in checked],
        "consistent": len(diffs) == 0,
        "diffs": diffs,
        "policy": "差异不静默覆盖：由用户裁定采用哪一方，报告记录 chart_source。",
    }


# ---------------------------------------------------------------- 对外入口

def build_bazi_chart(payload: dict, scope=None):
    """主入口；带 scope 时同一轮返回 (chart, sealed batch)。"""
    bi = normalize(payload)  # 信息不足会抛 ChartInputError → 上层转追问
    resolve_true_solar_time(bi, payload)  # 有经度就默认开，出处写进 ruleset

    if bi.time_precision == "L2":
        candidates = []
        for branch in bi.hour_branch_hint:
            core = _compute(bi, cal.BRANCH_SAMPLE_HOUR[branch], 0)
            candidates.append({"branch": branch, "hour_range": _hour_range(branch), **_compact(core)})
        cores = [_compute(bi, cal.BRANCH_SAMPLE_HOUR[bi.hour_branch_hint[0]], 0)]
        core = cores[0]
        core["pillars"]["time"]["known"] = False
        core["pillars"]["time"]["candidate_branches"] = bi.hour_branch_hint
        uncertainty = {
            "level": "L2",
            "level_desc": "仅知模糊区间，时辰未定",
            "missing": ["birth.hour"],
            "affected_conclusions": TIME_DEPENDENT_CONCLUSIONS,
            "stable_conclusions": TIME_INDEPENDENT_CONCLUSIONS,
            "candidates": candidates,
        }
    elif bi.time_precision == "L3":
        core = _compute(bi, 12, 0)  # 用午时占位只为取得三柱；时柱随后丢弃
        core["pillars"]["time"] = {
            "known": False,
            "ganzhi": None, "gan": None, "zhi": None,
            "note": "时辰未知，未排时柱；若实际出生于 23:00 之后，日柱可能为次日。",
        }
        uncertainty = {
            "level": "L3",
            "level_desc": "完全不知出生时辰",
            "missing": ["birth.hour"],
            "affected_conclusions": TIME_DEPENDENT_CONCLUSIONS,
            "stable_conclusions": TIME_INDEPENDENT_CONCLUSIONS,
            "candidates": [],
        }
    else:
        core = _compute(bi, bi.hour, bi.minute or 0)
        core["pillars"]["time"]["known"] = True
        uncertainty = {
            "level": bi.time_precision,
            "level_desc": "分钟级精确" if bi.time_precision == "L0" else "仅知时辰（推断）",
            "missing": [],
            "affected_conclusions": [] if bi.time_precision == "L0" else ["时辰边界附近的柱位"],
            "stable_conclusions": TIME_INDEPENDENT_CONCLUSIONS,
            "candidates": [],
        }

    warnings = list(bi.warnings)
    warnings.extend(_calendar_warnings(core["calendar"], bi))
    if not core["self_check"]["day_pillar_jdn_match"]:
        warnings.append(
            "【自检未通过】日柱与儒略日独立复算不一致，本结果不可用于正式解读。"
        )
    _civil = datetime.strptime(core["civil_datetime"], "%Y-%m-%d %H:%M")
    _corrected = datetime.strptime(core["solar_time"]["corrected_datetime"], "%Y-%m-%d %H:%M:%S")
    solar_note = solar_time_warning(core["solar_time"], _civil, _corrected)
    if solar_note:
        warnings.append(solar_note)
    # 结构化版本：给模型，绝对时刻不外发（见 engine/common/birth.py:solar_time_facts）
    core["solar_time"].update(solar_time_facts(core["solar_time"], _civil, _corrected))

    verification = _verify_provided(bi.provided_chart, core["pillars"])

    result = {
        "chart_source": "user_provided" if (verification and verification["consistent"]) else "engine",
        "uncertainty": uncertainty,
        "ruleset": bazi_ruleset(
            bi.options["late_zi_rule"],
            bool(bi.options.get("true_solar_time")),
            float(bi.options.get("tz_offset_hours", 8.0)),
            str(bi.options.get("true_solar_time_source") or "explicit"),
        ),
        "normalized_input": {
            "calendar_type": bi.calendar_type,
            "original_input": bi.original_input,
            "civil_datetime": core["civil_datetime"],
            "gender": bi.gender,
            "birthplace": bi.birthplace,
            "time_precision": bi.time_precision,
        },
        "calendar": core["calendar"],
        "solar_time": core["solar_time"],
        "pillars": core["pillars"],
        "wuxing_balance": core["wuxing_balance"],
        "day_master_strength": core["day_master_strength"],
        "pattern": core["pattern"],
        "yongshen": core["yongshen"],
        "dayun": _with_current_step(
            core["dayun"], int(payload.get("query_year") or datetime.now().year)),
        "liunian": _liunian(int(payload.get("query_year") or datetime.now().year),
                             core["pillars"]),
        "extra": {"taiyuan": core["taiyuan"], "minggong": core["minggong"], "shengong": core["shengong"]},
        # 关系层与神煞：只报"发生了什么"，不报"意味着什么"。
        # 四柱固定四位置，关系是 4 选 2 的穷举；神煞按通行口诀表查，每条带 basis。
        "relations": relations(core["pillars"]),
        "shensha": shensha(core["pillars"]),
        "self_check": core["self_check"],
        "verification": verification,
        "warnings": warnings,
    }
    # 知识库条目：条件由代码对上面这份盘求值，不由模型判断。
    # 放在最后算，因为它读的是 result 里的结构（pillars / shensha / relations）。
    if scope is not None:
        hits, batch = knowledge.match_with_batch("bazi", result, scope)
        result["knowledge"] = hits
        return result, batch
    result["knowledge"] = knowledge.match("bazi", result)
    return result


def _hour_range(branch: str) -> str:
    idx = cal.BRANCHES.index(branch)
    start = (idx * 2 - 1) % 24
    end = (idx * 2 + 1) % 24
    return f"{start:02d}:00-{end:02d}:59"


def _calendar_warnings(calendar_block: dict, bi: BirthInput) -> list[str]:
    out = []
    if calendar_block["is_leap_month"]:
        out.append(
            f"出生于农历闰{abs(calendar_block['lunar_month'])}月："
            "闰月归属口径（按当月/次月）会影响月柱与命宫，如需可指定重排。"
        )
    if bi.options["late_zi_rule"] == "next_day" and (bi.hour or 0) >= 23:
        out.append("出生于 23:00 后，已按换日口径将日柱记为次日。")
    if bi.options["late_zi_rule"] == "same_day" and (bi.hour or 0) >= 23:
        out.append(
            "出生于 23:00 后，按夜子时口径：日柱取当日，时柱时干按次日日干起子。"
        )
    if calendar_block["year_ganzhi_by_lichun"] != calendar_block["year_ganzhi_by_lunar_newyear"]:
        out.append(
            f"该生日处于立春与正月初一之间：八字年柱取 {calendar_block['year_ganzhi_by_lichun']}"
            f"（立春换年），紫微/农历年柱为 {calendar_block['year_ganzhi_by_lunar_newyear']}"
            "（正月初一换年）—— 两套体系此处的年柱不同是口径差异，不是错误。"
        )
    return out
