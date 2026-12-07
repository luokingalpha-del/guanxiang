"""西方本命盘确定性排盘引擎。

红线：**本模块不调用任何 LLM，也不导入 swisseph**。星体位置与宫位来自 `AstroBackend`，
本模块只做「换算 → 落座 → 落宫 → 相位 → 结构统计」这套确定性映射。

与八字/紫微的口径差异（写进 ruleset）：
- 占星用**民用时 + 时区**换算 UT，**不做真太阳时校正**（真太阳时是八字的校正项）。
- 必须有经纬度：没有经纬度就没有上升点，就没有宫位。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from engine import knowledge
from engine.astro import constants as K
from engine.astro.backend import (
    AstroBackend,
    BackendCalculationError,
    get_backend,
)
from engine.common.birth import normalize
from engine.common.errors import ChartInputError

# 0.2.0（P2）：ruleset 契约变更——`out_of_scope` 由"清单"改成"条目→理由"。
# 口径本身（宫制/相位/容许度）一字未动，但 ruleset 的形态变了：沿用 0.1.0 会让
# "旧报告是哪一版算的"失去判别力。行运位置层（engine/astro/transits.py）有独立的
# ENGINE_VERSION，它的口径没有变，不跟着升。
ENGINE_VERSION = "0.2.0"

# 相位只对北交点计算：南北交点恒为对冲，两者同时参与会让每一条相位重复出现两次
_ASPECT_BODIES = K.PLANETS + ("北交点",) + ("上升", "天顶")


# ---------------------------------------------------------------- 小工具

def _sign_of(lon: float) -> str:
    return K.SIGNS[int(lon // 30) % 12]


def _deg_in_sign(lon: float) -> float:
    return round(lon % 30.0, 4)


def _angular_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def _house_of(lon: float, cusps: list[float]) -> int:
    for i in range(12):
        start, end = cusps[i], cusps[(i + 1) % 12]
        if start <= end:
            if start <= lon < end:
                return i + 1
        elif lon >= start or lon < end:
            return i + 1
    return 12


def _dignity(planet: str, sign: str) -> str:
    if planet in K.DOMICILE and sign in K.DOMICILE[planet]:
        return K.DIGNITY_LABEL["domicile"]
    if planet in K.EXALTATION and sign in K.EXALTATION[planet]:
        return K.DIGNITY_LABEL["exaltation"]
    if planet in K.DETRIMENT and sign in K.DETRIMENT[planet]:
        return K.DIGNITY_LABEL["detriment"]
    if planet in K.FALL and sign in K.FALL[planet]:
        return K.DIGNITY_LABEL["fall"]
    return ""


def _house_ruler(sign: str) -> tuple[str, str]:
    """宫主星由**宫头所在星座**决定（不是宫位序号）。

    早期版本按星座序号建表却用宫位序号去查，导致 12 个宫有 11 个宫主星错位；
    回归测试 `test_house_ruler_matches_cusp_sign` 锁死这条。
    """
    traditional = K.RULER_TRADITIONAL[sign]
    modern = K.RULER_MODERN.get(sign, (traditional,))[0]
    return traditional, modern


def _points(positions: dict[str, dict], angles: dict) -> dict[str, float]:
    pts = {name: positions[name]["lon"] for name in K.PLANETS + K.NODES if name in positions}
    pts["上升"] = angles["asc"]
    pts["天顶"] = angles["mc"]
    return pts


def _compute_aspects(lon_now: dict[str, float], lon_later: dict[str, float]) -> list[dict]:
    out: list[dict] = []
    names = [n for n in _ASPECT_BODIES if n in lon_now]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a in ("上升", "天顶") and b in ("上升", "天顶"):
                continue                      # 上升与天顶的角距几乎恒定，无解读价值
            if a in K.NODES and b in K.NODES:
                continue                      # 南北交点恒为 180°
            sep = _angular_diff(lon_now[a], lon_now[b])
            for label, angle, orb in K.ASPECTS:
                delta = abs(sep - angle)
                if delta > orb:
                    continue
                sep_later = _angular_diff(lon_later[a], lon_later[b])
                out.append({
                    "a": a, "b": b, "type": label, "exact_angle": angle,
                    "separation": round(sep, 4),
                    "orb": round(delta, 4),
                    "applying": abs(sep_later - angle) < delta,
                })
                break
    out.sort(key=lambda x: x["orb"])
    return out


def _balance(planets: list[dict]) -> dict:
    elements = {e: 0 for e in ("火", "土", "风", "水")}
    modalities = {m: 0 for m in ("本位", "固定", "变动")}
    for p in planets:
        elements[K.SIGN_ELEMENT[p["sign"]]] += 1
        modalities[K.SIGN_MODALITY[p["sign"]]] += 1

    def count(houses: set[int]) -> int:
        return sum(1 for p in planets if p["house"] in houses)

    return {
        "elements": elements,
        "modalities": modalities,
        "hemispheres": {
            "东半球": count({10, 11, 12, 1, 2, 3}),
            "西半球": count({4, 5, 6, 7, 8, 9}),
            "上半球": count({7, 8, 9, 10, 11, 12}),
            "下半球": count({1, 2, 3, 4, 5, 6}),
        },
        "quadrants": {
            "第一象限": count({10, 11, 12}),
            "第二象限": count({1, 2, 3}),
            "第三象限": count({4, 5, 6}),
            "第四象限": count({7, 8, 9}),
        },
    }


# ---------------------------------------------------------------- 主流程

def _require_place(birth) -> tuple[float, float, int, str, str | None]:
    """取出经纬度、偏移、地名，以及 IANA 区名（有就带上）。

    为什么连区名一起往下带：出生那一刻的偏移（比如 1990 年夏天的 +540）**只对出生那一刻成立**。
    行运要算的是"另一个日期"的偏移，只能靠 IANA 区名重新解。
    以前 `input` 里只有 `place` 与 `tz_offset_minutes`，行运层拿不到区名，
    于是对大陆出生地永远走退化分支——要么常驻一条"可能差 1 小时"的警告，
    要么（更糟）把出生时的 +540 当成行运日期的偏移，安静地差一小时。
    """
    place = birth.birthplace or {}
    problems: list[dict] = []
    lat, lon, tz = place.get("latitude"), place.get("longitude"), place.get("tz_offset_minutes")
    if not isinstance(lat, (int, float)) or isinstance(lat, bool):
        problems.append({
            "field": "birthplace.latitude",
            "message": "西方本命盘必须有出生地纬度",
            "hint": "没有经纬度就没有上升点与宫位，无法排盘（不要用省会坐标糊弄）",
        })
    elif not -90 <= float(lat) <= 90:
        problems.append({"field": "birthplace.latitude", "message": "纬度必须在 -90~90", "hint": None})
    if not isinstance(lon, (int, float)) or isinstance(lon, bool):
        problems.append({
            "field": "birthplace.longitude",
            "message": "西方本命盘必须有出生地经度",
            "hint": "东经为正、西经为负",
        })
    elif not -180 <= float(lon) <= 180:
        problems.append({"field": "birthplace.longitude", "message": "经度必须在 -180~180", "hint": None})
    if not isinstance(tz, int) or isinstance(tz, bool):
        problems.append({
            "field": "birthplace.tz_offset_minutes",
            "message": "必须有出生时的时区偏移（分钟）",
            "hint": "如北京时间为 480；不要用经度反推时区，那是错误的来源",
        })
    if problems:
        raise ChartInputError(problems)
    zone = place.get("tz")
    # 只认字符串：调用方偶尔会塞 None 或占位符，宁可当没有，也不要让"Asia/Shanghai"之外的
    # 东西被当成区名传下去、在行运层炸出另一个错误
    zone_name = zone.strip() if isinstance(zone, str) and zone.strip() else None
    return float(lat), float(lon), int(tz), (place.get("name") or ""), zone_name


def build_astro_chart(payload: dict, backend: AstroBackend | None = None) -> dict:
    birth = normalize(payload)

    if birth.time_precision in ("L2", "L3"):
        raise ChartInputError([{
            "field": "birth.hour",
            "message": "西方本命盘的上升点与宫位由出生时刻决定，时辰模糊或未知时无法排出唯一盘",
            "hint": "请给出出生小时与分钟；若只知时辰，可先看八字或紫微",
        }])

    lat, lon, tz_offset, place_name, tz_zone = _require_place(birth)
    hour, minute = birth.hour or 0, birth.minute or 0

    local = datetime(birth.year, birth.month, birth.day, hour, minute)
    utc = local - timedelta(minutes=tz_offset)

    backend = backend or get_backend()
    jd = backend.julian_day(utc)

    system = (birth.options.get("house_system") or K.DEFAULT_HOUSE_SYSTEM).lower()
    if system not in K.HOUSE_SYSTEMS:
        raise ChartInputError([{
            "field": "options.house_system",
            "message": f"宫制仅支持 {'/'.join(K.HOUSE_SYSTEMS)}",
            "hint": "默认 placidus",
        }])

    warnings = list(birth.warnings)
    fallback_used = None
    if abs(lat) >= K.POLAR_LATITUDE and system == "placidus":
        fallback_used = "whole_sign"
        warnings.append(
            f"出生地纬度 {lat:.2f}° 已进入极圈附近（|lat| ≥ {K.POLAR_LATITUDE}°）："
            f"Placidus 在此纬度无解，已自动退回整宫制（宫位结果与 Placidus 不同）。"
        )
    try:
        cusps, angles = backend.houses(jd, lat, lon, fallback_used or system)
    except BackendCalculationError as exc:
        if system == "placidus" and fallback_used is None:
            fallback_used = "whole_sign"
            warnings.append(
                f"Placidus 在此经纬度无解（{exc}），已自动退回整宫制；宫位结果与会话中的默认值不同。"
            )
            cusps, angles = backend.houses(jd, lat, lon, "whole_sign")
        else:
            raise

    positions = backend.positions(jd, K.PLANETS + K.NODES)
    later = backend.positions(jd + 1.0 / 24.0, K.PLANETS + K.NODES)

    planets: list[dict] = []
    for name in K.PLANETS:
        p = positions[name]
        sign = _sign_of(p["lon"])
        planets.append({
            "name": name,
            "sign": sign,
            "deg_in_sign": _deg_in_sign(p["lon"]),
            "lon": round(p["lon"], 6),
            "house": _house_of(p["lon"], cusps),
            "retrograde": p["speed"] < 0,
            "speed": round(p["speed"], 5),
            "dignity": _dignity(name, sign),
            "element": K.SIGN_ELEMENT[sign],
            "modality": K.SIGN_MODALITY[sign],
        })

    nodes: list[dict] = []
    for name in K.NODES:
        p = positions[name]
        sign = _sign_of(p["lon"])
        nodes.append({
            "name": name,
            "sign": sign,
            "deg_in_sign": _deg_in_sign(p["lon"]),
            "lon": round(p["lon"], 6),
            "house": _house_of(p["lon"], cusps),
            "retrograde": p["speed"] < 0,
        })

    angle_info = {}
    for label, key in (("上升", "asc"), ("天顶", "mc")):
        value = angles[key]
        angle_info[label] = {
            "sign": _sign_of(value),
            "deg_in_sign": _deg_in_sign(value),
            "lon": round(value, 6),
            "element": K.SIGN_ELEMENT[_sign_of(value)],
        }
    angle_info["下降"] = {
        "sign": _sign_of((angles["asc"] + 180) % 360),
        "deg_in_sign": _deg_in_sign((angles["asc"] + 180) % 360),
        "lon": round((angles["asc"] + 180) % 360, 6),
    }
    angle_info["天底"] = {
        "sign": _sign_of((angles["mc"] + 180) % 360),
        "deg_in_sign": _deg_in_sign((angles["mc"] + 180) % 360),
        "lon": round((angles["mc"] + 180) % 360, 6),
    }

    houses = []
    for i, cusp in enumerate(cusps, start=1):
        members = [p["name"] for p in planets if p["house"] == i]
        node_members = [n["name"] for n in nodes if n["house"] == i]
        sign = _sign_of(cusp)
        ruler, modern_ruler = _house_ruler(sign)
        houses.append({
            "index": i,
            "cusp_lon": round(cusp, 6),
            "sign": sign,
            "deg_in_sign": _deg_in_sign(cusp),
            "ruler": ruler,
            "modern_ruler": modern_ruler,
            "planets": members,
            "nodes": node_members,
        })

    aspects = _compute_aspects(
        _points(positions, angles),
        _points(later, angles),
    )

    ephemeris = backend.ephemeris_in_use()
    if ephemeris == "moshier":
        warnings.append(
            "实际使用内置 Moshier 解析星历（未安装 .se1 星历文件）："
            "行星位置精度约角秒级，对占星解读无影响；若需 Swiss 原始精度，设置 EPHE_PATH。"
        )

    ruleset = {
        "engine": "astro",
        "engine_version": ENGINE_VERSION,
        "backend": backend.name,
        "ephemeris": ephemeris,
        "zodiac": "tropical（回归黄道，无 ayanamsa）",
        "house_system": K.HOUSE_SYSTEMS[fallback_used or system]["name"],
        "house_system_requested": K.HOUSE_SYSTEMS[system]["name"],
        "house_system_fallback": (
            K.HOUSE_SYSTEMS[fallback_used]["name"] if fallback_used else None
        ),
        "nodes": "True Node（真交点）",
        "aspects": "主要五相位 0/60/90/120/180（不含次要相位）",
        "orbs": {label: orb for label, _, orb in K.ASPECTS},
        "dignity_schema": "传统七曜（三王星不判尊贵）",
        "time_basis": "民用时 + 时区偏移换算 UT；不做真太阳时校正（真太阳时属八字口径）",
        # 派生自 constants.OUT_OF_SCOPE 的映射（条目 → 为什么不算），改口径只改常量一处。
        "out_of_scope": dict(K.OUT_OF_SCOPE),
    }

    chart = {
        "chart_source": "engine",
        "ruleset": ruleset,
        "uncertainty": {
            "level": birth.time_precision,
            "level_desc": "出生时刻精确" if birth.time_precision == "L0" else "时间为推断值",
            "missing": [],
            "affected_conclusions": [],
        },
        "input": {
            "solar_date": f"{birth.year:04d}-{birth.month:02d}-{birth.day:02d}",
            "local_time": f"{hour:02d}:{minute:02d}",
            "utc": utc.strftime("%Y-%m-%d %H:%M"),
            "tz_offset_minutes": tz_offset,
            # 只在地点表给了区名时才出现：这时下游（行运层）能按行运日期重新解偏移。
            # 不写 null，是因为"没有区名"与"区名是空"对下游是同一件事，
            # 而多一个恒为 null 的键会让 input 的键集随调用方写法变化。
            **({"tz": tz_zone} if tz_zone else {}),
            "latitude": lat,
            "longitude": lon,
            "place": place_name,
            "gender": birth.gender,
        },
        "angles": angle_info,
        "houses": houses,
        "planets": planets,
        "nodes": nodes,
        "aspects": aspects,
        "balance": _balance(planets),
        "warnings": warnings,
        "self_check": {
            "julian_day": round(jd, 6),
            "cusp1_equals_asc": abs(cusps[0] - angles["asc"]) < 1e-6,
            "cusp10_equals_mc": abs(cusps[9] - angles["mc"]) < 1e-6,
            "planet_count": len(planets),
            "house_count": len(houses),
            "aspect_count": len(aspects),
        },
    }
    # 知识库条目：条件由代码对上面这份盘求值，不由模型判断。
    # 放在最后算，因为它读的是 result 里的 planets / houses / aspects
    # （与 `engine/bazi/engine.py` 同一位置、同一理由）。
    chart["knowledge"] = knowledge.match("astro", chart)
    return chart
