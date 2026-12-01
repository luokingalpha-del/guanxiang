"""占星行运的**位置层**（engine-only，暂不接前端）。

## 这一层回答什么

给定一张**已经排好的本命盘**和一个时刻，只回答三件事：

1. 五颗慢行星（木星/土星/天王/海王/冥王）在该时刻的黄经与星座；
2. 这些行运行星与本命的相位点成了哪些主要相位、容许度多少、在入相还是出相；
3. 每颗行运行星落本命第几宫。

## 为什么只做位置层

`engine/capability.py` 把 `astro.transits` 记为 out_of_scope，理由是「行运要第二张盘
与相位时间轴，界面还没有承接它的形态」。这一层先把**可核对的部分**落地：
位置、相位、落宫都是天文量与几何量，能逐条回到 `swisseph` 核对；
「这场行运会带来什么」不是——那是解读层的事，且必须以现实信息为准。
所以出口 `note` 里明写「不含事件预测」，`ruleset.not_computed` 把次限/三限/太阳弧、
小行星、次要相位、恒星黄道一律列清：**能力边界写在返回值里，不靠调用方自觉**。

## 为什么复用本命盘的相位表与宫头

相位名与容许度只有一张表（`constants.ASPECTS`），角距换算只有一处
（`engine/astro/engine.py::_angular_diff`）。行运再抄一份，两者迟早会漂：
本命盘的容许度调宽了、行运表还是旧值，同一个用户看到两套标准。
宫头同理——落宫一律用**本命盘排出来的那 12 个宫头**，不按行运时刻重算：
行运讲的是「行星走到本命盘的哪一宫」，重算宫头等于换了一张盘。

## 为什么 `when` 必须过时区库

行运时刻是按**当地民用时**给的，而黄经要 UT。`engine/common/timezone.py` 已经按
IANA 历史规则处理夏令时（中国 1986–1991、香港 1941 等），这里直接调用它，不另写
UTC 偏移判断——两处偏移判断迟早给出两个时刻，而时区差一小时意味着上升、宫头整体偏约 15°。

本模块**不导入 swisseph**：位置一律来自 `AstroBackend`（隔离在 `backend.py`）。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone as _timezone

from engine.astro import constants as K
from engine.astro.backend import AstroBackend, get_backend

# 复用本命盘的相位点集合与几何换算。下划线是「模块内约定」，不是禁止同包引用；
# 重命名这几个函数必须同时改本模块——`tests/test_astro_transits.py` 也直接 import
# 它们做交叉核对，改名会当场红，不会静默漂成两套标准。
from engine.astro.engine import (
    _ASPECT_BODIES,
    _angular_diff,
    _deg_in_sign,
    _house_of,
    _sign_of,
)
from engine.common import timezone as tzlib
from engine.common.errors import ChartInputError

ENGINE_VERSION = "0.1.0"

# 慢行星：日行 0.0002°–0.08°，是「几个月到几年」这一时间尺度的行运主体。
# 不进太阳/月亮/水金火：它们几小时就换一宫，属于择日与每日运势，与「不预测事件」的
# 产品边界冲突更强，也不在本轮范围内。名字全部取自 `constants.PLANETS`（不另造译名）。
SLOW_PLANETS = ("木星", "土星", "天王星", "海王星", "冥王星")

# 只给日期不给钟点时，取当地**正午**：慢行星一天最多移动 0.08°，正午足以代表当日；
# 而且正午离夏令时切换窗口（多在凌晨）最远，不会莫名其妙撞进「本地时刻不存在」的区间。
NOON_HOUR = 12

# 判入相/出相的重算步长（天）。取 1 天而不是 1 小时：慢行星一小时只走
# 0.00001°–0.003°，落在 4 位小数的报告精度之下，差分会被浮点噪声吃掉，
# 于是「入相」变成随机数。1 天给出的差分远大于噪声，同时仍是**方向探测**而非事件预测。
# 做法与本命盘一致（`engine/astro/engine.py::_compute_aspects` 用 jd + 1/24 做同样的事）。
PHASE_STEP_DAYS = 1.0

# 容许度变化的浮点噪声下限（度）。不是占星阈值：小于它就说明两次重算的差
# 已经在浮点分辨率里，这时只能答 unknown，不能挑一边猜。
ORB_EPSILON = 1e-6

# 派生轴：与上升/天顶恒差 180°，只为「四轴」口径补齐，默认不进相位匹配
# （否则每一条轴位相位都会以互补相位名重复一次，与本命盘的取舍相反）。
DERIVED_ANGLES = {"下降": "上升", "天底": "天顶"}

NOTE = (
    "本表是行运的**位置层**：只回答「某时刻五颗慢行星在天球黄道上的位置、"
    "与本命哪些点成主要相位、落本命第几宫」。"
    "**不含事件预测**——不判吉凶、不给发生时间、不预言会发生什么；"
    "同一个行运在不同生活里对应什么，是解读层的事，且必须回到现实信息核对。"
    "相位名与容许度与本命盘同源（engine/astro/constants.py 的 ASPECTS 一张表），"
    "落宫沿用本命盘的 12 个宫头（同一宫制；本命盘在极圈回退整宫制时沿用回退后的宫头）。"
    "**不做次限**、三限、太阳弧与回归盘；不做小行星与凯龙星；"
    "不做半六合等次要相位；不做恒星黄道（无 ayanamsa）。"
    "入相/出相按相邻一天重算的容许度变化判定：缩小为入相、变大出相，"
    "变化小于浮点噪声时标 unknown，不猜。"
)


# ---------------------------------------------------------------- 时间

def _parse_when(when: str | date) -> tuple[datetime, bool, bool]:
    """解析时间点，返回 (当地钟表时间, 是否只给了日期, 是否自带时区)。

    只给日期时补正午；给 `datetime` 且带 tzinfo 时不再查时区库——调用方已经把
    偏移说清楚了，再按地名反推一次只会产生第二个答案。
    """
    if isinstance(when, datetime):
        return when, False, when.tzinfo is not None
    if isinstance(when, date):
        return datetime(when.year, when.month, when.day, NOON_HOUR), True, False
    if not isinstance(when, str):
        raise ChartInputError([{
            "field": "when",
            "message": "行运时刻只接受 'YYYY-MM-DD[ HH:MM]' 字符串或 date/datetime",
            "hint": "例如 '2026-03-01'（按当地正午）或 '2026-03-01 09:30'",
        }])

    text = when.strip()
    parsed: datetime | None = None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y/%m/%d"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        raise ChartInputError([{
            "field": "when",
            "message": f"无法解析行运时刻：{when!r}",
            "hint": "写成 'YYYY-MM-DD' 或 'YYYY-MM-DD HH:MM'（当地民用时）",
        }])

    aware = parsed.tzinfo is not None
    if ":" not in text:
        # 只有日期没有钟点：取当地正午（见 NOON_HOUR 的理由）
        parsed = parsed.replace(hour=NOON_HOUR, minute=0, second=0, microsecond=0)
        return parsed, True, aware
    return parsed, False, aware


def _resolve_offset(natal_input: dict, local_dt: datetime,
                    explicit: int | None, options: dict | None,
                    warnings: list[str]) -> tuple[int, str]:
    """定下这个时刻的 UTC 偏移（分钟）与来源。

    三种来源，按可信度排序：调用方显式给的 → IANA 历史规则 → 本命盘输入里的固定偏移。
    第三种是**退化路径**，会把「可能差 1 小时」写进 warnings，不静默当成事实。
    """
    if explicit is not None:
        if (not isinstance(explicit, int) or isinstance(explicit, bool)
                or abs(explicit) > 14 * 60):
            raise ChartInputError([{
                "field": "tz_offset_minutes",
                "message": "tz_offset_minutes 必须是 -840~840 的整数（分钟）",
                "hint": "例如北京时间 480、UTC 0",
            }])
        return int(explicit), "explicit"

    zone = tzlib.zone_for_place({"name": natal_input.get("place"),
                                 "tz": natal_input.get("tz")})
    if zone:
        resolved = tzlib.resolve_offset(zone, local_dt)
        if resolved["nonexistent"] or resolved["ambiguous"]:
            # 与出生地时区处理同一纪律：不替调用方在两个偏移里挑一个
            resolution = (options or {}).get("dst_resolution")
            if resolution not in ("dst", "standard"):
                raise ChartInputError([{
                    "field": "options.dst_resolution",
                    "message": (
                        "该行运时刻在本地不存在：夏令时开始时钟表前拨一小时，这一段被跳过"
                        if resolved["nonexistent"] else
                        "该行运时刻在本地出现过两次：夏令时结束时钟表回拨一小时"),
                    "hint": ("请确认按夏令时还是标准时计时，再传 options.dst_resolution="
                             "dst / standard；候选偏移："
                             + " / ".join(f"{c['label']}（{'夏令时' if c['is_dst'] else '标准时'}）"
                                          for c in resolved["candidates"])),
                }])
            chosen = tzlib.choose_candidate(resolved, resolution)
            warnings.append(
                f"行运时刻落在夏令时切换窗口，已按你确认的口径（{resolution}）"
                f"取偏移 {chosen['label']}。")
            return int(chosen["offset_minutes"]), "iana"
        return int(resolved["offset_minutes"]), "iana"

    natal_offset = natal_input.get("tz_offset_minutes")
    if isinstance(natal_offset, int) and not isinstance(natal_offset, bool):
        warnings.append(
            f"行运时刻的时区偏移沿用本命盘输入的 {natal_offset:+d} 分钟"
            "（本命盘没有可解析的 IANA 时区）：若该地在行运日期实行夏令时，"
            "实际偏移可能差 1 小时。慢行星位移极小，对位置与相位结论无影响，"
            "但这里的时刻口径是退化的——要精确就传 tz_offset_minutes 或 birthplace.tz。")
        return int(natal_offset), "natal"

    raise ChartInputError([{
        "field": "birthplace.tz_offset_minutes",
        "message": "行运时刻需要时区偏移：本命盘既没有可解析的 IANA 时区，也没有 tz_offset_minutes",
        "hint": "给 transits() 传 tz_offset_minutes=480，或在 birthplace 里写 tz='Asia/Shanghai'",
    }])


# ---------------------------------------------------------------- 本命盘取数

def _natal_cusps(natal: dict) -> list[float]:
    """取本命盘的 12 个宫头，并验证它们真的能把黄道切成 12 段。

    为什么校验：`_house_of` 找不到区间时会落回第 12 宫，
    于是一张宫头退化的盘会「每颗星都落 12 宫」——看起来像一个结果。
    宁可明确报不可用，也不让这种退化静默通过。
    """
    houses = natal.get("houses") or []
    if len(houses) != 12:
        raise ChartInputError([{
            "field": "natal.houses",
            "message": f"本命盘没有 12 个宫头（拿到 {len(houses)} 个），无法判落宫",
            "hint": "先把本命盘用 build_astro_chart 排出来，再把它的返回值传给 transits()",
        }])
    cusps: list[float] = []
    for house in houses:
        try:
            cusps.append(float(house["cusp_lon"]) % 360.0)
        except (KeyError, TypeError, ValueError) as exc:
            raise ChartInputError([{
                "field": "natal.houses",
                "message": "本命盘宫位缺少 cusp_lon，无法判落宫",
                "hint": "确认传的是 build_astro_chart 的返回值",
            }]) from exc

    steps = [(cusps[(i + 1) % 12] - cusps[i]) % 360.0 for i in range(12)]
    if any(not 0.0 < step < 180.0 for step in steps) or abs(sum(steps) - 360.0) > 1e-6:
        raise ChartInputError([{
            "field": "natal.houses",
            "message": "本命盘宫头退化（相邻宫头重复或跨度不在 0–180°），落宫不可用",
            "hint": "重排本命盘；极圈附近请显式用整宫制（options.house_system='whole_sign'）",
        }])
    return cusps


def _natal_targets(natal: dict, *, all_angles: bool) -> list[dict]:
    """本命相位点表：十个行星 + 北交点 + 上升/天顶，顺序取本命盘同一集合。

    `all_angles=True` 时补上下降/天底，并标 `derived_angle`——它们与上升/天顶恒差
    180°，补齐「四轴」口径用，但每条轴位相位都会以互补相位名重复一次，
    所以默认不开（与本命盘 `_ASPECT_BODIES` 的取舍一致）。
    """
    by_name: dict[str, dict] = {}
    for row in natal.get("planets") or []:
        name = row.get("name")
        if name and name in K.PLANETS:
            by_name[name] = {"name": name, "kind": "planet",
                             "lon": float(row["lon"]), "house": row.get("house")}
    for row in natal.get("nodes") or []:
        name = row.get("name")
        if name and name in K.NODES:
            by_name.setdefault(name, {"name": name, "kind": "node",
                                      "lon": float(row["lon"]), "house": row.get("house")})
    angles = natal.get("angles") or {}
    for label in K.ANGLES:
        info = angles.get(label)
        if not isinstance(info, dict) or "lon" not in info:
            continue
        by_name.setdefault(label, {
            "name": label,
            "kind": "angle" if label in _ASPECT_BODIES else "derived_angle",
            "lon": float(info["lon"]),
            "house": None,
        })

    order = list(_ASPECT_BODIES) + [a for a in K.ANGLES if a not in _ASPECT_BODIES]
    targets: list[dict] = []
    for name in order:
        row = by_name.get(name)
        if row is None:
            continue
        if row["kind"] == "derived_angle" and not all_angles:
            continue
        lon = row["lon"] % 360.0
        out = dict(row)
        out["lon"] = round(lon, 6)
        out["sign"] = _sign_of(lon)
        out["deg_in_sign"] = _deg_in_sign(lon)
        if name in DERIVED_ANGLES:
            out["derived_from"] = DERIVED_ANGLES[name]
        targets.append(out)
    return targets


# ---------------------------------------------------------------- 相位与落宫

def _applying(orb_now: float, orb_later: float) -> bool | None:
    """容许度在缩小 = 入相；变大 = 出相；差在浮点噪声内 = unknown。"""
    change = orb_now - orb_later
    if abs(change) <= ORB_EPSILON:
        return None
    return change > 0


def _transit_aspects(now: dict[str, dict], later: dict[str, dict],
                     targets: list[dict]) -> list[dict]:
    """行运行星 × 本命相位点的主要相位。

    与 `engine/astro/engine.py::_compute_aspects` 的差别只有一处，而且是必须的：
    那里比的是同一张盘里的两颗星，这里比的是「行运星 × 本命点」，所以外层多一重循环。
    相位表仍是 `K.ASPECTS`、角距仍是 `_angular_diff`、命中后取第一条仍是 `break`，
    三处都与本命盘一致，不另造标准。
    """
    rows: list[dict] = []
    for name in SLOW_PLANETS:
        lon_now = now[name]["lon"] % 360.0
        lon_later = later[name]["lon"] % 360.0
        for target in targets:
            sep = _angular_diff(lon_now, target["lon"])
            for label, angle, orb in K.ASPECTS:
                delta = abs(sep - angle)
                if delta > orb:
                    continue
                sep_later = _angular_diff(lon_later, target["lon"])
                applying = _applying(delta, abs(sep_later - angle))
                rows.append({
                    "transit": name,
                    "natal": target["name"],
                    "natal_kind": target["kind"],
                    "type": label,
                    "exact_angle": angle,
                    "separation": round(sep, 4),
                    "orb": round(delta, 4),
                    "orb_limit": orb,
                    "applying": applying,
                    "phase": "unknown" if applying is None else ("入相" if applying else "出相"),
                })
                break
    rows.sort(key=lambda r: (r["orb"], r["transit"], r["natal"]))
    return rows


def _ruleset(backend: AstroBackend, ephemeris: str, *, all_angles: bool) -> dict:
    """行运自己的口径字典。

    刻意**不**并进本命盘的 `ruleset`：本命卡的键集合由 `docs/57-技法口径总表.md`
    逐键锁死（`tests/test_ruleset_cards.py`），行运加键会让那份生成物失效。
    独立一份、独立声明，是本轮「不接前端」的直接后果。
    """
    targets_desc = "本命十行星 + 北交点 + 上升/天顶（与本命盘相位点同一集合）"
    if all_angles:
        targets_desc += "；另含下降/天底（与上升/天顶恒差 180° 的派生轴，重复相位已标注）"
    return {
        "engine": "astro-transits",
        "engine_version": ENGINE_VERSION,
        "layer": "位置层（position only）：只给位置、相位、落宫",
        "backend": backend.name,
        "ephemeris": ephemeris,
        "zodiac": "tropical（回归黄道，无 ayanamsa）",
        "transit_bodies": list(SLOW_PLANETS),
        "aspect_targets": targets_desc,
        "aspects": "主要五相位 0/60/90/120/180（与本命盘同一张表，不含次要相位）",
        "orbs": {label: orb for label, _, orb in K.ASPECTS},
        "houses": "本命盘的 12 个宫头（同一宫制；极圈回退整宫制时沿用回退后的宫头）",
        "time_basis": (
            "民用时 + 时区偏移换算 UT；偏移复用 engine/common/timezone.py 的 IANA 历史规则"
            "（含夏令时）；不做真太阳时校正（真太阳时属八字口径）"
        ),
        "phase_basis": (
            f"相邻 {PHASE_STEP_DAYS:g} 天重算相位差：容许度缩小=入相、变大=出相；"
            f"变化 ≤ {ORB_EPSILON:g}° 标 unknown"
        ),
        "not_computed": (
            "事件预测与吉凶断语（本层不判「会发生什么」）",
            "次限 / 三限 / 太阳弧 / 回归盘",
            "小行星与凯龙星",
            "次要相位（30/45/135/150）",
            "恒星黄道与 ayanamsa（印度占星）",
            "按行运时刻重算宫头（落宫一律回本命盘宫头）",
            "精确相位日期的时间轴检索（本层只给单个时刻的截面）",
        ),
        "reproduce": (
            "同一本命盘 + 同一时刻 → 逐字节相同的输出；"
            "本引擎不读当前时间、不用随机数"
        ),
    }


# ---------------------------------------------------------------- 主入口

def transits(natal: dict, when: str | date, *,
             tz_offset_minutes: int | None = None,
             all_angles: bool = False,
             options: dict | None = None,
             backend: AstroBackend | None = None) -> dict:
    """行运位置层：慢行星的位置、与本命相位点的相位、落本命第几宫。

    参数
    ----
    natal : 已排好的本命盘（`build_astro_chart` 的返回值）。只读，不修改。
    when  : 行运时刻，按**当地民用时**给；只给日期时取当地正午。
    tz_offset_minutes : 显式 UTC 偏移（分钟）。不给时按 IANA 历史规则算，
                        算不出来才退回本命盘输入里的固定偏移（并写警告）。
    all_angles : 是否把下降/天底也作为相位点（默认关闭的理由见 `_natal_targets`）。
    options : 目前只认 `dst_resolution`（'dst' / 'standard'），与出生时区同一套约定。
    backend : 测试注入用；默认 `swisseph`。

    返回可直接 `json.dumps` 的字典：`when` / `natal` / `planets` / `targets` /
    `aspects` / `ruleset` / `note` / `warnings`。
    """
    if not isinstance(natal, dict):
        raise ChartInputError([{
            "field": "natal",
            "message": "natal 必须是已排好的本命盘字典",
            "hint": "传 build_astro_chart 的返回值",
        }])
    if not natal.get("planets"):
        raise ChartInputError([{
            "field": "natal.planets",
            "message": "本命盘没有行星数据，无法算行运相位",
            "hint": "传 build_astro_chart 的返回值",
        }])

    warnings: list[str] = list(natal.get("warnings") or [])
    natal_input = natal.get("input") or {}

    parsed, date_only, aware = _parse_when(when)
    if aware:
        offset_minutes = int(round(parsed.utcoffset().total_seconds() / 60))
        local_naive = parsed.replace(tzinfo=None)
        utc = parsed.astimezone(_timezone.utc).replace(tzinfo=None)
        tz_source = "embedded"
    else:
        local_naive = parsed
        offset_minutes, tz_source = _resolve_offset(
            natal_input, parsed, tz_offset_minutes, options, warnings)
        utc = local_naive - timedelta(minutes=offset_minutes)

    backend = backend or get_backend()
    jd = backend.julian_day(utc)
    now = backend.positions(jd, SLOW_PLANETS)
    later = backend.positions(jd + PHASE_STEP_DAYS, SLOW_PLANETS)

    cusps = _natal_cusps(natal)
    targets = _natal_targets(natal, all_angles=all_angles)

    planets: list[dict] = []
    for name in SLOW_PLANETS:
        lon = now[name]["lon"] % 360.0
        house = _house_of(lon, cusps)
        planets.append({
            "name": name,
            "lon": round(lon, 6),
            "sign": _sign_of(lon),
            "deg_in_sign": _deg_in_sign(lon),
            "speed": round(now[name]["speed"], 5),
            "retrograde": now[name]["speed"] < 0,
            "house": house,
            # 落宫区间一起给出来：人眼能当场核对，不必回去翻本命盘
            "house_cusp_start": round(cusps[house - 1], 6),
            "house_cusp_end": round(cusps[house % 12], 6),
        })

    latitude = natal_input.get("latitude")
    polar = (abs(float(latitude)) >= K.POLAR_LATITUDE
             if isinstance(latitude, (int, float)) and not isinstance(latitude, bool)
             else None)
    natal_ruleset = natal.get("ruleset") or {}
    # `house_system_fallback` 里存的已经是中文宫制名（见 engine.py 的 ruleset 构造），
    # 不再拿它当键去查表——早期版本按"键"用，极圈盘会在这里 KeyError。
    fallback_name = natal_ruleset.get("house_system_fallback")
    if fallback_name:
        warnings.append(
            f"本命盘在极圈附近已退回{fallback_name}；"
            "行运落宫沿用退回后的宫头，因此与 Placidus 的宫位划分不同。")

    ephemeris = backend.ephemeris_in_use()

    return {
        "transit_source": "engine",
        "layer": "position",
        "when": {
            "requested": when if isinstance(when, str) else local_naive.strftime("%Y-%m-%d %H:%M"),
            "date_only": date_only,
            "local": local_naive.strftime("%Y-%m-%d %H:%M"),
            "utc": utc.strftime("%Y-%m-%d %H:%M"),
            "tz_offset_minutes": offset_minutes,
            "tz_source": tz_source,
            "julian_day": round(jd, 6),
        },
        "natal": {
            "birth_utc": natal_input.get("utc"),
            "place": natal_input.get("place"),
            "latitude": latitude,
            "longitude": natal_input.get("longitude"),
            "house_system": natal_ruleset.get("house_system"),
            "house_system_fallback": natal_ruleset.get("house_system_fallback"),
            # 极圈出生地：要么有结果（沿用本命盘宫头），要么在上面的校验里明确报不可用。
            # 不设「静默返回空表」这条路。
            "polar_latitude": polar,
            "houses_available": True,
        },
        "planets": planets,
        "targets": targets,
        "aspects": _transit_aspects(now, later, targets),
        "ruleset": _ruleset(backend, ephemeris, all_angles=all_angles),
        "note": NOTE,
        "warnings": warnings,
    }
