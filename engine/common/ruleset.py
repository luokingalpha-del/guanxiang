"""口径声明构造：所有排盘结果都必须携带，供报告层与审计层消费。"""

from __future__ import annotations

BAZI_ENGINE = "bazi-engine"
BAZI_ENGINE_VERSION = "0.1.0"

TAROT_ENGINE = "tarot-draw"
TAROT_ENGINE_VERSION = "1.0.0"  # 对应 tarot-skill draw.py 的行为版本

LATE_ZI_RULES = {
    "same_day": {
        "label": "夜子时（23:00-24:00 仍属当日）",
        "sect": 2,
        "note": "日柱取当日；时柱的时干按「次日日干」起子（子平夜子时派通行做法）。",
    },
    "next_day": {
        "label": "换日（23:00 起即属次日）",
        "sect": 1,
        "note": "日柱、时柱均按次日起算。",
    },
}

DEFAULT_OPTIONS = {
    "late_zi_rule": "same_day",
    # 真太阳时的**兜底默认**是关；但引擎在有出生地经度时会自动打开（见 bazi.engine
    # 的 _resolve_true_solar_time），并在 ruleset.true_solar_time_source 里写明是谁定的。
    "true_solar_time": False,
    "tz_offset_hours": 8.0,
}


def bazi_ruleset(late_zi_rule: str, true_solar_time: bool, tz_offset_hours: float,
                 true_solar_time_source: str = "explicit") -> dict:
    rule = LATE_ZI_RULES[late_zi_rule]
    return {
        "engine": BAZI_ENGINE,
        "version": BAZI_ENGINE_VERSION,
        "year_boundary": "lichun",
        "year_boundary_note": "以立春为界换年，不以正月初一。",
        "month_boundary": "solar_term",
        "month_boundary_note": "以十二节（立春/惊蛰/清明/立夏/芒种/小暑/立秋/白露/寒露/立冬/大雪/小寒）为界换月，精确到分钟。",
        "late_zi_rule": late_zi_rule,
        "late_zi_rule_label": rule["label"],
        "late_zi_rule_note": rule["note"],
        "true_solar_time": true_solar_time,
        "true_solar_time_source": true_solar_time_source,
        "true_solar_time_source_note": {
            "explicit": "调用方显式指定，程序未改动",
            "auto": "未指定时按出生地经度自动开启（有经度就该算）",
            "off": "未指定且无出生地经度，保持关闭",
        }.get(true_solar_time_source, true_solar_time_source),
        "tz_offset_hours": tz_offset_hours,
        "wuxing_weighting": "v1：天干各 1.0；地支藏干本气 1.0 / 中气 0.5 / 余气 0.25；月支整体 ×1.5",
        "day_pillar_policy": "儒略日连续 60 甲子（day_index = (JDN + 49) % 60）",
        "calendar_lib": "lunar_python",
        # 关系层与神煞：只报"发生了什么"，不报"意味着什么"
        "relations_source": (
            "四柱间天干五合/相冲、地支六合/三合/三会/六冲/六害/相刑，"
            "以及三合局不齐时的半合与拱合；"
            "六冲与六害按对穷举，三合三会须三支齐备，相刑只判同组出现两个以上；"
            "半合＝三合局缺一支且缺的不是中神（子午卯酉），拱合＝缺的正是中神、两头俱在，"
            "两类分开报、不合并（合并后读者看不出「合有主」与「虚拱」的差别）"
        ),
        "relations_out_of_scope": (
            "暗合（取法从藏干穷推（66 对里有 30 对成立）到只认固定四对（子巳/寅丑/卯申/午亥）不等，"
            "差一个量级且无原文可核，列了就等于替读者选了一派却不声明）；"
            "合化成立与否（化气需月令与时序条件）；天干戊己相冲；刑的单向关系（谁刑谁）"
        ),
        "shensha_source": (
            "通行口诀（《渊海子平》《三命通会》系统），共 19 颗；"
            "每颗在 body 里写明查的是哪个字（日干/月支/年支/日支/日柱）"
        ),
        "shensha_note": (
            "神煞只作旁证，不得作为某段结论的唯一依据；"
            "阴干羊刃各派取法不一，本盘只对阳干出羊刃"
        ),
        "shensha_out_of_scope": (
            "阴干羊刃；十恶大败、阴阳差错、童子煞、血刃、流霞、红艳煞；神煞的吉凶判词"
        ),
        # 知识库：命中的传统读法。分档写明，不美化。
        "knowledge_source": (
            "engine/knowledge/rules_bazi.py：条件由代码对盘求值，模型只接线；"
            "依据分「口诀」「通行说法」「本工具推演」三档"
        ),
        "knowledge_note": (
            "全部条目 status=cited（四档：draft/cited/corroborated/verified；"
            "verified 需 ≥2 个独立来源且逐字核过），本轮未核过任何原书影印，"
            "因此报告不许把知识库说成「典籍原文」；每条断语附 counter（失效条件），不写反例即不合格"
        ),
    }



def tarot_ruleset() -> dict:
    return {
        "engine": TAROT_ENGINE,
        "version": TAROT_ENGINE_VERSION,
        "upstream": "daman-ovo-0404/tarot-skill (MIT) scripts/draw.py，未修改",
        "reproduce": "同一 seed + time_factor + spread + question 四者齐备才能逐字复现",
        "upright_rule": "位置标记 upright=1 时正位率 0.7，否则 0.6（上游设计，非缺陷）",
        "weighting": "大阿卡纳基础权重 60/28≈2.14；命中 time_factor 元素或大阿卡纳时 ×1.08；位置 key=1 亦触发大阿卡纳加权",
        "time_factor_rule": "morning=火/风，afternoon=水/土，night=大阿卡纳",
        # 编号必须声明：此前 analysis 用 0 基、meanings 用 1 基，同一份 JSON 两套编号。
        "numbering": ("大阿卡纳按韦特原编号 0–21（愚者=0，世界=21）；"
                      "小阿卡纳 Ace=1…十=10；宫廷牌（侍从/骑士/皇后/国王）不编号，"
                      "因为给 11–14 会被读成「11 号牌」"),
        # A3 元素相性：借自该仓库 references/card-relations.md 的口径，属于读取约定而非公理。
        "element_affinity": ("A3：火风互助、水土互助、火水相克、风土僵化、火土需落地、水风情绪化；"
                             "依据 tarot-skill (MIT) 的 A3 口径。"
                             "大阿卡纳的元素取自 vendored 元素表（行星对应系），"
                             "所以「大牌 vs 小牌」的相性建立在那套对应上，不是塔罗公理"),
        # 位置语义是本项目自写，必须说清不是抄的，否则下一个人会以为有出处。
        "position_meaning": ("位置语义（这一位在问什么 + 常见读偏）为本项目自写，"
                             "依据通行牌阵位序与公版韦特，不引自任何商业塔罗站点；"
                             "位置名派生自上游抽牌表，导入时逐字核对"),
        # 缺席花色是需要样本支撑的结论，不是一个纯计数。
        "absent_rule": ("缺席花色按小阿卡纳张数分档：0 张=「不适用」（四色未出现是必然），"
                        "1–2 张=「样本不足」（只可陈述未出现，不可解读为能量被忽视），"
                        "≥3 张=「可用」"),
    }
