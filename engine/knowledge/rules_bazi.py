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

## 第二批（刑冲合会 5 条 ＋ 神煞 4 条）：把"算了没讲"变成"可核的落点"

`docs/64 §3.1` 指出两处"我们有谓词、有星表，却没有条目"的地方：`holds()` 早已认识
六合/三合/三会/六冲/六害/刑/五合/天干相冲，而八字侧只用过六冲；`shensha.py` 实算 19 颗，
条目只讲了 8 颗。本批按"已有的谓词 ＋ 已有的星表"补 9 条，**没有新增任何谓词、没有新增任何星**。

落点是《三命通會》卷二（刑冲合会）与卷三（神煞）的**专段**，键与引文都落在
`data/canon/sanming-tonghui.json` 里，逐字从整卷快照截取。为什么每条只挂**一个**来源、
状态只写 `cited`：本批每条的原文只在《三命通會》这一部书里核到，
另一部（《淵海子平》）在对应主题上没有可逐字核的对应段；
单源 + 同谱系就是 `cited` 的上限，凑 `corroborated` 需要第二部独立著作，不能拿本书的另一段顶。

三条写作口径（与第一批一致，但本批更容易踩，所以写在这里）：

1. **`claim` 不用原句**。原书的句子进索引的 `quote`，`claim` 是我们自己的白话读法；
   抄一句原文进 `claim` 等于把"引文"和"我们的读法"混成一件事。
2. **原书的吉凶断语不许悄悄改写成好话**。卷二、卷三里大量段落是"某系主某凶/主贵"，
   我们只取其中的**结构**（谁与谁成局、成刑、成害），凡与原书断语不同向的，
   都在 `counter` 里写明"原书此处作某断，本盘只取其结构"。
3. **旁证不升主证**。这 9 条的 `strength` 一律 `STRENGTH_CORROBORATE`：
   神煞在 `shensha.py` 里本来就写明"只作旁证"，关系结构也只说明"盘上有这个结构"，
   都不足以单独支撑一段结论。
"""

from __future__ import annotations

from engine.knowledge.schema import (Citation, Rule, LEVEL_COMMON, STATUS_VERIFIED,
                                     STRENGTH_CORROBORATE, STRENGTH_MAIN)
from engine.knowledge.sources import (ZIPING_TONGXING, cite, cite_many, common,
                                      derived, from_index, mnemonic,
                                      mnemonic_source)


def _c(text: str) -> Citation:
    """通行说法：出处是子平一系通行读法，未校勘原文。"""
    return common(text, ZIPING_TONGXING)


def _canon(text: str, key: str) -> Citation:
    """落点档：`text` 是我们的白话读法，出处是《三命通會》索引里的某卷某段。

    为什么状态只到 `cited`：这条路只挂得下**一个**来源。`corroborated` 要求两个
    不同书的独立来源（`schema.Citation.validate()` 逐条拦），而本批主题在第二部
    著作里没有可逐字核的对应段——硬凑就只能拿同书另一段顶，那正是"同祖本自证"。
    所以这里不设 `status` 参数：想升档请走 `_two_books()`，别在这个工厂上开孔。
    """
    return cite(text, LEVEL_COMMON, from_index("三命通會", key))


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
        counter="本盘只报「有冲」不判强弱，也不判吉凶——原书这一段的判语是「大概为凶」，"
                "又分出冲处相生为福、冲处相克为祸两层，那两层判词一律不取；"
                "年日冲与月日冲的实际张力差别很大，须逐对看 `relations` 里的 at 字段。",
        # P4 回填轮的**改口径**（原先是 `derived(...)`「本工具结构推演」，无落点）：
        # 《三命通會》卷二有【论冲击】专段，明写「地支取七位为冲」「相冲者，十二支战击之神」，
        # 我们说的「两股力量互逆」就是这段话的结构层。所以它不是自撰，是**有落点的通行说法**；
        # 但原书的吉凶判语（相生为福/相克为祸）与本盘「只报结构」的立场不同向，故写进 counter。
        citation=_canon("六冲：地支相隔七位，其势必逆（原书作「相冲」「冲击」）", "卷二·论冲击"),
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
    # P5-1：这 6 条原先只有"口诀"档（`_mnemonic`，非独立源、不计入 K1）。
    # 它们的落点其实早就在《三命通會》卷二/卷三里，只是 P4 那批没接。
    # 接法统一为：**引文给原典，口诀退回 counter**——口诀仍是本盘排盘的依据，
    # 但它说明的是"怎么算出来的"，不是"这句话是谁说的"，两者不能互相顶替。
    # 每条都要写清"原书口径 vs 我们的读法"是否同向，不同向的一律在 counter 里点名。
    Rule(
        id="bz.tianyi",
        system="bazi",
        when=(("神煞", "天乙贵人"),),
        claim="盘上有天乙贵人：遇事容易碰到愿意替你说一句话的人，但援手多出现在关键节点而非日常。",
        counter="贵人所落之柱决定援手出现的阶段（年柱偏早年环境、时柱偏晚运与人脉）；"
                "不看位置单说「有贵人」没有信息量。**原书口径**：这一段讲的是"
                "「所至之处，一切凶煞隐然而避」——是**辟邪解厄**，不是「有人替你说话」；"
                "后半另有昼夜贵、阳贵阴贵的取舍，本盘不取。"
                "起法口诀：甲戊庚牛羊，乙己鼠猴乡，丙丁猪鸡位，壬癸兔蛇藏，六辛逢马虎。",
        citation=_canon("天乙贵人：贵神所在，凶煞隐避", "卷三·论天乙贵人"),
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
        counter="驿马被合住（如与时支六合）时，动的意愿仍在但实际迁动减少。"
                "**原书口径**：这一段前半只讲「驿马者，乃先天三合数也」的起法（四局各一路），"
                "后半是马的名目与吉凶（福星马、大败马、驮尸马之类），本盘**只取「动」这一层**，"
                "吉凶名目一概不取。起法口诀：申子辰马在寅，寅午戌马在申，巳酉丑马在亥，亥卯未马在巳。",
        citation=_canon("驿马：三合之数所推的动位", "卷三·论驿马"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.huagai",
        system="bazi",
        when=(("神煞", "华盖"),),
        claim="华盖在盘：独处时效率最高，对玄学、艺术、冷门领域天然有耐心。",
        counter="华盖遇驿马或桃花时，独处需求会被外部活动稀释，表现成间歇性闭关。"
                "**原书口径**：这一段对华盖的判词是「凡人命得华盖，多主孤寡，总贵亦不免孤独，"
                "作僧道艺术论」，后接《理愚歌》「华盖虽吉亦有妨，或为孽子或孤孀」——"
                "**「孤寡」是凶断，我们取的是同一现象的现代说法**（独处效率、冷门领域的耐心），"
                "不带孤寡的意思，也不作六亲推断。起法口诀：申子辰见辰，寅午戌见戌，"
                "巳酉丑见丑，亥卯未见未。",
        citation=_canon("华盖：覆于帝座之星，主孤高而亲艺文", "卷二·论将星华盖"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.guchen",
        system="bazi",
        when=(("神煞", "孤辰"),),
        claim="孤辰在盘：对没人打扰的时间需求明确，长期缺乏独处会明显掉状态。",
        counter="这条只支撑作息偏好，不足以支撑「关系冷淡」这类判断——那是另一层的事。"
                "**原书口径**：这一段以「老而无夫曰寡，幼而无父曰孤」立义，是**亲缘缺损**之象，"
                "还分「在阳宫妨父、在阴宫妨母」一类的断法；本盘只取「孤」的字面一层，"
                "不作六亲缺损推断。起法口诀：寅卯辰年孤巳，巳午未年孤申，申酉戌年孤亥，"
                "亥子丑年孤寅。",
        citation=_canon("孤辰：进前一辰为孤，阴阳惆怅之义", "卷三·论孤辰寡宿"),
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
        counter="桃花只说明这个主题显性，不说明结果好坏；把它当婚恋结论属于过度推断，本盘禁止。"
                "**原书口径**：咸池（即桃花煞）在《三命通會》里判得极重——"
                "「其神之奸邪淫鄙…破散家业，唯务贪淫」「妇人尤忌之」「有破无成，非为吉兆」。"
                "那些判词**一条都不取**；本盘取的是它作为「五行沐浴之地、万物暗昧之时」的结构义"
                "（未定型、易受吸引），以及「一名败神，一名桃花煞」这个同星异名的事实。"
                "起法口诀：申子辰在酉，寅午戌在卯，巳酉丑在午，亥卯未在子。",
        citation=_canon("桃花：一名咸池，五行沐浴之地", "卷二·论咸池"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.tiande",
        system="bazi",
        when=(("神煞", "天德贵人"),),
        claim="天德在盘：遇到麻烦时容易出现化解口——不是问题不发生，而是有缓冲垫。",
        counter="德星不抵结构性的冲克；若同时刑冲重叠，缓冲只降低幅度，不改变方向。"
                "**原书口径**：这一段把天德说成「十二位宫，能回凶作善」，后文更推到"
                "「一生安逸，不犯刑，不逢盗，纵遇凶祸，自然消散」——那种**保票式的吉断不取**，"
                "本盘只说「有缓冲垫」，不说「遇祸消散」。起法口诀：正丁二申三壬四辛五亥六甲七癸八寅"
                "九丙十乙冬巳腊庚。",
        citation=_canon("天德：十二位宫，回凶作善", "卷三·论天月德（天德）"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ---------------- 关系层第二批（卷二·刑冲合会，5 条） ----------------
    # 只用 `match.py` 已有的 ("关系", <八种之一>) 谓词；八种之外的 半合/拱合
    # 没有谓词（`relations.py` 有字段，`match.py` 的 mapping 里没有），本批不写。
    Rule(
        id="bz.wuhe.tiangan",
        system="bazi",
        when=(("关系", "五合"),),
        claim="天干之间有合：事情容易经某段人情被推成，也容易被同一段人情牵住；"
              "分不清是自愿还是被关系绑着，是这类盘常见的处境。",
        counter="合不等于化：本盘只报「有合」，不判合化成立（化气要月令与时序条件，"
                "见 relations 的 out_of_scope）。原书按甲己、乙庚、丙辛、丁壬、戊癸五对"
                "分别作中正、仁义、威制、淫慝、无情之分，并给出尊崇宽厚或寡恩少义一类断语；"
                "本盘只取「两干相牵」这一层结构，那五组判词一律不取，也不把它当婚姻结论。",
        citation=_canon("天干五合：两干相牵，事由人情牵成，亦被人情牵住", "卷二·论十干合"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.liuhe.zhizhi",
        system="bazi",
        when=(("关系", "六合"),),
        claim="地支有六合：两支之间容易对上话，协调、结盟、互相让步这类事在你身上更容易发生。",
        counter="六合只说明「能靠近」，不说明靠近之后怎样：原书逐对列出福轻、福盛、福清、"
                "福慢一类分等（引《天元变化书》），本盘不取这些分等，也不判合化成立。"
                "同段还按性别立了忌（合绝与合贵各有所忌），这一层同样不取。"
                "同一对支出现在两处就报两对（看 relations.zhi.liuhe 的 at 字段），"
                "本盘不判两柱贴不贴。",
        citation=_canon("地支六合：两支相吸，善协调，靠近之后未必顺", "卷二·论支元六合"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    Rule(
        id="bz.sanhe.zhizhi",
        system="bazi",
        when=(("关系", "三合"),),
        claim="三支成局：同一股力量在盘上有三个落点，容易形成一条能长期走的路，"
              "也容易在同一条路上越走越窄。",
        counter="本盘的三合只在三支齐见时报出；两支不成局，另列在 relations.zhi.banhe "
                "与 gonghe，不按本条论。原书认为三支缺一便不能当作成局，这一点与本盘口径"
                "一致；但同节后半把成局直接判成形容姿美、福厚一类吉断，本盘只取「势聚于"
                "一处」，吉断不取。同段另有按性别立的忌（合里带煞对女命尤重），一并置之不取。",
        citation=_canon("三合成局：三支齐而势聚于一处", "卷二·论支元三合"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.xing.zhizhi",
        system="bazi",
        when=(("关系", "刑"),),
        claim="地支相刑：盘内有彼此磨损的一组关系，冲突多不在明面上，"
              "而在反复的自我校正里消耗。",
        counter="刑的取法各家有出入：本盘只判「同组两支以上并见」（子卯、寅巳申、丑戌未，"
                "以及辰午酉亥自见），不判单向谁刑谁；而原书是逐条按单向下断的（如申对寅）。"
                "原书并把这些刑按入贵格、入贱格分判吉凶，另有针对女命的产育凶断；"
                "本盘只取结构，判词一律不取。",
        citation=_canon("地支相刑：同组两支并见，磨损在暗处", "卷二·论三刑"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.hai.zhizhi",
        system="bazi",
        when=(("关系", "六害"),),
        claim="地支六害：本来能合上的两方在关键处互相拆台；"
              "这种损耗多半来自「本该帮你的那一方」。",
        counter="害必须两支并见才成立，本盘不判轻重、不排先后。原书逐对给出势家相害、"
                "官鬼相害一类分等，并把损克六亲写成结论，另附歌诀论日时何以最紧；"
                "本盘只取「合中生害」这一层，凶断与日时优先的说法都不取。"
                "同段末还写「女命尤忌」，这是性别断，本盘不取。",
        citation=_canon("地支六害：合中生害，损耗来自本该齐心的一方", "卷二·论六害"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
    # ---------------- 神煞第二批（卷三，4 条） ----------------
    # 星名全部来自 `shensha.py` 实算的 19 颗（`SHENSHA_NAMES`），没有新星、没有新查法。
    Rule(
        id="bz.lushen",
        system="bazi",
        when=(("神煞", "禄神"),),
        claim="禄神在盘：待遇与身份有一条走资历的稳定入口，靠够格的资格换相应资源，"
              "比靠机会更顺。",
        counter="禄神按日干查，落在哪一柱决定这条入口出现在哪个阶段（年柱偏早年环境、"
                "时柱偏晚运与人脉）；不看位置单说「有禄」没有信息量。原书把每干之禄再按"
                "所配天干分成福星禄、破禄、伏马禄等吉凶等级，本盘只判见与不见，"
                "不分这些等级，也不把禄直接当财。",
        citation=_canon("禄神：日干得势之位，待遇经资历而入", "卷三·论十干禄"),
        strength=STRENGTH_CORROBORATE, topic="财务",
    ),
    Rule(
        id="bz.jinyu",
        system="bazi",
        when=(("神煞", "金舆"),),
        claim="金舆在盘：重配置与体面，能把自己和身边的事安排得像样，"
              "旁人也容易因此高看一眼。",
        counter="金舆随禄而动（禄前两位），说明的是「得势之后怎么用」，不是一颗独立的吉星。"
                "原书在此处直接写妇人得之富贵、男子得之多妻妾，属性别化吉断；"
                "本盘只取结构，不作此断，也不把它当财富指标。"
                "**另须知道**：原书讲的是「车/载」这个明喻与性情判词，"
                "「重配置与体面、把事安排得像样」是我们的转写，这一步平移不在原文里。",
        citation=_canon("金舆：随禄而动的配置位，得势之后的体面", "卷三·论金舆"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.taiji",
        system="bazi",
        when=(("神煞", "太极贵人"),),
        claim="太极贵在盘：做事喜欢从一个源头查起，也要一个收得住的结尾；"
              "没有收尾的事会一直占着注意力。",
        counter="这条只说明日干与四支之间的这层对应成立。原书随后以《理愚歌》把四库全见"
                "判成至贵格局，那属格局层，本盘没有格局谓词，不据此推断贵显；"
                "太极贵也只作旁证，不能单独支撑一段结论。"
                "**另须知道**：原书讲的是「太初/始/成/收」这套宇宙论词义，"
                "「做事要查源头、要有收尾」是我们的转写，原文并没有说这种性格。",
        citation=_canon("太极贵：始与收的对应，做事要有收尾", "卷三·论太极贵"),
        strength=STRENGTH_CORROBORATE, topic="性格",
    ),
    Rule(
        id="bz.yuede",
        system="bazi",
        when=(("神煞", "月德贵人"),),
        claim="月德在盘：僵局里更容易被让一步，也更容易把话拉回可商量的地方。",
        counter="德星不抵结构性的冲克：原书说二德能压住凶煞、遇祸可以消散，"
                "本盘只取「缓和通道」这一层，不承诺解厄。另记一笔：电子本这句末尾写作"
                "「壬甲丙癸」，与其前文所举（巳酉丑月入垣于庚）不合，本盘取庚；"
                "原文照录不改字，此事在此单记。",
        citation=_canon("月德：月支三合组所会之辰，僵局里的缓和通道", "卷三·论天月德"),
        strength=STRENGTH_CORROBORATE, topic="关系",
    ),
)
