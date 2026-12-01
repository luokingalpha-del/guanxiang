"""紫微斗数的知识条目（星入宫的通行读法）。

写这批条目的四条自律，比内容本身更重要：

1. **只写倾向与代价，不写吉凶宿命。** 「七杀在命 → 行动先于方案」可以写；
   「七杀在命 → 一生多灾」不许写，那是宿命论也是巴纳姆。
2. **每条都带 counter。** 命理断语几乎都有反例，不写反例等于让读者无法反驳——
   这正是本项目禁止的说话方式。
3. **依据分档不美化。** 星曜读法属「通行说法」。
4. **不写本命以外的推运。** 流年/流月层面的读法不进这批。

出处状态：全部 29 条一律 `status="cited"`，**不许升 corroborated / verified**。
理由是紫微这一块的上限（docs/62 §3 决策 4）：中文维基文库只有《紫微斗數全書》与
《紫微斗數》，两者疑似同祖本、判定未做完；《十八飛星策天紫微斗數全集》不在文库；
陆斌兆/王亭之在版权内不可摄入。所以「两个独立来源」在这里凑不出来，
硬凑就是拿同祖本自证。定位可以做（指到卷次段落），档位不能升。

## P4-2 做了什么（以及刻意没做什么）

28 条挂《紫微斗數全書》的条目里，**24 条**从"只知道有这本书"升到"指到卷次段落"：
来源换成 `sources.canonical()`，带 `url + revision + retrieved_at + collation + quote`
四件套，`paragraph` 指向 `engine/knowledge/data/canon/ziwei-quanshu.json` 里的条目键。

- **4 条没挂上，仍挂 `sources.ZIWEI_QUANSHU`（通行本，未校勘）**，理由逐条写在
  对应条目的注释里。共同点是：全書里没有该星的段落，或段落与我们的读法**不同向**。
- **`claim` / `counter` / `citation.text` 一字未改**（docs/62 §7 明确保护这三栏）。
  这一批只动"出处指哪里"，不动"我们说什么""依据怎么说"。
- **引文一律从卷快照里原文截取**，不改标点、不转简体、不拼接（繁简混排是原页本就如此：
  卷一前半繁体、`問流年昌曲`之后的部分章节简体）。
- 星曜性质对得上、但原文讲的是「守身命」而条目讲的是具体宫的（`zw.kongjie.caibo`、
  `zw.tianyao.fude`），**也算挂上**：段落确实是论该星的那一段，引文没有假装原文说了那个宫。
  它们的宫位落点在全書里没有对应句——这一条缺口写在 P4-2 报告里，不在这里假装补上。

引号统一用「」，因为条目里经常要引用"某个词"，用 ASCII 引号会与 Python 字符串定界符打架
——这一批第一版就是这么写崩的。
"""

from __future__ import annotations

from engine.knowledge.schema import (Citation, Rule, STRENGTH_CORROBORATE,
                                     STRENGTH_MAIN)
from engine.knowledge.sources import (ZIWEI_QUANSHU, common, derived, from_index)

# ── 原典坐标（P4-2）────────────────────────────────────────────────────────
#
# 坐标（url / revision / retrieved_at / 卷次段落 / 逐字引文 / 谱系）**只存在索引里**：
#   engine/knowledge/data/canon/ziwei-quanshu.json
# 这里只写书名，规则侧只写「第几卷哪一段」这个键。为什么不再抄一份坐标：
# 抄一份的下场是索引换了 revision、条目还拿着旧的那一份，
# 而`verified`/定位的判定只看条目手里的坐标——两边各说各话，测试还只能证明索引自洽。
# `sources.from_index()` 在索引缺键时会当场抛错，宁可导入时炸，也不要安静退化。
QUANSHU_BOOK = "紫微斗數全書"


def _quanshu(paragraph: str):
    """按段落键造一条原典来源：坐标与原文全部从原典索引取。"""
    return from_index(QUANSHU_BOOK, paragraph)


def _cited(text: str, paragraph: str) -> Citation:
    """本批挂上原典的条目：依据栏的话不变，出处换成"某卷某段"。

    `claim` / `counter` / `text` 都不在这里——它们由条目自己写，
    这一批一个字都没动（docs/62 §7）。
    """
    return common(text, _quanshu(paragraph))


def _c(text: str) -> Citation:
    """**没挂上原典**的少数条目：出处仍是《紫微斗数全书》通行本，未校勘。

    为什么留着这条路径而不是把 28 条一律挂上：全書里有的星（红鸾/孤辰/空亡）
    根本没有段落，有的（天刑）段落与我们的读法不同向。挂上去会好看，
    但那是拿一句唱衰的话支撑一句中性的话（docs/62 §10-4）。
    """
    return common(text, ZIWEI_QUANSHU)


RULES: tuple[Rule, ...] = (
    # ---------------- 十四主星守命 ----------------
    Rule(
        id="zw.ziwei.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "紫微"),),
        claim="在意主导权与位置感；被放在从属位时容易消极抵抗，而不是直接说不。",
        counter="若命宫同时会照左辅/右弼/天魁/天钺，主导欲会转成组织力，不一定表现为要位。",
        citation=_cited("紫微为帝星，守命主人重尊位、喜居主导", "卷一·問紫微所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.tianji.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天机"),),
        claim="先想后动，善做方案；代价是选项一多就迟迟不落子。",
        counter="见擎羊/火星同宫时反而会抢着动，此时「想得多」表现为反复改方案而非拖延。",
        citation=_cited("天机主谋略、善变，守命多思虑", "卷一·問天機所主如何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.taiyang.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "太阳"),),
        claim="靠「被看见」获得推进力：公开场合表现好，长期无人回应就容易泄气。",
        counter="太阳落陷（亥/子）时外在输出会内敛，表现成「私下热心但不愿被公开提起」。",
        citation=_cited("太阳主发散、主贵，守命喜施与而重名声", "卷一·問太陽所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.wuqu.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "武曲"),),
        claim="以结果衡量事情，务实胜过铺陈；不擅长处理「没结果但必须维系」的关系。",
        counter="会照文昌/文曲后，务实里会带方法论的讲究，也愿意为长期投入做解释。",
        citation=_cited("武曲为财星、主刚毅，守命重实际", "卷一·問武曲星所主為何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.tiantong.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天同"),),
        claim="状态好才做得动：感受先行，硬撑会让效率塌得比常人快。",
        counter="见擎羊/陀罗时反而能长期忍耐，「感受先行」变成「忍着直到受不了」。",
        citation=_cited("天同主福、主柔和，守命重感受与安逸", "卷一·問天同星所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.lianzhen.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "廉贞"),),
        claim="边界感强、爱憎分明；一旦认定被侵犯，反应会比事情本身大。",
        counter="廉贞化忌时才明显放大；不化忌时会表现为原则清楚但可商量。",
        citation=_cited("廉贞主囚、主情，守命个性分明而重边界", "卷一·問廉貞所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.tianfu.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天府"),),
        claim="重储备与稳定，先把底盘做实再谈扩张；对「没底」的事本能回避。",
        counter="会照七杀/破军时也会冒险，只是冒险前一定要先留退路。",
        citation=_cited("天府为库、主稳，守命重积蓄与守成", "卷一·問天府所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.taiyin.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "太阴"),),
        claim="感受细、记性好；想清楚才说，容易被误读成疏离。",
        counter="太阴落陷（巳/午）或见火铃时，内敛会转成情绪起伏明显。",
        citation=_cited("太阴主静、主藏，守命细腻内敛", "卷一·問太陰星所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.tanlang.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "贪狼"),),
        claim="兴趣广、对新鲜刺激敏感；难点不在开始，而在把一件事做到收尾。",
        counter="见禄存或化禄时，兴趣能转成可变现的多线生意，「收不了尾」不再是主要问题。",
        citation=_cited("贪狼主欲、主多才，守命兴趣广而好学", "卷一·問貪狼所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.jumen.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "巨门"),),
        claim="口才与口舌同源：把话讲透是你擅长的事，也是关系摩擦的主要来源。",
        counter="巨门化禄或会照天同时，表达偏解释与安抚，摩擦显著减少。",
        citation=_cited("巨门主口舌，守命善辩亦易招非", "卷一·問巨門所主若何？"),
        strength=STRENGTH_MAIN, topic="表达",
    ),
    Rule(
        id="zw.tianxiang.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天相"),),
        claim="擅长协调与承接，习惯先照顾场面；代价是自己真正想要什么常常排到最后。",
        counter="天相被擎羊/陀罗夹制时，会从照顾场面翻成懒得再管。",
        citation=_cited("天相为印、主辅佐，守命重协调与体面", "卷一·問天相星所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.tianliang.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天梁"),),
        claim="习惯站在照看别人、给判断的位置；被反对时容易升级成讲道理比赛。",
        counter="见天马或迁移宫强时，护人倾向会外化为跑动与代劳，而非说教。",
        citation=_cited("天梁主荫、主清高，守命好济人而近于说理", "卷一·問天梁星所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.qisha.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "七杀"),),
        claim="行动先于方案，耐重复性差；在需要临场决断的场合占便宜，在需要长期细节的场合吃亏。",
        counter="会照文昌/文曲或化权时，冲劲会被组织进计划，不再表现为先干再说。",
        citation=_cited("七杀主将、主肃杀，守命果断而少耐性", "卷一·問七殺星所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.pojun.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "破军"),),
        claim="重开新局、轻做维护；旧结构一旦失效，你会比多数人更早决定推倒重来。",
        counter="见禄存或化禄时，会把「重来」用在可控范围内，表现为翻新而非推倒。",
        citation=_cited("破军主耗、主变，守命喜开创而惮守成", "卷一·問破軍所主若何？"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="zw.kong.palace.ming",
        system="ziwei",
        when=(("宫无主星", "命宫"),),
        claim="命宫无主星，主题随环境与对宫迁移：底色是在关系与外部反馈里长出来的，不容易被一句话概括。",
        counter="本盘不排对宫借星，此条只说「变」，不说「借来哪一颗」——要对宫取象须另按迁移宫主星谈。",
        citation=derived("命宫无主星时以迁移宫为对宫取象——这是本盘的结构事实，不是典籍原文"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    # ---------------- 辅星、煞星 ----------------
    Rule(
        id="zw.zuoyou.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "左辅"), ("宫有星", "命宫", "右弼")),
        claim="明暗两路都有人帮：明面的援手看得见，暗里的援手往往事后才知道。",
        counter="若同时见擎羊/陀罗同宫，助力会夹杂消耗，变成人情债式的支持。",
        # 辅弼在卷一没有合论段，只有「問左輔」「問右弼」两段；条目的读法是两者同守，
        # 所以取「問右弼」段末那首歌（歌里直接把辅弼并列），引文落在"辅佐"二字上。
        citation=_cited("左辅右弼主辅佐，同守命主多得人助", "卷一·问右弼所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zw.tiankui.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天魁"),),
        claim="麻烦时容易被「明面上的人」拉一把：介绍、提名、担保这类动作更常找上你。",
        counter="若命宫主星弱而煞重，援手常以「提醒你别踩坑」的形式出现，而非直接给资源；"
                "另需知道：原书把魁钺合在一段（「若魁临命，钺守身…得贵人成就扶助」），"
                "并未分出「阳贵／阴贵」，明暗之别是本盘的读法，不是原文字面。",
        # 全書把魁钺合在一段（「問天魁天鉞星所主若何」），且明写「若魁臨命，鉞守身」。
        # 条目的"明贵"一面由此段「得貴人成就扶助」而来；"明/暗"之分原文没有，见 P4-2 报告。
        citation=_cited("天魁主阳贵，守命多得明处提携", "卷一·问天魁天钺星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zw.tianyue.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天钺"),),
        claim="援手多来自「暗处」：不声张的提醒、私下递来的机会，事后才知道是谁帮的。",
        counter="天钺与天魁永远分居两宫（相差六位），所以本盘不会出现「魁钺同宫」——若哪份报告这么写，"
                "必是编造；另外原书这一段是魁钺合论、写的是「钺守身」，「阴贵」「暗处」是本盘的读法，"
                "原文没有这一分。",
        # 与天魁共用同一段（原文就是魁钺合论）。段里说的是「鉞守身」而非守命，
        # 且不分"阴贵/阳贵"——这处不对等在 P4-2 报告里记着，不在这里抹平。
        citation=_cited("天钺主阴贵，守命多得暗处相助", "卷一·问天魁天钺星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zw.wenchang.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "文昌"),),
        claim="表达与学习走文本、条理这条路：写下来比说出口更能显出你的水平。",
        counter="见火星/铃星时文气会被冲散，表现为思路快但成文反复改。",
        citation=_cited("文昌主文、主条理，守命利于文书与考据", "卷一·問文昌星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="表达",
    ),
    Rule(
        id="zw.lucun.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "禄存"),),
        claim="守财强于开财：钱一旦进来很难被你说动花出去，机会来了却可能因为怕动本金而错过。",
        counter="见天马同宫（禄马交驰）时，守财会转成钱跟着动，保守程度下降。",
        # 「若獨守命而無吉化，乃看財奴耳」是全書对"守财"最直白的一句。
        citation=_cited("禄存主守、主财库，守命重积蓄而少挥霍", "卷一·问禄存星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="财务",
    ),
    Rule(
        id="zw.qingyang.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "擎羊"),),
        claim="冲劲与自伤同源：你能在别人退的地方顶上去，也容易在情绪上把自己划伤。",
        counter="见天梁或化科时，硬会转成按规矩硬，冲突成本下降。",
        citation=_cited("擎羊主刑、主刚，守命性刚而易伤", "卷一·问擎羊星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="zw.tuoluo.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "陀罗"),),
        claim="拖延与打磨同源：不轻易交半成品，代价是窗口关得比成品来得早。",
        counter="见化禄或禄存时，打磨会得到市场认可，慢就变成溢价而非损失。",
        # 「作事進退」「橫成橫破」是"迁延"的原文说法。
        citation=_cited("陀罗主钝、主磨，守命事多迁延", "卷一·问陀罗星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="zw.tianxing.ming",
        system="ziwei",
        when=(("宫有星", "命宫", "天刑"),),
        claim="自我约束强，对不合规矩的容忍度低；容易用标准要求自己，也顺手要求别人。",
        counter="天刑落命而福德见天同时，标准会只对自己严，对别人反而宽松。",
        # **没挂上原典**（P4-2 逐条核过，P4 后一轮复核补正了一半）：
        # 全書「問天刑星所主若何」是**两说并存**——
        #   散文：「天刑守命身，不為僧道定主孤刑，不夭則貧……官事牢獄失財」（孤克与官非）；
        #   歌诀：「天刑未必是凶星，入廟名為天喜神，昌曲吉星來湊合，定然獻策到王庭」（入庙转吉）。
        # 两说都**没有**「主規、自律而嚴」这一层：那是我们从「刑＝法度」这一层意思推出来的，
        # 属本盘读法。所以仍然不挂——把歌诀挂上去会让读者以为"原典说了自律"，
        # 那是拿一句"未必是凶星"给一句"自我约束强"作保，同样是错配。
        citation=_c("天刑主刑、主规，守命自律而严"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    # ---------------- 财帛 / 夫妻 / 福德 ----------------
    Rule(
        id="zw.huoxing.caibo",
        system="ziwei",
        when=(("宫有星", "财帛", "火星"),),
        claim="钱来得急去得也急：进账时容易顺手加码，回撤时又容易一次性清仓。",
        counter="若财帛宫同时见禄存或化禄，急来急去会被先存一笔的习惯截住。",
        # 这一条是**宫位分论**：卷二「五财帛」逐星分论里有火星一条，逐字对得上「暴发暴败」。
        citation=_cited("火星主暴发暴败，入财帛主财来速而难守", "卷二·五财帛"),
        strength=STRENGTH_MAIN, topic="财务",
    ),
    Rule(
        id="zw.kongjie.caibo",
        system="ziwei",
        when=(("宫有星", "财帛", "地空"), ("宫有星", "财帛", "地劫")),
        claim="现金留存差：钱容易变成看不见的东西（体验、课程、人情），账面上说不出花在哪。",
        counter="若田宅宫有禄存或天府，钱会转成不动产/长期资产，账面留存反而好转。",
        # 空劫在卷二「五财帛」里**没有**独立条目（只作为别的星的修饰语出现），
        # 所以挂的是卷一「問天空地劫所主若何」的星性总论：「定主破財」。
        # 宫位落点（财帛）在原文里没有对应句——这一点记在 P4-2 报告，不在这里假装补上。
        citation=_cited("地空地劫主虚耗，入财帛主财难聚", "卷一·问天空地劫所主若何？"),
        strength=STRENGTH_MAIN, topic="财务",
    ),
    Rule(
        id="zw.hongluan.fuqi",
        system="ziwei",
        when=(("宫有星", "夫妻", "红鸾"),),
        claim="婚缘显性：这个主题在你人生里出现得早，也更容易被外人看见与讨论。",
        counter="见空亡/截路同宫时，显性会打折：事情被看见，但不一定走成结果。",
        # **没挂上原典**（P4-2 逐条核过）：全書三卷里红鸾只有三处——
        # 「紅鸞天喜屬水」（卷二星性表）、「安红鸾天喜诀」（安星法）、
        # 以及卷一赋文「淫奔大行，紅鸞差逢貪宿」一句。**没有**红鸾入夫妻宫的读法。
        # 用表格或安星诀去顶"入夫妻主姻缘显"就是拿排盘方法冒充断语。
        citation=_c("红鸾主婚喜，入夫妻宫主姻缘显"),
        strength=STRENGTH_MAIN, topic="关系",
    ),
    Rule(
        id="zw.guchen.fude",
        system="ziwei",
        when=(("宫有星", "福德", "孤辰"),),
        claim="独处需求高：热闹能参加，但要有明确的退场时间，否则会明显耗电。",
        counter="福德见天同/天梁时，独处需求会表现为需要有质量的陪伴，而非完全独处。",
        # **没挂上原典**（P4-2 逐条核过）：全書没有"孤辰"这条星曜的段落。
        # 唯一出现「孤辰」二字的地方是七杀段里的比喻「實成敗之孤辰」——那是说七杀，
        # 不是论孤辰星。拿它当孤辰的原典落点是张冠李戴。
        citation=_c("孤辰主孤，入福德主喜静而需独处"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="zw.kongwang.fude",
        system="ziwei",
        when=(("宫有星", "福德", "空亡"),),
        claim="兴趣热度短、容易在快到手时失去兴致；这不是懒，是想要的那个东西消解了。",
        counter="见禄存/化禄时，热度会靠利益回报维持，短热度问题被外部结构兜住。",
        # **没挂上原典**（P4-2 逐条核过）：全書里的"空亡"是煞名（截路空亡/旬空/天空），
        # 通篇只作「忌見」「不落空亡」这类附注出现，**没有**空亡入福德宫的读法，
        # 也没有把它当星曜单列的一段。卷二「十一福德」逐星分论里同样没有空亡条。
        citation=_c("空亡主虚，入福德主兴致易散"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="zw.tianyao.fude",
        system="ziwei",
        when=(("宫有星", "福德", "天姚"),),
        claim="对审美与氛围敏感，容易被好看的东西带走判断；决策前最好隔一晚。",
        counter="见天刑或化科时，审美会转成品味与标准，冲动成分下降。",
        # 天姚在卷二「十一福德」没有条目，挂的是卷一「問天姚星所主若何」。
        # 原文讲「善顏色、風流」——与"对好看的东西敏感"同向；但原文语气是道德批判
        # （「心性陰毒」「主淫」），这一点在 P4-2 报告里点名，不在这里悄悄抹掉。
        citation=_cited("天姚主风流、主美，入福德主喜美好之事", "卷一·问天姚星所主若何？"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
)
