# -*- coding: utf-8 -*-
"""方向（focus）→ 看什么、发什么材料、标题只能取哪些术语。

为什么单开一个模块：这三件事必须**同源**——
- 选材（`judgment_cards.cards_from`）按 topic 过滤；
- 提示词（`llm_writer`）按方向注入「只看/不看/一句话」；
- 判据（`cards.check_card`）按方向白名单判断标题术语是否越界。

三处各写一份，迟早漂移：改了白名单忘了提示词，模型就永远踩不到新词。
所以白名单只在这里写一次，另外三处都从这张表读。

## 方向块按体系分源（docs/78 H3）

`llm_writer.build_messages` 以前对本仓四个入口**无条件**注入同一份词表，而那份是按
命盘写的（事业首词"官禄宫"、感情首词"夫妻宫"）。三个后果都不是理论：

- **卦**：`prompts/gua_cards.md:8-11` 明令不许出现紫微宫位/十神，注入的方向块却在教它说
  "官禄宫"——实测洞察里就出现了"官禄宫：互卦蹇在前…"（docs/78b）；
- **星座**：`prompts/chat_system.md:44-48` 明令不许提宫位/相位/上升，注入的却是
  "夫妻宫/第七宫"，整段成了死文本（docs/78a）；
- **塔罗**：牌面没有宫位，那段字对它是无效文本，focus 只剩一个 `intent.domain`（docs/78c）。

所以词表按体系拆成四份（`FOCUS_BRIEF_BY_MODE`），由调用方交出体系键；**交不出体系就不注入**
——宁可不给方向，也不给一段别的体系的话（`brief_for` 的默认返回是空串，理由见该函数）。

四个体系的词域（与各自的契约同源，不是这里另立一套）：

| mode | 词域 | 契约 |
|---|---|---|
| `chart` | 日主/十神/格局/宫位/行星/相位（八字·紫微·星盘） | `chat_system.md` + `theme_cards.md` |
| `gua` | 本卦/互卦/变卦/动爻/体用/生克（梅花） | `gua_cards.md:8-11` 的禁词表 |
| `zodiac` | 太阳星座/日期区间/元素/模式/守护星 | `chat_system.md:38-48` |
| `tarot` | 大·小阿卡纳/正逆位/牌阵位置/花色 | `theme_cards.md` 的牌面字段 |

### 一处同类泄漏没在本轮修（Fact，供下一轮排期）

`build_messages` 的系统提示里还有一段 `prompt_builder.ANCHOR_WRITING_RULES`，它的反例里
写着「夫妻宫」（`prompt_builder.py:172`），而且对卦/星座**同样注入**（`anchor_rules` 只按
合盘/塔罗换行，其余一字不改）。那是全仓锚点写法的正反例，删一句会牵动所有入口的锚点
约束，不在这轮授权里。所以 `tests/test_focus_by_mode.py` 的断言只扫**注入的方向块**，
不扫整份系统提示——否则它会红在一处本轮不打算改的地方。

## `off_focus_terms` 的接线状态（docs/78 H3 的最后一条）

判据本体在这里，出口有两处，**都已接上**（P5-128 更新，此前 docstring 说"没接"是旧账）：

1. **写手指标**：`llm_writer.LLMWriter.insight()` 写完洞察句后检查，命中只记一条
   advisory 进 `last_meta["focus"]["off_terms"]`，**不改写、不降级**；
2. **读者可见**：`answer._focus_form_finding()` 把全部卡片标题拼起来判一次，命中进
   `SEG_FORM` 黄条 → 页脚「本篇自检」（`ReadingView` 的 `SelfCheckFold`）。

逐卡那条（`cards.check_card` 的 `focus:off_terms`）仍在，但它只进卡片事件的 `style`
数组，界面不渲染——它的用途是"指出是哪一张卡"，给人看的是整篇那一条。

**仍只在 `mode="chart"` 上跑**：`FOCUS_TERMS` 只有命盘一份词表（八字/紫微/星盘词），
别的体系没有"方向白名单"可对照。硬在卦上跑，会把每一个正常出现的梅花术语都判成
"越界"——那不是判据，是噪声。卦/星座/塔罗的跨体系禁词由各自的契约与
`cards.check_card` 的 jargon 判据负责（docs/78b P0-2、docs/78a 发现 7）。
"""

from __future__ import annotations

# 方向 → 知识库 topic（None = 不筛，全部主题）；括号里的第二项是"相邻主题"，
# 只在本方向主材料不足 3 条时才用——不拿无关主题凑数，但也不能只剩 1 张卡。
FOCUS_TOPICS: dict[str, tuple[str, ...] | None] = {
    # 性格不再进任何方向（方案 R）：它是"六个方向同一个味"的来源，
    # 只留给「整体」——那里问的本来就是"这是个什么人"。
    "overall": None,
    # 事业/财运不再共用「事业+财务」两套：那样两个方向拿到的是同一批卡，
    # 只是问题不同。现在各取自己那一套，缺的用 `direction_evidence` 补通行说法。
    "career": ("事业",),
    "love": ("关系",),
    "money": ("财务",),
    "academic": ("学业", "表达"),
    "study": ("表达", "迁移"),
}

# 方向 → 标题术语白名单（只用于判据；提示词里写的是同一批词）。
# **这张表只有命盘一份**：它是 `off_focus_terms` 的"已知术语宇宙"，
# 也是 `cards.check_card` 判断"标题术语越界"的依据（docs/78b P1-1 提到卦需要自己的那一份）。
FOCUS_TERMS: dict[str, tuple[str, ...]] = {
    "overall": ("日主", "旺衰", "格局", "喜用", "命宫", "上升", "太阳", "月亮"),
    "career": ("格局", "正官", "七杀", "伤官", "食神", "财星", "官禄宫", "迁移宫",
               "天顶", "土星", "大运"),
    "love": ("夫妻宫", "正官", "财星", "禄存", "天马", "太阳", "太阴", "日支",
             "第七宫", "金星", "月亮"),
    "money": ("正财", "偏财", "禄存", "太阴", "财帛宫", "田宅宫", "第二宫", "第八宫", "木星"),
    "academic": ("正印", "偏印", "食神", "伤官", "文昌", "文曲", "命宫", "第三宫", "第九宫", "水星"),
    "study": ("食神", "伤官", "迁移宫", "驿马", "天马", "第九宫", "木星", "天王星"),
}

# 四个入口（与 `oneshot.MODES_SUPPORTED` 同一个键集）。这张元组只用于校验与测试：
# `brief_for` 不靠它判断"是不是有效体系"，而是直接查 `FOCUS_BRIEF_BY_MODE`
# ——多维护一份白名单就多一个漂移点。
FOCUS_MODES: tuple[str, ...] = ("chart", "gua", "zodiac", "tarot")


def _block(only: str, avoid: str, insight: str, one_line: str) -> str:
    """方向块的四行。四份词表共用同一个块形：调用方追加的位置与标题都只有一处。"""
    return (f"【本方向只看】{only}\n"
            f"【本方向不看】{avoid}\n"
            f"【洞察只用】{insight}\n"
            f"【一句话】{one_line}")


# ── 命盘（八字 / 紫微 / 星盘）──────────────────────────────────────────────────
# 这一份是 P5-111 的原文，一字未改：它的词域与 `chat_system.md` 的白名单同源，
# 也是 docs/65 里 `FOCUS_BRIEF` 指的那一张表（现在的位置是 `FOCUS_BRIEF_BY_MODE["chart"]`）。
FOCUS_BRIEF_CHART: dict[str, str] = {
    "overall": (
        "【本方向只看】日主、旺衰、格局、喜用；命宫与三方；上升与日月。\n"
        "【本方向不看】单颗星的细枝末节；不预测具体事件。\n"
        "【洞察只用】三盘结构里最反常识的那一点（可以是格局，也可以是命宫/上升）。\n"
        "【一句话】整体看的是结构，不是某一个主题的细节。"
    ),
    "career": (
        "【本方向只看】格局、正官、七杀、财星、大运；官禄宫、迁移宫；天顶、土星。\n"
        "【本方向不看】亲密关系细节、家庭分工；不写\"适合什么行业\"这种无来源的断言；"
        "不写钱从哪进、怎么留住（那是财运方向的问题）。\n"
        "【洞察只用】官禄宫、天顶、格局、大运这类**事业位**的词——不要用七杀/伤官这类通用性格词"
        "当洞察（它们是每张卡都会出现的底色）。\n"
        "【一句话】事业看的不是\"是什么人\"，而是\"在什么结构里能拿到位置\"。"
    ),
    "love": (
        "【本方向只看】夫妻宫、正官、财星、太阳、太阴、日支；第七宫、金星、月亮。\n"
        "【本方向不看】理财建议、职业路径；不写\"什么时候遇到\"。\n"
        "【洞察只用】夫妻宫、太阳、太阴、金星、第七宫这类**关系位**的词。\n"
        "【一句话】感情看的是\"怎么靠近、怎么确认\"，不是\"你适合谁\"。"
    ),
    "money": (
        "【本方向只看】正财、偏财、禄存、太阴；财帛宫、田宅宫；第二宫、第八宫、木星。\n"
        "【本方向不看】感情判断、健康建议；不给投资标的。\n"
        "【洞察只用】财帛宫、禄存、太阴、正财/偏财这类**财位**的词。\n"
        "【一句话】财运看的是\"钱的入口与留存\"，不是\"能赚多少\"。"
    ),
    "academic": (
        "【本方向只看】正印、偏印、食神、伤官、文昌、文曲、命宫；第三宫、第九宫、水星。\n"
        "【本方向不看】职场晋升、婚恋；不承诺\"考得上\"。\n"
        "【洞察只用】文昌、文曲、印星、科名这类**学业位**的词——不要用七杀/伤官当洞察。\n"
        "【一句话】学业看的是\"吸收与输出\"，不是\"聪明不聪明\"。"
    ),
    "study": (
        "【本方向只看】食神、伤官、迁移宫、驿马、天马；第九宫、木星、天王星。\n"
        "【本方向不看】具体职业选择、收入数字。\n"
        "【洞察只用】迁移宫、驿马、食伤、第九宫这类**变化位**的词。\n"
        "【一句话】成长看的是\"靠什么长出新东西\"，不是\"应该变成什么样\"。"
    ),
}

# ── 梅花（卦）─────────────────────────────────────────────────────────────────
# 词域照抄 `prompts/gua_cards.md:8-11`：能用的只有本卦/互卦/变卦/动爻/体用/生克/五行。
# "不看"那一行点的是**体系与概念类别**，不点具体宫位名——理由有两条：
#   ① 具体的禁词表在 `gua_cards.md:9-11` 里，这里再抄一份就是第二个真源；
#   ② docs/78b:309 批的正是"方向块本身变成一份别的体系的名词表"：一段写满
#      "官禄宫/夫妻宫/七杀/天顶"的"禁止"句，字面上仍然是那些词（模型对否定句的
#      抵抗力比我们想的低），而读者/复核脚本 grep 到的也是那些词。
_GUA_ONLY = "本卦、互卦、变卦、动爻；体、用、体用；生克（体生用/用生体/体克用/用克体）与五行"
_GUA_AVOID = (
    "六亲、六神、世应、纳甲、旬空、伏神（六爻）；日主、十神、大运（八字）；"
    "上升、相位（占星）；主星、四化、宫位、本命盘（紫微/星盘）"
    "——这一卦里没有这些体系的东西，一个词都不许借"
)
_GUA_INSIGHT = (
    "一句画面，不写术语：本卦/互卦/变卦/动爻/体用/生克都不许进洞察句"
    "——第一眼要让读者看到自己，不是看到行话"
)

FOCUS_BRIEF_GUA: dict[str, str] = {
    "overall": _block(
        only=_GUA_ONLY,
        avoid=_GUA_AVOID + "；不预测具体事件、具体时间。",
        insight=_GUA_INSIGHT,
        one_line="整体看的是这一卦给出的结构（体用谁生谁、动爻落在哪一步），不是\"你是什么人\"。",
    ),
    "career": _block(
        only="变卦（走向）、用卦（所问的事）、体卦（自己）、动爻（变量）；"
             "生克方向——体生用是耗，用生体是得助",
        avoid=_GUA_AVOID + "；不写行业名、职位名、公司名，也不写\"你适合什么行业\"这种无来源的断言。",
        insight=_GUA_INSIGHT,
        one_line="事业看的是\"这件事上谁耗谁、动爻落在哪一步\"，不是\"什么行业适合你\"。",
    ),
    "love": _block(
        only="用卦（对方/这件事）、体卦（自己）、生克方向、动静（爻动＝有变化）、变卦（走向）",
        avoid=_GUA_AVOID + "；不写具体的人、相遇时间、婚期，也不写\"他还回不回来\"。",
        insight=_GUA_INSIGHT,
        one_line="感情看的是\"靠近时谁生谁、变化从哪一爻起\"，不是\"你们配不配\"。",
    ),
    "money": _block(
        only="体用生克（用生体＝进、体生用＝出）、变卦、动爻、动静",
        avoid=_GUA_AVOID + "；不写金额、不给投资标的与买卖点。",
        insight=_GUA_INSIGHT,
        one_line="财运看的是\"钱的进出方向与留存\"，不是\"能赚多少\"。",
    ),
    "academic": _block(
        only="本卦（当下）、互卦（过程）、变卦（结果）、动爻（转折点）、体用生克",
        avoid=_GUA_AVOID + "；不写分数、名次，不承诺\"考得上\"。",
        insight=_GUA_INSIGHT,
        one_line="学业看的是\"这一步的吸收与输出顺不顺\"，不是\"聪明不聪明\"。",
    ),
    "study": _block(
        only="变卦（去向）、动爻（起点）、互卦（过程中的助力）、体用生克",
        avoid=_GUA_AVOID + "；不写具体职业选择与收入数字。",
        insight=_GUA_INSIGHT,
        one_line="成长看的是\"哪一爻先动、靠什么松动\"，不是\"应该变成什么样\"。",
    ),
}

# ── 太阳星座 ─────────────────────────────────────────────────────────────────
# 这一入口**没有出生时刻**（`api/schemas.py` 的 `zodiac_sign` 就只是一个星座名），
# 所以行星/宫位/相位/上升在数据里根本不存在。`chat_system.md:44` 的"不许提"与
# `rules_zodiac.py` 的"不写本命盘才有的东西"是同一件事，这里只是把词域交给模型。
# 同 gua：不点具体宫位名（"第七宫"这种词出现在方向块里，读者/脚本 grep 到的就是它）。
_ZODIAC_ONLY = "太阳星座、日期区间；元素（火土风水）、模式（本位/固定/变动）、守护星、三条优势与那个盲点"
_ZODIAC_AVOID = (
    "宫位、相位、上升、月亮、行星（这一入口只有太阳星座，写出来就是假盘）；"
    "八字、紫微、梅花、塔罗的术语一律不用——它们在这张表里没有对应的事实"
)
_ZODIAC_INSIGHT = "太阳星座、元素、模式、守护星这类盘里真有的事实，并且每个术语跟一句白话"

FOCUS_BRIEF_ZODIAC: dict[str, str] = {
    "overall": _block(
        only=_ZODIAC_ONLY,
        avoid=_ZODIAC_AVOID + "；不写具体事件与时间。",
        insight=_ZODIAC_INSIGHT,
        one_line="整体看的是这一个星座的通用底色，不是你的本命盘。",
    ),
    "career": _block(
        only="元素（火＝先动手、土＝先立规矩、风＝先说清、水＝先感受）、"
             "模式（本位开新/固定啃深/变动换法）、守护星",
        avoid=_ZODIAC_AVOID + "；不写\"适合什么行业\"——太阳星座在事业上只能作旁证。",
        insight=_ZODIAC_INSIGHT,
        one_line="事业这一层只能给\"怎么出力\"的倾向，给不了\"该进哪个行业\"。",
    ),
    "love": _block(
        only="元素、模式、三条优势与盲点、守护星；这个星座在靠近人时的默认动作",
        avoid=_ZODIAC_AVOID + "；不写\"什么时候遇到\"，也不写\"谁是你的正缘\"。",
        insight=_ZODIAC_INSIGHT,
        one_line="感情看的是\"靠近人时的默认动作\"，不是\"谁是你的正缘\"。",
    ),
    "money": _block(
        only="元素（固定＝留存、变动＝流动）、模式、那个盲点、守护星",
        avoid=_ZODIAC_AVOID + "；不给投资标的与买卖点。",
        insight=_ZODIAC_INSIGHT,
        one_line="财务看的是\"钱在你这里怎么进、怎么留\"，不是\"能赚多少\"。",
    ),
    "academic": _block(
        only="模式（本位＝开新、固定＝啃深、变动＝换法）、元素、守护星",
        avoid=_ZODIAC_AVOID + "；不承诺\"考得上\"。",
        insight=_ZODIAC_INSIGHT,
        one_line="学业看的是\"吸收与输出\"的倾向，不是\"聪明不聪明\"。",
    ),
    "study": _block(
        only="元素、模式、那个盲点、守护星",
        avoid=_ZODIAC_AVOID + "；不写具体职业与收入。",
        insight=_ZODIAC_INSIGHT,
        one_line="成长看的是\"靠什么长出新东西\"，不是\"应该变成什么样\"。",
    ),
}

# ── 塔罗 ─────────────────────────────────────────────────────────────────────
# 牌面能给的只有：哪张牌、正位还是逆位、落在哪个位置、花色/元素、大牌占比与逆位张数
# （后两项是 `analysis` 里的可核对事实，见 `llm_writer.TAROT_KEYS`）。
# 别的体系一个词都不许进来：牌面没有宫位，也没有日主。
_TAROT_ONLY = ("大阿卡纳/小阿卡纳、正位/逆位、牌阵位置（现在/阻碍/走向）、"
               "花色（权杖/圣杯/宝剑/星币）与元素、逆位张数与大牌占比")
_TAROT_AVOID = (
    "宫位、相位、上升、行星（牌面没有）；日主、十神、大运（八字）；"
    "主星、四化（紫微）；本卦、互卦、变卦、动爻、体用（梅花）——塔罗只认牌面给过的东西"
)
_TAROT_INSIGHT = "只用牌名、正逆位、位置这类盘里真有的东西；牌义要能回到抽到的那张牌上"

FOCUS_BRIEF_TAROT: dict[str, str] = {
    "overall": _block(
        only=_TAROT_ONLY,
        avoid=_TAROT_AVOID + "；不写具体日期、具体人名与金额。",
        insight=_TAROT_INSIGHT,
        one_line="整体看的是\"这一副牌把问题摆成了什么结构\"，不是\"命运如何\"。",
    ),
    "career": _block(
        only="牌阵位置（现在＝手上的资源、阻碍＝卡点、走向＝趋势）、"
             "大阿卡纳（结构性变化）与小阿卡纳（日常操作）、正逆位",
        avoid=_TAROT_AVOID + "；不写行业名、职位名、公司名。",
        insight=_TAROT_INSIGHT,
        one_line="事业看的是\"这一手牌里哪张是结构、哪张是日常\"，不是\"该选哪条路\"。",
    ),
    "love": _block(
        only="位置、正逆位、花色（圣杯＝情感、宝剑＝言语、权杖＝行动、星币＝实际投入）",
        avoid=_TAROT_AVOID + "；不写对方真实想法（牌面没有），也不写婚期。",
        insight=_TAROT_INSIGHT,
        one_line="感情看的是\"你现在在哪个位置出牌\"，不是\"他心里到底怎么想\"。",
    ),
    "money": _block(
        only="花色（星币＝实际资源）、正逆位、位置、大牌占比",
        avoid=_TAROT_AVOID + "；不写金额、标的与买卖点。",
        insight=_TAROT_INSIGHT,
        one_line="财务看的是\"资源的进出与留存\"，不是\"能赚多少\"。",
    ),
    "academic": _block(
        only="位置、正逆位、大牌（结构性转变）、花色（宝剑＝思路、星币＝练习量）",
        avoid=_TAROT_AVOID + "；不写分数、名次，不承诺\"考得上\"。",
        insight=_TAROT_INSIGHT,
        one_line="学业看的是\"这一步在吸收还是在输出\"，不是\"聪明不聪明\"。",
    ),
    "study": _block(
        only="位置、正逆位、大阿卡纳（结构性转变）、花色",
        avoid=_TAROT_AVOID + "；不写具体职业与收入。",
        insight=_TAROT_INSIGHT,
        one_line="成长看的是\"哪张牌在动\"，不是\"应该变成谁\"。",
    ),
}

# 体系 → 方向 → 注入提示词的那一块。**没有默认项**：查不到就是不注入（见 `brief_for`）。
FOCUS_BRIEF_BY_MODE: dict[str, dict[str, str]] = {
    "chart": FOCUS_BRIEF_CHART,
    "gua": FOCUS_BRIEF_GUA,
    "zodiac": FOCUS_BRIEF_ZODIAC,
    "tarot": FOCUS_BRIEF_TAROT,
}

# 方向术语越界的 finding kind（advisory）。名字按 `cards.check_card` /
# `segment_check` 的既有风格取（`质量类` 用 `quality:`、`风格类` 用 `style:`），
# 这里单开一个 `focus:` 前缀：它量的既不是文风也不是事实，是"方向对不对得上"。
FOCUS_OFF_KIND = "focus:off_terms"


def topics_for(focus: str | None) -> tuple[str, ...] | None:
    return FOCUS_TOPICS.get(focus or "", None)


def _derived_terms(focus: str) -> tuple[str, ...]:
    """本方向问题里点名的术语也算本方向可用：白名单不再手写第二份。

    O3 要求「大运 + 流年」、S4 要求「大运 + 流年 + 迁移」，而手写白名单里没有
    「大运」——实测真实卡「乙酉大运」在 overall/study 各吃一条 `focus:off_terms`
    （P5-128）。这里从 `DIRECTIONS[*]["fields"]` 里取**已知术语宇宙**中出现的词补进
    本方向，判据与问题清单因此同源：改问题字段，白名单跟着变。
    """
    from engine.reading.directions import questions_for

    known = {term for terms in FOCUS_TERMS.values() for term in terms}
    extra: list[str] = []
    for item in questions_for(focus):
        fields = item.get("fields") or ""
        for term in sorted(known):
            if term in fields and term not in extra:
                extra.append(term)
    return tuple(extra)


def terms_for(focus: str | None) -> tuple[str, ...]:
    """本方向允许出现的命盘术语：手写白名单 + 问题字段里点名的术语。"""
    base = FOCUS_TERMS.get(focus or "", ())
    if not base:
        return ()
    return base + tuple(term for term in _derived_terms(focus) if term not in base)


def brief_for(focus: str | None, mode: str | None = None) -> str:
    """某体系某方向的方向块；**体系缺失或认不出 → 空串（调用方因此不注入）**。

    为什么默认返回空而不是回落 chart：回落等于把 bug 写进默认值。四个入口里只有
    `chart` 的术语域是命盘，卦/星座/塔罗拿到命盘词表的后果已经实测过（docs/78 H3）：
    卦的洞察里出现"官禄宫"、星座整段成了死文本。**宁可不给方向，也不给错的体系**。
    """
    return FOCUS_BRIEF_BY_MODE.get(mode or "", {}).get(focus or "", "")


def off_focus_terms(text: str, focus: str | None) -> list[str]:
    """文本里出现、但不属于本方向白名单的术语（空列表 = 没有越界）。

    `FOCUS_TERMS` 只有命盘一份，所以这条判据的语义是"**命盘术语**用错了方向"，
    不是"跨体系禁词"（后者是各体系契约与 `cards.check_card` 的事）。
    """
    allowed = terms_for(focus)
    if not allowed:
        return []
    known = {term for terms in FOCUS_TERMS.values() for term in terms}
    return sorted({term for term in known if term in (text or "") and term not in allowed})


def off_focus_finding(text: str, focus: str | None) -> dict | None:
    """把上面的判据包装成一条 advisory finding（没有越界 → None）。

    形状照 `cards.check_card` / `segment_check` 的 finding 写（`kind`/`severity`/`reason`），
    这样接进那两处不需要再翻译一次。今天唯一的调用点是 `llm_writer.LLMWriter.insight`，
    它把命中的 `terms` 记进写手指标；用户可见的出口还没接（理由见模块 docstring）。
    """
    hits = off_focus_terms(text, focus)
    if not hits:
        return None
    return {
        "kind": FOCUS_OFF_KIND,
        "severity": "advisory",
        "terms": hits,
        "reason": "这句话里出现了不属于本方向的术语：" + "、".join(hits),
    }
