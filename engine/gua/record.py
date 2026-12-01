"""起卦记录：把"用户给了什么"变成可复现的事实层。

这个模块只做三件事，做完就停：
1. 校验输入（缺什么、错什么，说清楚，不猜）；
2. 把时间/地点/真太阳时/农历/节气边界**逐项算出来并留下依据**；
3. 调用 `meihua` 出卦，把不确定项列出来。

**不写一个字的解读**——解读是模型的事，这里一旦开始"顺手说两句"，
事实层与解释层就混了（docs/50 §五层结构）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Sequence
from zoneinfo import ZoneInfo

from engine.common.calendar import to_true_solar_time
from engine.gua import meihua, texts
from engine.gua.constants import BRANCHES, BRANCH_SEQ
from engine.orchestrator.slots import city_coords

METHODS = ("时间卦", "数字卦", "摇卦")

# 体系名只在这里写一次。声明块（给读者/报告/提示词看）与锚点（给引用核对用）
# 都从它派生——两处各写一个字面量"梅花易数"，改名那天必然漏一处。
SYSTEM = "梅花易数"

# 交节前后多少分钟算"可能落在边界上"。传统上判月建要精确到节气时刻，
# 而我们只能在分钟级说明"这一项不确定"，不该假装能算到秒。
SOLAR_TERM_WINDOW_MINUTES = 120

# 中国夏令时窗口（1986–1991，每年 4 月中到 9 月中）。起卦时间若落在这个区间，
# 钟表时间比标准时快 1 小时，时支可能差一格——这是真实踩过的坑（1990-05-20 北京）。
DST_WINDOWS = (
    ((1986, 5, 4), (1986, 9, 14)), ((1987, 4, 12), (1987, 9, 13)),
    ((1988, 4, 10), (1988, 9, 11)), ((1989, 4, 16), (1989, 9, 17)),
    ((1990, 4, 15), (1990, 9, 16)), ((1991, 4, 14), (1991, 9, 15)),
)


@dataclass
class GuaRequest:
    method: str
    when: str | None = None                 # "YYYY-MM-DD HH:MM"
    place: str | None = None
    numbers: Sequence[int] | None = None    # 数字卦：2 或 3 个数
    throws: Sequence[int] | None = None     # 摇卦：6 次结果，6/7/8/9
    true_solar_time: bool = True


def _parse_when(text: str | None) -> datetime:
    if not text:
        raise ValueError("缺起卦时间：起卦时间决定时支与农历日，不能省")
    cleaned = text.strip().replace("/", "-").replace("T", " ")
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, pattern)
        except ValueError:
            continue
    raise ValueError(f"起卦时间看不懂：「{text}」。请写成 2026-11-30 15:22")


def _tz_offset_minutes(dt: datetime, zone: str | None) -> tuple[int, bool]:
    """返回（偏移分钟，是否夏令时）。拿不到时区就按 +08:00 记，并让调用方标注。"""
    if not zone:
        return 480, False
    try:
        info = dt.replace(tzinfo=ZoneInfo(zone)).utcoffset() or timedelta(0)
    except Exception:                      # noqa: BLE001 - 时区库缺数据时降级，但要显式标注
        return 480, False
    minutes = int(info.total_seconds() // 60)
    return minutes, minutes != 480


def _in_dst_window(dt: datetime) -> bool:
    for (start, end) in DST_WINDOWS:
        if datetime(*start) <= dt <= datetime(*end):
            return True
    return False


def _hour_branch_seq(hour: int) -> int:
    """钟表小时 → 时支序（子=1）。23:00 起算子时（晚子时归子，不跳日）。"""
    return ((hour + 1) // 2) % 12 + 1


def _nearest_solar_term(dt: datetime) -> tuple[str, float] | None:
    """距起卦时刻最近的交节：返回（节名，相差分钟，正数表示交节在之后）。"""
    try:
        from lunar_python import Solar
    except Exception:                      # pragma: no cover - 依赖缺失时只能放弃这项校验
        return None
    solar = Solar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0)
    table = solar.getLunar().getJieQiTable() or {}
    best: tuple[str, float] | None = None
    for name, value in table.items():
        if value is None:
            continue
        try:
            moment = datetime.strptime(value.toYmdHms(), "%Y-%m-%d %H:%M:%S")
        except Exception:                  # pragma: no cover - 数据异常就跳过这一条
            continue
        delta = (moment - dt).total_seconds() / 60.0
        if best is None or abs(delta) < abs(best[1]):
            best = (name, delta)
    return best


@dataclass
class GuaRecord:
    texts: dict
    request: GuaRequest
    civil: datetime
    tz_zone: str | None
    tz_offset_minutes: int
    dst: bool
    place: dict
    true_solar: dict
    lunar: dict
    cast: meihua.Cast
    # uncertain 与 textual 是两类东西，混在一起下游必然读错：
    # uncertain = 时区/真太阳时/交节边界/体用取法——**这条结论本身可信度下降**；
    # textual   = 卦辞爻辞的断句、异文、来源单一——**不是这次起卦的问题**，
    #             而是我们引用的那份原文不够硬。前者该拦住解释，后者只该提醒读者。
    uncertain: list[str] = field(default_factory=list)
    textual: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        # 顶层**不**放 `system`/`method`：这两个事实的真源是 `declaration`。
        # 曾经的写法是顶层与声明块各写一份同值字段，于是同一件事有了两个入口——
        # 下游迟早各读一个，而两份值一旦不等（改起卦方式时漏改一处），
        # 谁也不知道该信哪个。键集与"顶层不得与声明块同值"由
        # `tests/test_gua_record_shape.py` 钉住：增删键都会红，逼后来者做决定。
        declaration = self._declaration()
        return {
            "declaration": declaration,
            "when": {
                "civil": self.civil.strftime("%Y-%m-%d %H:%M"),
                "tz": self.tz_zone,
                "tz_offset_minutes": self.tz_offset_minutes,
                "dst": self.dst,
            },
            "place": self.place,
            "true_solar": self.true_solar,
            "lunar": self.lunar,
            "raw": self._raw(),
            "cast": self.cast.to_dict(),
            "texts": self.texts,
            "anchors": self._anchors(declaration),
            "uncertain": list(self.uncertain),
            "textual": list(self.textual),
            "warnings": list(self.warnings),
        }

    def _anchors(self, declaration: dict) -> dict:
        """锚点值：模型只能引用这里列出的短标量，与 `verify.GUA_ALIASES` 逐字对应。

        为什么不让锚点指向 `cast` 的嵌套字段：变卦在六爻皆静时是 `None`，
        `[卦.变卦=无变卦]` 会因路径取不到而被判"编造"。扁平块把"没有变卦"
        也写成可取到的字符串——既能核对，也逼模型把话说全。

        「体系」「起卦方式」这两条**从声明块取**，不再写第二份字面量：
        报告的总览行读的是锚点、起卦声明卡读的是声明块，两处必须是同一个事实。
        """
        cast = self.cast
        relation = cast.body_use.get("relation") or {}
        body = cast.body_use.get("body") or {}
        use = cast.body_use.get("use") or {}
        return {
            "体系": declaration["system"],
            "起卦方式": declaration["method"],
            "起卦时间": self.civil.strftime("%Y-%m-%d %H:%M"),
            "起卦地点": str(self.place.get("label") or self.place.get("typed") or "未解析"),
            "真太阳时": str(self.true_solar.get("corrected") or "未校正"),
            "农历": self.lunar["date_label"],
            "时支": self.lunar["hour_branch"],
            "本卦": cast.hexagram.full,
            "动爻": "、".join(cast.moving_labels) or "无动爻",
            "互卦": cast.mutual.full if cast.mutual else "无互卦",
            "变卦": cast.changed.full if cast.changed else "无变卦",
            "体": f"{body.get('name', '')}{body.get('element', '')}",
            "用": f"{use.get('name', '')}{use.get('element', '')}",
            "体用": str(relation.get("kind", "")),
            "倾向": str(relation.get("leaning", "")),
        }

    # --- 声明与原始输入（规范第 1、2 条：先说清体系与起卦方式） ---

    def _declaration(self) -> dict:
        """声明块：**起卦方式与解读体系这两件事的唯一真源**（顶层不再有副本）。

        读者、报告、提示词都读这里；改口径只改这一处，锚点会跟着派生。
        """
        method = self.request.method
        if method == "时间卦":
            source = "时间卦（梅花本门：农历年支序 + 农历月 + 农历日 + 时支序）"
        elif method == "数字卦":
            source = "数字卦（用户报数取余：上卦 %8、下卦 %8、动爻 %6）"
        else:
            source = "摇卦（六爻式六次记录）；注意这是六爻的起卦法，不是梅花本门"
        return {
            "system": SYSTEM,
            "method": method,
            "method_source": source,
            "reading": "体用生克 + 互卦/变卦（只用梅花术语；不谈六亲、六神、世应）",
            "note": ("起卦方式与解读体系来源不同：本盘按梅花体用读，不引入六爻的六亲六神。"
                     if method == "摇卦" else "起卦方式与解读体系同属梅花易数。"),
        }

    def _raw(self) -> dict:
        if self.request.method == "时间卦":
            return {"lunar_month": self.lunar["month"], "lunar_day": self.lunar["day"],
                    "year_branch_seq": self.lunar["year_branch_seq"],
                    "hour_branch_seq": self.lunar["hour_branch_seq"]}
        if self.request.method == "数字卦":
            return {"numbers": list(self.request.numbers or [])}
        return {"throws": list(self.request.throws or [])}


def build(request: GuaRequest) -> GuaRecord:
    """起卦主入口。任何缺项都抛 ValueError（路由层转 422），绝不默认补值。"""
    if request.method not in METHODS:
        raise ValueError(f"不支持的起卦方式：{request.method}。可选：{'、'.join(METHODS)}")

    civil = _parse_when(request.when)
    uncertain: list[str] = []
    textual: list[str] = []
    warnings: list[str] = []

    # --- 地点与时区 ---
    place = city_coords(request.place) if (request.place or "").strip() else None
    tz_zone = (place or {}).get("tz")
    tz_offset_minutes, dst = _tz_offset_minutes(civil, tz_zone)
    if _in_dst_window(civil) and not dst:
        warnings.append("该时刻落在 1986–1991 年夏令时窗口内，但时区表未给出 +09:00；"
                        "钟表时间可能比标准时快 1 小时，时支或许差一格")
        uncertain.append("时区/夏令时归属不确定（历史夏令时窗口）")

    # --- 真太阳时 ---
    longitude = (place or {}).get("longitude")
    true_solar: dict[str, Any] = {"applied": False, "reason": "起卦地未解析到经纬度"}
    solar_dt = civil
    if longitude is not None and request.true_solar_time:
        solar_dt, detail = to_true_solar_time(civil, float(longitude), tz_offset_minutes / 60.0)
        true_solar = {**detail, "civil": civil.strftime("%Y-%m-%d %H:%M"),
                      "corrected": solar_dt.strftime("%Y-%m-%d %H:%M"),
                      "place_label": (place or {}).get("label") or (place or {}).get("name")}
        if solar_dt.date() != civil.date():
            uncertain.append("真太阳时校正跨过了午夜：农历日按钟表日期取，"
                             "若按校正后的日期取则差一天，本盘取前者")
    elif longitude is None:
        uncertain.append("未做真太阳时校正（地点未解析或未提供），时支可能差一格")

    # --- 农历 ---
    lunar = _lunar_facts(civil, solar_dt)

    # --- 节气交界 ---
    nearest = _nearest_solar_term(solar_dt)
    if nearest is not None:
        name, delta = nearest
        solar_term = {"name": name, "minutes": round(delta, 1)}
        if abs(delta) <= SOLAR_TERM_WINDOW_MINUTES:
            uncertain.append(
                f"起卦时刻距「{name}」交节 {abs(delta):.0f} 分钟（{'之后' if delta > 0 else '之前'}）："
                "梅花时间卦按农历月日取数、不用节气月，但若改按六爻/八字口径，月建会不同"
            )
    else:                                       # pragma: no cover - 依赖缺失
        solar_term = None
        uncertain.append("节气表不可用，未能校验交节边界")
    lunar["solar_term"] = solar_term

    # --- 取卦 ---
    if request.method == "时间卦":
        hexagram, moving = meihua.time_hexagram(
            year_branch_seq=lunar["year_branch_seq"], lunar_month=lunar["month"],
            lunar_day=lunar["day"], hour_branch_seq=lunar["hour_branch_seq"])
    elif request.method == "数字卦":
        numbers = list(request.numbers or [])
        if len(numbers) not in (2, 3):
            raise ValueError("数字卦需要 2 个或 3 个数（第三个可选，并入动爻取余）")
        if not all(isinstance(value, int) and not isinstance(value, bool) for value in numbers):
            raise ValueError("数字卦的每个数都必须是整数")
        hexagram, moving = meihua.number_hexagram(
            numbers[0], numbers[1], numbers[2] if len(numbers) == 3 else None)
    else:
        throws = list(request.throws or [])
        if len(throws) != 6:
            raise ValueError("摇卦需要 6 次结果（每次 6/7/8/9：老阴/少阳/少阴/老阳），自下而上")
        hexagram, moving = meihua.throws_hexagram(throws)
        if not moving:
            warnings.append("六爻皆静（没有 6 或 9）：本卦没有变卦，体用取法不适用")

    cast = meihua.build_cast(hexagram, moving)
    if cast.body_use.get("uncertain"):
        uncertain.append(str(cast.body_use.get("reason")))

    # 原文：本卦卦辞 + 动爻爻辞。来源单一，且已知几处字句存疑——
    # 存疑的必须让用户看见，否则"引用古籍"就成了给自己背书。
    original = texts.for_cast(cast.hexagram.name, cast.moving)
    if not original.get("available"):
        textual.append(f"卦辞/爻辞原文不可用：{original.get('reason')}")
    elif original.get("disputed"):
        textual.append("这卦的古文断句各本略有不同：" + "；".join(original["disputed"]))

    return GuaRecord(texts=original, request=request, civil=civil, tz_zone=tz_zone,
                     tz_offset_minutes=tz_offset_minutes, dst=dst,
                     place=_place_facts(place, request.place), true_solar=true_solar,
                     lunar=lunar, cast=cast, uncertain=uncertain, textual=textual,
                     warnings=warnings)


def _place_facts(place: dict | None, typed: str | None) -> dict:
    if not place:
        return {"resolved": False, "typed": (typed or "").strip(),
                "reason": "查不到可用坐标（经纬度）",
                "consequence": "不做真太阳时校正；时支按钟表时间取，边界处可能差一格"}
    return {"resolved": True, "typed": (typed or "").strip(),
            "label": place.get("label") or place.get("name") or typed,
            "latitude": place.get("latitude"), "longitude": place.get("longitude"),
            "source": place.get("source"), "tz": place.get("tz"),
            "approximate": bool(place.get("approximate"))}


def _lunar_facts(civil: datetime, solar_dt: datetime) -> dict:
    """农历年支序/月/日 + 时支。日取**钟表日期**，时支取真太阳时（都在不确定项里交代）。"""
    try:
        from lunar_python import Solar
    except Exception as error:                  # pragma: no cover
        raise ValueError("农历库不可用，无法起时间卦") from error
    solar = Solar.fromYmdHms(civil.year, civil.month, civil.day, civil.hour, civil.minute, 0)
    lunar = solar.getLunar()
    month = abs(int(lunar.getMonth()))
    year_ganzhi = lunar.getYearInGanZhi()
    return {
        "year_zhi": lunar.getYearZhi(),
        "year_ganzhi": year_ganzhi,
        "year_branch_seq": BRANCH_SEQ.get(lunar.getYearZhi(), 0),
        "month": month,
        "month_name": f"{'闰' if int(lunar.getMonth()) < 0 else ''}{lunar.getMonthInChinese()}月",
        "day": int(lunar.getDay()),
        "day_name": f"{lunar.getDayInChinese()}日",
        "date_label": (f"{year_ganzhi}年{'闰' if int(lunar.getMonth()) < 0 else ''}"
                       f"{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}日"),
        "hour_branch": BRANCHES[_hour_branch_seq(solar_dt.hour) - 1],
        "hour_branch_seq": _hour_branch_seq(solar_dt.hour),
        "hour_from": "真太阳时" if solar_dt != civil else "钟表时间",
        "leap_month": int(lunar.getMonth()) < 0,
    }
