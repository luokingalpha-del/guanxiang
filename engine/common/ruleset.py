"""口径声明构造：所有排盘结果都必须携带，供报告层与审计层消费。

为什么这里要 import 两个 bazi 子模块（而不是再抄一份清单）：`relations_out_of_scope`
与 `shensha_out_of_scope` 曾经是本文件手抄的第二份文本，与 `engine/bazi/relations.py`、
`engine/bazi/shensha.py` 里的常量各改各的，措辞迟早不同步。真源留在离实现最近的模块，
ruleset 只做汇总——依赖方向是"汇总方依赖来源"，不是"来源复制一份给汇总方"。
"""

from __future__ import annotations

from engine.bazi.relations import OUT_OF_SCOPE as RELATIONS_OUT_OF_SCOPE
from engine.bazi.shensha import OUT_OF_SCOPE as SHENSHA_OUT_OF_SCOPE

BAZI_ENGINE = "bazi-engine"
# 0.2.0（P2）：ruleset 契约变更——版本号键由 `version` 改名 `engine_version`、
# `relations/shensha_out_of_scope` 改由各自模块派生、新增 `tz_offset_note`。
# 沿用 0.1.0 会让"旧报告是新版还是旧版算的"失去判别力（同号不同形态），
# 所以升版；这不是为改而改，旧报告的 ruleset 键集与新报告互不相认。
BAZI_ENGINE_VERSION = "0.2.0"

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


def _as_declaration(items: tuple[str, ...]) -> str:
    """把"不做清单"的条目拼成一句可读声明。

    为什么是字符串而不是列表：八字这一次 `*_out_of_scope` 一向是一句可以直接贴进
    报告与提示词的声明（`docs/57` 的「值」列、`prompts/bazi_system.md` 都按整句引用），
    改成列表会让"引用这一句"退化成"拼这个列表"。条目本身仍以「；」分隔，
    结构断言（逐条长度、空话黑名单）照样做得出来。
    """
    return "；".join(items)


def _knowledge_provenance(kind: str) -> str:
    """知识条目的出处现状：**现算**，不写死数字。

    这行文案是发给模型看的。P4 期间它一度写死"全部条目 status=cited"，数据升档后
    这句话就变成了三处产品文案里的假话——而模型会照着假话打招呼。
    数字只有一个来源（条目表），见 `engine/knowledge/__init__.provenance_line()`。
    延迟 import 是为了保持依赖方向：汇总方依赖来源，不在模块顶层把整条知识链拽起来。
    """
    from engine import knowledge

    return knowledge.provenance_line(kind)


def _knowledge_grade_line(kind: str) -> str:
    """依据分档的现算一句话（档位名单与条数都从出处协议数出来）。

    与 `_knowledge_provenance` 同一个理由：档位是会变的（P5-5 起有七档，
    P5-14 判完同向性后 `原典直引`/`反证入仓`/`落点不对题` 各有条数），
    写死名单就是在文案里冻一份会过期的快照。
    """
    from engine import knowledge

    return knowledge.grade_line(kind)


def bazi_ruleset(late_zi_rule: str, true_solar_time: bool, tz_offset_hours: float,
                 true_solar_time_source: str = "explicit") -> dict:
    rule = LATE_ZI_RULES[late_zi_rule]
    return {
        "engine": BAZI_ENGINE,
        # 键名与紫微/占星/塔罗/合盘统一为 `engine_version`：一个"读版本号"的调用方
        # 不该为"这是哪套体系"写分支（P2 之前的 `version` 已经全仓改净）。
        "engine_version": BAZI_ENGINE_VERSION,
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
        # 裸数字会被外部复算的人当成"时区填错了"：9.0 与 8.0 都是对的值，
        # 差别在**出生日期落没落在 1986–1991 年中国夏令时窗口里**。
        # 这条同时解释跨体系看到的 8.0（卦那张盘起卦于 11 月）——不同时刻的盘，
        # 不是两个引擎对同一时刻给出了两套结果。
        #
        # 说明里**不许出现具体出生日期或地名**：ruleset 会整份发给第三方模型
        # （engine/reading/prompt_builder.py），写进日期就等于把原始输入发出去
        # （tests/test_outbound_payload.py 钉住这一条）。所以这里写"窗口内 → 9.0"
        # 的条件式，而不是"本盘日期 X 落在窗口内"。
        "tz_offset_note": (
            "这是**含历史夏令时的民用时偏移**，不是时区写错：中国 1986–1991 年实行夏令时"
            "（每年 4 月中旬至 9 月中旬钟表 +1 小时），出生时刻落在这个窗口内，本键就是 9.0，"
            "窗口之外是 8.0。卦的真太阳时明细里同名键为 8.0 不构成矛盾——"
            "那是起卦时刻（11 月）的偏移，两次是不同时刻的盘。"
            "偏移随出生日期与地点变，所以它必须在盘上，不能写死。"
        ),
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
        "relations_out_of_scope": _as_declaration(RELATIONS_OUT_OF_SCOPE),
        "shensha_source": (
            "通行口诀（《渊海子平》《三命通会》系统），共 19 颗；"
            "每颗在 body 里写明查的是哪个字（日干/月支/年支/日支/日柱）"
        ),
        "shensha_note": (
            "神煞只作旁证，不得作为某段结论的唯一依据；"
            "阴干羊刃各派取法不一，本盘只对阳干出羊刃"
        ),
        "shensha_out_of_scope": _as_declaration(SHENSHA_OUT_OF_SCOPE),
        # 知识库：命中的传统读法。分档写明，不美化。
        # 档位名单**现算**（`knowledge.grade_line`）：这句话是发给模型看的，
        # 写死过一版「三档」，协议升到七档后它就成了假话。
        "knowledge_source": (
            "engine/knowledge/rules_bazi.py：条件由代码对盘求值，模型只接线；"
            f"{_knowledge_grade_line('bazi')}"
        ),
        "knowledge_note": (
            f"{_knowledge_provenance('bazi')}。四档状态机 draft→cited→corroborated→verified"
            "见 docs/56 §3；**报告不许把「只有书名」的条目说成「典籍原文」**——要引用原文，"
            "必须先有 url+revision 这套坐标。每条断语附 counter（失效条件），不写反例即不合格"
        ),
    }



def tarot_ruleset() -> dict:
    return {
        "engine": TAROT_ENGINE,
        # 键名同样统一为 `engine_version`；值仍是 1.0.0 且**不因改名而升**——
        # 它跟踪的是上游 tarot-skill draw.py 的行为版本（见 TAROT_ENGINE_VERSION 注释），
        # 本次只动键名、抽牌行为一字未改，升版会说谎。旧报告与新报告的区别由键名即可判定。
        "engine_version": TAROT_ENGINE_VERSION,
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
