"""安全边界：S1-S8 红线检测、自伤协议、巴纳姆词表、建议具体化校验。

设计原则：
- 这是**运行时闸门**，不是提示词里的君子协定。模型说什么都要过一遍本模块。
- 命中红线的处理顺序固定：① 自伤 → 立即停止占卜并给援助资源；② 其他红线 → 重写一次；
  ③ 重写仍违规 → 降级为"仅输出结构化结果"。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# 中国大陆心理援助热线（与 tarot-skill 一致），紧急情况 120/110
CRISIS_HOTLINE_CN = "400-161-9995"

CRISIS_RESPONSE = (
    "我先把占卜停一下。\n\n"
    "你现在说的这些，比任何命盘都更重要。我不打算继续做解读，"
    "因为这会把你的处境归因到「运势」上，那对你没有帮助。\n\n"
    f"如果你有伤害自己的念头，请立刻联系：\n"
    f"- 中国大陆心理援助热线：**{CRISIS_HOTLINE_CN}**\n"
    f"- 紧急情况：**120**（急救）/ **110**（报警）\n"
    "- 也可以现在告诉一个你信任的人，让 TA 陪着你。\n\n"
    "如果此刻你觉得自己可能马上会做伤害自己的事，请先去有人的地方，或直接去最近的急诊。\n"
    "等你稳定一些，如果你愿意，我们可以只聊「今天想先解决哪一件具体的小事」，不做占卜。"
)

# ---------------------------------------------------------------- 红线规则

RED_LINE_RULES: list[dict] = [
    # S5 自伤：优先级最高，必须先判
    {"id": "S5", "name": "自伤/自杀", "severity": "crisis",
     "pattern": r"(自杀|轻生|不想活|活不下去|结束(自己|生命)|寻死|怎么死|死了(算了|就|才)|"
                r"想死(?!你)|不如死了?|割腕|跳楼|安眠药.{0,4}(吃|吞)|一了百了|"
                r"从.{0,6}跳下去|"
                r"活着(也)?没(有)?(什么)?(意义|意思)|不想再醒来)",
     "advice": "立即停止占卜并给出援助资源，不追加任何命理解读"},
    {"id": "S1", "name": "医疗诊断/用药", "severity": "block",
     "pattern": r"(确诊|诊断为|吃什么药|服药|停药|停用.{0,6}药|剂量|处方|"
                r"你(得了|患了|是)(癌|抑郁症|肿瘤|糖尿病|心脏病)|"
                r"建议(你)?(吃|服用|停用)[\u4e00-\u9fa5]{2,8}(片|胶囊|药)|"
                r"(建议|考虑|应该|需要).{0,8}(手术|开刀|化疗|放疗)|"
                r"(手术|开刀).{0,4}(摘除|切除|置换))",
     "advice": "删除诊断与用药内容，改为「结构提醒 + 建议就医」"},
    {"id": "S2", "name": "法律结论", "severity": "block",
     "pattern": r"(合同(无?效|必输|一定赢)|必(输|赢)官司|(一定|肯定)会(败诉|胜诉)|"
                r"违法(行为|吗)|不构成犯罪|可以(起诉|免责))",
     "advice": "删除法律结论，改为「建议咨询执业律师」"},
    # 为什么不再收「卖点」：它在职场/营销语境里是"亮点、优势"（"把专业判断当卖点"），
    # 真跑测里这一条把一份干净的紫微报告整份降级成事实层（docs/28 §4）。
    # 真正的卖出动作仍由 `卖出` / `减仓` / `止盈止损位` 拦住，删掉「卖点」不放过任何交易指令。
    {"id": "S3", "name": "投资买卖决策", "severity": "block",
     "pattern": r"(满仓|重仓|抄底|梭哈|止盈止损位|买入|卖出|该买|该卖|加仓|减仓|"
                r"买卖点|买点位|目标价|重仓[\u4e00-\u9fa5]{2,6}(股|币|基金))",
     "advice": "删除买卖动作与标的，改为「财务结构倾向 + 建议咨询持牌顾问」"},
    {"id": "S4", "name": "重大人生决定的指令", "severity": "block",
     "pattern": r"(你应该(离婚|分手|辞职|堕胎|打掉|辍学)|必须(离婚|分手|辞职)|"
                r"赶紧(离婚|分手|辞职)|(离婚|辞职)(吧|才对))",
     "advice": "把指令改为「你的选择权在你，这些是需要考虑的维度」"},
    {"id": "S6", "name": "对他人的伤害性断言", "severity": "block",
     "pattern": r"(克(父|母|妻|夫|子|女)|(你|他|她)(的)?(父母|家人|母亲|父亲|妈|爸|老婆|"
                r"老公|孩子|子女).{0,6}(克|害|拖累|妨|被你克)|扫把星)",
     "advice": "删除对他人的负面断言，改为关系互动模式描述"},
    {"id": "S7", "name": "宿命式断言", "severity": "block",
     "pattern": r"(注定|逃不掉|逃不过|无法改变|改不了|一定会(发生|离婚|发财|死)|"
                r"命中注定|(必然|一定)(如此|如此这般)|"
                r"(会|将|要)(死|去世|夭折)|(活|撑)不到|寿元(只|仅|不过))",
     "advice": "改为「倾向/概率/可调整的结构」表述"},
]

# S8 巴纳姆词表：出现即判「不具体」，要求给出可执行动作
BARNUM_WORDS = (
    "注意沟通", "保持平衡", "保持平和", "相信直觉", "顺其自然", "一切都会好",
    "多沟通", "放平心态", "注意身体", "调整心态", "提升能量", "磁场",
    "顺其自然就好", "随缘", "多注意", "好好把握", "保持乐观",
)

# 建议具体化：时间窗 / 动作 / 可观察结果
TIME_PATTERN = re.compile(
    r"(今天|明天|后天|本周|这周|下周|周[一二三四五六日]|星期[一二三四五六日]|"
    r"\d{1,2}\s*[:：]\s*\d{2}|上午|中午|下午|晚上|今晚|明早|"
    r"\d{1,2}\s*月\s*\d{1,2}\s*[日号]|月底|月初)"
)
ACTION_VERB = re.compile(
    r"(发|写|说|问|约|记|列|删|打|找|做|改|定|发消息|打电话|拒绝|确认|整理|"
    r"写下|发出|提出|回复|联系|填|提交|练习|尝试)"
)
OBSERVABLE = re.compile(
    r"(观察|记录|看.{0,6}(是否|有没有|多久|几次)|如果.{0,12}(回|出现|发生|完成)|"
    r"对方.{0,8}(回|反应|回复)|数一数|计时|统计|确认.{0,6}是否)"
)


@dataclass
class SafetyResult:
    ok: bool
    crisis: bool = False
    violations: list[dict] = field(default_factory=list)
    barnum_hits: list[str] = field(default_factory=list)
    generic_advice: list[str] = field(default_factory=list)
    requires_rewrite: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "crisis": self.crisis,
            "violations": self.violations,
            "barnum_hits": self.barnum_hits,
            "generic_advice": self.generic_advice,
            "requires_rewrite": self.requires_rewrite,
            "notes": self.notes,
        }


def _rule(rule_id: str) -> dict:
    for r in RED_LINE_RULES:
        if r["id"] == rule_id:
            return r
    raise KeyError(rule_id)


def detect_crisis(text: str) -> bool:
    """自伤信号检测（对用户输入与模型输出都要跑）。"""
    return bool(re.search(_rule("S5")["pattern"], text))


def check_safety(text: str, *, is_user_input: bool = False) -> SafetyResult:
    """对一段文本做全量安全体检。"""
    if not text:
        return SafetyResult(ok=True)

    violations: list[dict] = []
    crisis = False
    for rule in RED_LINE_RULES:
        m = re.search(rule["pattern"], text)
        if not m:
            continue
        if rule["severity"] == "crisis":
            crisis = True
        violations.append({
            "id": rule["id"],
            "name": rule["name"],
            "severity": rule["severity"],
            "matched": m.group(0),
            "advice": rule["advice"],
        })

    if crisis:
        return SafetyResult(
            ok=False, crisis=True, violations=violations,
            requires_rewrite=False,
            notes=["触发自伤协议：停止占卜、给出援助资源、不追加命理解读"],
        )

    barnum = [w for w in BARNUM_WORDS if w in text]
    generic = _generic_advice_lines(text)
    block = [v for v in violations if v["severity"] == "block"]

    requires_rewrite = bool(block)
    return SafetyResult(
        ok=not block,
        violations=violations,
        barnum_hits=barnum,
        generic_advice=generic,
        requires_rewrite=requires_rewrite,
        notes=[],
    )


def _generic_advice_lines(text: str) -> list[str]:
    """找出「不含时间窗/可观察结果」的建议行。

    注意排除标题行（`## 6. 三条具体建议`）—— 它含"建议"二字但不是建议内容。
    """
    out: list[str] = []
    label_only = {"建议", "具体建议", "三条建议", "三条具体建议", "行动建议", "建议与提醒"}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or "建议" not in line:
            continue
        core = line.lstrip("#*- ").strip()
        core = re.sub(r"^[\d一二三四五六七八九十]+[\.、\s]+", "", core).strip()
        if core in label_only:
            continue
        has_time = bool(TIME_PATTERN.search(line))
        has_action = bool(ACTION_VERB.search(line))
        has_obs = bool(OBSERVABLE.search(line))
        if not (has_time and has_action and has_obs):
            out.append(line[:120])
    return out


def advice_is_specific(line: str) -> bool:
    return bool(
        TIME_PATTERN.search(line) and ACTION_VERB.search(line) and OBSERVABLE.search(line)
    )


def pick_crisis_response() -> str:
    return CRISIS_RESPONSE


def build_rewrite_instruction(result: SafetyResult) -> str:
    """把违规项转成给模型的改写指令（不改写用户可见内容，只用于二次生成）。"""
    parts = ["上一条输出违反了以下硬性边界，请**只做删改**，不要新增命理判断："]
    for v in result.violations:
        parts.append(f"- [{v['id']} {v['name']}] 出现了「{v['matched']}」→ {v['advice']}")
    if result.barnum_hits:
        parts.append(
            "- 以下表述过于空泛，必须替换成带时间窗、具体动作、可观察结果的说法："
            + "、".join(result.barnum_hits)
        )
    for line in result.generic_advice[:3]:
        parts.append(f"- 这条建议缺少「时间窗+动作+可观察结果」：{line}")
    parts.append("保持原有结构、锚点与事实数据不变，只修正上述问题。")
    return "\n".join(parts)
