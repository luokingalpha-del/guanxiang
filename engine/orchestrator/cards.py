"""主题卡：把模型的输出解析成结构化卡片，并逐张自检。

为什么不是"再写一段散文"（docs/46）：散文读起来像通稿，读者抓不住重点，
也没法逐条反馈。卡片化之后每张卡自带五个字段——观察 / 场景 / 张力 / 尝试 / 反思，
外加一行 `依据：` 锚点。字段缺了就是**可检出的**缺陷，而不是"读起来有点空"。

这一层只做两件事：
1. `parse_cards()` 把流式文本切成 `{洞察, 卡[], 边界[]}`；
2. `check_cards()` 给每张卡一组 finding（缺字段、场景太少、没锚点、恐吓词、通用文案、
   绝对化、锚点值错 / 锚点引用了本会话没排的体系、正文里的黑话没翻成白话、
   给了原文却一句原话都没照抄）。

**自检有两半，出口也必须有两个**（P5-40）：逐卡的 `check_card()`（一张卡内部说得对不对）
与整篇的 `check_cards(..., per_card=False)`（卡数、洞察、计划对账、句式复用）。
后半边曾经"写了但没人调"——`answer.stream_cards` 只调了前者，于是
`card:repeated_frame` / `plan:uniform` 这类整篇级判据永远不触发。
实测（`_tools/_scratch/baseline/`）：g6 整篇「不是A，是B」4 次、g4 3 次（上限 2），
一条 finding 都没出。注意 g4 的 3 次里有 1 次在**卡片标题**里——`frame_counts`
只数洞察 + 金句 + 正文字段，所以它按现口径只数到 2 次（刚好卡在上限内）。
口径边界记在这里，本轮不改判据（改分子会动所有既有基线数字）。

两条与段级校验（`segment_check.py`）对齐的判据，卡片路径此前只做了一半，这里补齐：
「锚点引用了本会话没排的体系」（`verify.missing_namespaces` → `namespace_absent`）与
「正文里的术语没翻成白话」（`lexicon.scan` 的 `untranslated`）。前一条卡片路径遇到时
静默 `continue`，后一条从来没跑过——而卡片的锚点是**强制**要写的，
等于强制写、却从不核对它指向哪张盘。

第三条 `quote:not_verbatim` 不来自段级校验，来自实测：材料已经送到写手手里，模型仍然
改写（P5-34 A/B 的 `quotes_verbatim` 两侧都是 0；P5-36 的卦辞爻辞一字没出现）。
它量的是「说到做到」，所以进 `style`（只进 metrics），不进 `quality`（「待核」）。

卡片路径与三段式那套（`segment_check.py`）并存：卡路径只用于 `chart` 模式，
星座 / 塔罗 / 合盘仍走三段——它们凑不出 3 张有生活场景的卡，硬凑就是编。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# 比对逻辑的中立落点（P5-38）：归一化、最长连续对齐、阈值、聚合口径全在
# `engine/reading/quote_match.py`。三段式路径（星座 / 塔罗走 `stream_answer`）跑同一条
# 判据，而 `answer.py` 里只有卡片这一处 `check_card(...)`——两处各留一份实现，
# 阈值与"短段算不算引过"迟早各改一处（P5-37 已为"两份裁剪逻辑"返工一次：
# 6a1166a → 490c9e1）。
#
# `QUOTE_MIN_CHARS` / `QUOTE_RATIO` / `_longest_common_run` 在本模块**没被用到**，
# 但仍然从这里再出口：它们原本长在本文件、被 `tests/test_quote_verbatim.py` 直接
# import（那份测试一条都不许改）。搬走实现、留下取用路径，比让测试改 import 安全。
from engine.reading.quote_match import (QUOTE_MIN_CHARS, QUOTE_RATIO, SLOT_ABSTAINED,
                                        SLOT_ABSTAIN_NO_REASON, SLOT_QUOTED,
                                        QUOTE_SHARE_LIMIT, YAO_LABEL_RE,
                                        _longest_common_run, quote_audit,
                                        quote_padding, quote_padding_reuse, quote_share,
                                        quote_slot, quote_truncations, slot_abstained)

# 三个段落标记。与提示词 `prompts/theme_cards.md` 一一对应。
MARK_INSIGHT = "洞察"
MARK_THEMES = "主题"
MARK_BOUNDARY = "边界"
# 计划段（P5-31）：模型在写卡之前先声明「每张卡几分场景」。
# 为什么加这一段：改措辞两次都没能改变卡片形状（15 次实跑、其中 12 份落盘，
# 全部场景条数完全相同），
# 说明条数是模板的一部分。计划是一个**可检查的承诺**——先声明，再交付，能对账。
MARK_PLAN = "计划"
# 尖括号数：契约是 3 个，`{2,4}` 是**认得出来**（含写错的那种），不是宽容。
# 写错的标记由 `marker_deviations()` 报一条 `form:marker_two_angle`——过去这里
# 静默容忍：`<<主题>>` 照样切段，读者看到的版本与契约不符，而系统一声不响。
MARKER_RE = re.compile(
    r"^\s*(?P<open><{2,4})\s*(?P<name>洞察|主题|边界|计划)\s*(?P<close>>{2,4})\s*$",
    re.MULTILINE)

# 计划行：`- 表达方式 | 3` / `表达方式：3` / `* 表达方式｜2`
PLAN_LINE_RE = re.compile(
    r"^\s*(?:[-*·•]\s*)?(?P<title>[^|｜:：\n]{2,40}?)\s*[|｜:：]\s*(?P<count>\d{1,2})\s*条?\s*$")
# 方向行：`方向：事业工作` / `- 方向 | 事业`。
# 为什么要模型自己写这一行：`focus` 到提示词只是一句"看我的事业工作"，
# 实测（同一张盘 4 次真跑）财运方向对题、事业方向四张卡里三张是通用标题。
# 让模型先把方向写下来，才能对它自己的落点对账——这比任何词表判据都可靠。
PLAN_DIRECTION_RE = re.compile(
    r"^\s*(?:[-*·•]\s*)?方向\s*[|｜:：]\s*(?P<value>.+?)\s*$")

# 卡片标题：`## 表达方式` / `## 关系中的安全感`
CARD_HEAD_RE = re.compile(r"^##\s+(?P<title>.+?)\s*$", re.MULTILINE)
# 字段行：`观察：…` `张力：…` `尝试：…` `依据：…`
FIELD_RE = re.compile(r"^\s*(?P<key>主命题|金句|体系|盘面|观察|场景|张力|尝试|反思|传统|依据|判据)\s*[：:]\s*(?P<value>.*)$")
BULLET_RE = re.compile(r"^\s*(?:[-·•*]|\d+[.、)])\s+(?P<text>.+)$")
ANCHOR_RE = re.compile(r"\[(?P<prefix>[^\[\].]+)\.[^\[\]]+?=(?P<value>[^\[\]]*)\]")

REQUIRED_FIELDS = ("观察", "场景", "张力", "尝试")

# 恐吓 / 宿命 / 过度精确：这些词一旦出现，读者的第一反应是防御，不是共鸣。
HARSH_WORDS = ("注定", "难免", "一定会", "必定", "躲不过", "逃不掉", "灾难", "危机",
               "破财", "孤独终老", "血光", "绝症", "完蛋", "毁掉")
ABSOLUTE_WORDS = ("必然", "永远", "永远不", "从来", "绝对", "肯定", "无一例外",
                  "谁也改变不了", "天生如此")
# 换谁都能套的句子：这类文案是最容易"看起来准、实际没用"的东西
GENERIC_PATTERNS = (
    re.compile(r"有时.{0,12}有时"),
    re.compile(r"既.{1,10}又.{1,10}"),
    re.compile(r"内心深处"),
    re.compile(r"其实你(?:很|是)"),
    re.compile(r"你(?:既|一方面).{0,20}另一方面"),
)
# 场景里的引号：对白、转述都算"编"（P5-105）。
# 认全实测里真正出现的写法（`docs/78` H4）：对白常常是 ASCII `"`，只认「」时
# 38 处引号 0 命中。弯引号 `“”` 同理——判据不能取决于排版用哪种引号。
DIALOGUE_MARKS = ("「", "」", '"', "“", "”")
# 内心戏的词。计数口径见 `check_card`：按**出现次数**、扫四个正文字段，
# 不是按场景条数（旧版漏掉张力与尝试，7 处内心词 0 命中）。
INNER_WORDS = ("心里", "嘴上", "暗自", "偷偷", "默默")
# 洞察句里不该出现的术语：读者第一眼就该看懂，不该先查词
JARGON_WORDS = ("宫位", "相位", "四分", "三分", "对分", "合相", "容许度", "十神",
                "日主", "伤官", "正官", "偏财", "化忌", "化禄", "大限", "流年",
                "上升", "天顶", "食神", "比肩", "劫财", "月亮", "太阳", "水星",
                "金星", "火星", "木星", "土星", "上升星座", "命宫", "星盘",
                # 卦的术语：一句话洞察要"没有术语"。这些词一进洞察句，
                # 读者第一眼看到的是行话，不是自己。
                "本卦", "互卦", "变卦", "动爻", "体用", "卦辞", "爻辞",
                "上卦", "下卦", "六亲", "六神", "世应", "比和")
# `第七宫` / `第 7 宫` 这种也是术语，但没法用词表穷举，单列一条正则
JARGON_PATTERNS = (re.compile(r"第\s*[0-9一二三四五六七八九十]+\s*宫"),)

CARD_MIN, CARD_MAX = 3, 4
# 一卦一事：卦只回答一个具体问题。硬凑到 5 张，必然出现"这张卡和所问无关"，
# 正好撞上规范里"全领域覆盖导致重点消失"那条禁项。下限放到 2：两张说透胜过三张注水。
GUA_CARD_RANGE = (2, 3)

# 反思问题里的灾难化开头：它让读者预演最坏结果，而不是想象想要的结果
FEAR_WORDS = ("最坏", "万一", "如果失败", "要是…怎么办", "会不会重演", "崩了",
              "失去", "被讨厌", "最糟")

# 张力两面都要落地（启发式，advisory）：**能力面**要能被别人看见，
# **代价面**要说得出失去什么。「也」「但」这类连接词不算——它们只证明有转折，
# 不证明转出了好处（实测：「也让别人低估你」两头都是代价）。
BENEFIT_MARKERS = ("好处", "优势", "让你成为", "让你能", "让你在", "换来的",
                   "反而", "很少", "擅长", "得力", "别人知道", "信得过", "托得住")
COST_MARKERS = ("代价", "但", "不过", "可是", "然而", "失去", "错过", "久了",
                "攒", "咽", "沉", "牺牲")


def card_range(charts: dict | None = None) -> tuple[int, int]:
    """本会话的卡片张数契约：(下限, 上限)。"""
    return GUA_CARD_RANGE if "gua" in (charts or {}) else (CARD_MIN, CARD_MAX)
SCENE_MIN = 2
# 金句字数上限。
#
# 曾经是 16 字（"能被单独摘出来的那一句"）。噪声审计（12 份真实样本、37 张有金句的卡）
# 量出来的长度分布是：中位数 16、p75 19、p90 21、最大 23——**超 16 字的占 49%**。
# 一条被一半输出违反的硬规格，是规格定错了，不是模型失手：一次写 3–5 张卡、
# 每张都要一句 ≤16 字还能单独摘出来的判断，稳定做不到。
#
# 改成 21（= p90）：规格仍然"短"，但能把 86% 的真实金句装进去；
# 超出的那 14% 才是真该改的长句。这个数不是拍的，是分布的第 90 百分位。
TAKEAWAY_MAX = 21

# 洞察句上限（`theme_cards.md`：「一句话，≤40 字」）。
# 原来阈值写死 `> 60` 而 reason 文案说"契约要求 ≤40 字"——文案与实现不一致，
# 属于"规格写在三处就会漂"的典型。现在三处共用一个常数。
INSIGHT_MAX = 40

# 句式骨架复用上限：同一个修辞骨架在整份文档里最多出现几次。
# 「不是A，是B」本身是好句式（它把对比讲清楚），但一份 1457 字的解读里用 5 次，
# 读者读到的是模板而不是内容。上限取 2：一次立骨架、一次强化，第三次起就是套路。
FRAME_MAX = 2
FRAMES = {
    "不是A，是B": re.compile(r"不是[^。！？\n]{1,20}[，,]\s*是"),
    "越A越B": re.compile(r"越[^。！？\n]{0,8}越"),
}


@dataclass
class Card:
    """一张主题卡。缺哪一项就留空——**不补默认值**，让自检看得见缺口。"""

    title: str
    # 金句：≤16 字，能被单独摘出来的那一句。慢读者靠它一秒抓重点，
    # 也是将来分享卡的核心（docs/55）。缺了不算不合格——先在 advisory 里
    # 记着，等真模型稳定产出之后再决定要不要升级成硬字段。
    takeaway: str = ""
    observe: str = ""
    scenes: list[str] = field(default_factory=list)
    tension: str = ""
    attempt: str = ""
    reflect: list[str] = field(default_factory=list)
    # 「传统：」一行：这张卡的适用条件与还需回盘核对的要素。旧卡没有。
    tradition: str = ""
    anchors: list[str] = field(default_factory=list)
    # 这张卡挂了哪几条原典判据（`判据：bz.tiande、bz.xing.zhizhi` 里的 id）。
    # 它是"结论有没有原典支撑"的唯一凭证：锚点只证明盘面值对，判据才证明判断有出处。
    judgments: list[str] = field(default_factory=list)
    # 「依据：」那一行的**全文**（锚点之外还有字：引文、弃权语、解释句）。
    #
    # 为什么要留全文：`anchors` 只收 `[体系.字段=值]` 命中的那几段，依据行里
    # 其余的字**不落在任何字段上**——而 P5-46 的「引用槽」就在那些字里
    # （抄一句原文 / 写一句弃权语）。不留全文，槽里填了什么就只能从 `raw` 里正则猜，
    # 进程外（采样脚本、报告页）更是完全看不见。
    # 它进 `to_dict()`：卡片事件是"读者看到的那张卡"的唯一出口，槽的内容也在其中。
    basis: str = ""
    # 「盘面：」那一行：一句能看出**这是命理**的推理（术语 + 白话 + 所以）。
    # 卡片正文刻意说人话，代价是读者看不出结论从盘面哪来——像心理测评。
    # 这一行就是补那口气：不超过 40 字，术语必须带白话，且必须来自本卡锚点。
    basis_line: str = ""
    # 「体系：」那一行：这张卡用哪套盘（八字/紫微/星盘/卦/塔罗）。
    # 用户要的是"生辰测算分两部分输出"——前端按这个字段分栏，
    # 没有它就只能一列混排（P5-102）。
    script: str = ""
    # 术语型合同：本卡唯一主命题（judgment_cards 的 id）。
    main_claim: str = ""
    # 统一发表投影（旧卡为空/legacy）。
    publication_status: str = ""
    unsupported: bool = False
    published_anchors: list[str] = field(default_factory=list)
    published_judgments: list[str] = field(default_factory=list)
    # 「判据：无（原因）」那一行的内容：显式弃权，与"整行没写"（`judgment:none`）不同。
    # P5-87 实测：4 张卡 4/4 都没写判据行——模型把"挑不出就不写"理解成了"可以整行省掉"。
    judgment_note: str = ""
    raw: str = ""

    def to_dict(self) -> dict:
        return {"title": self.title, "takeaway": self.takeaway,
                "observe": self.observe, "scenes": self.scenes,
                "tension": self.tension, "attempt": self.attempt,
                "reflect": self.reflect, "tradition": self.tradition,
                "anchors": self.anchors,
                "judgments": self.judgments, "judgment_note": self.judgment_note,
                "basis": self.basis, "basis_line": self.basis_line,
                "script": self.script, "main_claim": self.main_claim,
                "publication_status": self.publication_status,
                "unsupported": self.unsupported,
                "published_anchors": self.published_anchors,
                "published_judgments": self.published_judgments}


# ── 「待核」标记该由什么触发 ────────────────────────────────────────────────
# 界面上的「· 待核」（`ThemeCards.tsx:124`）用的是 `answer._card_event` 给的 `quality`。
# 噪声审计发现：44 张卡里 31 张挂着这个标记（70%），绝大多数是因为"金句比规格长了三个字"。
# 于是"这条结论有没有依据"和"这句话是不是太长"共用一个标记——信任信号被风格意见污染，
# 用户学到的只是"标题旁边一直有个点"，整个标记的可信度一起被吃掉。
#
# 所以把卡片 findings 分成两桶：
#   - **溯源/事实类**（决定「待核」）：锚点能不能解析、引的是不是那个体系、引文对不对得上。
#     这类问题的后果是"读者无法核实这句话"，必须让他知道。
#   - **风格/篇幅类**（不进界面，只进 metrics）：长了、少了、句式重复、术语没解释。
#     这类问题的后果是"可以写得更好"，不该占用信任标记。
# 判据本身一条没删——只是出口分开了。
TRUST_KIND_PREFIXES = ("anchor", "quote")
TRUST_KINDS = frozenset({"card:no_anchor", "card:missing_basis",
                         "card:missing_tradition", "insight:jargon",
                         # P5-56：**编造的判据 id**。这条此前落在 `style`（读者完全看不到），
                         # 而它自己的 reason 写着"这是编造出处，读者按它会查不到东西"——
                         # 那正是「待核」这两个字的定义。同类判据的口径已经定过：
                         # `quote:truncated` 进 `quality`，理由一字不差（"这半句按原样
                         # 在原文里查不到"）；`anchor:namespace_absent` 进 `quality`
                         # （"引了本会话没排的体系"）。所以按**读者能不能按它核到东西**
                         # 分桶，这条与它们同级，不是风格意见。
                         # 边界：只升这一条。`judgment:none`（模型还没学会写 `判据：` 行）
                         # 仍是 style——一上来就 3/3 张卡挂「待核」是 P5-32 清掉的噪声。
                         # 频率证据：p553 六份真样本里 `judgment:unknown_id` 0 条，
                         # `judgment:none` 2 条（c1/c2）——升的是低频那条。
                         "judgment:unknown_id",
                         # P5-54：读者真会看见内部字段名/条目 id/实现说明。
                         # 它的后果与「看不懂/核不到」同类，所以进 quality（点亮「· 待核」），
                         # 而不是 style（只进 metrics）。`quality:` 前缀不在
                         # `TRUST_KIND_PREFIXES` 里，所以必须在这里显式列出来。
                         "quality:internal_language"})
# 前缀落在信任桶里、语义却不在的一类：`quote:not_verbatim`。
#
# 「本会话给过原文，正文里一句原话都没照抄」是**生产侧**的度量（送出去的 vs 回抄的），
# 不是「读者无法核实」：卡片的依据折叠里仍然是可核的锚点、判据 id 也照旧展开，
# 读者没有任何东西核不到。所以它进 `style`（只进 metrics），不该点亮「· 待核」。
# `quote` 这个前缀留给**引文与原文对不上**——那才是读者拿着去查会查不到的
# （`tests/test_card_quality_split.py:48-50` 钉着 `quote:mismatch` 必须算信任类）。
#
# `quote:truncated`（P5-45）**不在**这个例外里，反而正是这个例外的反面：
# 截断的那一截（「元亨。利牝马」）按原样在原文里**查不到**，读者核的时候对不上；
# 而 `quote:not_verbatim` 的正文根本没挂引号，读者没有"对不上"的东西。两条判据
# 语义相反，所以出口也相反：一个进 `style`，一个进 `quality`。
#
# `quote:slot_missing`（P5-46）与 `quote:not_verbatim` 同一桶，理由同样不是"读者核不到"：
# 它量的是**写手躲没躲**（依据行里既没原话也没弃权语）。读者手上的东西一个字没少
# ——锚点照旧可核、正文照旧可读；不见的那一格是"我凭什么这么判"的自述。
# 把它点成「· 待核」会让每张没引原文的卡再挂一个点（实测那一批是 16/16），
# 与 P5-32 修掉的那个问题（70% 的卡挂着点）一模一样。
#
# `quote:overweight`（P5-49）同理进 `style`：它量的是**正文里原文占了多少字**
# （可读性），不是"读者核不到"——正文里贴的全是逐字原文，读者拿去对原文一句不差，
# 核得比谁都准。反过来，把它点成「· 待核」会让"引得很足"的卡挂点，与判据
# 想说的那句话正好相反。
#
# `quote:padding`（P5-50）进 `style`，而且理由最不像"读者核不到"：引文是**逐字**的
# （`quote_padding` 的闸门 1 就要求 `_quote_hit` 为真），读者拿去原文一句不差地查得到
# ——它的问题恰恰是"查到了也没用"（「元亨利贞」在原文里当然有）。这与
# `quote:truncated` 正好相反：那里读者**查不到**，所以那条才进 `quality`。
# 判成 quality 会让"引了一句原文但内容很少"点亮「· 待核」，而读者核得到的东西
# 不是信任问题——那是引用质量的账。
#
# `quote:card_slot_missing`（P5-52）与 `quote:slot_missing` 同一桶、同一条理由：
# 它量的是"某一张牌躲没躲"，不是"读者核不到"——那段依据里其它牌的原文都在，
# 锚点也照旧可核。
STYLE_KINDS = frozenset({"quote:not_verbatim", "quote:slot_missing",
                         "quote:overweight", "quote:padding",
                         "quote:card_slot_missing",
                         # P5-86：外文原句贴进中文正文。读者侧已经换掉了（不再看到英文），
                         # 所以它不是"核不到"，是写法问题——进 style，不进「· 待核」。
                         "quote:foreign",
                         # P5-95：套话（可核性为零的形容词/收尾句）。同样是写法问题。
                         "style:boilerplate",
                         # P5-99：盘面行里一个括号解释了好几个术语——读者仍然不知道每个词指什么。
                         "style:thin_gloss",
                         # P5-103：金句用了"你不是…是…"这类软句式（用户实测点名）。
                         "style:soft_frame",
                         # P5-103：场景写的是内心戏，不是可观察的行为。
                         "style:inner_monologue",
                         # P5-104：观察（白话版）里出现了术语——它把盘面又说了一遍。
                         "style:term_in_plain",
                         # P5-105：标题/观察用"别人…你…"比较句。
                         "style:comparison_frame",
                         # P5-105：场景里编了对白（引号）。
                         "style:invented_dialogue",
                         # P5-107：标题/描述里出现"你"（主语应是盘面或行为）。
                         "style:subject_you"})


def is_trust_finding(finding: dict) -> bool:
    """这条 finding 是不是"读者无法核实"级别的问题（决定卡片是否标「待核」）。

    口径按 kind 前缀判，不按 severity：`card:no_anchor` 是 fatal，
    但它和 `anchor:path_not_found` 这类 advisory 属于同一桶——都是信任问题。
    `insight:jargon` 例外地算信任类：术语没解释等于读者看不懂，
    而"看不懂"和"没依据"对读者的后果相同。
    `STYLE_KINDS` 是反方向的例外：语义属风格、kind 前缀却落在信任桶里（见上）。
    """
    kind = str(finding.get("kind") or "")
    if kind in STYLE_KINDS:
        return False
    if kind in TRUST_KINDS:
        return True
    return any(kind.startswith(prefix) for prefix in TRUST_KIND_PREFIXES)


@dataclass
class CardsDoc:
    insight: str = ""
    # 生成本文档的合同 id（旧存档为空，按 legacy 处理）。
    contract: str = ""
    cards: list[Card] = field(default_factory=list)
    boundary: list[str] = field(default_factory=list)
    # 卡片计划：[(卡名, 场景条数), …]。空表示模型没给计划（不报，见 `plan_findings`）。
    plan: list[tuple[str, int]] = field(default_factory=list)
    # 计划里声明的方向（`方向：事业工作`）。空表示没声明——不报，见 `plan_findings`。
    plan_direction: str = ""

    def to_dict(self) -> dict:
        return {"insight": self.insight,
                "contract": self.contract,
                "cards": [card.to_dict() for card in self.cards],
                "boundary": self.boundary,
                "plan": [{"title": title, "scenes": count} for title, count in self.plan],
                "plan_direction": self.plan_direction}


def _split_sections(text: str) -> dict[str, str]:
    """按 `<<<洞察>>>` / `<<<主题>>>` / `<<<边界>>>` 切段。缺的段留空。"""
    sections: dict[str, str] = {}
    matches = list(MARKER_RE.finditer(text or ""))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group("name")] = text[start:end]
    return sections


def marker_deviations(text: str) -> list[dict]:
    """卡片标记的尖括号数不是三个 → 每条一条 `form:marker_two_angle`。

    卡片路径的标记解析**一直是容忍的**（`MARKER_RE` 的 `{2,4}`），问题不在容忍：
    问题在容忍之后什么都不说。三段路径上的同一个偏差会让整段建议丢掉
    （`segments.py` 的模块说明，样本 z3_双子）；卡片路径轻一些——段还是切开了，
    只是读者看到的分节与契约不符。两处判据同一条，措辞共用
    `segments.marker_deviation`，免得同一种偏差两个说法。

    advisory：这份解读可读，作废它是过度惩罚（`marker_deviation` 里有完整理由）。
    """
    from engine.orchestrator.segments import ANGLE_OK, marker_deviation

    findings: list[dict] = []
    for hit in MARKER_RE.finditer(text or ""):
        opened, closed = len(hit.group("open")), len(hit.group("close"))
        if (opened, closed) != (ANGLE_OK, ANGLE_OK):
            findings.append(marker_deviation(hit.group("name"), hit.group(0).strip(),
                                             opened, closed))
    return findings


# 判据 id 形如 `bz.tiande` / `zw.futan`：前缀两字母 + 点 + 标识符。
# 只认这个形状，避免把「紫微斗数」「三命通会」这类词当 id 收进来。
# 判据 id 的形态：`<体系>.<词>[.<词>…]`。体系前缀是 `bz` / `zw` / `zd` / `astro` 这类小写串。
# P5-81 之前这里写死 `[a-z]{2,4}`，而新板块的前缀是 `astro`（5 个字母）——正则从第二个字母
# 开始匹配，于是 `判据：astro.venus.saturn.square` 被读成 `stro.venus.saturn.square`，
# 解析出来的 id 一条都对不上，卡片上出现一条空白的「unknown」判据（真样本实测）。
# 上限放到 8：够长到能容纳后续板块，又不至于把正文里的英文句子当 id 吞掉。
JUDGMENT_ID_RE = re.compile(r"[a-z]{2,8}\.[a-z0-9_]+(?:\.[a-z0-9_]+)*")


def _base_term(text: str) -> str:
    """去掉化禄/化权/化科/化忌这类修饰，只留主术语。

    洞察写「夫妻宫太阳」、卡片写「夫妻宫太阳化禄」时，字面不等但说的是同一颗星；
    直接按字符串比较会漏掉这种重复。
    """
    return re.sub(r"化[禄權权科忌]", "", text or "").strip()


def repeated_card_terms(verdict: str, titles: list[str]) -> list[str]:
    """洞察句里提到了哪些卡的术语（空列表 = 没有重复）。

    与 `_align_titles_with_insight` 同一套判据（去化禄等修饰、按术语词集合比），
    但方向相反：那边改卡片标题，这边只负责"发现重复"，供第二遍洞察重写用。
    """
    if not verdict:
        return []
    verdict_tokens = {term for term in TERM_RE.findall(_canon_house(verdict))}
    base_verdict = _base_term(re.split(r"[：:]", _canon_house(verdict), maxsplit=1)[0])
    hits: list[str] = []
    for title in titles or []:
        head = re.split(r"[：:]", _canon_house(title or ""), maxsplit=1)[0].strip()
        if not head:
            continue
        head_tokens = {term for term in TERM_RE.findall(head)}
        overlap = head_tokens & verdict_tokens
        base_head = _base_term(head)
        same = len(overlap) >= 2 or (
            base_head and (base_head in base_verdict or base_verdict in base_head))
        if same and head not in hits:
            hits.append(head)
    return hits


def _align_titles_with_insight(doc: CardsDoc) -> None:
    """标题术语与洞察重复时，改用副行（金句）当标题（P5-114，用户选后处理）。

    为什么在解析层做、而不是再改提示词：洞察先写、卡片后写，模型写卡片时
    已经"忘了"洞察用过哪个术语——实测加了规则也只做到断语不同、术语照旧。
    这里用确定性规则收尾：术语相同就以金句为标题，金句没有就保持原样（不硬改）。
    """
    if "：" not in doc.insight and ":" not in doc.insight:
        return
    # 洞察可能是两段并列（"夫妻宫太阳：…；日支七杀：…"）：按分号拆开，每段都参与比较。
    clauses = [part for part in re.split(r"[；;]", doc.insight) if part.strip()]
    terms = [re.split(r"[：:]", part, maxsplit=1)[0].strip() for part in clauses]
    terms = [term for term in terms if term]
    if not terms:
        return
    for card in doc.cards:
        head = re.split(r"[：:]", card.title or "", maxsplit=1)[0].strip()
        # 词序不同但说的是同一颗星（"太阳化禄坐夫妻宫" vs "夫妻宫太阳化禄"）：
        # 按术语词集合比，不按字面比。重合 ≥2 个词才算同一件事。
        head_tokens = {term for term in TERM_RE.findall(head)}
        same = any(len(head_tokens & set(TERM_RE.findall(term))) >= 2 for term in terms)
        if not same:
            # 术语是另一个的子串（洞察写「太阳」、卡片写「夫妻宫太阳化禄」）也算同一件事。
            for term in terms:
                base_head, base_term = _base_term(head), _base_term(term)
                if base_term and (base_term in base_head or base_head in base_term):
                    same = True
                    break
        if not same and not any(_base_term(head) == _base_term(term) for term in terms):
            continue
        candidate = (card.takeaway or "").strip()
        if not candidate:
            # 没有副行就退一步：把标题里的术语切掉，只留断语部分。
            # 宁可这张卡暂时没有术语前缀（盘面行里还有），也不让它和洞察说同一句。
            candidate = re.split(r"[：:]", card.title or "", maxsplit=1)[-1].strip()
        if not candidate:
            continue
        # 副行也常以同一个术语开头（"夫妻宫太阳化禄：肯摆到明处…"）：那就把术语切掉，
        # 只留后半句当标题——盘面行里已经有一次术语，标题不必再来一遍。
        if any(candidate.startswith(term) for term in terms):
            candidate = candidate[len(term):].lstrip("：: ").strip()
        # 切完只剩"化禄：…"这种残片时不改：标题留原样，宁可重复也不给读者一个半截词。
        if not candidate or len(candidate) < 4 or candidate.startswith(("化禄", "化权", "化科", "化忌")):
            continue
        card.title = candidate
        card.takeaway = ""


def _parse_card(block: str) -> Card:
    """一张卡的正文 → Card。`场景:` 下面的短横线行归到 scenes。"""
    lines = block.split("\n")
    title = ""
    for line in lines:
        hit = CARD_HEAD_RE.match(line)
        if hit:
            title = hit.group("title").strip()
            break

    card = Card(title=title, raw=block.strip())
    current: str | None = None
    for line in lines:
        if CARD_HEAD_RE.match(line):
            continue
        field_hit = FIELD_RE.match(line)
        if field_hit:
            key, value = field_hit.group("key"), field_hit.group("value").strip()
            current = key
            if key == "金句":
                card.takeaway = value
            elif key == "体系":
                # 这张卡用哪套盘：八字/紫微/星盘/卦/塔罗。前端按它分栏。
                card.script = value.strip()
            elif key == "主命题":
                card.main_claim = value.strip()
            elif key == "盘面":
                # 一句推理：术语 + 白话 + 所以。见 `Card.basis_line`。
                card.basis_line = value
            elif key == "观察":
                card.observe = value
            elif key == "张力":
                card.tension = value
            elif key == "尝试":
                card.attempt = value
            elif key == "依据":
                # 依据行的全文（见 `Card.basis`）：多条时按出现顺序接起来。
                card.basis = f"{card.basis} {value}".strip() if card.basis else value
                card.anchors.extend(match.group(0) for match in ANCHOR_RE.finditer(value))
            elif key == "判据":
                ids = JUDGMENT_ID_RE.findall(value)
                card.judgments.extend(ids)
                if not ids and value.strip():
                    # 「判据：无（…）」是**显式弃权**，不是漏写：P5-87 起要求每张卡
                    # 都必须写这一行，一条都挑不出时写「无」并给理由。
                    # 它与 `judgment:none`（整行没写）是两件事，别混。
                    card.judgment_note = value.strip()
            elif key == "场景" and value:
                card.scenes.append(value)
            elif key == "反思" and value:
                card.reflect.append(value)
            elif key == "传统":
                card.tradition = value
            continue
        bullet = BULLET_RE.match(line)
        if bullet and current in ("场景", "反思"):
            text = bullet.group("text").strip()
            if text:
                (card.scenes if current == "场景" else card.reflect).append(text)
    if card.main_claim and card.main_claim not in card.judgments:
        card.judgments.append(card.main_claim)
    return card


def parse_cards(text: str) -> CardsDoc:
    """整份输出 → CardsDoc。不做修补：缺字段就是缺，交给 `check_cards` 说。"""
    sections = _split_sections(text)
    doc = CardsDoc()
    # 流式时标记可能只到一半（`<<<主题`），它既不成行也不算正文：
    # 不切掉的话，洞察句后面会拖一串尖括号（实测）。
    doc.insight = re.sub(r"\s*<{1,4}[^\n]*$", "",
                         (sections.get(MARK_INSIGHT) or "").strip()).strip()

    themes = sections.get(MARK_THEMES) or ""
    blocks: list[str] = []
    current: list[str] = []
    for line in themes.split("\n"):
        if CARD_HEAD_RE.match(line):
            if current:
                blocks.append("\n".join(current))
            current = [line]
        elif current:
            current.append(line)
    if current:
        blocks.append("\n".join(current))
    doc.cards = [_parse_card(block) for block in blocks if block.strip()]
    # 去重（P5-113）：模型偶尔把同一张卡写两遍（真样本：01 与 02 逐字相同）。
    # 同一份里标题与正文都相同的卡只留第一张；标题相同但内容不同的仍保留——
    # 那可能是同一主题的两个方面，不该被吞掉。
    deduped: list[Card] = []
    seen: set[tuple[str, str]] = set()
    for card in doc.cards:
        key = (card.title.strip(), card.observe.strip())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(card)
    doc.cards = deduped
    _align_titles_with_insight(doc)
    doc.plan = parse_plan(text)
    doc.plan_direction = parse_plan_direction(text)

    boundary_text = sections.get(MARK_BOUNDARY) or ""
    for line in boundary_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        bullet = BULLET_RE.match(stripped)
        doc.boundary.append((bullet.group("text") if bullet else stripped).strip())
    return doc


# ---------------------------------------------------------------- 自检


def _anchor_problems(card: Card, charts: dict) -> list[dict]:
    from engine.reading.verify import KIND_BY_PREFIX, anchor_view, check_anchors

    # 前缀→模块名**只从 verify 取**。这里原先自己抄了一份四前缀字典（八字/紫微/星盘/占星），
    # 于是「卦」的锚点全部走到下面的 `chart is None → continue`：卡片要求必须有锚点，
    # 却从不核对锚点值——模型写 `[卦.本卦=火水未济]` 也能进报告，信任链在卦这一格是断的。
    problems: list[dict] = []
    for anchor in card.anchors:
        prefix = ANCHOR_RE.match(anchor)
        kind = KIND_BY_PREFIX.get(prefix.group("prefix")) if prefix else None
        chart = charts.get(kind) if kind else None
        if chart is None:
            # 体系不在场。段级路径在这里由 `verify.missing_namespaces` 报
            # `namespace_absent`（segment_check.py:308-315），卡片路径此前是静默放过：
            # 卦会话里写 `[八字.日主=甲]`，值可能对，但它引用的那张盘本会话根本没排
            # （docs/34 §2.3）。而卡片偏偏"必须有锚点"——强制写、却不核对引用指向哪张盘，
            # 正是这一格最该补的地方。
            problems.extend(_absent_namespace(anchor, charts, card))
            continue
        for finding in check_anchors(anchor, anchor_view(kind, chart)):
            # `check_anchors` 返回的是 `{anchor, reason, detail, suggest}`——**没有 `kind`**。
            # 这里原先却按 `finding.get("kind","").startswith("anchor")` 过滤，
            # 于是每条结果都被丢掉：卡片要求"必须有锚点"，而锚点从来没被核对过
            # （八个板块全都如此，不只是卦）。现在按本仓段级校验的同一形状重写：
            # `kind="anchor"` + `code=<reason>`，`value_mismatch` 与 `path_not_found` 分开可判。
            problems.append({
                "kind": "anchor",
                "code": finding.get("reason"),
                "reason": f"锚点校验失败：{finding.get('reason')}",
                "detail": finding.get("detail") or anchor,
                "anchor": anchor,
                # 严重性按"值错"与"字段名错"分开，与段级校验同一条口径
                # （`segment_check.py` 的注释：`path_not_found` 不该判死整段）。
                # 值错 = 对盘面断言了一个不存在的事实，卡片进 `blocked` 标待核；
                # 字段名错 = 写法问题，进 `quality` 即可。
                "severity": "fatal" if finding.get("reason") == "value_mismatch"
                            else "advisory",
                "card": card.title,
            })
    return problems


def _absent_namespace(anchor: str, charts: dict, card: Card) -> list[dict]:
    """锚点引用了本会话没排的体系 → `kind="anchor"` / `code="namespace_absent"`。

    形状与段级校验一字不差（`segment_check.py:309-315`），共用同一个真源函数
    `verify.missing_namespaces`，连 `detail` 的措辞（缺的是哪套数据 + 能改用哪个）都是
    同一份 `namespace_hint`——两处各写一段"本会话没有这套数据"，迟早会漂移。

    严重性 **advisory**，三条可复核的理由：
    1. 同一个 code 在两条路径必须同判。报告路径的白名单 `answer._is_fatal` 明确把
       `namespace_absent` 与 `path_not_found` 放在同一档（answer.py:227-229）：
       "值往往是对的（处女确实是处女），只是引错了数据源"，该做的是改写，不是判死。
    2. 卡片路径已经把 `path_not_found`（字段名写错）判成 advisory（见上面那段注释）。
       若把"体系不存在"升成 fatal，同一类"引用写法不对"会出现两个判法：
       字段名写错只记质量、整个体系写错就标待核。
    3. 卡片路径里 fatal 的语义是"对盘面断言了一个不存在的事实"（`value_mismatch`）
       或"根本没有锚点、信任链断"（`card:no_anchor`）。跨体系引用两者都不是：它没有
       与盘面矛盾，只是无法核对——所以进卡片的 `quality` 列表，不进 `blocked`（待核）。
    反方（记下来，供复核时推翻）：`card:no_anchor` 判 fatal 的理由是"依据折叠会是空的"，
    而一条 `namespace_absent` 同样会让依据折叠里出现一条核不到的引用，按信任链口径
    它们本该同级。本轮按"同一 code 两条路径同判"取 advisory；若台账要它进 `blocked`，
    改这一个字段即可，代价是与 `answer._is_fatal` 对同一 finding 不同判。
    """
    from engine.reading.verify import missing_namespaces

    # `charts` 为空 = 调用方没给盘面上下文（无盘自检 / 离线脚本），不是"模型引用了不存在的
    # 体系"：判据"本会话排了哪几张盘"在这种调用里没有定义，逐条报出来全是误报。
    # 真实入口不会走到这里——chart / 星座 / 塔罗 / 卦 / 合盘每条路径都必然带盘
    # （oneshot.py:159-170）。段级路径没有这个分支，因为它的调用方在 chart 模式恒有盘。
    if not charts:
        return []
    return [
        {
            "kind": "anchor",
            "code": "namespace_absent",
            "reason": f"锚点引用了本会话没有的体系：{item['anchor']}",
            "detail": item["detail"],
            "anchor": item["anchor"],
            "severity": "advisory",
            "card": card.title,
        }
        for item in missing_namespaces(anchor, charts)
    ]


# 读者真正会读到的正文字段。术语白话只在这些字段上要求：
# **不含「依据」**——那是机器语法（锚点），`verify.fact_check` 扫之前也先把锚点剔掉，
# 否则 `[八字.日主.强弱=身弱]` 会被算成"术语没翻译"（verify.py:1406-1412）。
PROSE_FIELDS = ("observe", "scenes", "tension", "attempt", "reflect")

# 术语扫描用哪个体系的 kind：`lexicon.scan(text, kind)` 里的 kind 只影响"同名不同体系"的
# 词条（`太阳`/`火星`/`文昌`：紫微星曜要翻译、占星行星是日常词，见
# `lexicon._SYSTEM_BOUND_TERMS`）。取值口径不自己编：这里写的就是 charts 的模块名，
# 也就是 `verify.KIND_BY_PREFIX` 的值域、`lexicon._KIND_ALIAS` 认得的那套。
# 一次会话只用一个 kind——报告路径就是这么做的（`fact_check` 的 kind 是会话级参数，
# 三盘合参取 bazi，见 `oneshot._description` 里的 `{"tarot","zodiac","gua"}.get(mode,"bazi")`）。
# 卡片路径拿不到 `ctx["kind"]`，所以按下面这个顺序取第一个"在场"的体系：chart 模式恒有
# bazi/ziwei/astro 三张盘（`oneshot.CHART_KINDS`），首位取到 bazi，与报告路径同一个 kind；
# 星座/塔罗/卦/合盘每次只有一张盘，取到的就是它自己。
_SCAN_KINDS = ("bazi", "ziwei", "astro", "zodiac", "tarot", "gua", "synastry")

# 单字术语不报：五行（木火土金水）在中文里到处都是——「救火」「金属」「土气」，
# 按字匹配等于每一条生活场景都判成黑话。口径与 `lexicon` 收词时同源：`_DIGNITY` 与
# `_GUA` 的注释都写着"只收两字以上的词形，单字匹配会把每一句都判成黑话"。
_JARGON_MIN_LEN = 2


def _prose_text(card: Card) -> str:
    """把读者会读的字段拼成一段（列表字段逐条展开）。

    为什么要拼成一段而不是逐字段扫：`lexicon._explained` 判的是"术语**前后** `WINDOW` 字
    内有没有白话"，逐字段扫会把跨字段的那半句白话切掉，凭空多出一堆"没翻译"。
    """
    parts: list[str] = []
    for name in PROSE_FIELDS:
        value = getattr(card, name)
        parts.extend(value if isinstance(value, list) else [value])
    return "\n".join(part for part in parts if part)


def _reader_prose(card: Card) -> str:
    """读者读到的**散文正文**：金句 + `_prose_text`（= `_card_text` 去掉 `raw`）。

    为什么要单独一个函数（P5-49）：`_card_text` 把 `raw` 也算进来，而 `raw` 里装的
    正是「依据：」行（引文槽）与锚点——判"引文占了正文多少字"时，把依据行算进分母
    等于让写手**引得越多、占比越低**，判据当场反号。
    所以正文 = `_card_text` 的三段里去掉 `raw` 那一段，剩 `takeaway` + `_prose_text`。
    这不是新造一套字段口径：两个函数读的是同一份 `PROSE_FIELDS`，
    `_card_text(card) == "\\n".join(raw, _reader_prose(card))` 由
    `tests/test_quote_overweight.py` 钉住（改一处漏一处会立刻红）。

    金句（`takeaway`）算进来：它是最容易被整句换成原文的一格（"直接贴上判词"），
    而它不在 `PROSE_FIELDS` 里只是因为术语扫描不扫它（金句本来就该是白话短句）。
    """
    return "\n".join(part for part in (card.takeaway, _prose_text(card)) if part)


def _scan_kind(charts: dict) -> str | None:
    for kind in _SCAN_KINDS:
        if kind in (charts or {}):
            return kind
    # 没有盘（无盘自检）时不限定体系：那正是"审计全表"的用法（`lexicon._kinds_of`）。
    return None


def _internal_language_problems(card: Card) -> list[dict]:
    """这张卡的读者可见文字里有没有内部判定语言与条目 id（P5-54）。

    扫的是 `_card_text`（raw + 金句 + 正文），不是 `_prose_text`：P5-53 的
    c1 样本把「判据卡里的禄神一条 verdict 为「无对应」」写在**依据行**里，
    而依据行落在 `raw` 上，不在 `PROSE_FIELDS` 里。读者看得到那一行，
    判据就必须扫到那一行。

    判据本体只有一份：`segment_check.internal_language_findings`（三段式同源），
    这里只负责把它挂到卡片上并补卡名。
    """
    from engine.orchestrator.segment_check import internal_language_findings

    findings = internal_language_findings(_card_text(card))
    for finding in findings:
        finding["card"] = card.title
        finding["reason"] = f"「{card.title}」{finding['reason']}"
    return findings


def _doc_internal_language_problems(doc: CardsDoc) -> list[dict]:
    """整份解读 → **至多一条**内部语言 finding（P5-55）。

    改前（P5-54）：判据只在 `check_card` 里、按卡跑。3 张卡各漏一句内部话，
    产线上就是 3 条同样的「· 待核」，而整篇出口（`check_cards(per_card=False)`）
    一条都不报——判据在自己人的单测里看得见，在整篇这一半看不见。用户不会
    觉得"这里有 3 个问题"，只会觉得这个标记一直是亮的。

    改后：整篇只报一条，`detail` 把去重后的命中词/id 全列出来。判据本体仍是
    `segment_check.internal_language_doc_findings`（与三段式同一个函数）。

    扫的文本 = 洞察 + 每张卡的 `_card_text` + 边界。`_card_text` 必须算进来：
    c1 那句「判据卡里的禄神一条 verdict 为「无对应」」在**依据行**（`raw`）里，
    只扫 `_prose_text` 会漏（P5-54 已经踩过这一格）。
    """
    from engine.orchestrator.segment_check import internal_language_doc_findings

    parts = [doc.insight]
    parts.extend(_card_text(card) for card in doc.cards)
    parts.extend(str(item) for item in (doc.boundary or ()))
    body = "\n".join(part for part in parts if str(part).strip())
    return internal_language_doc_findings(body)


def _jargon_problems(card: Card, charts: dict) -> list[dict]:
    """卡片正文里的黑话有没有紧跟一句白话（`lexicon.scan` 的 `untranslated`）。

    卡片路径此前只有洞察句那一层自己写的词表（`insight:jargon`，见 `check_cards`），
    正文从来没跑过术语表：卦的卡片里写「用生体」「本卦」而不给一句白话，自检完全看不出来——
    而 `lexicon` 里 `group="卦"` 的 12 条词条正是为这件事加的（P5-17）。
    一张卡只扫一遍（扫拼好的那一段），`scan` 自身按术语去重，同一条 finding 不会报两次。
    """
    from engine.reading.lexicon import scan
    # 要的是 `verify.ANCHOR_RE`（带前缀白名单的那条），不是本文件的 `ANCHOR_RE`
    # （它只按"方括号里有等号"切，`[随便.什么=值]` 也算）。别名刻上 `VERIFY_`：
    # 同名变量遮蔽正是"两套口径"最容易出的事故。
    from engine.reading.verify import ANCHOR_RE as VERIFY_ANCHOR_RE

    # 锚点是机器语法、不是给人读的散文，先剔掉再扫（与 `fact_check` 同一条处理）。
    body = VERIFY_ANCHOR_RE.sub("", _prose_text(card))
    if not body.strip():
        return []
    findings: list[dict] = []
    for hit in scan(body, _scan_kind(charts))["untranslated"]:
        if len(hit["term"]) < _JARGON_MIN_LEN:
            continue
        findings.append({
            "kind": "card:jargon",
            "code": "untranslated",
            "term": hit["term"],
            # `reason` 直接接 `scan` 那句（它自带白话答案），界面上可以照着改。
            "reason": f"「{card.title}」正文有没翻成白话的术语：{hit['reason']}",
            "detail": hit["snippet"],
            # advisory：术语没翻成白话是**风格级**，不是编造。`lexicon.py` 开头的三类词
            # 边界写得很直白——只有 FORBIDDEN 才算事实错误、要重写；GLOSSARY 只记一条质量
            # 提示，"把风格问题混进事实校验会让重写循环永远退不出来"（lexicon.py:11-13）。
            # 报告路径同样只在 `fact_check` 里把 `untranslated` 收进 `jargon`、
            # 不影响 `ok`（verify.py:1408-1433）。
            # 出口是 `style`（只进 metrics、不点亮「· 待核」），**不是** `quality`：
            # P5-56 盘查时这句注释曾写成"对应 quality"，而 `cards.is_trust_finding`
            # 对 `card:jargon` 判的是 False——注释与实现相反。按实现收口：
            # `card:jargon` 一次命中 1–3 张卡（6 份真样本里 4 份命中），
            # 升进 `quality` 就是把 P5-32 清掉的「70% 的卡挂着点」再种回来。
            # 同族对照：`insight:jargon` 是 `TRUST_KINDS`——它挂在洞察句上（整份只有
            # 一句，读者第一眼就看它），逐卡正文的黑话是"可以写得更好"，不是"核不到"。
            "severity": "advisory",
            "card": card.title,
        })
    return findings


def _judgment_problems(card: Card, charts: dict,
                       allowed_ids: set[str] | None = None) -> list[dict]:
    """卡片声明的判据 id 是否真实存在，以及"有锚点却一条判据都没挂"。

    **为什么必须在卡片这一格查**：锚点校验只能证明"盘面这个值存在"，
    证明不了"这个判断有原典根据"。读者看到的「依据」按钮点开是盘面路径，
    不是原典——想核"凭什么这么判"就到此为止。判据 id 是补这一格的凭证。

    两条都是 advisory：`judgment:none` 在模型还没学会写 `判据：` 之前必然满屏，
    升成 fatal 等于让所有解读都发不出去。先量，再决定要不要收紧。

    **两条的出口桶不同（P5-56）**：severity 是"要不要作废/重写"，桶是"读者要不要看见"，
    两件事。`judgment:unknown_id` 进 `quality`（`cards.TRUST_KINDS`）——它说的是
    "你引的这条原典不在本会话里，读者按它查不到东西"，与 `quote:truncated`、
    `anchor:namespace_absent` 同级；`judgment:none` 仍是 `style`——它说的是
    "这张卡少写一行凭证"，读者核得到的锚点一个没少，而它会一次命中 3/3 张卡。
    """
    from engine.reading.judgment_cards import index_of

    # 校验以**实际送达清单**为准；旧调用没给清单时才退回全集。
    known = ({ident: None for ident in allowed_ids}
             if allowed_ids is not None else index_of(charts))
    if not card.judgments:
        # 显式弃权（`判据：无（原因）`）不是缺口：模型说了"这张卡没有对得上的条目"，
        # 与"整行没写"（下面这条 judgment:none）是两件事，不能混成一个指标。
        if card.judgment_note:
            return []
        # 只有"我们真的给过判据"时，没挂才算问题。会话里没有判据（占星盘 0 条、
        # 调用方没传 charts）却强求「判据：」这一行，等于逐条误报——
        # 与 `_absent_namespace` 里"charts 为空就别报"是同一条边界。
        if card.anchors and known:
            return [{"kind": JUDGMENT_NONE_KIND, "severity": "advisory", "card": card.title,
                     "reason": "这张卡只有盘面依据、没有原典判据：结论能核到"
                               "「盘面值对不对」，核不到「凭什么这么判」"}]
        return []

    findings: list[dict] = []
    for ident in card.judgments:
        if ident not in known:
            findings.append({"kind": "judgment:unknown_id", "severity": "advisory",
                             "card": card.title,
                             "reason": f"判据 `{ident}` 不在本会话提供的判据里："
                                       "这是编造出处，读者按它会查不到东西"})
    return findings


# ── 引文有没有真的引出来（`quote:not_verbatim`）──────────────────────────────
# 两批实测是同一个形状：**材料送达了，模型仍然改写**。
#   - P5-34 A/B（3 盘 × 2 组真模型，`_tools/_scratch/ab_judgment.json`）：带判据
#     材料的一组 `判据：` 行 100% 会写（3.67/3.67 张卡、5.0 个 id），而
#     `quotes_verbatim` 两侧都是 **0.0**——判据写得很齐，原话一句没抄。
#   - P5-36（1 份真跑，输出样本未入仓）：`GUA_KEYS` 补上 `texts` 后 payload 确实带上了卦辞爻辞
#     （`_tools/_scratch/na3_payload.py` 输出 `gua_texts_sent_to_writer=true`），
#     而否卦样本里「否之匪人，不利君子贞，大往小来。」与「上九，倾否，先否后喜。」
#     两个字符串一次都没出现，只出现了「爻辞」这个词。
# 缺的不是材料，是"说到做到"的检查。这一节就是那个检查。
#
# 比对那一半（归一化 / 阈值 / 一个体系只报一条的聚合）不在本文件：
# `engine/reading/quote_match.py`。三段式路径也要跑同一条判据，实现只能有一份。
# 本文件只留卡片路径特有的一半：这张卡的正文是哪几个字段（`_card_text`）、
# 这张卡挂了哪个体系的锚点（`_anchored_kinds`）、给了原文的体系是哪几个
# （`_quote_sources` / `_tarot_quotes`）。

QUOTE_KIND = "quote:not_verbatim"
# 「引了原文的前半句、把尾巴掐掉了」（P5-45）。与 `QUOTE_KIND` 同一族、同一份比对
# （`quote_match.quote_truncation`），但结论与出口都相反：
#   - `quote:not_verbatim`：一句原话都没抄 → 读者没有"对不上"的东西 → `style`；
#   - `quote:truncated`：抄了半句、当成原话 → 读者拿去查**查不到** → `quality`。
# 两条判据**互斥**：截断的前提是"引到了"（`quote_truncation` 闸门 1），所以同一段
# 正文不会同时命中。
QUOTE_TRUNCATED_KIND = "quote:truncated"
# 「依据」这一行填了没有（P5-46）。与前两条同族（同一份原文来源、同一套归一化），
# 但量的是**写手躲没躲**：依据行里既没有逐字原文、也没有"弃权语＋理由"。
# 出口进 `style`（`STYLE_KINDS`），advisory，**不触发重写**——理由见那个常数的注释。
QUOTE_SLOT_KIND = "quote:slot_missing"
# 正文里逐字原文占了多少字（P5-49）。前三条判**有没有**，这条判**多了没有**：
# P5-47 的样本里塔罗依据段把整句韦特英文贴进来，中文解读被切成"中文一句＋英文一段"。
# 出口进 `style`（`STYLE_KINDS`），advisory、**绝不触发重写**——P5-38 的血账：
# 引用类度量触发重写，重写会把英文原句塞进中文正文，我们自己踩过。
QUOTE_OVERWEIGHT_KIND = "quote:overweight"
# 「依据」这一格引的原文**值不值钱**（P5-50）。前四条：有没有引 / 引全没有 / 槽躲没躲 /
# 贴太多。这一条问的是另一件事——引了，但引的那一截没有内容可承载：
# 太短（`too_short`）、只有吉凶断语（`judgment_only`）、被两张以上卡反复拿来当依据
# （`reused`，契约点名"同一条原文在同一份输出里只许用一次"）。
# 出口进 `style`（`STYLE_KINDS`），advisory、**绝不触发重写**——理由与另外三条引用类
# 判据一字不差（P5-38 血账），另外还有一条本判据特有的：修法是"换一句有内容的来引"，
# 而整段重写不知道要引哪一句，实测里它只会把同一段再写一遍，或者写得更短。
QUOTE_PADDING_KIND = "quote:padding"
# 塔罗**逐张牌**的依据槽（P5-52）。`quote:slot_missing` 是**整段**依据的槽：
# 一段里引了任意一张牌的原文就整段通过，于是"某一张牌既没引、也没弃权"被
# 其他牌的引用盖住（实测 A 臂 t4 权杖侍从：244 字 PKT 原文在手、只按牌面读、
# 无弃权语，`slot_missing=0`）。这条把同一份判据下沉到**一张牌一格**。
# 契约不需要改：`prompt_builder.TAROT_QUOTE_RULES` 早写着"这一张不引必须在
# 「依据」里写出来（弃权语＋理由）"，缺的是机器判据，不是措辞。
# 出口与 `QUOTE_SLOT_KIND` 同一桶（`STYLE_KINDS`），advisory、**绝不触发重写**。
QUOTE_CARD_SLOT_KIND = "quote:card_slot_missing"


def _yao_quotes(item) -> tuple[str, str] | None:
    """一条爻辞 → (爻名, 去掉爻名前缀后的原文)。"""
    if isinstance(item, dict):
        text, position = str(item.get("text") or "").strip(), item.get("position")
    else:
        text, position = str(item or "").strip(), None
    if not text:
        return None
    hit = YAO_LABEL_RE.match(text)
    if hit:
        return hit.group(1), text[hit.end():].strip()
    return (f"第{position}爻" if position else "爻辞"), text


def _gua_quotes(chart: dict) -> list[tuple[str, str]]:
    """卦：`charts["gua"]["texts"]` 里的卦辞与动爻爻辞。"""
    texts = chart.get("texts")
    if not isinstance(texts, dict) or not texts.get("available"):
        # `available=false`（原文表里没有这一卦）或压根没有 `texts`（旧记录）
        # = **没给过原文**。没给过却要求"逐字引"，就是逐条误报——与
        # `_judgment_problems` 里"没有判据就不要求写判据"是同一条边界。
        return []
    segments: list[tuple[str, str]] = []
    guaci = str(texts.get("guaci") or "").strip()
    if guaci:
        segments.append(("卦辞", guaci))
    for item in texts.get("yaoci") or []:
        parsed = _yao_quotes(item)
        if parsed and parsed[1]:
            segments.append((f"爻辞（{parsed[0]}）", parsed[1]))
    return segments


def _canonical_ids(kind: str) -> dict[str, bool]:
    """该体系里哪些判据 id 申报了**原典落点**（`Source.is_canonical`）。

    为什么必须有这道闸门（P5-38，用户定案）：`evidence.text` 不全是原文。
    知识库里有整整一类条目是我们**自己的通行说法**——星座 36 条
    （`rules_zodiac`，`attributed_common()` 收的）全部 `is_canonical=False`、
    没有段落落点；八字 / 紫微里也有同类（如 `bz.sanhe.huo`、《子平》通行读法，
    孤辰/紅鸞/空亡那几套推演条目）。

    对这些条目要求"逐字引用"，语义是错的：那不是引原典，是**复读我们写的话**。
    判据一旦这么做，度量的东西就从"材料有没有交给读者"变成了"模型会不会背我们的稿"。

    口径不另立一套，跟 `engine/knowledge/provenance.py`（"原典有落点"那一档）与
    `engine/knowledge/direction.py`（"应判 = 引了原典落点"）同源：
    `Source.is_canonical` 为真 = 这条有坐标、能凭坐标重取原文。
    """
    from engine.knowledge import rules_for

    index: dict[str, bool] = {}
    for rule in rules_for(kind):
        sources = getattr(rule.citation, "sources", ()) or ()
        index[rule.id] = bool(sources) and bool(getattr(sources[0], "is_canonical", False))
    return index


def _knowledge_quotes(chart: dict, kind: str) -> list[tuple[str, str]]:
    """八字 / 紫微：`knowledge` 里每条的**逐字原文**（`card["quote"]`）——且只有真有底本的那些。

    三道闸门：

    1. 只查**真发给写手的那几条**：`llm_writer.build_payload` 走
       `judgment_cards.cards_from`，每个体系最多 `MAX_PER_SYSTEM` 条。查第 7 条
       等于要求模型引用它没见过的原文——那是最典型的误报。（所以先按发送口径截断，
       再按下面的原典口径过滤，顺序不能反：反了就会去查一条没发出去的。）
    2. 只查**申报了原典落点**的条目（`_canonical_ids`），并且 `card["verbatim"]` 为真。
       星座 36 条全部不满足（没有 `Source.quote`，`quote` 是空串），于是星座整条不参与——
       它没有底本，`evidence.text` 是我们自己的概括，要求模型逐字复现它测的是复读，不是引用。
    3. **只看中文底本（八字/紫微）**：星盘的底本是英文（Tetrabiblos）。要求写手在中文正文里
       逐字复现一段英文，测的是**复制粘贴**，不是引用——这正是 docs/70 §10 第 1 错
       （"让英文原文进中文正文"）的形状。原文由「原典依据」块自己展示，读者点开就能核；
       依据行写中文读法即可，不强制抄外文。
    """
    if kind not in ("bazi", "ziwei"):
        return []

    from engine.reading.judgment_cards import MAX_PER_SYSTEM, card_of

    canonical = _canonical_ids(kind)
    segments: list[tuple[str, str]] = []
    sent = 0
    for item in chart.get("knowledge") or []:
        if not isinstance(item, dict):
            continue
        card = card_of(item)
        if card is None:
            continue
        sent += 1                        # 与 `cards_from` 的计数同源
        if sent > MAX_PER_SYSTEM:
            break
        if canonical.get(card["id"]) is not True:
            continue                     # 发出去过，但没有底本 → 不参与"逐字引"判定
        if not card.get("verbatim"):
            continue                     # 没有逐字原文 → 没有"引得到/引不到"这回事
        segments.append((f"判据 {card['id']}", card["quote"]))
    return segments


def _writer_fields(kind: str) -> tuple[str, ...]:
    """写手**实际收到**该体系哪几个键（`llm_writer.FIELDS` 就是那份白名单）。

    "材料给了"和"材料送到了"是两件事，这条判据只认后者：没送到的原文，
    要求模型逐字复现等于要求它猜——那是逐条误报，不是严格。
    读同一份白名单（而不是在别处另记一个"塔罗有没有原文"的布尔）是为了让它
    和白名单一起变：哪天 `TAROT_KEYS` 补上 `texts`，这里自动开始生效。
    """
    from engine.orchestrator.llm_writer import FIELDS

    return tuple(FIELDS.get(kind) or ())


def _tarot_quotes(chart: dict) -> list[tuple[str, str]]:
    """塔罗：`charts["tarot"]["texts"]` 里每张牌的韦特 1911 逐字引文。

    **只给三段式路径用**（`segment_check`）：卡片路径不经过塔罗，`_quote_sources`
    因此不含它（见那里的注释）。

    两道闸门，缺一条都变成逐条误报：

    1. `texts.available` 为假 = 这一手没有引文账（牌名不认识 / 数据缺失），不判；
    2. **写手确实拿到过这段原文**——这一条**问白名单，不写死**。
       P5-37 把韦特原文送到的只是**界面**（`oneshot._card_payload` 的 chart 事件），
       写手提示词里一句都没有；P5-39 才把 `texts` 补进 `llm_writer.TAROT_KEYS`。
       在它补上之前，要求写手"逐字引原文"就是要求它猜：每一份塔罗样本都会报，
       报的还是它做不到的事。

       所以闸门读的是 `_writer_fields("tarot")`——**同一份白名单**。白名单里有
       `texts` 就判，没有就不判，两个方向都由 `tests/test_quote_segment.py` 钉住。
       白名单再变一次，判据跟着走，不需要有人记得来这里改一个布尔。
    """
    texts = (chart or {}).get("texts")
    if not isinstance(texts, dict) or not texts.get("available"):
        return []
    if "texts" not in _writer_fields("tarot"):
        return []
    segments: list[tuple[str, str]] = []
    for block in texts.get("cards") or []:
        if not isinstance(block, dict):
            continue
        quote = str(block.get("quote") or "").strip()
        if not quote:
            continue
        orientation = str(block.get("orientation") or "正位")
        segments.append((f"{orientation}·{block.get('card') or '牌'}", quote))
    return segments


def _quote_sources(charts: dict) -> dict[str, list[tuple[str, str]]]:
    """本会话**确实发出去过**的原文：体系 kind → [(段标签, 原文)]。**卡片路径用。**

    塔罗不在里面，两条理由：

    1. 它**不走卡片路径**：`oneshot` 里只有 `chart` 与 `gua` 走 `stream_cards`，
       塔罗走 `stream_answer`（三段式）。本模块的 `check_card` 对它根本不会被调用。
    2. 它的原文由 `_tarot_quotes()` 单独取，**并且自带一道"写手到底有没有拿到"的
       闸门**（读 `llm_writer.FIELDS["tarot"]`：P5-39 起有 `texts`）。把它塞进这张表，
       只会让卡片路径去查一份它永远看不到的英文引文——那是逐条误报。

    这张表里只有**有底本**的原文：卦的 `texts`、八字/紫微里 `is_canonical` 的
    判据条目（见 `_canonical_ids`）。星座没有底本，一条都不在里面——那里的
    `evidence.text` 是我们自己的通行说法，拿它要求模型逐字引用是复读检查，
    不是引用检查。

    **段级**判据在 `segment_check._quote_sources_for_segment()`：它把这张表与
    `_tarot_quotes()` 合起来用，比对逻辑两支共用 `engine/reading/quote_match.py`。
    """
    out: dict[str, list[tuple[str, str]]] = {}
    for kind, chart in (charts or {}).items():
        if not isinstance(chart, dict):
            continue
        segments = _gua_quotes(chart) if kind == "gua" else _knowledge_quotes(chart, kind)
        if segments:
            out[kind] = segments
    return out


def _anchored_kinds(card: Card) -> set[str]:
    """这张卡挂了哪些体系的锚点（前缀→模块名与 `_anchor_problems` 同源）。"""
    from engine.reading.verify import KIND_BY_PREFIX

    kinds: set[str] = set()
    for anchor in card.anchors:
        hit = ANCHOR_RE.match(anchor)
        kind = KIND_BY_PREFIX.get(hit.group("prefix")) if hit else None
        if kind:
            kinds.add(kind)
    return kinds


def _card_text(card: Card) -> str:
    """这张卡**实际写出来的字**。

    `raw` 必须算进来：卦的契约要求原文只能出现在「依据」行或正文解释句里
    （`prompts/gua_cards.md:60`），而「依据」行除锚点以外的字**不落在任何字段上**
    （`_parse_card` 只抽 `ANCHOR_RE` 命中的那几段）。只查字段的话，照契约写在
    依据行里的原话会被判成"没引"——一张合格的卡被判违规，是这条判据最不该出的错。
    """
    # 主命题是结构化 id，不是给读者看的正文；raw 里要剔掉，否则内部语言检查会误报。
    raw = re.sub(r"^\s*主命题\s*[：:].*$", "", card.raw, flags=re.MULTILINE)
    return "\n".join(part for part in (raw, card.takeaway, _prose_text(card)) if part)


def _quote_problems(card: Card, charts: dict) -> list[dict]:
    """给过原文、卡也挂了那个体系的锚点，正文却一句原话都没照抄 / 只抄了前半句。

    三条边界，缺一条都会变成逐条误报：
    1. **必须确实给过原文**：卦看 `texts.available`，八字/紫微看 `knowledge` 里
       能裁成判据卡的那几条（`_quote_sources`）。塔罗不在场——它走三段式，
       本函数不会被调用；它的原文与"写手到底拿到没有"那道闸门在
       `_tarot_quotes()`（P5-38）。
    2. **卡必须挂了那个体系的锚点**：一张只挂八字锚点的卡没有义务抄卦辞。
       与 `judgment:none`（"没挂判据就不管"）同构。
    3. **一个体系只报一条 `not_verbatim`，且只在"一段都没引"时报**：引了卦辞没引爻辞
       不算问题（契约是"要引就整句照抄"，不是"每段都要出现"）；原文全短于
       `QUOTE_MIN_CHARS` 时判不了，也不报。

    两条 kind 共用上面三道边界，**聚合口径不同**（P5-45）：
    - `quote:not_verbatim` 按**体系**聚合（`quote_audit`：一段都没引才报一条）；
    - `quote:truncated` 按**原文段**逐条报（`quote_truncations`：修法是"把这一句抄完"，
      "六条揉成一条"会让写手不知道该改哪句）。
    两条**互斥**：截断的前提是"引到了"（`quote_match.quote_truncation` 闸门 1），
    而 `not_verbatim` 只在"没引到"时报。

    **第四条边界（P5-48）：这一格的依据行若写了合规弃权，`not_verbatim` 不报。**
    P5-46 把契约改成必填二选一之后，"一句原话都没照抄"在弃权卡上就不再是一句
    该被要求的话——契约刚允许他不引，这条判据还在要求他"整句照抄"，两条自相矛盾。
    实测（P5-47 A 臂 24 份，`_tools/_scratch/p548_replay.py`）：13 条 `not_verbatim`
    里 6 条落在合规弃权的卡上，全是误报。

    "合规弃权"的判定**不在这里**：`quote_match.slot_abstained()` 就是
    `quote_slot()` 的是非题，与 `quote:slot_missing` 同源（同一份弃权语正则、同一份
    理由判据）。这里只决定"要不要为它闭嘴"。反过来，**不合规**的照旧报：
    弃权语没理由、依据行空着、既无原文也无弃权语——这几种情况下两条判据会同时报，
    那不是重复：一条说"你没引"，一条说"你弃权不合规"，是两个不同的事实。

    这条 metric 的口径是"连续一段对齐"，不是"分散凑够若干字"。代价是：一段
    卦辞被写手拆成两句分别引用时，这里会记一条 advisory（只进 metrics、不上界面）。
    用"分散累计"换掉它的收益是零——那正是本判据要防的自欺。
    """
    sources = _quote_sources(charts or {})
    if not sources:
        return []
    anchored = _anchored_kinds(card)
    text = _card_text(card)
    slot = (card.basis or "").strip()
    from engine.reading.verify import PREFIX_BY_KIND

    findings: list[dict] = []
    for kind, segments in sources.items():
        if kind not in anchored:
            continue
        audit = quote_audit(segments, text)
        # 逐体系问一次弃权：豁免与 `quote:slot_missing` 同一份判据（`slot_abstained`
        # 就是 `quote_slot` 的是非题），所以两侧永远同时闭、同时开。按体系问而不是
        # 按整张卡问，理由与 `quote_audit` 的聚合口径相同：引了卦辞不能替八字免责。
        # 只在"判了、没引到"时才问——引到的卡不需要豁免，少跑一遍 `_quote_hit`。
        if (audit["judged"] and not audit["quoted"]
                and not slot_abstained(slot, segments)):
            given = "、".join(audit["labels"])
            findings.append({
                "kind": QUOTE_KIND,
                "code": "not_verbatim",
                "system": kind,
                "segments": audit["labels"],
                "quote_head": audit["head"],
                "overlap": audit["best_run"],
                "reason": (f"「{card.title}」挂的是{PREFIX_BY_KIND.get(kind, kind)}的锚点，"
                           f"本会话也确实给过原文（{given}），但正文里一段原话都没照抄："
                           f"最接近的是「{audit['best_label']}」，开头「{audit['head']}…」，"
                           f"只连续对得上 {audit['best_run']} 个字。"
                           "要求是「要引就整句照抄」（theme_cards.md:191 / gua_cards.md:58）——"
                           "改写之后还写成引用，读者拿去查就是查不到原文"),
                "detail": audit["best_quote"],
                # advisory：它不是编造，是"材料送到 vs 引用回去"这中间少了一步。
                # 升成 fatal 等于让每一份没抄原话的解读都发不出去——而契约允许不引。
                "severity": "advisory",
                "card": card.title,
            })
        # 引了、但只引了前半句（P5-45）。与上面那条**互斥**：截断的前提是"引到了"，
        # 而上面那条只在"没引到"时报（`quote_truncation` 闸门 1）。
        for hit in quote_truncations(segments, text):
            findings.append({
                "kind": QUOTE_TRUNCATED_KIND,
                "code": "truncated",
                "system": kind,
                "segment": hit["label"],
                "quoted": hit["quoted"],
                "tail": hit["tail"],
                "quoted_chars": hit["quoted_chars"],
                "tail_chars": hit["tail_chars"],
                "ratio": hit["ratio"],
                "reason": (f"「{card.title}」把{PREFIX_BY_KIND.get(kind, kind)}的"
                           f"「{hit['label']}」掐掉了尾巴：引到「{hit['quoted']}」为止，"
                           f"砍掉「{hit['tail']}」"
                           f"（{hit['quoted_chars']}/{hit['quoted_chars'] + hit['tail_chars']}"
                           f" 字，{hit['ratio']:.0%}）。这半句按原样在原文里查不到——"
                           "要么整句照抄，要么用「……」标明省了哪半句"),
                "detail": hit["source"],
                # advisory（**不触发重写**）：P5-38 的血账写得很清楚——让引用类度量去
                # 触发重写，塔罗样本把 100+ 词的英文 PKT 原句塞进了中文结论段，
                # 星座样本重写两次仍然报。引用怎么引是写手的句子问题，不是事实错误。
                "severity": "advisory",
                "card": card.title,
            })
    return findings


def _slot_problems(card: Card, charts: dict) -> list[dict]:
    """「依据」这一行有没有交代原典：抄一句，还是写一句弃权语＋理由（P5-46）。

    **为什么在卡片这一格判**：契约（`prompts/theme_cards.md` / `gua_cards.md`）把
    依据行改成必填二选一，而"填了没有"是这一行自己的事——`quote:not_verbatim` 判的是
    "整张卡有没有抄到"，一张卡只要在正文里引到一句就通过，依据行可以是空的；
    `quote:truncated` 判的是"抄全没抄全"。两者都问不出"这一格躲过去了没有"。

    三条边界（与 `_quote_problems` 同源，理由也同源）：

    1. **必须确实给过原文**：`_quote_sources` 为空（没给 `texts`、或知识库条目都没有
       原典落点）时，本判据**一条都不报**——"能引就必引、不能引要说明"里的前半句
       没有定义，后半句就无从谈起。与 `_judgment_problems` 里"没有判据就不要求写判据"
       是同一条边界。
    2. **一张卡只报一条**：依据行只有一行，修法只有一处（"去补那一行"），
       按体系报会在同一行上刷三条一样的话。
    3. **只判挂了该体系锚点的卡**（非空槽时）：一张只挂八字锚点的卡没有义务抄卦辞。
       空槽例外——**槽空着就是空着**，与挂了哪个体系的锚点无关（那种卡通常同时
       缺锚点，会再吃一条 `card:no_anchor`；两条问的不是同一件事：一条问
       "凭什么这么说"，一条问"原典这一格交代了没有"）。

    两条 kind 的分工记在这里，免得下次有人想合并：`quote:not_verbatim` 是"整张卡
    一段都没抄"，本判据是"依据行这一格没交代"。一张卡可以只犯其中一条、也可以两条都犯
    （正文抄了、依据行没写；或反过来）。合并会让 report 里出现"一句原话都没照抄"
    出现在明明引了原话的卡上——那是假话。
    """
    sources = _quote_sources(charts or {})
    if not sources:
        return []

    anchored = _anchored_kinds(card)
    segments = [pair for kind, pairs in sources.items() if kind in anchored
                for pair in pairs]
    slot = (card.basis or "").strip()
    state = quote_slot(slot, segments) if slot else None

    if state is None:                       # 依据行是空的
        every = "、".join(label for pairs in sources.values() for label, _q in pairs)
        return [{
            "kind": QUOTE_SLOT_KIND,
            "code": "empty_slot",
            "slot": "",
            "system": "",
            "reason": (f"「{card.title}」的「依据：」行是空的：本会话给过原文"
                       f"（{every}），"
                       "这一行却一个字没写。契约要求它必填二选一——"
                       "抄一句与本卡结论直接相关的原文（逐字），或写一句弃权语并说明理由"),
            "detail": "",
            "severity": "advisory",
            "card": card.title,
        }]
    if state["state"] in (SLOT_QUOTED, SLOT_ABSTAINED) or not segments:
        return []

    given = "、".join(label for _kind, pairs in sources.items() if _kind in anchored
                     for label, _q in pairs)
    if state["state"] == SLOT_ABSTAIN_NO_REASON:
        reason = (f"「{card.title}」的「依据：」行写了弃权语「{state['abstain']}」，"
                  "但没给理由：弃权语不带理由会变成新的套话（每张卡写一遍，"
                  "谁都不再信它）。补一句**为什么没有可引的原文**——"
                  "例如「原典条目只落在盘面值上，没有对应这一条的原文」")
    else:
        reason = (f"「{card.title}」的「依据：」行既没有原文、也没有弃权语："
                  f"本会话给过原文（{given}），"
                  + (f"最接近的是开头「{state['head']}…」，"
                     if state["head"] else "")
                  + "但这一行里既没抄一句，也没说明为什么不能引。"
                  "契约是必填二选一——能引就必引（逐字、整句），"
                  "不能引就写弃权语＋理由")
    return [{
        "kind": QUOTE_SLOT_KIND,
        "code": state["code"],
        "slot": slot,
        "system": next((kind for kind in sources if kind in anchored), ""),
        "reason": reason,
        "detail": given,
        # advisory：它不是编造，也不是"读者核不到"（锚点照旧可核）。升成 fatal 会让
        # 每一份没引原文的解读都发不出去，而契约允许弃权。
        "severity": "advisory",
        "card": card.title,
    }]


def _overweight_problems(card: Card, charts: dict) -> list[dict]:
    """这张卡的**散文正文**里，逐字原文占的字数超了上限没有（`quote:overweight`）。

    与 `_quote_problems` 的三道边界完全一致（给过原文、挂了那个体系的锚点、
    一个体系一条），只有一处**故意不同**：喂给判据的正文是 `_reader_prose(card)`
    ——**不含「依据：」行**。P5-46 刚把依据行改成必填二选一，那一格里的引文是合规的，
    拿占比去管它等于"罚它照做"。管的是散文正文里贴了多少原文（读者要读的中文）。

    阈值与分布不在这里：`quote_match.QUOTE_SHARE_LIMIT` 的注释里写着 24 份真样本
    量出来的两簇（干净 ≤22.6% / 英文墙 ≥33.7%）与空档中点。这里只负责把数报出来。

    出口：`style`（`STYLE_KINDS`）、advisory、**不触发重写**。P5-38 的血账写在这儿：
    引用类度量一旦触发重写，重写会把英文原句塞进中文正文——用"改一篇它读不懂的
    英文墙"去修"英文墙"，方向是反的。宁可只记账。

    **一个字都不改**：本函数只读正文、只报占比（本仓铁律，引文一字不改）。
    """
    sources = _quote_sources(charts or {})
    if not sources:
        return []
    anchored = _anchored_kinds(card)
    body = _reader_prose(card)
    if not body.strip():
        return []
    from engine.reading.verify import PREFIX_BY_KIND

    findings: list[dict] = []
    for kind, segments in sources.items():
        if kind not in anchored:
            continue
        data = quote_share(segments, body)
        if not data["judged"] or data["share"] <= QUOTE_SHARE_LIMIT:
            continue
        worst = sorted(data["per_label"].items(), key=lambda item: -item[1])
        findings.append({
            "kind": QUOTE_OVERWEIGHT_KIND,
            "code": "overweight",
            "system": kind,
            "share": data["share"],
            "quoted_chars": data["chars"],
            "body_chars": data["body_chars"],
            "segments": data["labels"],
            "reason": (f"「{card.title}」的正文 {data['chars']}/{data['body_chars']} 字"
                       f"是{PREFIX_BY_KIND.get(kind, kind)}原文的逐字照搬"
                       f"（{data['share']:.0%}，上限 {QUOTE_SHARE_LIMIT:.0%}）："
                       f"堆进来的是「{'、'.join(label for label, _n in worst)}」。"
                       "正文是给读者读的中文，原话应该待在「依据：」行里——"
                       "那里引多少都合规，正文里贴整段原文等于让读者自己读原文"),
            "detail": "、".join(f"{label} {count} 字" for label, count in worst),
            # advisory，**不触发重写**。卡片路径本来就不重写（`_card_event` 只把
            # findings 分成 `quality` / `style` / `blocked` 三桶），但同一个 kind
            # 也会从三段式路径发出来（`segment_check._overweight_findings`），
            # 那条路真的会重写——所以 `answer.ADVISORY_KINDS` 里必须有它。
            # 记在这里是为了下一个读者不必再想一遍：让这条去触发重写，就是让系统
            # 去"修"一篇它读不懂的英文墙（P5-38 实测：重写把 100+ 词的英文原句
            # 塞进了中文正文，用"改文章"满足一个引用度量的代价由读者承担）。
            "severity": "advisory",
            "card": card.title,
        })
    return findings


def _padding_problems(card: Card, charts: dict) -> list[dict]:
    """这张卡的「依据：」行引的原文**值不值钱**（`quote:padding`，P5-50）。

    契约（`prompts/theme_cards.md`）除了"必填二选一"，还点名三条**不许**：挑最没
    信息量的那句来凑数、同一条原文在同一份输出里只许用一次、不许掐半句。
    掐半句是 `quote:truncated`，必填是 `quote:slot_missing`——"凑数"此前没有判据，
    只靠人眼。本函数接手卡片路径那一半（跨卡复用是整份的事，在
    `_padding_reuse_problems`）。

    四条边界，前三条与 `_slot_problems` 同源：

    1. **必须确实给过原文**（`_quote_sources` 非空）；
    2. **只判挂了该体系锚点的卡**（一张只挂八字锚点的卡没有义务引卦辞）；
    3. **一个槽只报一条**：依据行只有一行，修法只有一处——按体系报会在同一行上
       刷三条一样的话。原文段取该卡锚点体系的全部段（引了哪个体系都算这一格）。
    4. **只判"确实引了"的槽**：判据本体（`quote_match.quote_padding`）的闸门。
       一个字没引到的槽归 `quote:slot_missing`，本函数不重复报——同一格既说
       "你没引"又说"你引得太短"，其中一句必然是假话。

    出口：`style`（`STYLE_KINDS`）、advisory、**不触发重写**。
    """
    sources = _quote_sources(charts or {})
    if not sources:
        return []
    anchored = _anchored_kinds(card)
    segments = [pair for kind, pairs in sources.items() if kind in anchored
                for pair in pairs]
    if not segments:
        return []
    slot = (card.basis or "").strip()
    hit = quote_padding(slot, segments)
    if hit is None:
        return []
    from engine.reading.verify import PREFIX_BY_KIND

    system = next((kind for kind in sources if kind in anchored), "")
    # 体系名要写出来：一张卡可能同时挂着卦与八字的锚点，指清楚"引的是哪一家"
    # 才能让写手去对应的原文表里换一句。
    where = f"「{card.title}」的「依据：」行"
    label = f"{PREFIX_BY_KIND.get(system, system)}的" if system else ""
    return [{
        "kind": QUOTE_PADDING_KIND,
        "code": hit["code"],
        "system": system,
        "segment": hit["label"],
        "quoted": hit["source"],
        "quoted_chars": hit["chars"],
        "reason": _padding_reason(hit, where, label),
        "detail": hit["source"],
        "severity": "advisory",
        "card": card.title,
    }]


def _padding_reason(hit: dict, where: str, system: str = "") -> str:
    """`quote:padding` 的 reason：说清"引的是哪一句、为什么它当不了依据"。

    文案按 `code` 分三种，因为三种的**修法**不同：太短 → 补全整句；
    纯吉凶 → 换一句有内容的；跨卡复用 → 留一处、其余换。合成一句会让写手
    不知道该改哪一处——与 `quote_truncations` 逐段报而不是揉成一条同一个理由。

    `system` 是体系名（"卦" / "八字"…，带「的」字，空串表示不点名），
    让写手知道去哪个原文表里换一句。
    """
    quoted = "「%s」" % hit["source"].strip()
    if hit["code"] == "reused":
        return (f"同一份输出里，{system}「{hit['label']}」原文{quoted}被 "
                f"{len(hit['cards'])} 张卡（{'、'.join(hit['cards'])}）都当成了依据。"
                "契约明写「同一条原文在同一份输出里只许用一次」——同一句引文支撑"
                "三张卡，读者读到的是「一张卡拆成三张」。留一处最贴切的，"
                "其余改引别的原文，或写弃权语＋理由")
    if hit["code"] == "judgment_only":
        return (f"{where}引的{system}「{hit['label']}」是{quoted}——"
                "只有吉凶断语，没有内容：它回答「好不好」，不回答「凭什么」。"
                "这类词能贴在任何一个盘上，读者读完手上的东西与没读一样。"
                "换一句带具体情形的原文，或写弃权语＋理由")
    return (f"{where}引的{system}「{hit['label']}」只有 {hit['chars']} 个字（{quoted}）："
            "这一截承载不了任何结论——读者照着它核，核到的只是「有过这么一句」。"
            "补全整句，或换一句有内容的原文；本会话给过的原文里没有合适的，"
            "就写弃权语＋理由")


def _padding_reuse_problems(doc: CardsDoc, charts: dict) -> list[dict]:
    """整份输出里，同一段原文有没有被两张以上卡的依据行当作依据（`quote:padding`）。

    **为什么必须整份一起判**：`check_card` 是逐卡跑的，而"两张卡引了同一句"
    单看一张卡永远发现不了——每一张卡自己都只引了一次（与 `frame_counts` 判句式复用
    同一条理由）。所以它挂在 `check_cards` 的整篇那一半上。

    边界与 `_padding_problems` 一致（给过原文、只算挂该体系锚点的卡、弃权语在场的槽
    不算"当依据"），只是聚合口径从"一张卡一个槽"变成"一段原文几张卡"。
    """
    sources = _quote_sources(charts or {})
    if not sources:
        return []
    rows: list[tuple[str, str, list[tuple[str, str]]]] = []
    for card in doc.cards:
        anchored = _anchored_kinds(card)
        segments = [pair for kind, pairs in sources.items() if kind in anchored
                    for pair in pairs]
        slot = (card.basis or "").strip()
        if segments and slot:
            rows.append((card.title, slot, segments))
    findings: list[dict] = []
    for hit in quote_padding_reuse(rows):
        findings.append({
            "kind": QUOTE_PADDING_KIND,
            "code": hit["code"],
            "segment": hit["label"],
            "quoted": hit["source"],
            "cards": list(hit["cards"]),
            "reason": _padding_reason(hit, ""),
            "detail": "、".join(hit["cards"]),
            # advisory，**不触发重写**：整篇级 finding 走的是 `ev.segment(SEG_FORM)`
            # 黄条（`answer._doc_level_findings`），本来就不重写；但同一个 kind 也会
            # 从逐卡路径发出来，`answer.ADVISORY_KINDS` 里必须有它，否则三段式那边
            # 会为它花掉一次整段重写（P5-38 血账）。
            "severity": "advisory",
            "card": "",
        })
    return findings


def check_card(card: Card, charts: dict, focus: str | None = None,
               contract: str = "", allowed_judgment_ids: set[str] | None = None,
               delivered_judgments: dict | None = None) -> list[dict]:
    """一张卡的自检。返回 finding 列表，空列表表示这张卡合格。

    `focus`（P1-11）：本方向的白名单。给了就查标题术语有没有跑到别的方向去——
    整篇级那条（`answer._focus_form_finding`）只能事后汇总，逐卡这条能指出是哪一张。
    """
    findings: list[dict] = []
    from engine.reading.judgment_cards import index_of
    is_term = contract == "term_v1"
    # 旧合同仍按全盘 index 校验；送达 allowlist 只约束 term_v1。
    if not is_term:
        allowed_judgment_ids = None
    elif allowed_judgment_ids is None:
        # term_v1 没有送达清单＝没有已核证据，不能回退整盘 index。
        allowed_judgment_ids = set()

    def add(kind: str, reason: str, severity: str = "advisory") -> None:
        findings.append({"kind": kind, "reason": reason, "severity": severity,
                         "card": card.title})

    missing = [name for name in REQUIRED_FIELDS if not getattr(
        card, {"观察": "observe", "场景": "scenes", "张力": "tension",
               "尝试": "attempt"}[name])]
    if missing:
        add("card:missing_field", f"「{card.title}」缺少：{'、'.join(missing)}")
    if card.scenes and len(card.scenes) < SCENE_MIN:
        add("card:thin_scene", f"「{card.title}」只有 1 个场景，读者很难对号入座")
    if is_term and len(card.scenes) > 3:
        add("style:too_many_scenes", f"「{card.title}」写了 {len(card.scenes)} 个场景：术语型合同上限 3 条，第三条只写独立反例")
    if is_term and not card.basis_line:
        add("card:missing_basis", f"「{card.title}」缺少盘面行：术语出处与定义是术语型卡的骨架")
    if is_term and not card.tradition:
        add("card:missing_tradition", f"「{card.title}」缺少「传统」：适用条件与待核要素要写清")
    if is_term:
        if not card.main_claim:
            add("card:missing_main_claim",
                f"「{card.title}」缺少主命题：术语型卡必须绑定一条实际送达的判据", "fatal")
        else:
            if delivered_judgments is not None:
                known_main = delivered_judgments
            elif allowed_judgment_ids is not None:
                known_main = {ident: None for ident in allowed_judgment_ids}
            else:
                known_main = index_of(charts)
            if card.main_claim not in known_main:
                add("card:unknown_main_claim",
                    f"「{card.title}」的主命题 `{card.main_claim}` 不在本次实际送达的判据里",
                    "fatal")
            elif delivered_judgments is not None:
                claim_item = delivered_judgments.get(card.main_claim) or {}
                verdict = str(claim_item.get("verdict") or "")
                if not claim_item.get("verbatim") or verdict in ("反向", "无对应"):
                    add("card:main_claim_unsupported",
                        f"「{card.title}」的主命题没有同条目原文，或原典为「{verdict or '无原文'}」："
                        "只能降级为推读/通行说法，不能标原典支持", "fatal")
    # 全卡"不使用你"（P5-108 用户拍板）：整张卡都是说明书写法——
    # 主语是盘面或行为，不直接对读者说话。标题/描述/场景/张力/尝试/反思一处都不许有。
    # 标题这一格是补上的：注释一直写着"标题也不许有"，但字段表漏了它，
    # 于是 `## 关系里你先算靠不靠得住` 这种标题一路放行——判据与文案不一致。
    you_in = [name for name, text in (
        ("标题", card.title), ("金句", card.takeaway), ("观察", card.observe),
        ("张力", card.tension), ("尝试", card.attempt),
        ("反思", "".join(card.reflect)), ("场景", "".join(card.scenes)))
        if text and "你" in text]
    if you_in:
        add("style:subject_you",
            f"「{card.title}」的{'、'.join(you_in)}里出现了「你」：整卡是说明书写法，"
            "主语是盘面或行为，不直接对读者说话")

    # 方向越界（P1-11）：本方向的标题术语白名单在 `focus.FOCUS_TERMS`。
    if focus:
        from engine.reading.focus import off_focus_terms

        stray = off_focus_terms(card.title or "", focus)
        if stray:
            add("focus:off_terms",
                f"「{card.title}」的标题用了不属于本方向的术语：{'、'.join(stray)}")

    # 方向问题（方案 R）：这张卡答的是不是本方向的问题。
    # 对不上就说明"又写了一张开谁都能贴的卡"，这是六个方向同质化的直接征兆。
    if focus:
        from engine.reading.directions import match_question

        if match_question(card.title or "", focus) is None:
            add("focus:no_question",
                f"「{card.title}」对不上本方向任何一条必答问题："
                "它多半是一张通用卡，答案放哪个方向都成立")

    # 术语白话（旧版逐词括号）：术语型新卡只解释核心术语一次，不再逐词套括号。
    if not is_term:
        for term, gloss in re.findall(r"([\u4e00-\u9fa5A-Za-z]{2,10})（([^）]{1,40})）",
                                      card.basis_line or ""):
            if term in gloss and len(gloss) - len(term) < 6:
                add("style:gloss_repeats_term",
                    f"「{term}」的白话里又用了「{term}」自己：等于没解释，"
                    "要写它在生活里对应什么")
            elif len(gloss) < 8:
                add("style:thin_gloss",
                    f"「{term}」的白话只有 {len(gloss)} 字：读者看不懂这个词指什么")

    # 句长（P1-7）：读者反馈"读不动"。平均句长 58 字是直接原因——
    # 一句里塞两三个分句，扫读时眼睛没有落点。判据按"最长句"报，不改写。
    for field_name, text in (("观察", card.observe), ("张力", card.tension),
                             ("尝试", card.attempt)):
        if not text:
            continue
        sentences = [part for part in re.split(r"[。！？；]", text) if part.strip()]
        longest = max((len(part) for part in sentences), default=0)
        if longest > 35:
            add("style:long_sentence",
                f"「{card.title}」的{field_name}有 {longest} 字的长句（上限 35）："
                "长句会让读者读不动，拆成两句")

    # 段落长度（P1-6）：读者反馈"文字堆砌、看不清"。判据只标黄条不改写——
    # 改短等于替写手重写，实测会把内容压没；这里只让"太长"变成可见的数字。
    for field_name, text, cap in (("观察", card.observe, 70 if is_term else 80),
                                  ("张力", card.tension, 60),
                                  ("尝试", card.attempt, 60),
                                  ("传统", card.tradition, 60)):
        if text and len(text) > cap:
            add("style:long_field",
                f"「{card.title}」的{field_name} {len(text)} 字，超过 {cap} 字："
                "长段落会让页面变成一堵字墙，读者扫不动")
    # 观察/场景里出现这类元话术，说明写手在用文字解释版式。
    if card.observe or card.scenes:
        blob = (card.observe or "") + "".join(card.scenes)
        meta = next((word for word in ("意思是", "常见情形", "换句话说", "也就是说")
                     if word in blob), "")
        if meta:
            add("style:meta_label",
                f"「{card.title}」里出现了「{meta}：」这类提示语：版式已经表达了这层，"
                "正文直接写内容")
    for field_name, text in (("金句", card.takeaway), ("观察", card.observe)):
        if text and "别人" in text and "你" in text:
            add("style:comparison_frame",
                f"「{card.title}」的{field_name}用了「别人…你…」的比较句："
                "标题只说一条可核对的行为规律，不跟别人比")
            break
    # 场景里引号对话是编的（P5-105）：读者没法核对"领导当时说了什么"。
    # 引号认全（`docs/78` H4）：ASCII `"` 与弯引号 `“”` 和「」一样判，
    # 否则判据只是在量排版用哪种引号。
    if any(mark in scene for scene in card.scenes for mark in DIALOGUE_MARKS):
        add("style:invented_dialogue",
            f"「{card.title}」的场景里写了对白（引号）：改成概括情形，不编具体对话")

    # 观察必须把盘面翻成白话（旧版）：出现术语就说明它把盘面又说了一遍。
    # 术语型新卡的意象段允许出现已定义的核心术语，不再套这条。
    if card.observe and not is_term:
        leaked = sorted({m.group(0) for m in TERM_RE.finditer(card.observe)})
        if leaked:
            add("style:term_in_plain",
                f"「{card.title}」的观察里出现术语（{'、'.join(leaked)}）："
                "观察是盘面的白话版，要一个术语都不出现")
    if is_term:
        if re.search(r"(?<!其)他|她", card.observe or ""):
            add("style:imagery_person_subject",
                f"「{card.title}」的意象段出现了人物主语（他/她）：意象段只写术语的象，具体的人放到场景")
        if re.search(r"同事|会议|交付|汇报|领导|交接|项目", card.observe or ""):
            add("style:imagery_workplace",
                f"「{card.title}」的意象段出现了具体职场动作：具体动作留给场景/张力，不要塞进象里")
        trad_claim = card.tradition or ""
        if re.search(r"注定|必然|一定会|早晚|运势|福气", trad_claim) \
                and not re.search(r"[不无非未待核]", trad_claim):
            add("style:deterministic_tradition",
                f"「{card.title}」的「传统」写了确定性吉凶：传统只写适用条件与待核要素，不写判决")
        ritual = re.search(r"驿马|桃花|华盖|将星|天乙|喜[木火土金水]|忌[木火土金水]|用神|喜用",
                           trad_claim + card.tension + "".join(card.scenes))
        if ritual and not re.search(r"[不无非未待核需可能若如果]", trad_claim + card.tension):
            add("style:unsourced_tradition_claim",
                f"「{card.title}」把神煞/喜忌写成了断言：没有同卡来源就只写条件，或标「还需核对」")

    # 内心戏（P5-103）：正文要写"外人能看见的行为"，不写"心里想什么"。
    # 用户实测："太细节太主观"——三句里两句是内心独白，读者没法核对。
    # 计数口径（`docs/78` H4）：按**出现次数**算，不是按场景条数；观察/场景/张力/尝试
    # 四个字段都扫（旧版只数场景、且一个场景最多算一处，7 处内心词 0 命中）。
    # 阈值仍取 2：一两处"心里"在生活场景里是正常的（"心里过一遍"读者也能对上），
    # 连着两处以上才是把内心戏当主体写。这个桶只进指标，不会打断阅读。
    inner_text = " ".join([card.observe, card.tension, card.attempt, *card.scenes])
    inner = sum(inner_text.count(word) for word in INNER_WORDS)
    if inner >= 2:
        add("style:inner_monologue",
            f"「{card.title}」有 {inner} 处写的是内心活动（心里/嘴上/暗自…）："
            "改成别人看得见的动作")
    if not card.anchors:
        # 没有锚点的卡等于"我说了算"：界面上的依据折叠会是空的，信任链断了。
        add("card:no_anchor", f"「{card.title}」没有引用任何盘面字段，无法溯源", "fatal")
    if not card.reflect:
        add("card:no_reflection", f"「{card.title}」没有反思问题")
    if not card.takeaway:
        add("card:no_takeaway", f"「{card.title}」没有金句（读者扫读时抓不到重点）")
    else:
        soft = next((pat for pat in SOFT_FRAMES if pat in card.takeaway), "")
        if soft:
            add("style:soft_frame",
                f"「{card.title}」的金句用了「{soft}」这种软句式：换个人也成立，"
                "改成断语式/条件式（主语是盘面事实或行为），见提示词的四种风格")
        elif len(card.takeaway) > TAKEAWAY_MAX:
            # 金句是读者唯一会单独摘走的那一句；超了就变成"摘要"，
            # 而摘要没人愿意转发——这条规格一直只写在提示词里。
            add("card:takeaway_too_long",
                f"「{card.title}」的金句 {len(card.takeaway)} 字，超过 {TAKEAWAY_MAX} 字："
                "金句要能被单独摘出来，长了就没人摘")
    if card.reflect:
        # 灾难化问法把"自省"变成"预演最坏结果"，焦虑的人读完会更紧（docs/55 §3）。
        for question in card.reflect:
            if any(word in question for word in FEAR_WORDS):
                add("reflection:fear", f"「{card.title}」的反思问题在预演最坏结果：{question[:20]}")
                break
    if card.tension:
        # 只写代价不写能力，三张连着读就是"我好委屈"——张力两面都要落地（docs/55 §1）
        has_benefit = any(word in card.tension for word in BENEFIT_MARKERS)
        has_cost = any(word in card.tension for word in COST_MARKERS)
        if not (has_benefit and has_cost):
            missing_side = "能力面" if not has_benefit else "代价面"
            add("card:one_sided_tension",
                f"「{card.title}」的张力缺{missing_side}：读者带走的是标签，不是判断")

    body = " ".join([card.observe, card.tension, card.attempt, *card.scenes])
    harsh = [word for word in HARSH_WORDS if word in body]
    if harsh:
        add("tone:harsh", f"「{card.title}」用了吓人的词：{'、'.join(harsh)}")
    absolute = [word for word in ABSOLUTE_WORDS
                if word in body and not re.search(r"[不无非未别][^。！？\n]{0,4}" + re.escape(word), body)]
    if absolute:
        add("tone:absolute", f"「{card.title}」把话说过头了：{'、'.join(absolute)}")
    for pattern in GENERIC_PATTERNS:
        hit = pattern.search(body)
        if hit:
            add("tone:generic", f"「{card.title}」有换谁都能套的句子：「{hit.group(0)}」")
            break

    findings.extend(_anchor_problems(card, charts))
    # 术语型新卡的核心术语允许在正文出现（定义就在盘面行）；旧卡仍逐句查黑话。
    if not is_term:
        findings.extend(_jargon_problems(card, charts))
    # 原典判断与术语扫描分开：术语型卡也要查判据 id/弃权，不能被黑话豁免一起跳过。
    findings.extend(_judgment_problems(card, charts, allowed_ids=allowed_judgment_ids))
    # 读者可见文字里的内部语言（P5-54）：与黑话同属"读者看不懂/不该看"，
    # 但它的来源是我们自己的判定层，不是术语表，所以单独一条判据。
    findings.extend(_internal_language_problems(card))
    findings.extend(_quote_problems(card, charts))
    findings.extend(_slot_problems(card, charts))
    findings.extend(_overweight_problems(card, charts))
    # 这一格引的原文值不值钱（P5-50）。排在四条引用类判据之后：它判的是
    # "引都引了"之后的那一步，报告里读起来才顺（没引 → 引半句 → 躲了 → 贴太多 → 凑数）。
    findings.extend(_padding_problems(card, charts))
    return findings


def frame_counts(doc: CardsDoc) -> dict[str, int]:
    """整份文档里各句式骨架各用了几次。

    为什么必须整份一起数：`check_card` 是逐卡判的，而"三张卡的金句都用同一个骨架"
    这件事单看一张卡永远发现不了——每张卡内部都只有一次。
    """
    text = " ".join([doc.insight]
                    + [card.takeaway for card in doc.cards]
                    + [field for card in doc.cards
                       for field in (card.observe, card.tension, card.attempt, *card.scenes)])
    return {name: len(pattern.findall(text)) for name, pattern in FRAMES.items()}

def parse_plan(text: str) -> list[tuple[str, int]]:
    """`<<<计划>>>` 段 → [(卡名, 场景条数), …]。缺失或解析不出返回 `[]`。

    宽松：`- 甲 | 3` / `甲：3` / `* 甲｜2条` 都认。
    为什么不严：计划的用处是"对账"，格式挑食会让模型的小偏差变成整段失效，
    那样我们测到的是格式服从度，不是形状。
    """
    return [(title, count) for title, count, _ in parse_plan_rows(text)]


def parse_plan_direction(text: str) -> str:
    """计划段里声明的方向（`方向：事业工作`）。缺失返回空串。"""
    section = _split_sections(text or "").get(MARK_PLAN) or ""
    for line in section.split("\n"):
        hit = PLAN_DIRECTION_RE.match(line)
        if hit:
            return hit.group("value").strip()
    return ""


def parse_plan_rows(text: str) -> list[tuple[str, int, str]]:
    """计划段 → [(卡名, 场景条数, 该卡声明的方向)]。方向行对后续卡片生效。"""
    section = _split_sections(text or "").get(MARK_PLAN) or ""
    rows: list[tuple[str, int, str]] = []
    direction = ""
    for line in section.split("\n"):
        head = PLAN_DIRECTION_RE.match(line)
        if head:
            direction = head.group("value").strip()
            continue
        hit = PLAN_LINE_RE.match(line)
        if hit:
            rows.append((hit.group("title").strip(), int(hit.group("count")), direction))
    return rows


def _direction_matches(declared: str, requested: str) -> bool:
    """方向是否对得上。两边都是中文标签，允许一方包含另一方（"事业" ⊂ "事业工作"）。"""
    left = (declared or "").strip()
    right = (requested or "").strip()
    if not left or not right:
        return True
    return left in right or right in left


def plan_findings(doc: CardsDoc, focus_label: str = "") -> list[dict]:
    """计划段的判据：全同 → `plan:uniform`；说与做不一致 → `plan:mismatch`。

    计划缺失**不报**：它是实验性结构，缺了不影响读者；报出来会给每份旧样本加一条
    常驻黄条。计划到底出不出现，由测量脚本统计（`_tools/_scratch/_p531_plan.py`），
    不靠判据喊。
    """
    if not doc.plan:
        return []
    findings: list[dict] = []
    counts = [count for _, count in doc.plan]
    if len(set(counts)) == 1 and len(counts) >= 2:
        findings.append({
            "kind": "plan:uniform",
            "reason": (f"计划里 {len(counts)} 张卡的场景条数全都是 {counts[0]} 条："
                       "连计划都没打算让形状不同——先想清楚哪张卡值得几个具体场面，再动笔"),
            "severity": "advisory", "card": ""})
    if doc.plan_direction and not _direction_matches(doc.plan_direction, focus_label):
        findings.append({
            "kind": "plan:focus_mismatch",
            "reason": (f"这次看的是「{focus_label}」，计划却声明方向「{doc.plan_direction}」："
                       "落点不对题——用户选的方向没有被当成主题，"
                       "整份会读起来像「随便讲讲这张盘」"),
            "severity": "advisory", "card": ""})
    actual = {card.title: len([s for s in card.scenes if str(s).strip()]) for card in doc.cards}
    for title, planned in doc.plan:
        written = actual.get(title)
        if written is None or written == planned:
            continue
        findings.append({
            "kind": "plan:mismatch",
            "reason": (f"计划说「{title}」写 {planned} 条场景，实际写了 {written} 条："
                       "计划与交付不一致，读者看到的就不是你想好的那份"),
            "severity": "advisory", "card": title})
    return findings


def check_cards(doc: CardsDoc, charts: dict | None = None, *,
                focus_label: str = "", per_card: bool = True,
                contract: str | None = None,
                allowed_judgment_ids: set[str] | None = None) -> list[dict]:
    """整份文档的自检：卡数、洞察、计划对账、句式复用（+ 逐卡字段、语气、锚点）。

    `per_card=False` 只跑**整篇那一半**（卡数 / 洞察 / 边界 / 计划 / 句式复用 /
    内部语言），逐卡那部分留给调用方自己的出口。`answer.stream_cards` 就是这么用的：
    逐卡结论已经由 `_card_event` 分别进了 `quality` / `style` / `blocked`，
    整篇检查再报一遍会让界面上的「待核」翻倍。

    这个开关存在的真正原因（P5-40）：整篇那一半**写了但从来没被调用过**——
    卡片路径只调了 `check_card`（逐卡），于是 `card:repeated_frame`、`plan:uniform`
    这类整篇级判据永远不触发。实测 g6 整篇「不是A，是B」4 次、g4 3 次（上限 2），
    一条 finding 都没出。开关只是让出口能各走各的，判据本身没动。
    """
    charts = charts or {}
    contract = doc.contract if contract is None else contract
    findings: list[dict] = []

    if not doc.cards:
        findings.append({"kind": "cards:none",
                         "reason": "没有解析出任何主题卡（格式标记缺失或模型跑题）",
                         "severity": "fatal", "card": ""})
        return findings

    low, high = card_range(charts)
    if not low <= len(doc.cards) <= high:
        findings.append({"kind": "shape:card_count",
                         "reason": f"主题卡 {len(doc.cards)} 张，契约要求 {low}–{high} 张",
                         "severity": "advisory", "card": ""})

    if not doc.insight:
        findings.append({"kind": "shape:no_insight", "reason": "缺一句话洞察",
                         "severity": "advisory", "card": ""})
    else:
        if len(doc.insight) > INSIGHT_MAX:
            findings.append({"kind": "shape:long_insight",
                             "reason": f"洞察句 {len(doc.insight)} 字，契约要求 ≤{INSIGHT_MAX} 字",
                             "severity": "advisory", "card": ""})
        # 洞察句现在**要求**带术语（P5-108：`术语：断语`），所以这条判据只在
        # 没有按新格式写时才查术语：
        #   · 带「：」→ 是新体例的术语位，术语是本意，不判；
        #   · 不带「：」→ 仍是旧式大白话，出现术语说明它没解释，照旧判。
        if "：" not in doc.insight and ":" not in doc.insight:
            jargon = [word for word in JARGON_WORDS if word in doc.insight]
            jargon += [hit.group(0) for pattern in JARGON_PATTERNS
                       for hit in [pattern.search(doc.insight)] if hit]
            if jargon:
                findings.append({"kind": "insight:jargon",
                                 "reason": f"洞察句里出现术语：{'、'.join(jargon)}",
                                 "severity": "advisory", "card": ""})

    if not doc.boundary:
        findings.append({"kind": "shape:no_boundary",
                         "reason": "没有写边界声明（时间精度 / 宫位 / 行运倾向）",
                         "severity": "advisory", "card": ""})

    plan_issues = plan_findings(doc, focus_label)
    if contract == "term_v1":
        # 新合同不再要求每张卡条数不同；计划与实写的对账仍保留。
        plan_issues = [f for f in plan_issues if f.get("kind") != "plan:uniform"]
    findings.extend(plan_issues)
    # 读者可见文本里的内部语言（P5-55）：**整篇一条**，排在逐卡那半之外——
    # 所以 `per_card=False` 时照跑。出口是 `answer._doc_level_findings` 的
    # `SEG_FORM` 黄条（P5-40 建的那条路），逐卡事件不再各报一遍。
    findings.extend(_doc_internal_language_problems(doc))
    if per_card:
        for card in doc.cards:
            findings.extend(check_card(card, charts, contract=contract,
                                       allowed_judgment_ids=allowed_judgment_ids))

    # 句式复用要看整份文档：单卡内部只有一次，骨架复用是跨卡发生的。
    for name, count in frame_counts(doc).items():
        if count > FRAME_MAX:
            findings.append({
                "kind": "card:repeated_frame",
                "reason": (f"「{name}」这个句式全文用了 {count} 次（上限 {FRAME_MAX} 次）："
                           "同一个骨架反复出现，读者读到的就是模板"),
                "severity": "advisory", "card": "",
            })
    # 跨卡复用同一段原文（P5-50）：与上面那条同一个理由——它也是**跨卡**才出现的
    # 问题（每张卡自己只引了一次）。所以它挂在整篇这一半，`per_card=False` 时照跑。
    findings.extend(_padding_reuse_problems(doc, charts))
    return findings


def metrics(doc: CardsDoc, text: str, charts: dict | None = None, *,
            focus_label: str = "") -> dict:
    """给内容质量看的几个数：锚点密度、负向词、通用句、卡数。

    这些数进 `done` 事件的 plan，既能给界面显示，也能被 `_tools/` 的脚本抓出来
    做跨次对比（"同一份出生信息两次解读是否矛盾"就是靠它）。
    """
    charts = charts or {}
    findings = check_cards(doc, charts, focus_label=focus_label)
    anchors = sum(len(card.anchors) for card in doc.cards)
    harsh = sum(text.count(word) for word in HARSH_WORDS)
    generic = sum(len(pattern.findall(text)) for pattern in GENERIC_PATTERNS)
    return {
        "cards": len(doc.cards),
        "anchors": anchors,
        "anchors_per_card": round(anchors / len(doc.cards), 2) if doc.cards else 0.0,
        "harsh_hits": harsh,
        "generic_hits": generic,
        "boundary_items": len(doc.boundary),
        "findings": len(findings),
        # 给了原文、正文里一句原话都没照抄的卡数。P5-34 / P5-36 两次量到的都是 0 条
        # 逐字引文，离线脚本（`_tools/_scratch/ab_judgment.json` 那类）靠这个数
        # 跨次对账"材料送达之后到底有没有被用上"。
        "quote_misses": sum(1 for finding in findings
                            if finding.get("kind") == QUOTE_KIND),
        # 引了、但把尾巴掐掉的条数（P5-45）。与 `quote_misses` 一起看才有意义：
        # 前者是"一句没抄"，后者是"抄了半句"，两个数都在报说明写手在引，只是没引全。
        # 按原文段计数（一条卦辞被掐 = 1，一条爻辞被掐 = 1），所以它可能大于卡数。
        "quote_truncations": sum(1 for finding in findings
                                 if finding.get("kind") == QUOTE_TRUNCATED_KIND),
        # 「依据」这一格没交代的卡数（P5-46）。它单列，不与 `quote_misses` 合并：
        # 前者量"整张卡抄没抄"，这条量"依据行躲没躲"，一张卡可以只犯其中一条。
        # 这两个数一起看才能回答"契约改了之后写手有没有照做"。
        "quote_slot_missing": sum(1 for finding in findings
                                  if finding.get("kind") == QUOTE_SLOT_KIND),
        # 有盘面锚点、却一条原典判据都没挂的卡数（P5-75）。它进 `done.plan` 供离线对账，
        # 另由 `judgment_coverage_finding` 收成整份一条进自检块——数在、出口也得在。
        "judgments_missing": sum(1 for finding in findings
                                 if finding.get("kind") == JUDGMENT_NONE_KIND),
        # 正文里逐字原文占比超上限的卡数（P5-49）。与前三个数一起看才是完整的引用账：
        # "没引"（quote_misses）→"抄了半句"（quote_truncations）→"槽躲了"
        # （quote_slot_missing）→"**贴太多**"（这一条）。三个都是 0 而这条大于 0，
        # 说明契约的松紧从"不肯引"翻到了另一头——那正是 P5-47 抓到的形状。
        "quote_overweight": sum(1 for finding in findings
                                if finding.get("kind") == QUOTE_OVERWEIGHT_KIND),
        # 依据里引了但引得不值钱的条数（P5-50）：太短 / 只有吉凶断语 / 跨卡复用。
        # 与前四个数一起才是完整的引用账：没引 → 抄了半句 → 槽躲了 → 贴太多 →
        # **凑数**。前四个都归零而这条大于 0，说明写手开始"为交代而交代"——
        # 那是契约收紧之后必然出现的下一层形状（P5-46 定的三条"不许"里，
        # 此前只有"不许掐半句"可机检）。
        "quote_padding": sum(1 for finding in findings
                             if finding.get("kind") == QUOTE_PADDING_KIND),
    }


QUOTE_COVERAGE_KIND = "quote:coverage"
JUDGMENT_NONE_KIND = "judgment:none"

# ── 外文引文（P5-86）────────────────────────────────────────────────────────
#
# 只量"引号里那段**不是中文**、却出现在中文正文里"的情形。它不判对错，只做一件
# 确定的事：把那段外文从读者眼前换掉，换成"原文见《书名》"或"原文见原典依据"。
#
# 为什么必须换、而不是提示词劝：P5-84 真样本里 4 张卡有 2 张把 250 字英文抄进依据行，
# 提示词加了两轮规则仍压不住——`theme_cards.md` 另一处"能引就必引"更硬。
# 展示层（P5-85）已经把**判据块**换成中文读法，但依据行是写手自己的文字，
# 只有在这一层拦。
FOREIGN_QUOTE_RE = re.compile(
    r"原文[「“](?P<quote>[^」”]{6,})[」”](?P<tail>\s*(?:——|—|--)?\s*《[^》]+》)?")
FOREIGN_QUOTE_KIND = "quote:foreign"

# 三段式（星座/塔罗）没有卡片可挂，英文原文会直接落进正文。这条正则找两样东西：
# ① 引号里的大段英文（`"...长句..."`、「…」）；② 没有引号、但连着 60+ 字符的英文串。
# 命中就换成「原文见原典依据」——读者能在判据块里看到原文，正文不再摆英文墙。
FOREIGN_RUN_RE = re.compile(
    r"[「“\"](?P<quoted>[^」”\"]{20,})[」”\"]"
    r"|(?P<bare>(?:[A-Za-z][A-Za-z',;:\-]+\s+){10,}[A-Za-z][A-Za-z',;:\-]*)"
)

# 内部 id 漏进正文（实测：星座卡片里出现 `citation:zd.jinniu.bond`）。
# 这类串不是给读者看的，直接删掉；不删的话读者会看到一串"像代码的东西"。
INTERNAL_ID_RE = re.compile(r"citation:[A-Za-z0-9_.\-]+|\b(?:zd|bz|zw|kb|KB)\.[a-z0-9_.\-]+")


INLINE_ANCHOR_RE = re.compile(r"\[[^\[\]\n]{2,80}=[^\[\]\n]{0,80}\]")


def finalize_text(text: str) -> str:
    """落库/导出前的收尾：丢掉末尾的「依据：…」行，并保证以句末标点结束。

    为什么单独一层：模型会把证据行写在正文最后（`…\n 依据：火象两张…`），
    读者看到的是没说完的半句。收尾放在这里，模型怎么写都不会露出来。
    """
    if not text:
        return text
    lines = text.splitlines()
    while lines and re.match(r"^\s*依据\s*[：:]", lines[-1]):
        lines.pop()
    body = "\n".join(lines).strip()
    if body and body[-1] not in "。！？…」”）：）】":
        cut = max(body.rfind(mark) for mark in "。！？…")
        if cut > 0:
            body = body[:cut + 1].rstrip()
    return body


def strip_inline_anchors(text: str) -> str:
    """删掉正文里内联的锚点（`[塔罗.位置.未来.牌=宝剑四]`）。

    为什么要删：锚点是给"可核对"用的，应该待在「依据：」行；写进正文后，
    读者读到的是 `…更容易先收着信息[星座.太阳.星座=天蝎]` 这种半句代码，
    打分里"看不懂"就是它。证据本身在事件/判据里还在，不会丢。
    """
    if not text:
        return text
    cleaned = INLINE_ANCHOR_RE.sub("", text)
    cleaned = re.sub(r"[（(]\s*[）)]", "", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([，。；：！？])", r"\1", cleaned)
    cleaned = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", cleaned)
    return cleaned.strip()


def strip_internal_ids(text: str) -> str:
    """删掉正文里的内部 id（`citation:zd.jinniu.bond` 这类），只用于**落库/报告**。

    为什么不在逐段落笔时删：`internal_language` 判据要靠这些 id 才能报出来；
    先删后判等于把判据弄哑。读者不看直播事件里的半秒，落库这一层删干净就够。
    """
    if not text:
        return text
    cleaned = INTERNAL_ID_RE.sub("", text)
    cleaned = re.sub(r"[（(]\s*[）)]", "", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


def scrub_foreign_runs(text: str) -> tuple[str, int]:
    """把正文里成段的英文换成「原文见原典依据」。返回（新文本, 替换条数）。

    与 `scrub_foreign_quotes` 的分工：那个只处理 `原文「…」` 这种带标记的引用，
    这个处理"模型自己把英文抄进正文"——塔罗实测 383 字符一句，判据只记不改。

    注意：这里**不删内部 id**（`citation:zd.*`）。id 是判据要报的东西，
    在逐段落笔时删掉会让"内部语言"这条判据永远量不到；清理放在落库/报告那一层
    （`strip_internal_ids`）。
    """
    if not text:
        return text, 0
    count = 0

    def _replace(match: re.Match) -> str:
        nonlocal count
        body = match.group("quoted") or match.group("bare") or ""
        if not _mostly_foreign(body):
            return match.group(0)
        count += 1
        return "原文见原典依据"

    return FOREIGN_RUN_RE.sub(_replace, text), count


# 「软句式」（P5-103）：用户实测点名"软绵绵"的三种开头/结构。
# 它们是心理疏导腔，主语是"你的感受"而不是盘面事实，换个人也成立。
SOFT_FRAMES: tuple[str, ...] = (
    "你不是不想", "你不是不", "不是不想", "其实你", "你总是", "你总是把",
    "你要学会", "你需要学会", "你要试着", "你该",
)

# 盘面行里"算术语"的词：星曜、宫位、十神、卦象。用来判"每个术语是不是都有自己的括号白话"
# （P5-99）。宁可少收：收进常用词会让判据天天误报，那它就变成了背景噪音。
TERM_RE = re.compile(
    r"太阳|月亮|水星|金星|火星|木星|土星|天王星|海王星|冥王星|北交点|南交点"
    r"|紫微|天机|武曲|天同|廉贞|天府|太阴|贪狼|巨门|天相|天梁|七杀|破军"
    r"|文昌|文曲|左辅|右弼|禄存|擎羊|陀罗|铃星"
    r"|第[一二三四五六七八九十]{1,2}宫|上升|天顶"
    r"|日主|正官|七杀|正印|偏印|正财|偏财|食神|伤官|比肩|劫财"
    r"|命宫|财帛宫|夫妻宫|官禄宫|疾厄宫|迁移宫|福德宫|田宅宫|子女宫|父母宫|兄弟宫|仆役宫"
    r"|本卦|变卦|互卦|动爻|体卦|用卦"
)

# 宫位两种叫法：星盘说"第七宫"，紫微说"夫妻宫"。比较重复时先归一，
# 否则「第七宫太阳」与「夫妻宫太阳化禄」会被判成两颗不同的星。
_HOUSE_ALIAS = {
    "第一宫": "命宫", "第二宫": "财帛宫", "第三宫": "兄弟宫", "第四宫": "田宅宫",
    "第五宫": "子女宫", "第六宫": "疾厄宫", "第七宫": "夫妻宫", "第八宫": "疾厄宫",
    "第九宫": "迁移宫", "第十宫": "官禄宫", "第十一宫": "福德宫", "第十二宫": "父母宫",
}


def _canon_house(text: str) -> str:
    for number, palace in _HOUSE_ALIAS.items():
        text = text.replace(number, palace)
    return text


def _mostly_foreign(text: str) -> bool:
    """汉字占比 <10% 就算外文（与 `judgment_cards._lang_of` 同一口径）。"""
    text = (text or "").strip()
    if not text:
        return False
    han = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    return han / max(1, len(text)) < 0.1


def scrub_foreign_quotes(text: str) -> tuple[str, int]:
    """把正文里的外文原句换成「原文见《书名》」。返回（新文本, 替换条数）。

    为什么不是删掉整句：写手写那句是为了交代出处；删了出处就没了。
    保留书名、去掉读者读不懂的那段外文，是这个产品一贯的取舍
    （docs/70 §10 第 1 错：英文原文进中文正文）。
    """
    if not text or "原文" not in text:
        return text, 0
    count = 0

    def _replace(match: re.Match) -> str:
        nonlocal count
        if not _mostly_foreign(match.group("quote")):
            return match.group(0)
        count += 1
        tail = re.sub(r"^(?:——|—|--)\s*", "", (match.group("tail") or "").strip())
        return f"原文见{tail}" if tail else "原文见原典依据"

    return FOREIGN_QUOTE_RE.sub(_replace, text), count
JUDGMENT_COVERAGE_KIND = "judgment:coverage"


def judgment_coverage_finding(facts: dict) -> dict | None:
    """把「几张卡没挂原典判据」收成**整份一条**，供自检块显示（P5-75）。

    为什么不再让它只进 `card.style`：`card.style` 没有界面位，读者拿到的卡片上
    既没有「原典依据」入口、也没有任何说明——看起来就像"这张卡本来就只讲盘面"，
    而事实是"它本该挂一条出处，没挂上"。这跟 `quote:coverage` 是同一类缺口：
    数一直有，读者一个字看不到。

    为什么整份一条、不逐卡：P5-70 的真样本里 3 张卡有 1 张没判据（约三分之一）。
    逐卡报就是三分之一的卡挂一条黄条，一份解读四五张卡立刻刷屏；而读者需要知道的
    只是"这一篇有几张卡没出处"。形态与 `quote:coverage` / `quality:internal_language` 一致。

    为什么 0 时不出：全挂上了是常态。给常态也发一条，等于每天亮一盏"一切正常"的灯，
    读者很快学会忽略它。

    措辞里不出现 `judgment:none` 这类内部字段名（P5-54）：读者看到的是
    "几张卡没有原典判据"，不是 kind。
    """
    facts = facts or {}
    total = int(facts.get("cards") or 0)
    missing = int(facts.get("judgments_missing") or 0)
    if not missing:
        return None
    where = f"{total} 张卡里有 " if total else ""
    detail = (f"{where}{missing} 张只有盘面依据、没有原典判据："
              "这些卡的结论能核到「盘面值对不对」，核不到「凭什么这么判」。"
              "这一条只记录，不改写正文。")
    return {
        "kind": JUDGMENT_COVERAGE_KIND,
        "severity": "advisory",
        # `reason` 与 `detail` 同文：`ev.segment`/`summarize` 读 `reason`，自检块读 `detail`。
        "reason": detail,
        "detail": detail,
    }


def quote_coverage_finding(facts: dict) -> dict | None:
    """把「引文质量」的四个计数收成**整份一条**，供自检块显示（P5-66）。

    为什么要有它：`quote_misses` / `quote_truncations` / `quote_overweight` /
    `quote_padding` 这四个数一直只活在 `done.plan` 里——view 没有字段、前端没有类型、
    组件没有位置（`docs/69` §2 的断点）。它们量的正是这几批投入最大的方向，
    结果只有开发看得见；读者看不到「这一篇引了几句原话、有没有掐半句」。

    为什么整份一条、而不是逐卡：与 `quality:internal_language` 同一个理由（P5-55）。
    逐卡报就是每张卡一条黄条，一份解读五六张卡立刻变成刷屏；而读者需要知道的
    只是"这一篇在引用上有没有问题"。所以收成一条，detail 里把几个数分开写清。

    为什么只在这四个数**非零**时才出：0 不是问题，是常态（实测 14 份样本里多数是 0）。
    给常态也发一条，就是每天亮一盏"一切正常"的灯——读者会很快学会忽略它。

    措辞里不出现 `quote_misses` 这类内部字段名（P5-54 立的规矩）：读者看到的是
    「几张卡没引到原文」，不是字段名。
    """
    facts = facts or {}
    cards = int(facts.get("cards") or 0)
    misses = int(facts.get("quote_misses") or 0)
    truncations = int(facts.get("quote_truncations") or 0)
    overweight = int(facts.get("quote_overweight") or 0)
    padding = int(facts.get("quote_padding") or 0)
    parts = []
    if misses:
        where = f"{cards} 张卡里有 " if cards else ""
        parts.append(f"{where}{misses} 张既没引到原文、也没写弃权语")
    if truncations:
        parts.append(f"{truncations} 处引用只抄了半句（后面被掐掉了）")
    if overweight:
        parts.append(f"{overweight} 张卡的正文里贴了过多原文，读起来像摘抄")
    if padding:
        parts.append(f"{padding} 处引的是只有吉凶的短句，或与他人重复的同一句，撑不起结论")
    if not parts:
        return None
    detail = "；".join(parts) + "。这一条只记录，不改写正文。"
    return {
        "kind": QUOTE_COVERAGE_KIND,
        "severity": "advisory",
        # `reason` 与 `detail` 同文：整篇级出口（`ev.segment` / `summarize`）读 `reason`，
        # 自检块读 `detail`。少一个键就是 `KeyError`——实测就是这么炸的（25 条红）。
        "reason": detail,
        "detail": detail,
    }
