"""紫微斗数确定性排盘引擎。

红线：**本模块不调用任何 LLM**。命宫、五行局、安星、四化、大限全部按固定规则推演，
输出结构化 JSON，由解读层解释。

与八字的口径差异（重要，写进 ruleset）：
- 换年用**农历正月初一**（紫微传统），而八字用**立春**。二者在立春~春节之间会分歧。
- 命宫/身宫由**农历月 + 时支**决定，因此时辰未知（L3）或模糊（L2）**无法给出唯一盘**。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from lunar_python import Solar
from lunar_python.util import LunarUtil

from engine.common.birth import (corrected_datetime, normalize, resolve_true_solar_time,
                                 solar_time_facts, solar_time_warning)
from engine.common.calendar import BRANCHES
from engine.common.errors import ChartInputError
from engine.ziwei import constants as K
from engine.ziwei import extras
from engine.ziwei import flying
from engine import knowledge

# 0.2.0（P2）：ruleset 契约变更——`year_boundary` 的值改回纯枚举并新增
# `year_boundary_note`（此前把整句说明塞进值里，外部没法当枚举消费），
# `out_of_scope` 由"清单"改成"条目→理由"。沿用 0.1.0 会让旧报告与新报告同号不同形态。
# 流年盘（engine/ziwei/liunian.py）有独立的 ENGINE_VERSION，口径没有变，不跟着升。
ENGINE_VERSION = "0.2.0"

# v1 明确不复现的字段（诚实声明，避免被误认为「已经对齐」）。
#
# 从 P2 起这份常量是映射而不是清单：**只写「不排什么」等于没说**，下一个人只会看到
# 「没做」，不知道是克制还是漏了。每条的理由要落到「差在哪一维」（派别、数据源、
# 起法），不许用空话顶替（黑名单见 engine/capability.py 的 VAGUE_REASONS）。
# ruleset 由这份常量派生，不再另抄一份。
OUT_OF_SCOPE = {
    "中州派独有的杂曜 龙德/截空/劫杀/大耗（本盘走 iztro default 口径，只排通行派 38 杂曜）":
        "中州派把龙德/截空/劫杀/大耗当杂曜另安；通行派里龙德与大耗已并入岁前十二神、"
        "劫杀已属将前十二神——同一个名字在两派指的不是同一套安法。混排会出现同一宫"
        "既有岁前十二神的龙德、又有一颗中州派杂曜「龙德」，读者无从分辨，"
        "所以本盘只走 iztro 2.6.5 default 一派，四颗一概不排",
    "辅星中 左辅/右弼/天魁/天钺/禄存/天马/地空/地劫 的亮度（iztro 2.6.5 无此数据）":
        "iztro 2.6.5 的 lib/data/stars.js 只给 14 主星与文昌/文曲/火星/铃星/擎羊/陀罗"
        "亮度档位，这八颗在数据源里没有值。没有数据就不给档——自己挑一颗「近似的星」"
        "补一档，等于把本盘推出来的数冒充成那一家也有的数据",
    "擎羊在寅巳申亥、陀罗在卯午酉子 的亮度（原始数据该宫无值）":
        "这两颗在原始数据里正是「某几宫无值」——不是 0，也不是「平」。补一个默认档会让"
        "「庙」与「无值」混成同一件事，而这八个宫位可不可评，差别恰恰在这里；"
        "所以本盘照原始数据的空缺留空，并在 brightness_note 里写明",
    "流曜（流昌/流曲/流魁/流钺/流禄/流羊/流陀/流马/流鸾/流喜/年解）随流年，不在本命盘上":
        "流曜的落宫由流年干支决定，本命盘没有它们的固定位置；要排就得先定流年，"
        "而流年盘是独立入口（engine/ziwei/liunian.py），另有自己的 ruleset。"
        "把流曜挂进本命盘，会让「这张盘属于哪一年」变成一个没人声明的前提",
    "流月/流日/流时盘（斗君已算出，但只作流月起点，不展开）":
        "斗君只用来定流月从哪一宫起；逐月/逐日/逐时展开还要另定「月盘从斗君顺行还是"
        "逆行」「日盘从初几起」这两条，各派不一，且本引擎没有可核的对照样本。"
        "只出起点、不展开，是能写清复现方式的最小范围",
    "小限、童限":
        "小限是另一套岁限映射（按年支起宫、男顺女逆），与本盘大限（五行局起运、"
        "阳男阴女顺行）不是同一层：两套并排，同一年会给出两个宫位，而报告里只能有"
        "一个「今年行到哪」。童限（起运前虚岁）本盘按 iztro default 不排",
}

# 给终端用户看的类目版（降级输出用）：不逐个罗列星名，避免把"未复现"读成"盘里有"
OUT_OF_SCOPE_CATEGORIES = (
    "部分辅星亮度",
    "中州派杂曜",
    "流曜与流月流日流时盘",
    "小限、童限",
)


# ---------------------------------------------------------------- 基础换算

def _hour_branch_index(hour: int) -> int:
    """0-23 小时 -> 时支索引（子=0）。23 点归子时（晚子时）。"""
    if hour == 23:
        return 0
    return (hour + 1) // 2


def _year_ganzhi(lunar_year: int) -> tuple[str, str]:
    """农历年 -> 年干支（以农历正月初一换年，紫微口径）。"""
    idx = (lunar_year - 4) % 60
    return K.STEMS[idx % 10], K.ZHI[idx % 12]


def _nayin(ganzhi: str) -> str:
    return LunarUtil.NAYIN[ganzhi]


def _ziwei_branch_index(ju: int, day: int) -> int:
    """五行局 + 农历日 -> 紫微星所在支索引。

    口诀实现：日数借数至能被局数整除，「借数」为偶数则顺行、奇数则逆行。
    这条公式对 5 局 × 30 日共 150 种组合全部与 iztro 一致（见对齐测试）。
    """
    borrow = (-day) % ju
    quotient = (day + borrow) // ju
    base = 2 + quotient - 1          # 自寅宫起数
    offset = borrow if borrow % 2 == 0 else -borrow
    return (base + offset) % 12


def _star_map(ziwei_idx: int) -> dict[str, int]:
    """十四主星落宫（支索引）。"""
    tianfu_idx = (4 - ziwei_idx) % 12     # 紫微与天府关于寅申轴对称
    stars: dict[str, int] = {}
    for name, off in K.ZIWEI_SERIES_OFFSET.items():
        stars[name] = (ziwei_idx + off) % 12
    for name, off in K.TIANFU_SERIES_OFFSET.items():
        stars[name] = (tianfu_idx + off) % 12
    return stars


def _minor_map(year_gan: str, year_zhi: str, month: int, hour_idx: int) -> dict[str, int]:
    """十四辅星落宫（支索引）。"""
    m = month - 1
    group = K.group_of(year_zhi)
    huo_start, ling_start = K.HUO_LING_START[group]

    lucun = K.branch_index(K.LUCUN[year_gan])
    kui, yue = K.KUI_YUE[year_gan]

    return {
        "左辅": (K.branch_index("辰") + m) % 12,
        "右弼": (K.branch_index("戌") - m) % 12,
        "文昌": (K.branch_index("戌") - hour_idx) % 12,
        "文曲": (K.branch_index("辰") + hour_idx) % 12,
        "天魁": K.branch_index(kui),
        "天钺": K.branch_index(yue),
        "禄存": lucun,
        "天马": K.branch_index(K.TIANMA[group]),
        "擎羊": (lucun + 1) % 12,
        "陀罗": (lucun - 1) % 12,
        "火星": (K.branch_index(huo_start) + hour_idx) % 12,
        "铃星": (K.branch_index(ling_start) + hour_idx) % 12,
        "地空": (K.branch_index("亥") - hour_idx) % 12,
        "地劫": (K.branch_index("亥") + hour_idx) % 12,
    }


# ---------------------------------------------------------------- 主流程

def _attach_surrounded(palaces: list[dict]) -> None:
    """给每个宫位补三方四正（就地写入 `surrounded`）。

    术语不许含糊——定义错了就是把事实说错：
    - **三方**：三合三宫，**含本宫**（命宫在戌 → 寅午戌）
    - **四正**：三方 ＋ 对宫（→ 寅午戌辰，共四宫）

    为什么要在引擎里算：提示词一直在邀请模型谈"三方四正"
    （`engine/reading/prompt_builder.py:147`），但盘里从来没有这个字段，
    模型说什么都无从对账。算出来之后它才是 Fact，而不是模型的自由发挥。
    """
    by_index = {p["palace_index"]: p for p in palaces}
    for palace in palaces:
        i = palace["palace_index"]
        trine = [by_index[(i + off) % 12] for off in (0, 4, 8)]     # 三合三宫
        opposite = by_index[(i + 6) % 12]                            # 对宫
        four = (*trine, opposite)
        palace["surrounded"] = {
            "trine_branches": "".join(q["branch"] for q in trine),
            "four_branches": "".join(q["branch"] for q in four),
            "four_names": "、".join(q["name"] for q in four),
            "opposite_branch": opposite["branch"],
            "opposite_name": opposite["name"],
        }


def build_ziwei_chart(payload: dict, scope=None):
    birth = normalize(payload)

    if birth.time_precision in ("L2", "L3"):
        # 紫微的命宫完全由时辰决定：没有唯一时辰就没有唯一盘。
        # 与其给一张"大概的盘"，不如明确要求补信息。
        raise ChartInputError([{
            "field": "birth.hour",
            "message": "紫微斗数的命宫由出生时辰决定，时辰模糊或未知时无法排出唯一命盘",
            "hint": "请给出出生小时（0-23）；若完全不知，可先看八字（不受此限制）",
        }])

    # 真太阳时：和八字走同一个判定与同一次换算（engine/common/birth.py）。
    # 紫微的命宫完全由时辰决定，所以这一步比八字更要紧——
    # 两边口径不一致时，同一个生日会得出"八字未时、紫微午时"这种自相矛盾的结果。
    resolve_true_solar_time(birth, payload)
    civil = datetime(birth.year, birth.month, birth.day,
                     birth.hour if birth.hour is not None else 0, birth.minute or 0)
    moment, solar_detail = corrected_datetime(birth, civil)
    hour, minute = moment.hour, moment.minute
    if birth.hour is None:
        hour = 0

    # 晚子时：紫微传统按**次日**起盘（日柱与农历日都进一位）。
    # 这条是实测出来的：iztro 对 timeIndex=12 的农历日比出生日大一天。
    palace_date = moment.date() + (timedelta(days=1) if hour == 23 else timedelta(0))
    solar = Solar.fromYmd(palace_date.year, palace_date.month, palace_date.day)
    lunar = solar.getLunar()

    lunar_year = lunar.getYear()
    lunar_month_raw = lunar.getMonth()          # 负数表示闰月
    lunar_day = lunar.getDay()
    is_leap = lunar_month_raw < 0
    lunar_month = abs(lunar_month_raw)

    options = birth.options
    leap_rule = options.get("leap_month_rule", "as_next_month")
    # 宫干飞星四化 + 大限四化是**可选图层**，默认关（见 engine/ziwei/flying.py 顶部）。
    # 取法与本文件其他 option 一致（都走 birth.options，即 DEFAULT_OPTIONS 合并后的字典）。
    # 这里刻意用 `is True` 而不是 bool(...)：口径开关读错方向的代价是"以为是三合派、其实混了飞星"，
    # 而字符串 "false"、"0" 在 bool() 下都是真，这种坑不该留给调用方。
    flying_on = options.get("flying_sihua") is True

    # 闰月口径（实测为「前半月算本月、后半月算下月」）：
    # - as_next_month：闰月 1~15 日按本月，16 日起按下月
    # - as_same_month：一律按本月
    month_for_palace = lunar_month
    leap_note = None
    if is_leap and leap_rule == "as_next_month" and lunar_day > 15:
        month_for_palace = lunar_month % 12 + 1
        if lunar_month == 12:
            leap_note = (
                "出生于闰十二月的后半段：本盘按「闰月后半月作下月」推为正月。"
                "该边界没有金样本可校验，属低置信推断。"
            )

    year_gan, year_zhi = _year_ganzhi(lunar_year)
    hour_idx = _hour_branch_index(hour)

    # 命宫 / 身宫
    soul_idx = (K.branch_index("寅") + (month_for_palace - 1) - hour_idx) % 12
    body_idx = (K.branch_index("寅") + (month_for_palace - 1) + hour_idx) % 12
    soul_zhi = K.ZHI[soul_idx]
    body_zhi = K.ZHI[body_idx]

    # 五行局：命宫纳音
    soul_gan = K.palace_stem_index(year_gan, soul_idx)
    nayin = _nayin(f"{soul_gan}{soul_zhi}")
    ju_name, ju = K.WUXING_JU[nayin[-1]]

    ziwei_idx = _ziwei_branch_index(ju, lunar_day)
    majors = _star_map(ziwei_idx)
    minors = _minor_map(year_gan, year_zhi, month_for_palace, hour_idx)
    tianfu_idx = (4 - ziwei_idx) % 12

    # 杂曜与十二神：只算落宫，不参与四化（杂曜不化）
    adjectives = extras.adjective_stars(
        year_gan=year_gan,
        year_zhi=year_zhi,
        month_for_palace=month_for_palace,
        lunar_day=lunar_day,
        hour_idx=hour_idx,
        soul_idx=soul_idx,
        body_idx=body_idx,
        zuo_idx=minors["左辅"],
        you_idx=minors["右弼"],
        chang_idx=minors["文昌"],
        qu_idx=minors["文曲"],
    )
    yang_year = year_gan in "甲丙戊庚壬"
    is_male = birth.gender == "male"
    changsheng = extras.changsheng12(ju=ju, year_yang=yang_year, is_male=is_male)
    boshi = extras.boshi12(lu_idx=minors["禄存"], year_yang=yang_year, is_male=is_male)
    # 将前/岁前十二神：只按年支安，与性别时辰无关。
    # 口径走 iztro default（大耗而非中州派的岁破），已用 24 例 × 12 宫逐宫对账。
    jiangqian = extras.jiangqian12(year_zhi)
    suiqian = extras.suiqian12(year_zhi)

    lu, quan, ke, ji = K.SIHUA[year_gan]
    sihua = {"禄": lu, "权": quan, "科": ke, "忌": ji}
    mutagen_by_star = {lu: "禄", quan: "权", ke: "科", ji: "忌"}

    # 阴阳男女定大限顺逆（与长生/博士十二神同一判据：阳男阴女顺行）
    forward = (yang_year and is_male) or (not yang_year and not is_male)
    direction = "顺行" if forward else "逆行"

    # 十二宫
    # 来因宫：自寅宫起顺数，第一个「宫干 = 生年天干」的宫。
    # （十二宫只有十个天干，必然有两个宫同干，取其先者。）
    original_idx = next(
        idx for idx in ((2 + k) % 12 for k in range(12))
        if K.palace_stem_index(year_gan, idx) == year_gan
    )

    palaces: list[dict] = []
    for idx in range(12):
        zhi = K.ZHI[idx]
        name_index = (soul_idx - idx) % 12      # 命宫起逆行
        name = K.PALACE_NAMES[name_index]
        stem = K.palace_stem_index(year_gan, idx)
        palaces.append({
            "branch": zhi,
            "branch_index": idx,
            "palace_index": (idx - 2) % 12,     # 0 = 寅宫（与主流排盘软件一致）
            "name": name,
            "heavenly_stem": stem,
            "is_body_palace": idx == body_idx,
            "is_original_palace": idx == original_idx,
            "major_stars": [
                {"name": s, "mutagen": mutagen_by_star.get(s, ""),
                 "brightness": K.brightness_of(s, zhi)}
                for s, pos in majors.items() if pos == idx
            ],
            "minor_stars": [
                {"name": s, "mutagen": mutagen_by_star.get(s, ""),
                 "brightness": K.brightness_of(s, zhi)}
                for s, pos in minors.items() if pos == idx
            ],
            "adjective_stars": [
                {"name": s} for s, pos in adjectives.items() if pos == idx
            ],
            "changsheng": changsheng.get(idx),
            "boshi": boshi.get(idx),
            # 将前（将星起）/ 岁前（岁建起）十二神：每宫各一颗，与性别无关
            "jiangqian": jiangqian.get(idx),
            "suiqian": suiqian.get(idx),
            "decadal": None,
        })

    # 大限：自命宫起，起运岁数 = 五行局数，每宫 10 年
    order = [(soul_idx + step) % 12 if forward else (soul_idx - step) % 12
             for step in range(12)]
    decadal_list = []
    for step, idx in enumerate(order):
        start = ju + step * 10
        palace = palaces[idx]
        palace["decadal"] = {"range": [start, start + 9]}
        decadal_list.append({
            "branch": palace["branch"],
            "name": palace["name"],
            "range": [start, start + 9],
            "heavenly_stem": palace["heavenly_stem"],
        })

    _attach_surrounded(palaces)

    warnings = list(birth.warnings)
    if is_leap:
        warnings.append(
            f"出生于农历闰{lunar_month}月{lunar_day}日：本盘按「"
            f"{'前半月作本月、后半月作下月' if leap_rule == 'as_next_month' else '一律作本月'}"
            f"」口径排定（实际取{'闰月' + str(lunar_month) if month_for_palace == lunar_month else str(month_for_palace) + '月'}），"
            f"不同流派结果会不同。"
        )
    if leap_note:
        warnings.append(leap_note)
    solar_note = solar_time_warning(
        solar_detail, civil, moment,
        affected_field="命宫",
        note="紫微的命宫完全由时辰决定，全盘按校正后的时辰重排。",
    )
    if solar_note:
        warnings.append(solar_note)
    # 结构化版本给模型：绝对时刻（钟表→真太阳）只留在 warnings 里给用户看
    solar_detail.update(solar_time_facts(solar_detail, civil, moment,
                                         affected_field="命宫"))
    if hour == 23:
        warnings.append(
            "出生于 23:00 之后（晚子时）：按紫微传统以**次日**起盘，"
            f"排盘用公历 {palace_date.year:04d}-{palace_date.month:02d}-{palace_date.day:02d}"
            f"（农历{('闰' if is_leap else '')}{lunar_month}月{lunar_day}日）。"
        )

    ruleset = {
        "engine": "ziwei",
        "engine_version": ENGINE_VERSION,
        # 值只放稳定枚举：外部要能拿它跟八字的 `lichun` 直接比对/分支，
        # 所以「（农历正月初一换年，与八字的立春口径不同）」那类说明搬到 `_note`，
        # 键名与八字同形（`year_boundary` + `year_boundary_note`），读的人不必为
        # 两个体系记两套写法。
        "year_boundary": "lunar_new_year",
        "year_boundary_note": (
            "农历正月初一换年（紫微传统）；八字的同名字段是 lichun（立春），"
            "两者在立春到春节之间会给不同的年柱——这不是谁算错，是两套体系的换年点不同，"
            "融合报告必须把这一段差异说出来而不是抹平"
        ),
        "month_basis": "农历月（非节气月）",
        "leap_month_rule": leap_rule,
        # 这里曾经写的是"农历日不跳"，与实现相反（L170 把日子 +1 之后才取农历）。
        # 那不是措辞问题：照 ruleset 复现会得到另一张盘，属于口径说谎。
        "hour_system": ("十二时辰；23:00 后归子时（晚子时），按紫微传统以次日起盘"
                        "（日柱与农历日都进一位）"),
        "true_solar_time": bool(birth.options.get("true_solar_time")),
        "true_solar_time_source": str(birth.options.get("true_solar_time_source") or "explicit"),
        "true_solar_time_note": "与八字共用同一次换算：有出生地经度时自动开启",
        "five_elements_basis": "命宫纳音五行",
        "palace_sequence": "命宫起，十二宫逆行",
        "decadal_rule": "自命宫起，起运岁数=五行局数，阳男阴女顺行",
        "adjective_stars_source": (
            "engine/ziwei/extras.py 自写实现，口径对齐 iztro 2.6.5 的 default 算法；"
            "已用 BaziQA（MIT）的 116 例真实盘逐宫核对 1392/1392"
        ),
        "adjective_stars_scope": (
            "38 杂曜（年系/月系/日系/时系）+ 每宫一颗长生十二神、博士十二神、"
            "将前十二神、岁前十二神；中州派独有的龙德/截空/劫杀/大耗 本盘不排"
        ),
        "changsheng_12_rule": "五行局定长生起点（水二/土五在申、木三在亥、金四在巳、火六在寅），阳男阴女顺行",
        "boshi_12_rule": "禄存起博士，阳男阴女顺行",
        "jiangqian_12_rule": (
            "年支三合局旺支起将星（寅午戌在午、申子辰在子、巳酉丑在酉、亥卯未在卯），顺行；"
            "只按年支安，与性别时辰无关"
        ),
        "suiqian_12_rule": (
            "年支起岁建，顺行；大耗一体（中州派作岁破，本盘走 iztro default 口径）"
        ),
        "year12_source": (
            "engine/ziwei/extras.py 自写实现，口径对齐 iztro 2.6.5 default；"
            "已用 24 例（覆盖 12 个年支）× 12 宫 = 288 宫逐宫核对，不符 0"
        ),
        # 原值是"仅生年四化；杂曜不参与四化"，宫干飞化落地后那句话就成了假话：
        # 飞化是**可选图层**，默认仍然只输出生年四化。口径键必须跟着能力一起改，
        # 否则照 ruleset 复现的人会得出"这个引擎根本没有宫干飞化"的错误结论。
        "mutagen_scope": (
            "生年四化默认输出；宫干飞化是可选图层，默认关"
            "（options.flying_sihua=true 时才出现 flying 键）；杂曜不参与四化"
        ),
        "knowledge_source": (
            "engine/knowledge/rules_ziwei.py：条件由代码对盘求值，模型只接线；"
            f"{knowledge.grade_line('ziwei')}"
        ),
        # 现算，不写死：这句话是发给模型看的，写死就会在数据升档后变成假话
        # （P4 之前这里写着"全部条目 status=cited"，紫微挂上卷次定位后即失效）。
        "knowledge_note": (
            f"{knowledge.provenance_line('ziwei')}。四档状态机 draft→cited→corroborated→verified"
            "见 docs/56 §3；**报告不许把「只有书名」的条目说成「典籍原文」**；"
            "每条断语附 counter（失效条件）"
        ),
        "alignment_target": "iztro 2.6.5（MIT，仅测试期 oracle）",
        # 派生而不是复述：值就是上面那份映射的一份拷贝（条目 → 为什么不做），
        # 改口径只改常量一处，ruleset 跟着走。
        "out_of_scope": dict(OUT_OF_SCOPE),
        # 亮度口径：这三行是"说清楚"而非"免责"。用户拿别家排盘一对照必然有差，
        # 差异该读成"流派不同"，不该读成"你们算错了"。
        "brightness_scale": "七档：庙 > 旺 > 得 > 利 > 平 > 不 > 陷",
        "brightness_source": "iztro 2.6.5（MIT）lib/data/stars.js",
        "brightness_note": (
            "亮度取值随流派而异，本盘采用 iztro 那一套，"
            "只代表与它一致、不代表唯一正确。"
            "覆盖：14 主星 + 文昌/文曲/火星/铃星/擎羊/陀罗；"
            "左辅/右弼/天魁/天钺/禄存/天马/地空/地劫 本盘不评亮度；"
            "擎羊在寅巳申亥、陀罗在卯午酉子 原始数据无值，本盘亦不评。"
        ),
    }

    result = {
        "chart_source": "engine",
        "ruleset": ruleset,
        "uncertainty": {
            "level": birth.time_precision,
            "level_desc": "时辰精确" if birth.time_precision == "L0" else "时辰为推断值",
            "missing": [],
            "affected_conclusions": [],
        },
        "solar_time": solar_detail,
        "calendar": {
            "solar": f"{birth.year:04d}-{birth.month:02d}-{birth.day:02d}",
            "solar_for_palace": f"{palace_date.year:04d}-{palace_date.month:02d}-{palace_date.day:02d}",
            "lunar": {
                "year": lunar_year,
                "month": lunar_month,
                "day": lunar_day,
                "is_leap": is_leap,
                "text": f"农历{'闰' if is_leap else ''}{lunar_month}月{lunar_day}日",
                "month_used_for_palace": month_for_palace,
            },
            "year_ganzhi": f"{year_gan}{year_zhi}",
            "hour_branch": K.ZHI[hour_idx],
            "hour_branch_index": hour_idx,
        },
        "core": {
            "soul_branch": soul_zhi,
            "body_branch": body_zhi,
            "soul_star": K.SOUL_STAR[soul_zhi],
            "body_star": K.BODY_STAR[year_zhi],
            "five_elements": ju_name,
            "ju": ju,
            "soul_palace_ganzhi": f"{soul_gan}{soul_zhi}",
            "soul_palace_nayin": nayin,
            "ziwei_branch": K.ZHI[ziwei_idx],
            "tianfu_branch": K.ZHI[tianfu_idx],
        },
        "palaces": palaces,
        "sihua": sihua,
        "dayun": {
            "direction": direction,
            "start_age": ju,
            "list": decadal_list,
        },
        "warnings": warnings,
        "self_check": {
            "year_ganzhi_from_lunar_year": f"{year_gan}{year_zhi}",
            "lunar_year": lunar_year,
            "hour_branch_consistent": K.ZHI[hour_idx] in BRANCHES,
            "major_star_count": sum(len(p["major_stars"]) for p in palaces),
            "original_palace_branch": K.ZHI[original_idx],
        },
    }
    if flying_on:
        # 图层挂载点：只在开启时追加。关闭时 payload 一个键都不多，
        # 主盘与 iztro 金样本的逐字段对齐因此不受影响
        # （见 tests/test_ziwei_alignment.py，135 项）。
        # 星曜落宫读取的是上面这份 palaces（已经排好的盘），不重算安星：
        # 重算一处就是两处真相，飞化的落宫迟早与本命星位对不上。
        result["flying"] = {
            "palace_sihua": flying.palace_sihua(result),
            "decadal_sihua": flying.decadal_sihua(result),
        }
        # 口径键与能力同时出现：只开图层不加口径，等于让读者自己猜这是哪一派。
        ruleset.update(flying.RULESET)

    # 知识库条目：条件由代码对上面这份盘求值（星落在哪一宫是事实，不由模型判断）。
    if scope is not None:
        hits, batch = knowledge.match_with_batch("ziwei", result, scope)
        result["knowledge"] = hits
        return result, batch
    result["knowledge"] = knowledge.match("ziwei", result)
    return result
