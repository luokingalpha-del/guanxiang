"""八字的知识条目（十神、神煞、刑冲合会的通行读法）。

与紫微那批同规矩：只写倾向与代价、每条带反例、依据分档不美化。

八字侧比紫微侧更需要小心一件事：**同一颗十神在不同位置意义不同**。
所以本批条目的 `when` 一律带位置（月干/日支/年干/时干），
不写「命带七杀」这种不分位置的说法——那种写法既无法复核，也容易套到所有人身上。

反例里经常要引用"某种说法"。引号统一用「」，避免与 Python 字符串定界符打架。

出处状态（P4-3 更新）：**大部分条目仍是 `cited`，三条已经升到 `verified`。**
- 挂「子平通行读法（通行本，未校勘）」的：只有书名与版本印象，影印本不在手上 → `retrieved=False`；
- 挂「神煞通行口诀」的：表就是由这些韵文推出来的，文本在仓库里 → `retrieved=True`，
  但这只说明"这句话我们有"，不说明它出自哪本影印本，所以同样只是 `cited`
  （口诀汇编在 `Source.independent` 上是 False，凑不成"两个独立来源"）；
- 挂「本工具结构推演」的：出处就是我们自己，永远不是独立源；
- **升到 `verified` 的三条**（`bz.zhengguan.yuegan` / `bz.qisha.yuegan` / `bz.kuigang`）：
  各挂两个独立著作（《三命通會》与《淵海子平》，谱系分别是"三命通會系"与"子平系"），
  四条坐标（url + revision + retrieved_at + 段落 + 逐字引文）全部落在
  `engine/knowledge/data/canon/*.json` 里，凭 revision 可以重取到同一段文本。
  这三条是 docs/62 §3 里"八字是四个板块里唯一能到 verified 的"那句话的落地。

为什么升档只挑三条而不是二十条：`verified` 说的是"两个独立版本逐字核过同一件事"，
而这两本书的通篇行文常常在**同一段**里各说各话。挑得少不是保守，是不想把
"我核过两句原文"说成"我核过一整批条目"。想再加，就按同一路径做，别改判据。
"""

from __future__ import annotations

from engine.knowledge.schema import (Citation, Rule, STATUS_VERIFIED,
                                     STRENGTH_CORROBORATE, STRENGTH_MAIN)
from engine.knowledge.sources import (ZIPING_TONGXING, cite_many, common,
                                      derived, from_index, mnemonic,
                                      mnemonic_source)


def _c(text: str) -> Citation:
    """通行说法：出处是子平一系通行读法，未校勘原文。"""
    return common(text, ZIPING_TONGXING)


def _mnemonic(text: str) -> Citation:
    """口诀档：本盘的神煞表就是由这句话推出来的，所以可复现。"""
    return mnemonic(text)


def _two_books(text: str, level: str, first: tuple[str, str],
               second: tuple[str, str], verse: str | None = None) -> Citation:
    """两个独立文献来源 → `verified`。

    `text` 是这条依据的主表述，**内容一字不改**（docs/62 §7：`claim` / `counter` /
    `citation.text` 是保护字段，升档只动出处链，不动说法本身）。
    `first` / `second` 是 `(书名, 段落键)`，坐标与原文都从原典索引里取
    （见 `sources.from_index`）。`verse` 非空时把口诀韵文也留在来源链上：
    它说明这条规则的表格是怎么来的，但由于 `independent=False`，
    它**不参与**"两个独立来源"的计数——留着是为了可溯，不是为了凑数。
    """
    chain = [from_index(*first), from_index(*second)]
    if verse:
        chain.append(mnemonic_source(verse))
    return cite_many(text, level, *chain, status=STATUS_VERIFIED)


RULES: tuple[Rule, ...] = (
    # ---------------- 十神（按位置） ----------------
    Rule(
        id="bz.qisha.yuegan",
        system="bazi",
        when=(("十神干", "month", "七杀"),),
        claim="用外部压力驱动自己：没人盯着也能推，但松弛时刻容易被自己判成懈怠。",
        counter="若日主极弱而七杀无制，压力会转成持续紧绷与回避，而非驱动力。",
        citation=_two_books("七杀在月干为当令之杀，主压力与魄力并存", "通行说法",
                            ("三命通會", "卷五·论偏官"),
                            ("淵海子平", "全書·论七杀")),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="bz.zhengguan.yuegan",
        system="bazi",
        when=(("十神干", "month", "正官"),),
        claim="靠规则与身份感定位自己：有明确职责时表现最稳，模糊地带会反复确认边界。",
        counter="正官被伤官贴近克制时，规则感会翻转成对规矩的抗拒。",
        citation=_two_books("正官在月干为当令之官，主责任与秩序", "通行说法",
                            ("三命通會", "卷五·论正官"),
                            ("淵海子平", "全書·正官论")),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="bz.zhengyin.yuegan",
        system="bazi",
        when=(("十神干", "month", "正印"),),
        claim="学习与吸收是主要路径：先把体系搞清楚再动手，动手之前需要有被允许的感觉。",
        counter="印重而食伤弱时，吸收会变成只进不出，表现为学历与证书很多但产出少。",
        citation=_c("正印在月干主受荫与吸纳，重学理"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="bz.pianyin.yuegan",
        system="bazi",
        when=(("十神干", "month", "偏印"),),
        claim="对正统路径不耐，偏好冷门与自成一派的方法；别人不易复述你在想什么。",
        counter="偏印遇食神（枭神夺食）时，独特方法会变成难以交付，合作成本升高。",
        citation=_c("偏印主偏门之学，性近孤而善独思"),
        strength=STRENGTH_MAIN, topic="性格",
    ),
    Rule(
        id="bz.piancai.yuegan",
        system="bazi",
        when=(("十神干", "month", "偏财"),),
        claim="对机会与流动性敏感：擅长从人际与信息里找钱，不擅长守着固定流程挣。",
        counter="偏财无根而比劫重时，机会多但留不住，容易反复进出。",
        citation=_c("偏财在月干主流动之财与人情资源"),
        strength=STRENGTH_MAIN, topic="财务",
    ),
    Rule(
        id="bz.shishang.zhigan",
        system="bazi",
        when=(("十神干", "time", "食神"),),
        claim="表达与享受同一条通道：把事情讲明白、做成可交付的样子，是你的舒适区。",
        counter="食神被偏印夺时，表达会转成自娱，交付意愿下降。",
        citation=_c("食神在时干主晚运之表达与享受"),
        strength=STRENGTH_CORROBORATE, topic="表达",
    ),
    Rule(
        id="bz.shangguan.zhigan",
        system="bazi",
        when=(("十神干", "time", "伤官"),),
        claim="对既定说法天然不服：能提出别人没想到的角度，也容易在表达上撞到权威。",
        counter="伤官佩印时，不服会转成有理有据的重构，冲突成本下降。",
        citation=_c("伤官在时干主才智外露而少拘束"),
        strength=STRENGTH_MAIN, topic="表达",
    ),
    Rule(
        id="bz.bijian.rizhi",
        system="bazi",
        when=(("十神支", "day", "比肩"),),
        claim="在亲密关系里重对等：付出要对得上，单方面的迁就撑不久。",
        counter="比肩遇官杀有力时，对等需求会收在规则框架内，不表现为硬碰。",
        citation=_c("日支为配偶宫，见比肩主重平等"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.zhengguan.rizhi",
        system="bazi",
        when=(("十神支", "day", "正官"),),
        claim="亲密关系里需要一个明确的框架（约定、身份、对外说法），含糊会持续消耗你。",
        counter="官星过旺而日主弱时，框架会变成压迫感，反而想从关系里退开。",
        citation=_c("日支见正官，主配偶宫重名分与规矩"),
        strength=STRENGTH_MAIN, topic="关系",
    ),
    Rule(
        id="bz.zhengcai.rizhi",
        system="bazi",
        when=(("十神支", "day", "正财"),),
        claim="在关系里用实际投入表达在意：给资源、解决问题，而不是讨论感受。",
        counter="财星被比劫分夺时，投入会带计较，容易为付出算账。",
        citation=_c("日支见正财，主以实用方式经营关系"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ---------------- 关系层 ----------------
    Rule(
        id="bz.chong.sizhu",
        system="bazi",
        when=(("关系", "六冲"),),
        claim="四柱内部存在对冲：同一时间要往两个方向使劲，是这张盘的常态节奏。",
        counter="本盘只报「有冲」不判强弱；年日冲与月日冲的实际张力差别很大，须逐对看 `relations` 里的 at 字段。",
        citation=derived("四柱对冲即两股力量互逆——结构事实的直接推论，不是典籍原文"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.sanhe.huo",
        system="bazi",
        when=(("三合五行", "火"),),
        claim="火成局：表达、外显与热度是这张盘的合力方向，容易被看见也容易被消耗。",
        counter="若局中火无根，成局只是看起来有势，实际持续力有限。",
        citation=_c("三合成局者，其五行之势聚于一处"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    # ---------------- 神煞 ----------------
    Rule(
        id="bz.tianyi",
        system="bazi",
        when=(("神煞", "天乙贵人"),),
        claim="盘上有天乙贵人：遇事容易碰到愿意替你说一句话的人，但援手多出现在关键节点而非日常。",
        counter="贵人所落之柱决定援手出现的阶段（年柱偏早年环境、时柱偏晚运与人脉）；不看位置单说「有贵人」没有信息量。",
        citation=_mnemonic("甲戊庚牛羊，乙己鼠猴乡，丙丁猪鸡位，壬癸兔蛇藏，六辛逢马虎"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.yangren",
        system="bazi",
        when=(("神煞", "羊刃"),),
        claim="羊刃在盘：冲劲足、临界点低，能在硬碰硬的场合顶住，也容易把自己划伤。",
        counter="羊刃有制（官杀有力或食伤泄秀）时，硬度会转成执行力；无制时才表现为伤人伤己。",
        citation=_mnemonic("阳干取帝旺位：甲卯、丙午、戊午、庚酉、壬子"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.yima",
        system="bazi",
        when=(("神煞", "驿马"),),
        claim="驿马在盘：环境与位置的变动频率高于同龄人，稳定是选择而非默认。",
        counter="驿马被合住（如与时支六合）时，动的意愿仍在但实际迁动减少。",
        citation=_mnemonic("申子辰马在寅，寅午戌马在申，巳酉丑马在亥，亥卯未马在巳"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.huagai",
        system="bazi",
        when=(("神煞", "华盖"),),
        claim="华盖在盘：独处时效率最高，对玄学、艺术、冷门领域天然有耐心。",
        counter="华盖遇驿马或桃花时，独处需求会被外部活动稀释，表现成间歇性闭关。",
        citation=_mnemonic("申子辰见辰，寅午戌见戌，巳酉丑见丑，亥卯未见未"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.guchen",
        system="bazi",
        when=(("神煞", "孤辰"),),
        claim="孤辰在盘：对没人打扰的时间需求明确，长期缺乏独处会明显掉状态。",
        counter="这条只支撑作息偏好，不足以支撑「关系冷淡」这类判断——那是另一层的事。",
        citation=_mnemonic("寅卯辰年孤巳，巳午未年孤申，申酉戌年孤亥，亥子丑年孤寅"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.kuigang",
        system="bazi",
        when=(("神煞", "魁罡"),),
        claim="魁罡日：认死理、不服软，适合需要硬扛角色的位置，不适合长期做协调妥协。",
        counter="魁罡遇强官杀或刑冲时，硬会变成持续内耗，反而不如普通日柱耐受。",
        citation=_two_books("魁罡四日：庚辰、庚戌、壬辰、戊戌", "口诀",
                            ("三命通會", "卷六·魁罡"),
                            ("淵海子平", "全書·论魁罡"),
                            verse="魁罡四日：庚辰、庚戌、壬辰、戊戌"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.taohua",
        system="bazi",
        when=(("神煞", "桃花"),),
        claim="桃花在盘：关系相关的事更容易发生在你身上，也更容易被旁人拿来讨论。",
        counter="桃花只说明这个主题显性，不说明结果好坏；把它当婚恋结论属于过度推断，本盘禁止。",
        citation=_mnemonic("申子辰在酉，寅午戌在卯，巳酉丑在午，亥卯未在子"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.tiande",
        system="bazi",
        when=(("神煞", "天德贵人"),),
        claim="天德在盘：遇到麻烦时容易出现化解口——不是问题不发生，而是有缓冲垫。",
        counter="德星不抵结构性的冲克；若同时刑冲重叠，缓冲只降低幅度，不改变方向。",
        citation=_mnemonic("正丁二申三壬四辛五亥六甲七癸八寅九丙十乙冬巳腊庚"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
)