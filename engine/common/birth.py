"""出生输入规范化与校验：先追问、再排盘的代码级门禁。

这是**跨模块共享**的输入契约（八字 / 紫微 / 西方本命盘同一套），
所以放在 `engine/common/` 而不是某个模块内部——避免每个模块各自解释一遍输入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from lunar_python import Lunar

from engine.common import calendar as cal
from engine.common import timezone as tzlib
from engine.common.calendar import BRANCHES, TIME_PRECISION, TIME_PRECISION_DESC
from engine.common.errors import ChartInputError, EngineUnavailableError
from engine.common.ruleset import DEFAULT_OPTIONS, LATE_ZI_RULES


@dataclass
class BirthInput:
    calendar_type: str
    year: int
    month: int
    day: int
    is_leap_month: bool
    gender: str
    hour: int | None
    minute: int | None
    time_precision: str
    hour_branch_hint: list[str] = field(default_factory=list)
    birthplace: dict | None = None
    options: dict = field(default_factory=dict)
    provided_chart: dict | None = None
    original_input: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    # 规范化后的公历时刻（尚未做真太阳时校正）
    def civil_datetime(self) -> datetime:
        return datetime(self.year, self.month, self.day, self.hour or 0, self.minute or 0)

    def gender_code(self) -> int:
        return 1 if self.gender == "male" else 0


def _need(problems: list[dict], key: str, message: str, hint: str | None = None) -> None:
    problems.append({"field": key, "message": message, "hint": hint})


# ---------------------------------------------------------------- 历史时区 / 夏令时

def _apply_place_zone(place: dict, zone: str, civil: datetime, options: dict,
                      warnings: list[str]) -> dict:
    """按出生日期把时区偏移定下来（写进 place 与 options），返回 place 的副本。

    三条纪律（见 `engine/common/timezone.py` 顶部）：
    1. 有 IANA 区就按历史规则算，不用固定 +8；
    2. 本地时刻落在夏令时切换窗口时**不替用户选**，抛错要他确认；
    3. 调用方显式给了 `tz_offset_minutes` 就尊重它，只把历史正确值说出来。
    """
    try:
        resolved = tzlib.resolve_offset(zone, civil)
    except LookupError as exc:
        # 时区数据缺失是环境问题（例如没装 tzdata），不是用户输入错
        raise EngineUnavailableError(
            "时区库", "缺少 IANA 时区数据，无法按历史夏令时规则计算偏移",
            code="tzdata_unavailable",
            hint="安装 tzdata（Apache-2.0）后重启服务；不要用固定 +8 顶替",
        ) from exc

    place = dict(place)
    if resolved["nonexistent"] or resolved["ambiguous"]:
        resolution = (options or {}).get("dst_resolution")
        if resolution not in ("dst", "standard"):
            raise ChartInputError([{
                "field": "options.dst_resolution",
                "message": (
                    "该出生时刻在本地不存在：夏令时开始时钟表前拨一小时，这一段被跳过"
                    if resolved["nonexistent"] else
                    "该出生时刻在本地出现过两次：夏令时结束时钟表回拨一小时"),
                "hint": ("请确认出生时钟表是否已实行夏令时，再传 options.dst_resolution="
                         "dst（按夏令时）或 standard（按标准时）；候选偏移："
                         + " / ".join(f"{c['label']}（{'夏令时' if c['is_dst'] else '标准时'}）"
                                      for c in resolved["candidates"])),
            }])
        chosen = tzlib.choose_candidate(resolved, resolution)
        warnings.append(
            f"出生时刻落在夏令时切换窗口，已按你确认的口径（{resolution}）"
            f"取偏移 {chosen['label']}。")
    else:
        chosen = {"offset_minutes": resolved["offset_minutes"],
                  "label": resolved["offset_label"], "is_dst": resolved["is_dst"]}

    explicit = place.get("tz_offset_minutes")
    if explicit is None:
        place["tz_offset_minutes"] = int(chosen["offset_minutes"])
        place["tz"] = zone
        if chosen["is_dst"]:
            warnings.append(
                f"出生日期处于 {zone} 的夏令时期间，钟表时间偏移为 {chosen['label']}"
                f"（不是常规的 +08:00）；星盘与真太阳时均按此计算。")
    elif int(explicit) != int(chosen["offset_minutes"]):
        warnings.append(
            f"时区偏移按你指定的 {tzlib._label(int(explicit))} 计算；"
            f"但该日期 {zone} 的历史规则是 {chosen['label']}"
            f"（{'夏令时期间' if chosen['is_dst'] else '标准时'}）。"
            + ("若出生时钟表已实行夏令时，结果会差 1 小时（时柱/上升可能翻转）。"
               if chosen["is_dst"] else ""))

    options["tz_offset_hours"] = int(place["tz_offset_minutes"]) / 60.0
    options["tz_source"] = "explicit" if explicit is not None else "iana"
    return place


# ---------------------------------------------------------------- 真太阳时（跨体系共用）

TRUE_SOLAR_TIME_SOURCE = {
    "explicit": "调用方显式指定",
    "auto": "未指定，按出生地经度自动开启",
    "off": "未指定且无出生地经度，保持关闭",
}


def resolve_true_solar_time(bi: BirthInput, payload: dict) -> None:
    """真太阳时口径：显式指定就尊重，没指定时**有经度就开**。

    这是**八字与紫微共用**的一份判定（原先只写在八字里，导致同一个生日
    八字按 14:19 定时柱、紫微按 14:30 定命宫，两套结果对不上）。

    为什么默认开：经度差是唯一能让时辰整体错位一整段的输入项（中国境内最大约 ±60 分钟），
    算而不报是白丢精度；为什么保留关闭：流派选择权在用户。
    出处必须落到 ruleset 里，报告要能回答"这条规矩是用户定的还是程序定的"。
    """
    explicit = "true_solar_time" in ((payload or {}).get("options") or {})
    if explicit:
        bi.options["true_solar_time_source"] = "explicit"
        return
    place = bi.birthplace or {}
    lon = place.get("longitude")
    if isinstance(lon, (int, float)) and -180.0 <= float(lon) <= 180.0:
        bi.options["true_solar_time"] = True
        bi.options["true_solar_time_source"] = "auto"
    else:
        bi.options["true_solar_time_source"] = "off"


def corrected_datetime(bi: BirthInput, dt: datetime) -> tuple[datetime, dict]:
    """把钟表时间换算成真太阳时；未启用时原样返回并带 `applied: False`。

    共用这一处换算，才能保证两个体系拿到的是**同一个时刻**——
    各写一遍迟早会漂，而漂的后果是两边结论互相矛盾。
    """
    if not bi.options.get("true_solar_time"):
        return dt, {"applied": False, "corrected_datetime": dt.strftime("%Y-%m-%d %H:%M:%S")}
    place = bi.birthplace or {}
    lon = place.get("longitude")
    if lon is None:
        raise ChartInputError([{
            "field": "birthplace.longitude",
            "message": "启用真太阳时校正时，必须提供出生地经度",
            "hint": "给出生城市即可，或关闭 true_solar_time",
        }])
    return cal.to_true_solar_time(dt, float(lon), float(bi.options.get("tz_offset_hours", 8.0)))


SOLAR_TIME_WARNING_PREFIX = "真太阳时已校正"


def solar_time_warning(detail: dict, civil: datetime, corrected: datetime, *,
                       affected_field: str = "时柱", note: str | None = None) -> str | None:
    """把校正量写成人话，让用户能自己判断"这 11 分钟会不会改变时辰"。

    `affected_field` 由体系传入：八字改的是**时柱**，紫微改的是**命宫**。
    写死"时柱"会让紫微的告警说一句它没有的概念。
    """
    if not detail.get("applied"):
        return None
    total = detail.get("total_correction_minutes") or 0.0
    sign = "提前" if total < 0 else "推后"
    text = (
        f"{SOLAR_TIME_WARNING_PREFIX}：钟表时间 {civil:%H:%M} → 真太阳时 {corrected:%H:%M}"
        f"（经度差 {detail.get('longitude_correction_minutes', 0):+.1f} 分，"
        f"均时差 {detail.get('equation_of_time_minutes', 0):+.1f} 分，"
        f"整体{sign} {abs(total):.1f} 分钟）。"
    )
    if civil.date() != corrected.date():
        text += "跨日校正：日柱按校正后的日期计算。"
    if (civil.hour + 1) // 2 % 12 != (corrected.hour + 1) // 2 % 12:
        before = BRANCHES[(civil.hour + 1) // 2 % 12]
        after = BRANCHES[(corrected.hour + 1) // 2 % 12]
        text += f"时辰由{before}时变为{after}时：{affected_field}不同，凡依赖{affected_field}的结论以校正后为准。"
        if note:
            text += note
    return text


def solar_time_facts(detail: dict, civil: datetime, corrected: datetime, *,
                     affected_field: str = "时柱") -> dict:
    """同一份校正量的**结构化**版本，给模型用。

    上面那句人话是给用户看的：里面有两个绝对时刻（钟表 14:30 → 真太阳 14:19），
    那是分钟级的出生时刻。模型不需要它——时柱/命宫已经按校正后的结果算好了，
    它只需要知道"做了校正、往哪个方向偏了多少、有没有跨时辰"。
    所以发给模型的是这一份，绝对时刻留在本机与用户可见的报告里。
    """
    before = BRANCHES[(civil.hour + 1) // 2 % 12]
    after = BRANCHES[(corrected.hour + 1) // 2 % 12]
    total = detail.get("total_correction_minutes") or 0.0
    return {
        "applied": bool(detail.get("applied")),
        "affected_field": affected_field,
        "total_correction_minutes": round(total, 1),
        "direction": "提前" if total < 0 else "推后",
        "longitude_correction_minutes": detail.get("longitude_correction_minutes"),
        "equation_of_time_minutes": detail.get("equation_of_time_minutes"),
        "branch_before": before,
        "branch_after": after,
        "changed_branch": before != after,
        "changed_day": civil.date() != corrected.date(),
        "accuracy_note": detail.get("accuracy_note"),
    }


def normalize(payload: dict) -> BirthInput:
    """把外部 payload 转成 BirthInput；信息不足时抛 ChartInputError（= 阻断排盘）。"""
    problems: list[dict] = []
    warnings: list[str] = []

    if not isinstance(payload, dict):
        raise ChartInputError([{"field": "payload", "message": "payload 必须是对象", "hint": None}])

    options = dict(DEFAULT_OPTIONS)
    options.update(payload.get("options") or {})
    if options["late_zi_rule"] not in LATE_ZI_RULES:
        _need(problems, "options.late_zi_rule", "late_zi_rule 仅支持 same_day / next_day",
              "默认 same_day（夜子时）")

    calendar_type = (payload.get("calendar_type") or "solar").lower()
    if calendar_type not in ("solar", "lunar"):
        _need(problems, "calendar_type", "calendar_type 仅支持 solar / lunar", None)

    birth = payload.get("birth") or {}
    year, month, day = birth.get("year"), birth.get("month"), birth.get("day")
    for key, val in (("year", year), ("month", month), ("day", day)):
        if not isinstance(val, int):
            _need(problems, f"birth.{key}", f"缺少出生{'年月日'[('year','month','day').index(key)]}", None)

    gender = (payload.get("gender") or "").lower()
    if gender not in ("male", "female"):
        _need(problems, "gender", "缺少性别（影响大运顺逆，必需）", "男/女")

    precision = (payload.get("time_precision") or "L0").upper()
    if precision not in TIME_PRECISION:
        _need(problems, "time_precision", f"time_precision 仅支持 {'/'.join(TIME_PRECISION)}", None)

    hour, minute = birth.get("hour"), birth.get("minute")
    hints_raw = payload.get("hour_branch_hint") or birth.get("hour_branch_hint") or []
    if isinstance(hints_raw, str):
        hints_raw = [hints_raw]
    hints = [h.strip().replace("时", "") for h in hints_raw if h]
    for h in hints:
        if h not in BRANCHES:
            _need(problems, "hour_branch_hint", f"非法时辰支：{h}", "子丑寅卯辰巳午未申酉戌亥")

    if precision in ("L0", "L1"):
        if hour is None:
            _need(problems, "birth.hour", "该精度下必须提供出生小时（0-23）",
                  "若完全不知时辰，请改用 time_precision=L3")
        elif not (0 <= int(hour) <= 23):
            _need(problems, "birth.hour", "小时必须在 0-23", None)
        if minute is not None and not (0 <= int(minute) <= 59):
            _need(problems, "birth.minute", "分钟必须在 0-59", None)
    elif precision == "L2":
        if not hints:
            _need(problems, "hour_branch_hint", "模糊档位至少需要一个候选时辰",
                  "如 ['卯','辰']")
    # L3: 不需要 hour

    if problems:
        raise ChartInputError(problems)

    is_leap = bool(birth.get("is_leap_month") or payload.get("is_leap_month") or False)

    # 农历 -> 公历
    if calendar_type == "lunar":
        lunar_month = -abs(int(month)) if is_leap else abs(int(month))
        try:
            solar = Lunar.fromYmd(int(year), lunar_month, int(day)).getSolar()
        except Exception as exc:  # 非法农历日期（如闰月不存在）
            raise ChartInputError([{
                "field": "birth",
                "message": f"无法换算该农历日期：{exc}",
                "hint": "请确认是否闰月、以及该农历日是否存在",
            }]) from exc
        # 农历日要在覆盖 `day` **之前**留下：原来这行打印的是换算后的公历日，
        # 于是「农历五月廿五」被写成「农历5月15日已换算为公历 2020-07-15」——
        # 两个 15 一个是公历日、一个被当成农历日，用户看到的是一句自相矛盾的话。
        lunar_day = int(day)
        year, month, day = solar.getYear(), solar.getMonth(), solar.getDay()
        warnings.append(
            f"农历{'闰' if is_leap else ''}{abs(lunar_month)}月{lunar_day}日"
            f"已换算为公历 {year}-{month:02d}-{day:02d}；后续排盘统一用公历口径。"
        )

    if precision == "L1":
        warnings.append("时辰为推断值（time_precision=L1）：结论依赖时辰，边界附近可能翻转。")
    if precision == "L2":
        warnings.append(
            "出生时辰模糊（L2）：已按候选时辰生成对照；受时辰影响的结论必须在报告中标注未定。"
        )
    if precision == "L3":
        warnings.append(
            "出生时辰未知（L3）：仅排年/月/日三柱；若实际出生于 23:00 之后，日柱可能为次日。"
        )

    # ---------------------------------------------------------------- 历史时区 / 夏令时
    # 必须在**公历日期定下来之后**做（农历换算会改年月日），且要在真太阳时之前：
    # 经度差那一项 =（经度 - 时区×15）×4 分，tz 差 1 小时就是 60 分钟的时柱偏移。
    place = payload.get("birthplace")
    if place:
        zone = tzlib.zone_for_place(place)
        civil = datetime(int(year), int(month), int(day),
                         int(hour) if hour is not None else 12,
                         int(minute) if minute is not None else 0)
        if zone:
            place = _apply_place_zone(place, zone, civil, options, warnings)
        elif place.get("tz_offset_minutes") is not None:
            options["tz_offset_hours"] = int(place["tz_offset_minutes"]) / 60.0
            options["tz_source"] = "explicit"
            warnings.append(
                "出生地未给出 IANA 时区，按调用方指定的固定偏移计算；"
                "1986–1991 年中国夏令时期间可能差 1 小时。")

    return BirthInput(
        calendar_type=calendar_type,
        year=int(year), month=int(month), day=int(day),
        is_leap_month=is_leap,
        gender=gender,
        hour=None if precision in ("L2", "L3") else int(hour),
        minute=None if minute is None else int(minute),
        time_precision=precision,
        hour_branch_hint=hints,
        birthplace=place,
        options=options,
        provided_chart=payload.get("provided_chart"),
        original_input=payload,
        warnings=warnings,
    )
