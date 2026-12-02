"""星座入口的知识条目（太阳星座的通行读法）。

## 这一批解决什么

星座入口（`mode=zodiac`）此前只有 `engine/zodiac/knowledge.facts()` 那张 11 字段事实表
（区间/元素/形态/守护星/季节/三条特质/盲点/声明/交界日），**没有一个可回指的条目 id**。
于是正文只能靠模型把"白羊座如何如何"重新回忆一遍，报告里连一句 `[KB.…]` 都挂不上。

更根本的边界：这条入口**没有出生时刻**（`api/schemas.py` 的 `ReadingRequest.zodiac_sign`
就只是一个星座名，`slots` 里连日期都可以不填）。所以行星落宫、相位、上升都没法算——
不是"没写代码"，是输入里没有那个信息。仓库里 `pyswisseph` 与 `engine/astro/` 能算这些，
但那条路要出生时刻，星座入口拿不到。本批**不补计算**，只补"读法层"：
把太阳星座这件事上通行说法公认的倾向与代价写成条目，让正文有 id 可挂。

## 四条自律（与 `rules_ziwei.py` 同一套，逐条检查在 `tests/test_knowledge_zodiac.py`）

1. **只写倾向与代价，不写吉凶宿命。** 「你外表热情内心敏感」不合格——那是巴纳姆；
   「白羊在协作里先做自己那段再对接口，代价是联调返工」合格。所以每条 `claim`
   都必须点名**代价**（测试直接断言 `"代价" in claim`），这是这批唯一的机器可判的
   反巴纳姆护栏：巴纳姆句写不出代价。
2. **每条都带 `counter`**，且末尾点明「原书未收／无底本」。
3. **依据分档不许美化**：全部 `level="通行说法"`、`status="cited"`，
   **不许** `corroborated` / `verified`（`tests/test_knowledge_zodiac.py` 逐条断言）。
4. **不写本命盘才有的东西**：行星、宫位、相位、上升一律不碰。

## 出处：为什么是"标注式收录"，而不是某个书名

`canon.SLUG_BY_BOOK` 里西方占星只登记了 `Christian Astrology`（William Lilly, 1647），
而**它的索引文件在仓里不存在**（`canon.load_index()` 会返回 None）。也就是说这一批
**没有原典落点**：没有 url、没有 revision、没有段落键、没有原文引文可核。

按本仓 D2「标注式收录」的口径（`engine/knowledge/schema.py` 的对应一节），这种条目的
正确写法是：出处写泛称、`independent=False`、`paragraph`/`quote` 为空，并且**永远**
不能升档。所以这里走 `sources.attributed_common()`，`book` 写「西方占星通行说法」。

**为什么不写《Christian Astrology》**：那等于替 Lilly 认领一句我们没核过的话——
手上连索引都没有，写上去只是好看。作者名只是记在这里，供下一个人去补底本，不进条目。

**为什么这个泛称定义在本模块，而不在 `sources.SOURCES`**：`sources` 里的泛称登记表
（`ATTRIBUTED_BOOKS`）是紫微那一轮（D2）的数据表，有专门的守卫测试逐条比对；
本次改动范围不含 `engine/knowledge/sources.py`。判据并没有因此放松：
`schema.Source.validate()` 的六条（`independent=False`／书名含泛称标记／不许有坐标／
不许有段落／不许有引文／`retrieved=False`）都是**读字段**的，与登记表无关，
本模块的条目逐条过这六条。**未闭合的缺口写在这里**：若日后把「泛称必须在
`ATTRIBUTED_BOOKS` 里」这条检查从紫微/八字推广到全部板块，本模块的
`ZODIAC_TONGXING` 必须同时登记进 `sources.SOURCES`，否则那条检查会把这一批判红。

## 为什么性格是「主证」、关系与事业是「旁证」

这不是随手分的。太阳星座只有 **1 个位置、1/12 的精度**（`facts()` 的 `disclaimer`
自己就这么写）："性格底色"已经是它能承载的上限，所以性格那一条按「主证」报；
而关系至少要月亮＋金星、事业至少要十宫/官禄结构，这些在星座入口里**根本不存在**，
拿一个星座去断关系与事业只能作「旁证」，写进报告时必须带上这层折扣
（`strength` 是给写手看的，测试逐条钉住这个分布）。

引号统一用「」，理由同 `rules_ziwei.py`：条目里经常要引用"某个词"，用 ASCII 引号
会和 Python 字符串定界符打架。
"""

from __future__ import annotations

from engine.knowledge.schema import (Citation, Rule, STRENGTH_CORROBORATE,
                                     STRENGTH_MAIN)
from engine.knowledge.sources import Source, attributed_common

# ── 泛称来源（标注式收录，见模块 docstring）────────────────────────────────
# 书名必须含 `ATTRIBUTION_MARKERS`（「通行说法」/「通行读法」）之一：一本具体的书
# 不会自称通行说法，所以这个字符串本身就是"我们没在冒充某本书"的机器判据。
ZODIAC_TONGXING = Source(
    book="西方占星通行说法",
    # `edition` 里**不许出现具体书名**：`Citation.book` 就是「书名（版本）」这个 label，
    # 在版本里塞一本具体的书＝「紫微斗數系通行说法（據紫微斗數全書）」那种伪泛称
    # （`engine/knowledge/sources.py` 的登记表注释点名要防的就是这个写法）。
    # Lilly 的书名只留在本文件的 docstring 里当线索、不进条目——
    # `tests/test_knowledge_zodiac.py::TestCitation` 逐条挡住它。
    edition="通行读法；本仓未收西方占星底本，无索引可查",
    retrieved=False,
    independent=False,
    attributed_common=True,
)


def _c(text: str) -> Citation:
    """标注式收录：出处写泛称、`independent=False`、无段落无引文（D2）。

    与 `sources.common()` 的差别不在措辞，而在 `Source.attributed_common` 这个字段：
    `Source.validate()` 与 `Citation.validate()` 会据此拦住六条升档路径
    （独立源／具体书名／坐标／段落／引文／lineage）。注释挡不住升档，字段挡得住。
    """
    return attributed_common(text, ZODIAC_TONGXING)


# 每条 `counter` 末尾都挂这一句：「原书未收 + 无底本」必须在条目里说出来，
# 而不是留给读者从 `book` 的措辞里猜。测试断言每条 counter 都含「原书未收」与「无底本」。
_NO_BASE = ("**出处须知**：原书未收、无底本可校——本仓没有西方占星底本"
            "（`canon.SLUG_BY_BOOK` 只登记 Lilly《Christian Astrology》1647，"
            "索引文件不存在），这一句是通行读法，不得写成「原典直引」。")

RULES: tuple[Rule, ...] = (
    # ════════════════ 白羊 ════════════════
    Rule(
        id="zd.baiyang.temper",
        system="zodiac",
        when=(("太阳星座", "白羊"),),
        claim="接到新任务先动手再补方案，启动速度是优势；代价是做到一半发现方向错了，"
              "前面那截要重做。",
        counter="在对外报价、合同条款这类错一步就要赔的场合，先动手会变成违约风险，"
                "这条不成立。" + _NO_BASE,
        citation=_c("白羊座通行读法：行动先于方案，开局快"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.baiyang.bond",
        system="zodiac",
        when=(("太阳星座", "白羊"),),
        claim="冲突里倾向当场把话说完，痛快，但对方记住的是语气而不是内容；"
              "代价是事后的解释成本远高于当场停三秒。",
        counter="若对方也习惯当场摊开说，冲突反而收得更快——这条描述的是单方面的"
                "时机差，不是关系质量。" + _NO_BASE,
        citation=_c("白羊座通行读法：冲突当场摊开，不留隔夜"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.baiyang.work",
        system="zodiac",
        when=(("太阳星座", "白羊"),),
        claim="并行协作里先做完自己那一段再对齐接口；代价是联调时返工，"
              "还要替别人兜住没接上的缺口。",
        counter="接口边界在开工前就写死（有接口文档或契约测试）时，先做再对齐不会返工，"
                "代价会落到别处。" + _NO_BASE,
        citation=_c("白羊座通行读法：协作里先做自己的段落，再对接口"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 金牛 ════════════════
    Rule(
        id="zd.jinniu.temper",
        system="zodiac",
        when=(("太阳星座", "金牛"),),
        claim="对已经跑通的流程改主意很慢，稳定是资源；代价是环境变了以后，"
              "还要用两三轮失败才肯换方法。",
        counter="当旧流程直接卡住产出（交付不出去）时，改主意会突然变得很快，"
                "这条的「慢」就不成立。" + _NO_BASE,
        citation=_c("金牛座通行读法：认已经跑通的做法，改主意慢"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.jinniu.bond",
        system="zodiac",
        when=(("太阳星座", "金牛"),),
        claim="用持续的小事表达在意（记住口味、按时到场），很少说出口；"
              "代价是对方收不到翻译时，把这读成冷淡。",
        counter="对方只看重明说的承诺时，这些小事不计分，这条的「表达」就不被接收。" + _NO_BASE,
        citation=_c("金牛座通行读法：以持续小事示好，不擅长口头表达"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.jinniu.work",
        system="zodiac",
        when=(("太阳星座", "金牛"),),
        claim="报价与承诺按最坏情况留余量，交付稳；代价是谈判里常先把自己压下来，"
              "回款周期被自己拉长。",
        counter="对手方按市场价硬压时，留余量换不到单，这条的「稳」会变成丢单。" + _NO_BASE,
        citation=_c("金牛座通行读法：报价留余量，交付求稳"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 双子 ════════════════
    Rule(
        id="zd.shuangzi.temper",
        system="zodiac",
        when=(("太阳星座", "双子"),),
        claim="靠交换信息建立连接，话题跳得快；代价是同一件事讲给三个人听，"
              "却对谁都没讲完。",
        counter="需要一次性把复杂背景交代清楚时（病历、法务），跳话题会直接造成误解，"
                "这条的沟通优势反转。" + _NO_BASE,
        citation=_c("双子座通行读法：以信息交换建立连接，话题跳转快"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.shuangzi.bond",
        system="zodiac",
        when=(("太阳星座", "双子"),),
        claim="关系里最怕重复与沉默，用新话题维持热度；代价是对方真正想谈的"
              "旧问题一直没被处理。",
        counter="对方本来就不需要深谈（长期异地、各自忙碌）时，新话题足以维持关系，"
                "不算回避。" + _NO_BASE,
        citation=_c("双子座通行读法：靠新鲜话题维持关系热度"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.shuangzi.work",
        system="zodiac",
        when=(("太阳星座", "双子"),),
        claim="适合同时开几个口子找方向；代价是每个口子都停在「查过资料」这一步，"
              "没有人为你收口。",
        counter="有明确的一项主任务压着截点（只有一个交付物）时，多口子会收成一个，"
                "这条不成立。" + _NO_BASE,
        citation=_c("双子座通行读法：多线并行探路，收口能力需外部补"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 巨蟹 ════════════════
    Rule(
        id="zd.juxie.temper",
        system="zodiac",
        when=(("太阳星座", "巨蟹"),),
        claim="先记住别人随口提过的细节，再据此预判需求；代价是把「他那天语气不对」"
              "当证据，容易被自己的推断带走。",
        counter="对方表达一向直白时，凭细节推断反而更准，这条的误判代价不会出现。" + _NO_BASE,
        citation=_c("巨蟹座通行读法：记住细节、据细节预判需求"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.juxie.bond",
        system="zodiac",
        when=(("太阳星座", "巨蟹"),),
        claim="不安全感上来时先缩小活动范围（不出门、不回消息），等对方来问；"
              "代价是这段沉默被读成冷处理。",
        counter="对方知道这只是你的缓冲方式并主动确认过时，沉默不会被误读，"
                "代价转成「等待的时间」。" + _NO_BASE,
        citation=_c("巨蟹座通行读法：不安时收缩活动范围，等待被确认"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.juxie.work",
        system="zodiac",
        when=(("太阳星座", "巨蟹"),),
        claim="在团队里顺带承担情绪劳动（劝人、圆场、记得谁在赶工）；代价是这些"
              "不进考核，还被默认你会一直做。",
        counter="团队有明确的协作角色分工、情绪劳动被记进职责时，这活不会默认落到你头上。"
                + _NO_BASE,
        citation=_c("巨蟹座通行读法：团队里承担情绪劳动"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 狮子 ════════════════
    Rule(
        id="zd.shizi.temper",
        system="zodiac",
        when=(("太阳星座", "狮子"),),
        claim="有观众时表现明显更好，愿意把场面撑住；代价是没人回应时容易从"
              "「再做好一点」直接滑到「不做了」。",
        counter="任务本身自带反馈（数据、评审、考试分）时，没有观众也能推进，"
                "这条的依赖关系不成立。" + _NO_BASE,
        citation=_c("狮子座通行读法：靠被看见获得推进力"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.shizi.bond",
        system="zodiac",
        when=(("太阳星座", "狮子"),),
        claim="收到明确的肯定就加倍回馈；代价是你很少主动说「我需要」，"
              "于是对方以为你不需要。",
        counter="对方本来就善于主动确认时，你说不出口也没关系，这条的空缺被补上。" + _NO_BASE,
        citation=_c("狮子座通行读法：需要明确肯定，不主动说自己需要"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.shizi.work",
        system="zodiac",
        when=(("太阳星座", "狮子"),),
        claim="愿意站出来担责与兜面子；代价是把「方案被否」听成「人被否」，"
              "讨论很快变成立场之争。",
        counter="评审规则事先写明只评方案、不评提案人时，否定不会升级成立场之争。"
                + _NO_BASE,
        citation=_c("狮子座通行读法：愿意担责，容易把否定方案当成否定人"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 处女 ════════════════
    Rule(
        id="zd.chuzi.temper",
        system="zodiac",
        when=(("太阳星座", "处女"),),
        claim="先把标准拆成清单再动手，交付质量稳；代价是「还没准备好」会拖住开始，"
              "启动成本比同组人高。",
        counter="外部给了硬截止时间时，清单会立刻缩短，拖延被截点吃掉，这条不成立。" + _NO_BASE,
        citation=_c("处女座通行读法：先立标准与清单，标准高"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.chuzi.bond",
        system="zodiac",
        when=(("太阳星座", "处女"),),
        claim="用指出问题的方式表达在意（挑错＝我在乎）；代价是对方只收到挑错，"
              "没收到在意。",
        counter="你同时把肯定说出口时（先讲哪句好、再讲哪句改），挑错会被收到在意。" + _NO_BASE,
        citation=_c("处女座通行读法：以挑错表达在意"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.chuzi.work",
        system="zodiac",
        when=(("太阳星座", "处女"),),
        claim="适合需要校对与验收的活；代价是接手别人的半成品时忍不住重做，"
              "时间花在替人收尾上。",
        counter="团队有明确的返工责任归属时，重做会被拦下来，代价改落到流程里。" + _NO_BASE,
        citation=_c("处女座通行读法：擅长校对与验收，倾向重做半成品"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 天秤 ════════════════
    Rule(
        id="zd.tiancheng.temper",
        system="zodiac",
        when=(("太阳星座", "天秤"),),
        claim="先看两边各自的道理再决定，判断周全；代价是关键处说「都行」，"
              "把决定权交出去，又被结果绑住。",
        counter="规则事先写明裁量标准时（评分表、法条），「再看两边」变成加分项而不是拖延。" + _NO_BASE,
        citation=_c("天秤座通行读法：先看两边道理，倾向不表态"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.tiancheng.bond",
        system="zodiac",
        when=(("太阳星座", "天秤"),),
        claim="擅长把冲突降温；代价是真正的分歧被压到下一次，攒到某天一次爆出来。",
        counter="对方不介意当场把分歧讲完时，降温反而是多余动作，代价不会累积。" + _NO_BASE,
        citation=_c("天秤座通行读法：以协调降温冲突，分歧后移"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.tiancheng.work",
        system="zodiac",
        when=(("太阳星座", "天秤"),),
        claim="协调多方的事务里效率高；代价是不愿做会得罪人的取舍，"
              "方案常停在各方都能接受的折中版。",
        counter="取舍权不在你手上时（上级拍板），折中不会成为你的负担，这条不成立。" + _NO_BASE,
        citation=_c("天秤座通行读法：擅长多方协调，回避得罪人的取舍"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 天蝎 ════════════════
    Rule(
        id="zd.tianxie.temper",
        system="zodiac",
        when=(("太阳星座", "天蝎"),),
        claim="先观察再表态，信息攥在手里；代价是别人只能靠猜你的立场，"
              "合作要等你开口才能继续。",
        counter="场合要求即时表态（当众表决、限时回复）时，观察期会被压成随口答应，"
                "这条反转为表态太早。" + _NO_BASE,
        citation=_c("天蝎座通行读法：先观察后表态，信息不外露"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.tianxie.bond",
        system="zodiac",
        when=(("太阳星座", "天蝎"),),
        claim="确认之后投入很深，愿意兜住对方的难处；代价是把「不完全坦白」当背叛，"
              "验一次不够，会反复验。",
        counter="双方事先约定哪些事可以不说（隐私边界）时，反复确认的动力会明显下降。"
                + _NO_BASE,
        citation=_c("天蝎座通行读法：投入深，要求完全坦白"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.tianxie.work",
        system="zodiac",
        when=(("太阳星座", "天蝎"),),
        claim="擅长处理别人不愿碰的难题（追责、谈判、收烂账）；代价是这些活只有你会，"
              "于是反复落到你身上。",
        counter="这类活有轮值与交接机制时，不会固定落到一个人头上，代价被摊开。" + _NO_BASE,
        citation=_c("天蝎座通行读法：接手他人回避的难题"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 射手 ════════════════
    Rule(
        id="zd.sheshou.temper",
        system="zodiac",
        when=(("太阳星座", "射手"),),
        claim="先答应再评估，机会抓得住；代价是承诺出去的活多于能交付的，"
              "最后靠加班补。",
        counter="答应前被要求先报工作量（排期会、报价单）时，这条的「先答应」被制度挡掉。"
                + _NO_BASE,
        citation=_c("射手座通行读法：先应承后评估，乐观估时"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.sheshou.bond",
        system="zodiac",
        when=(("太阳星座", "射手"),),
        claim="需要保留自己的空间与出口，不喜欢被追问行程；代价是对方把「不解释」"
              "读成「不在乎」。",
        counter="对方也把空间当默认设定时，不解释不会造成误解，这条的代价消失。" + _NO_BASE,
        citation=_c("射手座通行读法：需要空间与出口，回避被追问"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.sheshou.work",
        system="zodiac",
        when=(("太阳星座", "射手"),),
        claim="擅长开新方向（调研、拓客、讲愿景）；代价是收尾与复盘得交给别人，"
              "否则项目停在八成就没人推。",
        counter="项目按里程碑验收、每段都有验收人时，收尾不会被漏掉，代价改落到交接成本。"
                + _NO_BASE,
        citation=_c("射手座通行读法：擅长开局与拓新，收尾需他人接手"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 摩羯 ════════════════
    Rule(
        id="zd.mojie.temper",
        system="zodiac",
        when=(("太阳星座", "摩羯"),),
        claim="默认按长期回报算账，能熬；代价是把「再等等看」当稳妥，"
              "机会窗口关了才发现。",
        counter="窗口本身有明确关闭时间（报名截止、配额售罄）时，等待会被截点打断，"
                "这条不成立。" + _NO_BASE,
        citation=_c("摩羯座通行读法：按长期回报决策，耐受等待"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.mojie.bond",
        system="zodiac",
        when=(("太阳星座", "摩羯"),),
        claim="用承担责任表达感情（把事安排好、把路径铺平）；代价是很少说情绪，"
              "关系像在合伙做项目。",
        counter="对方更看重事情落地而非情绪表达时，这套方式恰好对味，代价不出现。" + _NO_BASE,
        citation=_c("摩羯座通行读法：以承担责任表达感情，少说情绪"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.mojie.work",
        system="zodiac",
        when=(("太阳星座", "摩羯"),),
        claim="愿意在不被看见的位置做基础工作；代价是功劳常被别人汇报，"
              "你自己也不好意思提。",
        counter="团队有明确的署名与汇报机制时，基础工作的贡献会被记到人头上。" + _NO_BASE,
        citation=_c("摩羯座通行读法：愿做基础工作，不主动争功"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 水瓶 ════════════════
    Rule(
        id="zd.shuiping.temper",
        system="zodiac",
        when=(("太阳星座", "水瓶"),),
        claim="先看结构再看人，能跳出既定做法；代价是把「我和别人不一样」当护城河，"
              "团队提议先被当成妥协。",
        counter="团队本来就在等一个反常规方案时，跳出做法会被当成贡献而不是拆台。" + _NO_BASE,
        citation=_c("水瓶座通行读法：先看结构，与惯例保持距离"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.shuiping.bond",
        system="zodiac",
        when=(("太阳星座", "水瓶"),),
        claim="需要明确的边界与独立空间；代价是用距离表达自主，对方收到的是疏远。",
        counter="对方同样需要独立空间时，距离不会被读成疏远，这条的错位消失。" + _NO_BASE,
        citation=_c("水瓶座通行读法：以边界与距离表达自主"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.shuiping.work",
        system="zodiac",
        when=(("太阳星座", "水瓶"),),
        claim="适合做制度与流程改造；代价是不愿做日常维护，方案上线后没人接"
              "就慢慢废掉。",
        counter="改造方案同时带着维护责任人一起交付时，这条的「废掉」不会发生。" + _NO_BASE,
        citation=_c("水瓶座通行读法：擅长改造制度，回避日常维护"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
    # ════════════════ 双鱼 ════════════════
    Rule(
        id="zd.shuangyu.temper",
        system="zodiac",
        when=(("太阳星座", "双鱼"),),
        claim="先接住对方的情绪再处理事实，共情准；代价是把感受当证据，"
              "事后才发现关键事实记错了。",
        counter="事实有书面记录可对（合同、账目、病历）时，感受会被记录校正，代价变小。"
                + _NO_BASE,
        citation=_c("双鱼座通行读法：先接情绪再看事实，共情准"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zd.shuangyu.bond",
        system="zodiac",
        when=(("太阳星座", "双鱼"),),
        claim="容易替对方承担情绪与后果；代价是边界模糊到分不清哪些是自己的责任，"
              "累且说不清。",
        counter="关系里有明确的责任划分（谁的事谁决定）时，承担会被挡住，这条不成立。"
                + _NO_BASE,
        citation=_c("双鱼座通行读法：替对方承担情绪与后果"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zd.shuangyu.work",
        system="zodiac",
        when=(("太阳星座", "双鱼"),),
        claim="适合需要想象力与氛围的活（策划、内容、设计）；代价是截止时间与优先级"
              "由别人替你定，否则拖到最后一刻。",
        counter="你自己愿意给这件事设一个硬截点并对外承诺时，优先级不必由别人定。" + _NO_BASE,
        citation=_c("双鱼座通行读法：擅长想象与氛围，时间管理依赖外部"),
        strength=STRENGTH_CORROBORATE, topic="事业",
    ),
)
