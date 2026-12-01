r"""术语 ↔ 原典对照表生成器（P4-7 首版 30 个）。

## 这个脚本解决什么问题

`docs/62 §4` 的 K5（术语挂载率）分母是 `engine.reading.lexicon.GLOSSARY`——
报告里被要求翻成白话的词。分子是 `canon/terms.json` 里**真的指到了某书某卷某句**的术语数。

所以本脚本只做一件事：把"术语 → (书, 卷, 引文)"的声明**写死在这里**，然后逐条
用离线可验的三件事证明它不是编的，再落成 JSON。

**声明是唯一真源，JSON 是产物**。要加一个术语，改 `TERMS` 再重跑；
不许手改 `terms.json`（`tests/test_terms_index.py` 会把条数与声明对上）。

## 每条为什么能过（三道闸，缺一不可）

1. **引文逐字出自快照**：`canon._normalize(quote) in canon._normalize(快照)`。
   改标点、改异体字、把两段拼起来都会在这里断。口径与 `canon.quote_sha256()` 同一处
   （去全部空白），所以不引入第二套比对口径。
2. **`sha256` 由引文现算**：`canon.quote_sha256(quote)`。落库后谁悄悄改一个字，摘要就对不上。
3. **`url` 与 `revision` 从索引文件里取**：同书同卷的任一条目。**不许自己编 revision**，
   也不许用"索引里没有条目的卷"——那种卷没有可信的 revision，硬填就是编造。

有 `index_key` 的 17 条额外跑一遍 `canon.verify_entry()`：那条引文与
`ziwei-quanshu.json` / `sanming-tonghui.json` 里已核过的条目**一字不差**
（同一句进两张表，不给它们分叉的机会）。

## 选词口径（怕下一个人以为这 30 个是随手挑的）

- 只从 `GLOSSARY` 里挑，且**优先**挑 49 条文案里真出现过的（K5 的下界清单，56 个）——
  本版 30 个**全部**在那 56 个里面，没有一个是"凑数的高级词"。
- 每一条都必须是原典**有专段解释这个术语**，不是"原文里提了一句"。
- 因此**没挂**的词及原因（不是漏了，是挂不上）：
  * `命宫` / `身宫` / `借星` / `对宫` / `夹宫` / `夫妻` / `田宅` / `财帛` / `迁移` / `福德`
    —— 《全書》正文里这些宫位名只作**行文用词**（"在夫妻主於隔角"），没有一段是
    "什么是命宫"。`借星` 在《全書》快照里一次都没出现。宁可空着，不把"提了一句"当解释。
  * `利益` / `落陷` / `得地` —— 亮度分级在快照里散见于断语，没有一段定义，同上。
  * 八字侧的 `驿马` / `天乙贵人` / `华盖` / `空亡` / `六冲` / `三合` —— **不在 `GLOSSARY`**，
    挂上去 K5 也数不到（`load_term_index` 只按 JSON 数，而 K5 的分母/口径是 GLOSSARY）。
    这类词要进来，得先在术语表里立词条，那是另一批的事（`docs/62 §8`：术语表是本仓库口径）。
  * `四柱` / `日主` / `比肩` / `劫财` / `月令` / `大运` —— 有段落，但那是"顺带提到"或
    "整段在讲别的"，达不到上面"专段解释"的标准；`劫财`《淵海子平》那段太短（13 字）。
  * `七杀` 只挂了一条（`三命通會·卷五·论偏官`）。它是紫微主星也是八字十神，
    `terms.json` 的键只有一个，本版选了**定义十神的那段**。

## 跑法

    & '.\_tools\python311\python.exe' _tools\build_terms_index.py          # 校验 + 写文件
    & '.\_tools\python311\python.exe' _tools\build_terms_index.py --check  # 只校验，不写

验不过就中止并且**不写文件**：宁可只交 22 个，也不能把一个擦边命中写进对照表。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                       # noqa: E402
from engine.knowledge.schema import QUOTE_LIMIT          # noqa: E402

OUT_PATH = canon.CANON_DIR / "terms.json"

# 本版只用这三本（三本都在 canon.SLUG_BY_BOOK 里登记过；别的书不能出现在这里）。
BOOKS = ("紫微斗數全書", "三命通會", "淵海子平")

# ── 声明（唯一真源） ────────────────────────────────────────────────────────
#
# `juan` 必须与 snapshots/<slug>/<卷>.txt 的文件名一致；`url` / `revision` 由
# `locator()` 从同书同卷的索引条目里取，这里刻意**不写**——写了就有两个真源。
# `index_key` 非空的，额外用 canon.verify_entry() 与已核过的索引条目对一遍。

TERMS: tuple[dict, ...] = (
    # ── 紫微斗數全書 · 卷一（《全書》逐星問答，每颗星一段"所主若何"） ──
    {"term": "紫微", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問紫微所主若何？",
     "quote": "答曰：紫微屬土，乃中天之尊星為帝座，主掌造化樞機，人生主宰。仗五行育萬物，以人命為之立定數。"},
    {"term": "天机", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問天機所主如何？",
     "quote": "答曰：天機屬木，南斗第三益算之善星也。後化氣曰善，又得地合之行事，解諸星之順逆。定數於人命，逢諸吉咸集，則萬事皆善。勤於禮佛，敬乎六親，利於林泉，宜於僧道。無惡虐不仁之心，有靈機應變之志。淵魚察見，作事有方。"},
    {"term": "太阳", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問太陽所主若何？",
     "quote": "答曰：太陽星屬火，日之精也。乃造化之表儀，在數主人有貴氣，能為文為武。諸吉集則降禎祥，處黑星則勞心費力。"},
    {"term": "武曲", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問武曲星所主為何？",
     "quote": "答曰：武曲北斗第六星，屬金，乃財帛宮主。與天府同宮有壽，其施權於十二宮分，其臨地有廟、旺、陷宮。主於人，性剛果決，有喜有怒，可福可災。"},
    {"term": "天同", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問天同星所主若何？",
     "quote": "答曰：天同星屬水，乃南方第四星也，為福德宮之主宰。復云：化福最喜遇吉曜，助福添祥，為人廉潔，貌稟清奇。有機樞無亢激，不怕七殺相侵，不怕諸殺同纏。"},
    {"term": "廉贞", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問廉貞所主若何？",
     "quote": "答曰：廉貞屬火，北斗第五星也。在斗司品秩，在數司權令。不臨廟旺，更犯官符，故曰化囚為殺。觸之不可解其禍，逢之不可測其祥。主人心狠性狂，不習禮義。逢帝座執威權，遇祿存主富貴，遇文昌好禮樂，遇殺曜顯武職，在官祿有威權，在身命為次桃花。"},
    {"term": "天府", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問天府所主若何？",
     "quote": "希夷先生曰：天府乃南斗延壽解厄之星，又曰司命。上相鎮國之星，在斗司權，在數則職掌財帛、田宅、衣祿之神。為帝之佐貳，能制羊陀為從，能化火鈴為福。主人相貌清奇，稟性溫良端雅。與昌曲會，必登首選。逢祿存武曲，必有巨萬之富。祕云：天府為祿庫，命逢終是富是也。"},
    {"term": "太阴", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問太陰星所主若何？",
     "quote": "答曰：太陰乃水之精，為田宅主，化富，與日為配。天儀表有上弦下弦之用，黃到黑到分勢尚好，虧數定廟樂。其為人也聰明俊秀，其稟性也端雅純祥。"},
    {"term": "贪狼", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問貪狼所主若何？",
     "quote": "答曰：貪狼北斗解厄之神，第一星也。屬水，化氣為桃花，為標準，乃主禍福之神。受善惡定奸詐瞞人，授學神仙之術。又好高吟浮蕩，作巧成拙。"},
    {"term": "巨门", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問巨門所主若何？",
     "quote": "答曰：巨門屬水、金。北斗第二星也，為陰精之星，化氣為暗。在身命一生招口舌之非；"},
    {"term": "天相", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問天相星所主若何？",
     "quote": "答曰：天相屬水，南斗第五星也。為司爵之宿，為福善，化氣曰印，是為官祿文星，佐帝之位。"},
    {"term": "天梁", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問天梁星所主若何？",
     "quote": "答曰：天梁屬土，南斗第二星也。司壽化氣為蔭為福壽，乃父母之主命化暴戾為祥和。於人命則性情磊落，於相貌則厚重溫謙，循直無私。"},
    {"term": "破军", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問破軍所主若何？",
     "quote": "答曰：破軍屬水，北斗第七星也，司夫妻、子息、奴僕之神。居子午入廟，在天為殺氣，在數為耗星，故化氣曰耗。"},
    {"term": "文昌", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·問文昌星所主若何？",
     "quote": "答曰：文昌主科甲，守身命主人幽閑儒雅，清秀魁梧，博文廣記，機變異常，一舉成名，披緋衣紫，福壽雙全。"},
    {"term": "禄存", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·问禄存星所主若何？",
     "quote": "希夷先生答曰：禄存北斗第三星，真人之宿，主人贵爵，掌人寿基。帝相扶之施权，日月得之增辉。天府武曲为厥职，天梁天同共其祥。十二宫中惟身命、田宅、财帛为要，主富。居迁移则佳，与帝星守官禄宜子孙爵秩。若独守命而无吉化，乃看财奴耳。"},
    {"term": "擎羊", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·问擎羊星所主若何？",
     "quote": "希夷先生答曰：擎羊北斗之助星。守身命性粗行暴，孤单，视亲为疏，翻恩为怨。入庙性刚果决，机谋好勇，主权贵。"},
    # ── 紫微斗數全書 · 卷一（辅星：本轮补的 10 个；《全書》每颗星一段"所主若何"） ──
    # 为什么这一批能一次补 10 个：卷一本来就是"逐星问答"，辅星与主星同体例。
    # 只有「地空」没补上——全书作「天空」，与本盘术语「地空」是否同指一星未定，
    # 名字对不上就不许悄悄映射（见 `_tools/verify_canon_index.py` 的复核口径）。
    {"term": "左辅", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "quote": "希夷先生答曰：左辅帝极主宰之星，守身命诸宫降福。主人形貌敦厚慷慨风流。"},
    {"term": "右弼", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "索引里那一条（`卷一·问右弼所主若何？`）收的是「辅弼为上相…」的歌诀，"
             "讲的是左辅右弼合称的位次；本表取同一段的散文定义句，故不走索引复核。",
     "quote": "希夷先生答曰：右弼帝极主宰之星，守身命文墨精通。紫府吉星同垣，财官双美，文武双全。"},
    {"term": "文曲", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "引文里「主科甲文车之宿」的「文车」照录原文（疑为「文章」之讹），不改字——"
             "改了就不再是这段快照里的句子。",
     "quote": "答曰：文曲属水，北斗第四星也，主科甲文车之宿。其象属水，与文昌同协，吉数最为祥，临身命中作科第之客。"},
    {"term": "天魁", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "原书这一段以「魁钺」合称，未分列二星；天魁与天钺共用同一句引文。",
     "quote": "希夷先生答曰：魁钺斗中司科之星，入命坐贵向贵，或得左右吉聚无不富贵。"},
    {"term": "天钺", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "同「天魁」一条：原文以「魁钺」合称，天钺没有单独的段落。",
     "quote": "希夷先生答曰：魁钺斗中司科之星，入命坐贵向贵，或得左右吉聚无不富贵。"},
    {"term": "天马", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "原文以「驿马」释天马（「如身命临之谓之驿马」），此段内二者同指。",
     "quote": "希夷先生答曰：诸宫各有制化，如身命临之谓之驿马。喜禄存、紫府、昌曲，守照为吉。"},
    {"term": "陀罗", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·问陀罗星所主若何？",
     "quote": "希夷先生答曰：陀罗北斗之助星。守身命心行不正，暗泪长流，性刚威猛，作事进退。横成横破，飘荡不定。"},
    {"term": "火星", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "引文含歌诀开头几句：快照里「希夷先生歌曰」后无冒号，是原文排版，未补标点。",
     "quote": "答曰：火星乃南斗浮星也。希夷先生歌曰火星大杀将，南斗号杀神，若主身命位，诸宫不可临，"},
    {"term": "铃星", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "同「火星」：歌诀在快照里「歌曰」后无冒号，照录未补标点。",
     "quote": "答曰：铃星乃南斗助星也。希夷先生歌曰大杀铃星将，南斗为从神，值人身命者，性格亦沉吟，形貌多异类，威势有声名，"},
    {"term": "地劫", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": "卷一·问天空地劫所主若何？",
     "note": "原书这一段是「天空地劫」二星**合论**（「二星守身命」「大抵二星俱不宜见」），"
             "没有只讲地劫的句子；引文照录整段合论。",
     "quote": "希夷先生曰：二星守身命，遇吉则吉，遇凶则凶。如四杀冲照，轻者下贱，重者六畜之命。僧道不正，女子婢妾，刑克孤独。大抵二星俱不宜见，定主破财，二限逢之必凶。"},
    # ── 紫微斗數全書 · 卷一（四化：各有一段"问化X星所主若何"） ──
    # ── 三命通會 · 神煞与关系（P4 回填轮补的 6 个） ──────────────────────────────
    # 这 6 个词条此前**在术语表里根本不存在**（见 `engine/reading/lexicon.py` 的
    # `_BAZI_SHENSHA`）：没词条就没法挂原典定义，K5 的分子上不去、分母里也没有它们。
    # 现在两边一起补：词条给了白话，这里给"这句话的出处"。
    {"term": "驿马", "book": "三命通會", "juan": "卷三",
     "index_key": "卷三·论驿马",
     "note": "引文把四局的推法都收进来（不只手举火局）——只截火局那 52 字会让读者以为"
             "驿马只有一种，而本盘的驿马表是按四局整张推的。",
     "quote": "所谓驿马者，乃先天三合数也，先天寅七、午九、戌五，合数二十有一，故自子顺至申，凡二十有一而为火局之驿马。亥卯未之数，四、六与八合为十八，故自子顺至巳，凡十八而为木局之驿马。木、火，阳局也，从子一阳顺行。金、水、阴局也，从午一阴逆行，甲子辰之数，七、九与五合，为二十有一，故自午逆至寅，凡二十有一，而为水局之驿马。巳酉丑之数，四、六与八合为十八，故自午至亥，凡十有八，而为金局之驿马。此法之所由立也。"},
    {"term": "天乙贵人", "book": "三命通會", "juan": "卷三",
     "index_key": "卷三·论天乙贵人",
     "quote": "天乙者，乃天上之神，在紫微垣、阊阖门外，与太乙并列，事天皇大帝，下游三辰，家在己丑斗牛之次，出乎己未井鬼之舍，执玉衡较量天人之事，名曰在乙也。其神最尊贵，所至之处，一切凶煞隐然而避。"},
    {"term": "华盖", "book": "三命通會", "juan": "卷二",
     "index_key": "卷二·论将星华盖",
     "note": "原文此处写作「化盖者」，与同段后半的「华盖」同指（疑为「華蓋」形近之讹）；"
             "引文照录，不改字。引文从整段开头截，因为**同一段同时定义将星与华盖**，"
             "只取后半会让锚句以讹字起头。",
     "quote": "将星者，如将札中军也，故以三合中位谓之将星；化盖者，喻如宝盖，天有此星，其形如盖，常覆乎大帝之座，故以三合底处得库谓之华盖。"},
    {"term": "空亡", "book": "三命通會", "juan": "卷三",
     "index_key": "卷三·论空亡",
     "note": "引文必须带上末句「然空而有实，亡而有存，所以未可便为凶论」——"
             "只截「故以甲旬尽处曰空亡」那 30 字，读起来像原书一律判凶，与原文口径相反。",
     "quote": "空对实、亡对有言。《神白经》云：“空亡空亡几多般，十干不到作空看。”《洞玄经》云：“遁穷而亡生。”故以甲旬尽处曰空亡，盖有是位而无禄，曰空；有支而无干，曰亡。如甲子的遁至酉而十干足，所以无戌亥，余五干例见，是为空亡。然空而有实，亡而有存，所以未可便为凶论。"},
    {"term": "六冲", "book": "三命通會", "juan": "卷二",
     "index_key": "卷二·论冲击",
     "note": "原书标题作「论冲击」，段内称「相冲」；与术语「六冲」同指十二支对冲，"
             "“六”是六对之数，原书没有「六冲」这个连写字。引文带到「冲处相生」为止，"
             "因为 bz.chong.sizhu 的 counter 说的是原文两层判语（相生为福／相克为祸）。",
     "quote": "地支取七位为冲，犹天干取七位为煞之义。如子午对冲，子至午七数，甲逢庚为煞，甲至庚七数。数中六则合，七则过，故相冲击为煞也。相冲者，十二支战击之神，大概为凶。然有为福之甚者，乃冲处相生。"},
    {"term": "三合", "book": "三命通會", "juan": "卷二",
     "index_key": "卷二·论支元三合",
     "quote": "如申子辰，申乃子之母，辰乃子之子，申乃水生，子乃水旺。辰乃水气，生即产，旺即成，库即收，有生有成有收，万物得始得终，乃自然之理，故申子辰为水局。若三字缺一则化不成局，不可以三合化局论。"},

    {"term": "化禄", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "这一段讲「化禄」的作用（禄为福德之神），不是「化禄者，…」式定义；"
             "且快照此处为简体，其余卷为繁体——照录未改，不统一字形。",
     "quote": "希夷先生答曰：禄为福德之神。守身命官禄之位，科权相逢必作大臣之职。"},
    {"term": "化权", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "同上：讲作用而非定义；快照此处简体，照录未改。",
     "quote": "希夷先生答曰：权星掌判生杀之神。守身命科禄相逢出将入相。"},
    {"term": "化科", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "同上：讲作用而非定义；快照此处简体，照录未改。",
     "quote": "希夷先生答曰：科星上界应试，主掌文墨之星。守身命权禄相逢宰臣之贵。"},
    {"term": "化忌", "book": "紫微斗數全書", "juan": "卷一",
     "index_key": None,
     "note": "同上：讲作用而非定义；快照此处简体，照录未改。",
     "quote": "希夷先生答曰：忌为多管之神。守身命一生不顺，小限逢之一年不足，大限十年悔吝。"},
    # ── 三命通會 · 卷五（十神：各有一节"论X"） ──
    {"term": "正官", "book": "三命通會", "juan": "卷五",
     "index_key": "卷五·论正官",
     "quote": "正官者，乃甲见辛、乙见庚之例。阴阳配合，相制有用，成其道也。故正官为六格之首，止许一位，多则不宜。"},
    {"term": "七杀", "book": "三命通會", "juan": "卷五",
     "index_key": None,
     "note": "原书这一条以「偏官」「七煞」两名并释，字面写作「七煞」，与通用写法「七杀」同指一物；"
             "引文照录原字，未改写成键名。",
     "quote": "偏官者，乃甲见庚、乙见辛之例，犹二男不同处，二女不同居，不成配偶，故谓之偏官。以其隔七位而相克战，故谓之七煞。"},
    # ── 三命通會 · 卷六（十神续） ──
    {"term": "正财", "book": "三命通會", "juan": "卷六",
     "index_key": None,
     "quote": "正财者，乃甲见己、乙见戊之例。受我克制，为我之妻，譬人娶妻，妻赍财嫁我，我必精神康强，而后可享用，若衰微不振，虽妻财丰厚，但能目视，终不得用。"},
    {"term": "偏财", "book": "三命通會", "juan": "卷六",
     "index_key": None,
     "quote": "何谓偏财？乃甲见戊、乙见己之例。非妻所带，乃众人之财也。切忌有姊妹兄弟分夺，柱无官星，祸患百出。"},
    {"term": "食神", "book": "三命通會", "juan": "卷六",
     "index_key": None,
     "quote": "食神者，日干所生顺数第三位，乃甲食丙、乙食丁之例。甲生丙为泄气，丙生戊为甲偏财，偏财是天禄自然之财，不劳己之心力，享见成福禄。"},
    {"term": "伤官", "book": "三命通會", "juan": "卷六",
     "index_key": None,
     "quote": "伤官者，我生彼之谓，乃甲见丁、乙见丙之类，甲用辛为官，丁火乘旺，盗我之气，克制辛金，使不辅甲为贵，故名伤官。"},
    {"term": "偏印", "book": "三命通會", "juan": "卷六",
     "index_key": None,
     "note": "原文以同一性陈述给出：「倒食即偏印之谓」；其后讲的是倒食的机理，不是「偏印者，…」式定义。",
     "quote": "倒食即偏印之谓，一名吞啖煞，食神最忌见之。"},
    {"term": "枭神", "book": "三命通會", "juan": "卷六",
     "index_key": None,
     "note": "枭神是倒食的别名（与「偏印」同指），引文为逐字截取，原样止于「寿夭身贫」、无句末标点。",
     "quote": "倒食者，名为偏印，号曰枭神，值身旺而财丰福厚，遇刑煞则寿夭身贫"},
    # ── 淵海子平 · 全書（单页；子平早期的定义句与《三命通會》措辞不同） ──
    {"term": "正印", "book": "淵海子平", "juan": "全書",
     "index_key": None,
     "note": "引文先释「印綬」为一类，再以「以阳见阴…谓之正印」分出名目——定义的是印綬这一类，"
             "「正印」出现在分句里。",
     "quote": "夫印綬者，生我之谓也，亦名生气。以阳见阴，以阴见阳，谓之正印；阳见阳，阴见阴，谓之偏印。喜官星生印，忌财旺破印。"},
    {"term": "羊刃", "book": "淵海子平", "juan": "全書",
     "index_key": None,
     "note": "原文作「阳刃」（同物异写，即羊刃）；照录原字，不改写成键名。",
     "quote": "夫阳刃者，号天上之凶星，作人间之恶杀，以禄前一位是也；如甲禄在寅，卯为阳刃。"},
)


# ── 定位（url / revision 只能来自索引，不许编） ────────────────────────────

def locator(book: str, juan: str) -> tuple[str, int]:
    """从索引里同卷的任一目条目取 (页面 URL, revision)。

    为什么不许手写：`revision` 是"凭它重取"的坐标（docs/62 §6-2），手写等于把可核
    变成看起来可核。为什么同卷任取一条就够：revision 是**整卷页面**的版本号，
    同一卷的所有条目共用它（`sanming-tonghui.json` 卷一/卷六内部就是一致的）。

    卷在索引里没有条目 → 报错，不是"随便找个数填上"。
    """
    index = canon.load_index(book)
    if index is None:
        raise LookupError(f"{book} 没有原典索引（{canon.index_path(book).name} 不存在）")
    for key, entry in index["entries"].items():
        if str(entry.get("juan") or "").strip() != juan:
            continue
        url = unquote(str(entry.get("url") or "")).strip()
        revision = entry.get("revision")
        if not url.startswith("https://zh.wikisource.org/wiki/"):
            raise LookupError(f"{book}/{key} 的 url 不是维基文库页面：{url!r}")
        if not isinstance(revision, int) or revision <= 0:
            raise LookupError(f"{book}/{key} 的 revision 不是正整数：{revision!r}")
        return url, revision
    raise LookupError(
        f"{book} 的索引里没有 {juan} 的条目：这一卷没有可信的 revision，"
        "不许用（先在索引里挂一条同卷条目，再来挂术语）")


# ── 校验（三道闸） ──────────────────────────────────────────────────────────

def verify(item: dict) -> list[str]:
    """核对一条声明。空列表＝可核。

    与 `canon.verify_entry()` 共用同一套比对口径（`canon._normalize`，去全部空白），
    刻意不另写一个：两套口径迟早分叉，而分叉之后"引文对不对"就没有唯一答案了。
    """
    problems: list[str] = []
    term = str(item.get("term") or "")
    book = str(item.get("book") or "")
    juan = str(item.get("juan") or "")
    quote = str(item.get("quote") or "")
    if not term:
        problems.append("有一条声明没有 term")
        return problems
    if book not in BOOKS:
        problems.append(f"「{term}」的 book {book!r} 不在允许的三本之内：{list(BOOKS)}")
    if not quote.strip():
        problems.append(f"「{term}」没有引文")
        return problems
    if len(quote) > QUOTE_LIMIT:
        problems.append(f"「{term}」的引文 {len(quote)} 字超过 {QUOTE_LIMIT} 字上限")

    snapshot = canon.read_snapshot(book, juan)
    if not snapshot:
        problems.append(
            f"「{term}」指向的 {book}/{juan} 快照没入仓"
            f"（{canon.snapshot_path(book, juan).name}）：没有底本就无法逐字核对")
    elif canon._normalize(quote) not in canon._normalize(snapshot):
        problems.append(
            f"「{term}」的引文在 {book}/{juan} 快照里找不到：引文必须逐字照录，"
            "改标点、改异体字、拼接两段都会导致这里对不上")

    key = item.get("index_key")
    if key:
        problems.extend(f"「{term}」索引复核：{p}"
                        for p in canon.verify_entry(book, str(key), quote))
    return problems


def build() -> tuple[dict, list[str]]:
    """跑完所有声明 → ({术语: 记录}, 问题列表)。有问题时**不写文件**。"""
    terms: dict[str, dict] = {}
    problems: list[str] = []
    for item in TERMS:
        term = str(item["term"])
        if term in terms:
            problems.append(f"术语「{term}」在声明里重复了：同一术语只能有一个落点")
            continue
        found = verify(item)
        if found:
            problems.extend(found)
            continue
        try:
            url, revision = locator(str(item["book"]), str(item["juan"]))
        except LookupError as exc:
            problems.append(f"「{term}」定位失败：{exc}")
            continue
        quote = str(item["quote"])
        terms[term] = {
            "book": item["book"],
            "juan": item["juan"],
            "quote": quote,
            "url": url,
            "revision": revision,
            "sha256": canon.quote_sha256(quote),
        }
        # `note` 只在"这条引文与术语名有距离"时出现（同物异写、讲作用而非定义、
        # 逐字截取没句读）。它不是注释，是**免责的那一句**：读者看 note 就知道
        # 该不该把这条当成"原典定义了这个术语"。空 note 不写，省得满屏噪声。
        note = str(item.get("note") or "").strip()
        if note:
            terms[term]["note"] = note
    return terms, problems


def render(terms: dict) -> str:
    return json.dumps({"terms": terms}, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="术语 ↔ 原典对照表生成器（P4-7）")
    parser.add_argument("--check", action="store_true",
                        help="只校验，不写 terms.json（CI 用）")
    args = parser.parse_args(argv)

    terms, problems = build()
    if problems:
        print("术语对照表生成中止：以下声明过不了离线校验，", file=sys.stderr)
        print("**没有写文件**（宁可少挂，也不写一条追不回来的引文）：", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    counted: dict[str, int] = {}
    for item in terms.values():
        counted[item["book"]] = counted.get(item["book"], 0) + 1
    indexed = sum(1 for item in TERMS if item.get("index_key"))
    print(f"声明 {len(TERMS)} 条，全部通过校验"
          f"（其中 {indexed} 条与已核过的索引条目一字不差）")
    for book, count in counted.items():
        print(f"  - {book}：{count}")
    if args.check:
        print("--check：不写文件")
        return 0
    OUT_PATH.write_text(render(terms), encoding="utf-8")
    print(f"已写入 {OUT_PATH.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
