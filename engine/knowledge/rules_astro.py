"""星盘的知识条目（Tetrabiblos 的行星性质与宫位主题）。

## 这一批解决什么

星盘（`engine/astro`）此前**一条知识条目都没有**：盘面能算出落座、落宫、相位，
报告里却挂不上任何 `[citation:astro.…]`，所有"所以怎样"只能靠写手回忆。
底本已经在仓（`engine/knowledge/data/canon/tetrabiblos.json`，32 个索引键），
缺的正是这一层：把「土星落第七宫」这类结构查成一条可回指、带反例的读法。

## 与八字/紫微最重要的一条差别：原文只到「星性」与「宫位主题」

Tetrabiblos 讲的是行星的性质（I.IV–I.VI）、哪些位置归哪颗星（I.XX）、
以及按主题分章（财富 IV.II、地位 IV.III、职业 IV.IV、婚姻 IV.V、旅行 IV.VIII…）。
它**没有** Lilly 那种「某星落某宫主何」的逐条判读（docs/65 P5-78、docs/70 §79 都写明）。

所以这 18 条（P5-81 的 12 条 + P5-83 的 6 条）的 `claim` 是**本工具的合读**：把
「行星性质」与「宫位主题」拼成一句现代白话。这件事必须在每条 `counter` 里说出来，
不能把合读冒称原典直引——

- `citation.text` 是**索引里那一段的逐字原文**（英文，由 `_tetra()` 机器校验连续子串），
- `claim` / `counter` 是我们的白话读法，
- `direction.json` 里 36 个 (条目, 段落) 对全部判 `弱支持`（`why` 写明缺哪一环），
  于是 `provenance` 的档位停在「原典部分支持」，而不是「原典直引」。

## 写作口径

1. **第二人称、一条一件事、必须点出代价**（`"代价是"` 是这一批的机器可判护栏，
   与 `rules_zodiac.py` 同一条：巴纳姆句写不出代价）。
2. **技术词第一次出现顺手翻译**（「第七宫（伴侣与合作）」「六分相（60 度的协作相位）」）。
3. **不写宿命**：没有「一定会／注定」，只有倾向与代价。
4. `strength` 一律 `旁证`：原文只支持到星性/主题，落宫与成相的合读是我们的，
   它不能单独支撑一段结论（与能力账本 `astro.knowledge` 的「只能作旁证」同一条口径）。

## 为什么加第 4 个谓词 `("相位", …)`

用户要求 12 条里有 2 条相位类。既有三个谓词只读「行星落宫/落座」与「宫主星」，
写不出「月亮与土星成六分」这种条件；`chart["aspects"]` 早就算好了，
所以补 `("相位", a, b, 类型)` 一个谓词（只收十行星，不把交点/角点混进来）。
它不是"顺手多加的"：没有它，相位类条目只能退回「星落宫」，那是另一件事。

## P5-83：把 `行星在座` 与 `宫主星` 两个谓词接上（第 13–18 条）

P5-81 把四个谓词一起注册，但只有 `行星在宫` 与 `相位` 有条目消费；`行星在座`
与 `宫主星` 是"先备工具"（docs/65 P5-81 风险 4）。本批补 6 条把这两个谓词用起来：

- **4 条入庙**（`行星在座`）：太阳狮子、月亮巨蟹、金星金牛、土星摩羯；
- **2 条宫主星**（`宫主星`）：第七宫主星金星（关系由金星定调）、
  第十宫主星土星（事业由土星定调）。

**一条硬限制：`when` 是 AND，不是 OR。** 所以"金星在金牛**或**天秤"写不成一条：
本批只能取金牛，土星同理取摩羯。天秤/水瓶那两支没有条目——这不是"已覆盖"，是
"谓词表达式装不下"。这条限制必须写进条目的 `counter`，否则读者会以为天秤的盘也命中。

**引文为什么每条两段**：Tetrabiblos 有星性（I.IV–I.VI）、有宫位/主题
（I.XX、IV.IV、IV.V），但没有"行星-星座对照表"，也没有"宫主星定调"这条技术规则。
所以每条取两段——本批关心的星性/主题段 ＋ 入庙总纲（I.XX）——合起来仍只到
`弱支持`，`counter` 的 `出处须知` 会明说哪一半是我们的。
"""

from __future__ import annotations

from engine.knowledge.schema import (Citation, Rule, LEVEL_COMMON,
                                     STRENGTH_CORROBORATE)
from engine.knowledge.sources import cite, cite_same_book, from_index

BOOK = "Ptolemy's Tetrabiblos"

# 每条 counter 的共同尾巴：**合读是我们的**这句话必须在条目里，而不是只写在文档里。
# 读者/写手看到的是 counter，看不到本模块的 docstring。
# `reading` 是"哪一类合读"：默认值保持 P5-81 那 12 条的原文一字不动
# （它们讲的是星落宫/两星成相）；P5-83 的入庙与宫主星条目换一个说法，
# 否则读者会看到「星落宫的合读」而这条根本没讲落宫。
def _reading_note(original: str,
                  reading: str = "「星落宫」「两星成相」") -> str:
    return ("**出处须知**：原文只讲" + original + "，"
            "没有讲这一条合读——" + reading + "的合读是本工具的读法，"
            "不是 Tetrabiblos 的原句。")


def _tetra(key: str, quote: str) -> Citation:
    """单段落引文：`quote` 必须是该索引段原文的**连续子串**，否则导入时炸。

    与 `rules_bazi._canon_quote()` 同一条纪律（P5-58）：判据卡发给写手的 `quote`
    取自 `citation.text`，所以这里必须放原文；我们的白话在 `claim` 里。
    只挂一个来源、状态停在 `cited`：Tetrabiblos 是单版本（PG #70850 电子本），
    第二本独立著作没有，凑 `corroborated` 只能拿同书另一段顶，那是自证。
    """
    source = from_index(BOOK, key)
    if quote not in source.quote:
        raise ValueError(
            f"{key} 的引文不是原典原文的连续子串：{quote!r}\n该段原文：{source.quote!r}")
    if len(quote.strip()) < 8:
        raise ValueError(f"{key} 的引文太短（{len(quote.strip())} 字）：短句撑不起一条读法")
    return cite(quote, LEVEL_COMMON, source)


def _tetra_two(quote: str, first: str, second: str) -> Citation:
    """同书两段合引：星性在一段、宫位主题在另一段时用它。

    为什么不用 `cite_many()` 随手拼：同书两段**不是两个独立来源**（`schema.py`
    的 `cite_same_book()` 就是为这件事开的入口），档位与 K1 都不该因此变好。
    `quote` 取自第一段（主源），第二段的原文留在来源链里供读者回查。
    """
    primary = from_index(BOOK, first)
    secondary = from_index(BOOK, second)
    if quote not in primary.quote:
        raise ValueError(
            f"{first} 的引文不是原典原文的连续子串：{quote!r}\n"
            f"该段原文：{primary.quote!r}")
    if len(quote.strip()) < 8:
        raise ValueError(f"{first} 的引文太短（{len(quote.strip())} 字）：短句撑不起一条读法")
    return cite_same_book(quote, LEVEL_COMMON, primary, secondary)


RULES: tuple[Rule, ...] = (
    # ── 太阳 ───────────────────────────────────────────────────────────────
    Rule(
        id="astro.sun.house10",
        system="astro",
        when=(("行星在宫", "太阳", 10),),
        claim="太阳落在第十宫（事业与公共形象）：你在有观众的位置上才长得开，"
              "做事会本能地争取被看见；代价是一旦没人回应，你容易先怀疑自己是不是走错了方向。",
        counter="若太阳同时被土星压住、或第十宫宫主星落在隐蔽的宫位，"
                "「争取被看见」可能表现为长期回避曝光，这条就不成立。"
                + _reading_note("「太阳与天顶星座共同主管职业」与「日月状态定地位等级」"),
        citation=_tetra_two(
            "The dominion of the employment, or profession, is claimed in two quarters",
            "Book IV·Ch. IV", "Book IV·Ch. III"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    Rule(
        id="astro.mercury.house3",
        system="astro",
        when=(("行星在宫", "水星", 3),),
        claim="水星落在第三宫（同辈、日常交流与学习）：你靠跟人聊、随手记来把事想明白，"
              "消息和笔记就是你的外脑；代价是摄入一多就停在「知道」，真正动手那一步容易被拖过去。",
        counter="若水星与土星成硬相位、或第三宫宫主星落在第九宫，"
                "交流可能反而变少、转而靠独处消化，这条不成立。"
                + _reading_note("「行星与宫位各有归属」与「星象分兄弟姊妹、年长年幼」"),
        citation=_tetra_two(
            "have particular familiarity with certain places in the zodiac",
            "Book I·Ch. XX", "Book III·Ch. VI"),
        strength=STRENGTH_CORROBORATE, topic="表达",
    ),
    # ── 月亮 ───────────────────────────────────────────────────────────────
    Rule(
        id="astro.moon.house4",
        system="astro",
        when=(("行星在宫", "月亮", 4),),
        claim="月亮落在第四宫（家与情绪底盘）：你的安全感绑在「回去有没有人在」上，"
              "外面再顺也会先看家里那盏灯；代价是情绪低的时候容易缩回壳里，让别人以为你在赌气。",
        counter="若月亮落在第四宫却被火星或天王星刑冲，家的主题会从「安稳」翻成「待不住」，"
                "这条不成立。"
                + _reading_note("「湿热属滋养、干冷属破坏」与「父母一事要最先处理」"),
        citation=_tetra_two(
            "two are nutritive and prolific, viz. heat and moisture",
            "Book I·Ch. V", "Book III·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ── 金星 ───────────────────────────────────────────────────────────────
    Rule(
        id="astro.venus.house2",
        system="astro",
        when=(("行星在宫", "金星", 2),),
        claim="金星落在第二宫（钱与自我价值）：你愿意为好看、好用、待着舒服的东西付钱，"
              "收入也常从审美或人情里来；代价是预算容易被「这个值得」说服。",
        counter="若金星落在第二宫却与土星成硬相位，花钱会反过来变得过度克制，这条不成立。"
                + _reading_note("「湿热属滋养」与「财富的损失按星体下降与角宫续宫推算」"),
        citation=_tetra_two(
            "which operate the loss, in respect of the angles and succedent houses",
            "Book IV·Ch. II", "Book I·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="财务",
    ),
    Rule(
        id="astro.venus.house7",
        system="astro",
        when=(("行星在宫", "金星", 7),),
        claim="金星落在第七宫（伴侣与合作）：你在关系里先看相处舒不舒服，愿意用让步换和气；"
              "代价是把不满吞下去，久了会变成一次突然的疏远。",
        counter="若金星落在第七宫但与火星成硬相位，「用让步换和气」会变成一边让步一边记账，"
                "这条不成立。"
                + _reading_note("「婚姻是本命接下来要问的主题」与「湿热属滋养」"),
        citation=_tetra_two(
            "The consideration of circumstances relating to marriage",
            "Book IV·Ch. V", "Book I·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ── 火星 ───────────────────────────────────────────────────────────────
    Rule(
        id="astro.mars.house1",
        system="astro",
        when=(("行星在宫", "火星", 1),),
        claim="火星落在第一宫（自我与身体）：你遇事的第一反应是上前一步，行动比解释快；"
              "代价是别人还在组织语言，你已经把人推远了。",
        counter="若火星落在第一宫却被土星或月亮压住，冲劲会转成憋着不动，这条不成立。"
                + _reading_note("「火星属干冷、偏破坏性」与「形貌要从上升等角宫看」"),
        citation=_tetra_two(
            "the other two are noxious and destructive, viz. dryness and cold",
            "Book I·Ch. V", "Book III·Ch. XVI"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="astro.mars.house7",
        system="astro",
        when=(("行星在宫", "火星", 7),),
        claim="火星落在第七宫（伴侣与合作）：关系里你不怕把话挑明，冲突对你是把事推进的方式；"
              "代价是对方容易只记住你的语气，记不住你的道理。",
        counter="若火星落在第七宫却与金星成柔和相位，冲突会更多以协商出现，这条不成立。"
                + _reading_note("「婚姻是本命要问的主题」与「火星属干冷、偏破坏性」"),
        citation=_tetra_two(
            "The consideration of circumstances relating to marriage",
            "Book IV·Ch. V", "Book I·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ── 木星 ───────────────────────────────────────────────────────────────
    Rule(
        id="astro.jupiter.house9",
        system="astro",
        when=(("行星在宫", "木星", 9),),
        claim="木星落在第九宫（远方、高等教育与信念）：你换地方、换老师比多数人更容易学到东西，"
              "看法常常是在路上改的；代价是容易把「又看了一个新说法」当成「已经想明白了」。",
        counter="若木星在第九宫被土星或水星压住，远行与进修会变成负担而不是机会，这条不成立。"
                + _reading_note("「旅行要看日月的位置，尤其月亮」与「湿热属滋养」"),
        citation=_tetra_two(
            "The circumstances indicative of travel are to be considered",
            "Book IV·Ch. VIII", "Book I·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ── 土星 ───────────────────────────────────────────────────────────────
    Rule(
        id="astro.saturn.house4",
        system="astro",
        when=(("行星在宫", "土星", 4),),
        claim="土星落在第四宫（家与根基）：你对「家」的标准比多数人高，也更早学会自己扛；"
              "代价是回去也像在值班，很难真的松下来。",
        counter="若土星落在第四宫却得到月亮或金星的柔和相位，家的感觉会明显变暖，这条不成立。"
                + _reading_note("「土星属干冷、偏破坏性」与「父母一事要最先处理」"),
        citation=_tetra_two(
            "the other two are noxious and destructive, viz. dryness and cold",
            "Book I·Ch. V", "Book III·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="astro.saturn.house7",
        system="astro",
        when=(("行星在宫", "土星", 7),),
        claim="土星落在第七宫（伴侣与合作）：你在关系里先看可靠性，推进比多数人慢；"
              "代价是对方容易把谨慎读成不上心。",
        counter="若土星在第七宫得到金星或木星的柔和相位，慢会变成稳，这条不成立。"
                + _reading_note("「婚姻是本命要问的主题」与「土星属干冷、偏破坏性」"),
        citation=_tetra_two(
            "The consideration of circumstances relating to marriage",
            "Book IV·Ch. V", "Book I·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ── 相位（合读跨度最大，counter 里写明差的是哪一整环）──────────────────
    Rule(
        id="astro.moon.saturn.sextile",
        system="astro",
        when=(("相位", "月亮", "土星", "六分"),),
        claim="月亮与土星成六分相（60 度的协作相位）：你能把难受说成一件待办，先稳住再处理；"
              "代价是稳得太久，别人会以为你不需要被安慰。",
        counter="如果这张盘的月亮同时被火星或天王星刑冲，情绪会从「先稳住」翻成「突然爆」，"
                "这条不成立。"
                + _reading_note("「夜晚属湿、宜休息」与「干冷属破坏性」"),
        citation=_tetra_two(
            "the night, in its moisture and its appropriation to rest, feminine",
            "Book I·Ch. VII", "Book I·Ch. V"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="astro.venus.saturn.square",
        system="astro",
        when=(("相位", "金星", "土星", "四分"),),
        claim="金星与土星成四分相（90 度的摩擦相位）：你在喜欢的人面前会先算「靠不靠得住」，"
              "把心动压到确认之后；代价是谨慎拖成错过，对方只看到你的冷淡。",
        counter="若金星同时得到木星或月亮的柔和相位，谨慎会被关系里的温度化开，这条不成立。"
                + _reading_note("「湿热属滋养」与「干冷属破坏性」"),
        citation=_tetra_two(
            "two are nutritive and prolific, viz. heat and moisture",
            "Book I·Ch. V", "Book I·Ch. VII"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ── P5-83：入庙（`行星在座` 谓词的第一次消费）────────────────────────────
    # 每条都取两段：星性（或主题章）＋ 入庙总纲 I.XX。原文没有行星-星座对照表，
    # 所以「入庙的人怎样」整层是我们的；counter 里明说，direction 判弱支持。
    Rule(
        id="astro.sun.leo",
        system="astro",
        when=(("行星在座", "太阳", "狮子"),),
        claim="太阳落在狮子（入庙：这颗星回到自己主管的星座，像回到自己家）："
              "你不太需要向人证明自己为什么在场，站出来、被看见对你是本能；"
              "代价是顺的时候容易把「我在」当成「我说了算」，听不进别人的节奏。",
        counter="若太阳在狮子却被土星或天王星压住，「站出来」会转成「先确保不出错」，"
                "这条不成立。"
                + _reading_note("「太阳产生热与适度干燥」与「行星在黄道上有自己的宫位」",
                                reading="「行星入庙」"),
        citation=_tetra_two(
            "is found to produce heat and moderate dryness",
            "Book I·Ch. IV", "Book I·Ch. XX"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="astro.moon.cancer",
        system="astro",
        when=(("行星在座", "月亮", "巨蟹"),),
        claim="月亮落在巨蟹（入庙：月亮回到自己主管的星座）："
              "你的安全感从「熟悉的人、熟悉的地方」里长出来，照顾人与被人照顾都是你的母语；"
              "代价是别人一句无心的话，你会先收进心里慢慢发酵。",
        counter="若月亮在巨蟹却与土星成硬相位，「照顾」会变成「先忍住不说」，"
                "这条不成立。"
                + _reading_note("「月亮与金星偏湿、属阴性」与「行星在黄道上有自己的宫位」",
                                reading="「行星入庙」"),
        citation=_tetra_two(
            "The Moon and Venus are therefore said to be feminine, "
            "since their qualities are principally moist",
            "Book I·Ch. VI", "Book I·Ch. XX"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="astro.venus.taurus",
        system="astro",
        when=(("行星在座", "金星", "金牛"),),
        claim="金星落在金牛（入庙：金星回到自己主管的星座）："
              "你判断一样东西值不值，先看摸得着、用得久的质感，关系里也一样；"
              "代价是认定之后很难换，哪怕已经不舒服也先忍着。",
        counter="若金星在金牛却与天王星成硬相位，「认定了就不换」会翻成「说走就走」，"
                "这条不成立。另：金星在天秤也是入庙，但本条谓词只写了金牛这一支，"
                "天秤的盘不会命中——别把这条当成已覆盖天秤。"
                + _reading_note("「金星偏湿、属阴性」与「行星在黄道上有自己的宫位」",
                                reading="「行星入庙」"),
        citation=_tetra_two(
            "The Moon and Venus are therefore said to be feminine, "
            "since their qualities are principally moist",
            "Book I·Ch. VI", "Book I·Ch. XX"),
        strength=STRENGTH_CORROBORATE, topic="财务",
    ),
    Rule(
        id="astro.saturn.capricorn",
        system="astro",
        when=(("行星在座", "土星", "摩羯"),),
        claim="土星落在摩羯（入庙：土星回到自己主管的星座）："
              "你对「把事做成」有本能的耐心，愿意用时间换位置；"
              "代价是标准定得太早，放松和求助都要重新学。",
        counter="若土星在摩羯却得到月亮或金星的柔和相位，耐力会松成「不必什么都自己扛」，"
                "这条不成立。另：土星在水瓶也是入庙，但本条谓词只写了摩羯这一支，"
                "水瓶的盘不会命中——别把这条当成已覆盖水瓶。"
                + _reading_note("「干冷属消耗与破坏」与「行星在黄道上有自己的宫位」",
                                reading="「行星入庙」"),
        citation=_tetra_two(
            "the other two are noxious and destructive, viz. dryness and cold",
            "Book I·Ch. V", "Book I·Ch. XX"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ── P5-83：宫主星（`宫主星` 谓词的第一次消费）────────────────────────────
    # 两段：宫位主题章（IV.V 婚姻 / IV.IV 职业）＋ 入庙总纲 I.XX（行星对位置有归属）。
    # 「宫主星给这一宫定调」这条技术规则原典没有，所以仍判弱支持。
    Rule(
        id="astro.ruler7.venus",
        system="astro",
        when=(("宫主星", 7, "金星"),),
        claim="第七宫（伴侣与合作）的宫主星（主管这一宫的那颗星）是金星："
              "你判断一段关系好不好，先看两个人在一起顺不顺、有没有温度，条件排在后面；"
              "代价是为了维持和气，该谈的条件一拖再拖。",
        counter="若金星与土星成硬相位、或第七宫里压着火星，"
                "「先求和」会转成「先设防、先算条件」，这条不成立。"
                + _reading_note("「婚姻是本命接下来要问的主题」与「行星在黄道上有自己的宫位」",
                                reading="「宫主星定调」"),
        citation=_tetra_two(
            "The consideration of circumstances relating to marriage",
            "Book IV·Ch. V", "Book I·Ch. XX"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="astro.ruler10.saturn",
        system="astro",
        when=(("宫主星", 10, "土星"),),
        claim="第十宫（事业与公共形象）的宫主星（主管这一宫的那颗星）是土星："
              "你评价自己的事业，看的是「撑不撑得住、有没有积累」，位置和名头反而次要；"
              "代价是把成长全押在熬时间上，可能错过该换赛道的那一刻。",
        counter="若土星落在巨蟹或狮子（它不舒服的位置），或第十宫里坐着木星，"
                "「先熬住」会转成「先找方向、先借力」，这条不成立。"
                + _reading_note("「职业的支配权由太阳与天顶星座主张」"
                                "与「行星在黄道上有自己的宫位」",
                                reading="「宫主星定调」"),
        citation=_tetra_two(
            "The dominion of the employment, or profession, is claimed in two quarters",
            "Book IV·Ch. IV", "Book I·Ch. XX"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
)


# P5-70 之后，判据卡把 sources[].quote 当「原文」、把 citation.text 当「读法」。
# 本模块最初按旧约定把**英文原句**放进 	ext，于是界面上会出现
# 「读法：The consideration of circumstances…」——中文报告里塞一句英文，既读不懂、
# 又把「我们的读法」和「书上的话」混在一处。
# 这里统一改回正确语义：	ext = 我们的中文读法（即 claim），英文原句只留在来源链的
# quote 里，供读者回查与逐字核对。
from dataclasses import replace as _replace  # noqa: E402

RULES = tuple(_replace(rule, citation=_replace(rule.citation, text=rule.claim))
              for rule in RULES)
