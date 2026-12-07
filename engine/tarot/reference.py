"""牌义底表的校对来源与取舍记录。

**校对底本**：A. E. Waite,《The Pictorial Key to the Tarot》(1910)，公版（作者 1942 年去世）。
用的是 Part III §2「四花色占卜义」与 §3「大阿卡纳占卜义」两节。

## 引文已入仓（P5-4 改了这条）

上一版这一段写的是「**没有把原文抄进仓库**，英文原文留在我本地的对照表里，不进 git」。
那句话现在**不成立**，所以整段重写——留在原地比错着更糟：

- 78 张牌每张一条**逐字**英文引文（54 aligned + 5 divergent + 19 adapted，P5-15 把
  adapted 那 19 条也抽了进来），落在 `engine/tarot/data/waite-quotes.json`；
- 引文所在的校对页有快照：`engine/knowledge/data/canon/snapshots/waite-pictorial-key/`
  （5 份、123 个 Page 命名空间校对页），并进了 `snapshots.sha256`；
- 每条引文的 `quote_sha256` 由 `_tools/verify_waite_quotes.py` **离线**复算
  （去空白口径走 `canon.quote_sha256`，与中文侧同一条），引文还要能在
  **它自己那一页**的快照切片里 `in` 到。

为什么引文指向「校对页」而不是 `The Pictorial Key to the Tarot/Part 3`：那个主页面是
`<pages>` 转引壳，只有 497 字节，它的 revision 在一百多张校对页里任何一张被改时都**不变**。
拿它当引文坐标等于没有坐标——这是本批最大的一个坑，详见 `_tools/fetch_waite_quotes.py`。

## 三种状态各自声明了什么（别把三档混成一句「对得上」）

| 状态 | 张数 | 声称 | 引文 |
|---|---|---|---|
| `aligned` | 54 | 关键词的语义能在 PKT 该牌的正位条目里指到 | 有，且引文**支持**我们的读法（但支持强弱另分三档，见下节） |
| `divergent` | 5 | 校过、明确不同、是**主动**选择现代读法（见 `DIVERGENT`） | 有，但引文是**反证**：数据里标 `alignment: "divergent"`，`note` 写「原文说的是另一回事」 |
| `adapted` | 19 | 关键词在 PKT 对应条目里**指不到**（`meanings.SOURCE_SELF` 且不在 `DIVERGENT`） | P5-15 起**有**引文，但一句都不许标 `strong`。引文在这里的用处是让人自己看见原句讲的是什么，档位仍算「本工具推演」——给它标原典支持等于把自撰说成原典，校验工具会挡 |

`divergent` 的五张照引，是把反向写进数据而不是藏起来：引文在、坐标在、`note` 在，
读者一眼能看见「PKT 说的和我们读的不是一回事」。

## 「对得上」也不是一个数：`english_support`

`waite-quotes.json` 给每条引文标了 `strong` / `partial` / `weak` 三档，说明
**这句英文到底支持我们那条中文读法的哪一层**：

- `strong` 10 条：原句直接说了那句断言的谓词与对象（如节制 = moderation）；
- `partial` 32 条：只支持断言的一半（如「被照顾」是女皇画面的事，原句只给到「丰盛」）；
- `weak` 17 条（12 张 aligned + 5 张 divergent）：原句其实说的是另一回事。
  （上面三行是 59 条**非 adapted** 引文的账：54 aligned + 5 divergent。P5-15 之后
  19 张 adapted 也有引文，其中 9 条 partial / 10 条 weak，它们不改变档位，另记在下一节。）

`weak` 的 12 张 aligned 是：世界、倒吊人、命运之轮、圣杯八、太阳、宝剑十、审判、
战车、星币七、星币九、权杖三、皇帝。

**2026-12-03 的两次改判，方向相反，都留在台账里**：

1. P5-71 把命运之轮从 `weak` 升到 `partial`（引文 `success, elevation, luck, felicity`）。
2. P5-72 定下统一尺子（`docs/72`）后**降回 `weak`**：那一串里没有「转折」也没有「时机」，
   `luck` 只是褒贬方向；按 §2 Q2，"好运"不是"转折"的必要条件（没有好运也可能转折）。
   升档要有片段支撑，而这一段撑不住——两次判定都记在这里，不删前一次。

同一条尺子还降了五张：世界（`voyage/change of place` 是移动不是到达）、审判（`outcome` 不是做决定）、
权杖三（`established strength` 是已立足不是起步）、圣杯八（原句只说衰退，没有离开/放手）、
宝剑十（原句把意义交给画面 `Whatsoever is intimated by the design`，"结束/到底"不在句里）。
这不是"变严了"，是原来那几张用的是"方向沾边"，而尺子写明方向沾边只算 weak。

**宝剑九原本也在这份名单里，现在升成了 `divergent`**——因为它的差距不是"支持弱"，
是"方向相反"：PKT 说 `Death, failure, miscarriage, delay, deception, disappointment,
despair`（事情坏了），我们读的是「失眠、过度担忧、内耗」（当事人睡不着）。
把它留在 `weak` 里等于用"支持较弱"这种温和的说法盖住一个反向结论。

### 2026-12-03 第三次改判：不再数关键词，改按「断言」判（当轮主导口径）

`docs/72` §6 留下了这一批最诚实的读数：两个判手按同一份文字独立判 54 张，19 张（35%）不一致。
原因不在判手，在门槛本身——"片段覆盖三个关键词里的两个算直引"这条，三个词没有主次，
覆盖哪两个都吵得起来。所以这一轮把门槛换了：每张牌在 `meanings.MEANINGS[牌]["assertion"]`
里有一句 **谁 + 做什么/是什么 + 对什么** 的断言（≤30 字，只从原有三个关键词读出，不改关键词；
这条"不改关键词"在下面「收窄试点」一节里有一处例外，理由写在那里），
判档位改问**这一段撑不撑得起这句话**（谓词 + 对象）。判据细节见本节末"这一轮用的尺子"。

按断言重判后：`strong` 20 → **10**，`partial` 22 → **32**，`weak` 12 张不动（名单同上）。
**升 0 张、降 10 张**。降的全是同一个形状：断言里有一个小句，原句**一整段都指不到**，
原来靠"还有两个词对得上"撑着 strong：

- 高塔 → partial：`ruin` / `unforeseen catastrophe` 给的是崩塌与突变，「拆掉重建」原句没有。
  （收窄试点一度删掉「拆掉重建」升回 strong；**P5-79 末回退了**——"能重建"是这张牌唯一的出口，
  删了会让牌阵更宿命，而原句对它的沉默已经由 partial 这个档位说清。见下节。）
- 权杖六 → partial：`it is a victor triumphing` 给的是赢，「被认可」「士气」要跨到分号后面去。
  （收窄试点删「士气」后仍是 partial，等于白丢一层；**已回退**。见下节。）
- 权杖九 → partial：`strength in opposition` 说的是对抗中站得住，「疲惫」原句一个词都没有。
- 权杖十 → partial：`the oppression of these things` 说的是被压住，「收尾」没有。
- 圣杯四 → partial：`Weariness, disgust, aversion` 与 `he sees no consolation therein`
  是两句，一段连续片段只能覆盖一半（「视而不见」在另一句里）。
- 圣杯五 → partial：原句是"失去，但还有剩下"，我们读的是"只盯失去"——后半与原句相抵。
  （收窄试点删掉「只盯失去」后**不相抵了**，但仍 `partial`：剩下两个词也分居两句。见下节。）
- 圣杯六 → partial：怀念与旧人旧事都在，`happiness/enjoyment` 不是「单纯的善意」。
- 圣杯九 → partial：满足与达成要跨分号去拿，「自我犒赏」原句没有（那是画面里那个人）。
- 圣杯骑士 → partial：`advances, proposition, invitation` 是表白与邀约，「追随内心」没有。
- 星币侍从 → partial：`Application, study, scholarship, reflection` 是学习，「小钱」「务实起步」没有。

**为什么一张都没升**：原尺子的 strong 门槛是"≥2 个关键词"，新尺子要求整句都有着落，
只可能更严；weak 那 12 张的缺口是"核心谓词整段没有"，不是"少覆盖一个词"，
所以按断言看也升不上去（逐张复核过：这 12 张的片段连断言的谓词都指不到）。**降级不是放宽**的反面同样成立：
不是"这轮变严了"，是上一轮的 strong 里有十张本来就是"两个词碰上了"。
（这句说的是**当轮**：尺子只会更严。下一节的收窄试点里高塔一度升了上去，
但那一轮动的是读法而不是尺子——"一张都没升"与"读法收窄后升了一张"是两件事；
而 P5-79 末尾又把那张退回 partial：升档不能以删掉读者唯一的出口为代价。）

这一轮用的尺子（`docs/72` 未改，规则以本节为准，日后要动先改本节与测试）：

1. 断言拆成**谓词 + 对象**；主体不要求在引文里（PKT 的占卜义段多是名词词表，不带主语）。
2. `support_span` 必须是 `quote` 里**逐字连续**的一段，且限于一个分句/短语：
   **不跨分号、不取整条引文**——否则"整条引文"永远能自证，这条尺子就白定了。
3. 一段里谓词与对象都在、断言其余小句在同一段里也有落点 → `strong`；
   只到其中一半（或只有一个小句）→ `partial`；一项都没有、只剩同域或泛词
   （`success`/`luck`/`happiness` 这类对任何正面读法都成立的词）→ `weak`。
4. 降级不改断言、不改关键词：断言撑不住就降档，不许反过来把断言削到能被撑住。
   本轮 78 句先写、再拿引文逐条对；写完自查时删掉过两处从画面来的词（节制原来写"两股力量"、
   死神原来写"一段关系"），那两处是违反了"不引入新意思"，不是看着引文往回改。
   反过来，片段是**对着断言**挑的：权杖Ace、权杖四两处把片段放宽到能同时读出谓词与对象，
   档位没动——片段本来就该挑最能读出断言的那一段。

### 2026-12-03 收窄试点：试了三张，只留下圣杯五

`docs/72` §7 末尾留过一条出口：「这类牌以后要么改读法（把两件事收成一件），要么就一直停在推演」。
本轮拿三张试它。**判据一个字没动**（仍是那句断言 vs 一个分句内的连续片段），
动的是**读法**：删掉 PKT 原句撑不住的那一个关键词，`reversed` 一个字不动。

| 牌 | 原正位关键词 | 收窄后 | 档位 | 结论 |
|---|---|---|---|---|
| 高塔 | 崩塌 / 突变 / 拆掉重建 | 崩塌 / 突变 | partial → strong | **回退**：删掉的是这张牌唯一的出口 |
| 权杖六 | 被认可 / 阶段性胜利 / 士气 | 阶段性胜利 / 被认可 | partial（不变） | **回退**：没升档，纯损失 |
| 圣杯五 | 失落 / 遗憾 / 只盯失去 | 失落 / 遗憾 | partial（不变） | **保留**：删掉的那层与原文相抵 |

**留下的这一张（圣杯五）**：原先 partial 是因为「只盯失去」与原句**相抵**
（原句明说 `but something remains over`）；删掉它之后不相抵了，可「失落」与「遗憾」
仍分居两个分句（`a card of loss` / `not without bitterness or frustration`），
一个分句内的片段仍只覆盖一半。档位没动，失败方式从"读反了"降级成"跨分句"。
这条收窄**没有换到任何数字**，换到的是"我们的读法不再与底本顶牛"。

**回退的两张，理由写死（别下一轮又试一遍）**：
- **高塔**：删掉「拆掉重建」后整句只剩「结构突然崩塌」，`unforeseen catastrophe` 确实一句话就说完了，
  档位升到 strong。**但它删掉的是这张牌唯一的动作/出口**——正位只说崩、逆位只说硬撑修补，
  整套牌里再没有"可以重来"。这与本项目 docs/31 的灾难化口径正相冲：升档换来的是更宿命的一张牌。
  原句对"重建"的沉默，**partial 这个档位已经说清了**，不必靠删读法来再说一遍。
- **权杖六**：删掉「士气」后剩两个词仍分居两个分句，档位一点没动——**纯损失**：
  "赢了之后心气起来"这层在逆位（名不副实/认可延迟/骄傲）里也没有兜底。

**判据落到 `docs/72` §8**：收窄只在两种情况下值得做——① 删掉那层与原文**相抵**；
② 档位**真升了、且那层别处有兜底**。两条都不占的收窄，是拿读者的内容换一个更干净的数字。

名单落在 `meanings.NARROWED_UPRIGHT`（**当前只剩圣杯五**；测试按名单核正位关键词个数，
名单外仍是三个）。圣杯五"从此只读失落与遗憾"写进 `data/waite-quotes.json` 的
`zh_reading_for_quote`，读者点开就能看见少掉的是哪一层——不是静默删除。
**除这一张外，第 4 条照旧**：以后谁要再收窄，得先改名单，并在交付报告里点名
"这张牌从此不再说这件事"，不能夹在判档位里顺手做掉。

## 读法出处三档（`provenance`，2026-12-01 用户拍板）

`english_support` 说的是"这句英文支持我们哪一层"，但它不是**对外**该用的档位：
读者看到的是一句中文读法，他需要知道的是"这句话是原典给的，还是本工具推的"。
所以再降一层，得到三档，且**判据只有数据**：

| `provenance` | 什么时候 | 张数 |
|---|---|---|
| `原典直引` | `aligned` 且 `english_support == "strong"` | 10 |
| `原典部分支持` | `aligned` 且 `english_support == "partial"` | 32 |
| `本工具推演` | `weak`（无论 aligned 还是 divergent）或 `adapted` | 36 |

（10 / 32 是 P5-77 按断言重判的账；P5-79 的收窄试点一度把高塔升成 strong（11/31），
同日回退——收窄只留下圣杯五，档位没动。所以现在是 10 / 32，与 P5-77 相同。）

**为什么要把 `weak` 也算「本工具推演」**：引文是真的，但引文不支持那句读法。
这时读法的真实来源是画面、现代通行讲法或我们自己，不是 PKT。继续标"原典支持"，
等于让一份 34 字的引文替一句它没说过的话作保——这正是本项目反复要挡的那种"看起来有据"。

这一档是**算出来的**，不是手写的标签：`provenance()` 只读数据（`alignment` +
`english_support`），所以改了引文或档位，它自己会跟着变，没人能"顺手"把它调好看。

## 一条必须写下来的结论：PKT 的「逆位」不能当现代逆位的来源

逐张比对后发现，PKT 的 Reversed 段**大多不是正位的反面，也不是减弱**，而是"另有一种说法"：

- 太阳逆位：The same in a lesser sense.（同一件事，程度轻些）
- 女皇逆位：Light, truth, the unravelling of involved matters, public rejoicings.（几乎全是正面词）
- 星币Ace逆位：The evil side of wealth…; also great riches. In any case it shews prosperity.
- 宝剑三逆位：Mental alienation, error, loss, distraction, disorder, confusion.（比正位更糟）
- 圣杯二干脆**没有** Reversed 段。

所以 v1 的逆位口径（同一主题的内化 / 阻滞 / 过头）**不来自 PKT**，而是现代通行读法；
这一点必须在代码里写清楚，否则下一个人会以为我们在"按韦特原义"解释，而事实不是。
正位语义才是 PKT 真正能校的地方，`DIVERGENT` 记的就是那些**明确知道不同、仍然选择现代读法**的牌。
入仓的 78 条引文全部取自**正位**段落——逆位一句都没引（引了就等于说我们的逆位是从书里来的）。

## 那次校对实际改了什么

17 张牌的逆位关键词被改写：它们原先写成了正位的反义（"走出哀伤""化解冲突""松绑"），
既不符合本盘口径，也让牌阵读起来像许愿池。现在统一改成"同一主题的阻滞/内化/过头"。
"""

from __future__ import annotations

from engine.tarot import meanings
from engine.tarot.meanings import MEANINGS

SOURCE = {
    "work": "The Pictorial Key to the Tarot",
    "author": "A. E. Waite",
    "year": 1910,
    "license": "public domain（作者 1942 年去世）",
    "sections_used": "Part III §2（四花色占卜义）、§3（大阿卡纳占卜义）",
    "used_for": "正位语义对照",
    "not_used_for": "逆位语义（PKT 的 Reversed 多为「另有一种说法」，不是反义也不是减弱，见模块说明）",
    # P5-4 之前这里是 False（"照过但没抄进来"）。现在 78 条引文 + 校对页快照入仓，
    # 改 True 不是措辞问题：它决定"别人能不能不联网把这条引文复算一遍"。
    "text_stored_in_repo": True,
    "stored_where": "engine/tarot/data/waite-quotes.json（78 条逐字引文）"
                    "＋ engine/knowledge/data/canon/snapshots/waite-pictorial-key/（5 份快照、"
                    "123 个校对页）",
    "verified_by": "_tools/verify_waite_quotes.py（离线复算：引文能在它自己那一页的快照里 in 到、"
                   "quote_sha256 重算一致、revision 与页面账/ snapshot 分隔符一致；"
                   "快照 sha 由 _tools/hash_canon_snapshots.py 记账）",
    "what_is_quoted": "只引正位段的 Divinatory Meanings 原句；逆位段一句不引",
    "support_scale": "english_support 三档（strong / partial / weak）记「这句英文支持我们哪一层读法」；"
                     "被支持的**对象**是 meanings.MEANINGS[牌][\"assertion\"] 那一句断言，"
                     "不再数关键词（2026-12-03 第三次改判，理由与降级的 10 张见模块说明）；"
                     "weak 的 12 张 aligned 在模块说明里点名；支撑片段记在 "
                     "waite-quotes.json 的 support_span（必须是 quote 的连续子串、限于一个分句，"
                     "不跨分号、不取整条引文）",
}

REVERSED_DOCTRINE = (
    "逆位 = 同一主题的内化、阻滞或过头；不写成正位的反义词，"
    "因为「问题已解决」式的逆位会让牌阵读起来像许愿池。"
)

# 与 PKT 正位口径明显不同、且是**主动**选择现代主流读法的牌。
# 不是"漏了没校"，是"校过、不同、记下理由"。
DIVERGENT: dict[str, str] = {
    "教皇": "PKT 正位首义是「婚姻、结盟、束缚、奴役」，现代主流读作「规则、传统、求教」；"
            "本盘用后者（问事业/选择时前者没有落点）。",
    "星星": "PKT 正位自身两说：一说「损失、被弃、盗劫」，一说「希望与光明前景」；取后者。",
    "宝剑皇后": "PKT 正位是「寡居、女性的悲伤、不育、哀悼」，带强烈的维多利亚式人身指向；"
                "取现代「理性、边界清晰、一针见血」。",
    "宝剑Ace": "PKT 以「力量、征服、过度」为主；现代主流读作「看清真相、一句话点破」；取后者。",
    # P5-4 把它标成 `aligned` + `english_support: weak`，理由是"差距大但还没到反向"。
    # 2026-12-01 复核后改判：PKT 的原句是 Death, failure, miscarriage, delay, deception,
    # disappointment, despair —— 讲**事情坏了**；我们读的是「失眠、过度担忧、内耗」——
    # 讲**当事人睡不着**。这不是支持弱，是主语和方向都换了：一个说外境，一个说内耗。
    # 留在 aligned 里，等于用"支持较弱"盖住一个反向结论，所以升 divergent。
    "宝剑九": "PKT 正位是「Death, failure, miscarriage, delay, deception, disappointment, "
              "despair」（事情坏了：死亡、失败、小产、延误、欺骗、失望、绝望）；"
              "本盘读「失眠、过度担忧、内耗」（当事人睡不着、内耗自伤）——主语与方向都不同。"
              "取现代读法，并把反向写进数据（`alignment: divergent`）。",
}

# 读法出处的三档标签（2026-12-01 用户拍板：weak/divergent 一律不声称原典支持）
LABEL_VERBATIM = "原典直引"
LABEL_PARTIAL = "原典部分支持"
LABEL_SELF = "本工具推演"

# 逆位无从对照的牌：PKT 没有 Reversed 段，逆位关键词属自定，需单独说明。
NO_REFERENCE_REVERSED: dict[str, str] = {
    "圣杯二": "PKT 的圣杯二没有 Reversed 段，逆位关键词（失衡/猜疑/疏远）是本盘自定。",
}


def alignment(card: str) -> dict:
    """给单张牌一个可审计的校对结论。

    三档，判据全部来自数据而不是印象：

    - `divergent`：`DIVERGENT` 里点名的牌——校过、明确不同、留了取舍理由；
    - `adapted`：P4-5 逐张复核后落在 `self-authored` 的牌——关键词在 PKT 对应条目里
      **指不到**（或者只对得上画面描述，而画面描述不是 Waite 的判断）。这一档是本轮新增的：
      旧版把这类牌一律报成 "aligned / 与 PKT 正位语义同向"，那是在没有逐张对照时
      做出的乐观判断，而 P4-5 复核发现 23 张并不成立。**"没记进 DIVERGENT" ≠ "同向"**，
      所以两个状态必须分开——统一报 aligned 会让覆盖表看起来比实际干净。
    - `aligned`：关键词能在 PKT 正位对应条目里指到。

    P5-4 之后，`aligned` 与 `divergent` 都有逐字引文（见 `waite-quotes.json`），
    `adapted` 一条都没有——这三档现在不只是标签，各有一条可复算的数据形态。
    """
    if card not in MEANINGS:
        return {"card": card, "status": "unknown", "note": "牌名不在底表里"}
    if card in DIVERGENT:
        return {"card": card, "status": "divergent", "note": DIVERGENT[card]}
    if meanings.source_of(card) == meanings.SOURCE_SELF:
        return {"card": card, "status": "adapted",
                "note": "本盘取现代读法：关键词在 PKT 对应条目里指不到"
                        "（P4-5 逐张复核，逐条理由见 meanings.SELF_AUTHORED_WHY）"}
    return {"card": card, "status": "aligned",
            "note": "关键词能在 PKT 正位对应条目里指到"}


def coverage() -> dict:
    """覆盖表：三档必须相加等于 78，缺一档就等于把"没核对"算成了"核对过"。"""
    total = len(MEANINGS)
    divergent = [c for c in MEANINGS if c in DIVERGENT]
    adapted = [c for c in MEANINGS
               if c not in DIVERGENT and meanings.source_of(c) == meanings.SOURCE_SELF]
    unknown = [c for c in DIVERGENT if c not in MEANINGS]
    return {
        "total": total,
        "aligned": total - len(divergent) - len(adapted),
        "divergent": len(divergent),
        "adapted": len(adapted),
        "divergent_cards": sorted(divergent),
        "adapted_cards": sorted(adapted),
        "unknown_cards": unknown,
    }


def _quotes_index() -> dict:
    """读引文账（`engine/tarot/data/waite-quotes.json`）。

    为什么在这里读而不是在 `meanings.py` 里读：这张表是**校对产物**，不是牌义底表。
    牌义（78 张关键词）在任何情况下都要能出，引文账缺了只该让"出处档位"降级，
    不该让整个塔罗板块炸掉。所以这里对缺文件/缺牌一律按"没有引文"处理，
    再由 `tests/test_tarot_quotes.py` 去红——测试负责严格，运行时代码负责不崩。
    """
    global _QUOTES_CACHE
    if _QUOTES_CACHE is None:
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parent / "data" / "waite-quotes.json"
        try:
            _QUOTES_CACHE = json.loads(path.read_text(encoding="utf-8")).get("cards") or {}
        except (OSError, ValueError):
            _QUOTES_CACHE = {}
    return _QUOTES_CACHE


_QUOTES_CACHE: dict | None = None

# `support_kind` 的合法取值（`docs/72` §5）。改这个集合等于改判据，先改文档。
SUPPORT_KINDS = ("直接结论", "同谓词", "必要条件", "同域", "反证", "自撰")


def support_span(card: str) -> str:
    """这张牌的**支撑片段**：引文里逐字连续的一段，指不出就是空串。

    为什么单独记一个字段而不是写理由：理由是给人看的，片段是给机器核的。
    `tests/test_tarot_spans.py` 只认后者——`span in quote` 过不了的，一律当"没支持"。
    """
    return str((_quotes_index().get(card) or {}).get("support_span") or "")


def span_problems() -> list[str]:
    """支撑片段与档位的一致性。空列表 = 数据自洽。

    三条：① 标了 strong/partial 的必须给片段，且片段是 `quote` 的连续子串；
    ② 非 aligned（divergent / adapted）不给片段，kind 只能是「反证」「自撰」；
    ③ aligned 但 weak 的也不给片段，kind 只能是「同域」。
    """
    problems: list[str] = []
    index = _quotes_index()
    for card in MEANINGS:
        entry = index.get(card) or {}
        quote = str(entry.get("quote") or "")
        span = support_span(card)
        kind = str(entry.get("support_kind") or "")
        support = str(entry.get("english_support") or "")
        status = str(entry.get("alignment") or "aligned")
        if kind not in SUPPORT_KINDS:
            problems.append(f"{card}：support_kind={kind!r} 不在 {SUPPORT_KINDS}")
            continue
        if status != "aligned":
            if span:
                problems.append(f"{card}：{status} 不该有支撑片段")
            if kind not in ("反证", "自撰"):
                problems.append(f"{card}：{status} 的 kind 只能是 反证/自撰，现有 {kind!r}")
            continue
        if support in ("strong", "partial"):
            if not span:
                problems.append(f"{card}：标了 {support} 却没有支撑片段")
            elif span not in quote:
                problems.append(f"{card}：支撑片段不在引文里：{span!r}")
            elif support == "strong" and kind != "直接结论":
                problems.append(f"{card}：strong 的 kind 必须是「直接结论」，现有 {kind!r}")
        else:
            if span:
                problems.append(f"{card}：weak 不该有支撑片段")
            if kind != "同域":
                problems.append(f"{card}：weak 的 kind 只能是「同域」，现有 {kind!r}")
    return problems


def quote_coordinate(card: str) -> dict:
    """这张牌**逐字引文**的坐标：校对页、章节、引文本身、以及它支持到哪一层。

    为什么要有这个公开出口：引文账（`_quotes_index()`）是校对产物，但"这张牌的引文落在
    哪一页、支持到什么程度"是**对外要回答的问题**（报告层要点名，出处协议
    `engine.knowledge.provenance` 要按页记落点）。让调用方自己去摸私有缓存，
    等于把内部形状当接口，下次改缓存结构就会在两处各炸一次。

    没有引文的牌返回空字段——不是"取不到"，是引文账里没有这张牌的条目
    （P5-15 之后 78 张都有引文，所以真出现在运行时的只有"账缺了"这种情况）。
    """
    entry = _quotes_index().get(card) or {}
    return {
        "page": str(entry.get("page") or ""),
        "section": str(entry.get("section") or ""),
        "url": str(entry.get("url") or ""),
        "revision": entry.get("revision", ""),
        "quote": str(entry.get("quote") or ""),
        "english_support": str(entry.get("english_support") or ""),
    }


def provenance(card: str) -> dict:
    """这张牌的**中文读法**是谁给的：原典直引 / 原典部分支持 / 本工具推演。

    判据全是数据，没有印象分（见模块说明那一节）：

    - `divergent` → 本工具推演（引文是反证，不是依据）；
    - `adapted`（关键词在 PKT 里指不到）→ 本工具推演；
    - `aligned` + `english_support: strong` → 原典直引；
    - `aligned` + `partial` → 原典部分支持；
    - `aligned` + `weak` → **本工具推演**（引文是真的，但不支持这句读法）。

    为什么最后一条要这么狠：引文 `in` 得到只证明**没被篡改**，不证明**同向**。
    把"引文真、方向不同"标成"原典支持"，就是拿一句它没说过的话给读法作保。
    """
    entry = alignment(card)
    status = entry["status"]
    support = (_quotes_index().get(card) or {}).get("english_support")
    if status in ("divergent", "adaptive") or status == "adapted" or status == "unknown":
        # P5-15 之后 adapted 也有引文了，所以"没有原典支撑"这句话不能一律照说：
        # `partial` 的牌是"原句只支持其中一层"，`weak` 的牌才是"原句说的是另一回事"。
        # 档位一样（都是本盘自撰，因为 P4-5 的门槛是三个关键词至少两个能指到），
        # 但理由必须说实话，否则读者点开引文会看到与说明相反的东西。
        if status == "adapted" and support == "partial":
            return {"card": card, "provenance": LABEL_SELF, "why":
                    "校对状态 adapted：原句只支持其中一层，其余来自画面与现代读法；"
                    "按「至少两个关键词可指到」的门槛仍算本盘自撰"}
        if status == "adapted" and support == "weak":
            return {"card": card, "provenance": LABEL_SELF, "why":
                    "校对状态 adapted：原句讲的是另一回事（引文照留，便于读者自己对照），"
                    "读法出自本盘"}
        return {"card": card, "provenance": LABEL_SELF, "why":
                f"校对状态 {status}：关键词没有原典支撑（或原典反着说），读法出自本盘"}
    if support == "strong":
        return {"card": card, "provenance": LABEL_VERBATIM, "why":
                "原句直接说了这句读法的意思"}
    if support == "partial":
        return {"card": card, "provenance": LABEL_PARTIAL, "why":
                "原句支持其中一层，另一层来自画面或现代读法"}
    return {"card": card, "provenance": LABEL_SELF, "why":
            f"english_support={support!r}：原句说的是另一回事，读法出自本盘"}


def provenance_counts() -> dict:
    """三档张数（78 张全算）。给报告与测试用，避免各处各算一遍。"""
    counts = {LABEL_VERBATIM: 0, LABEL_PARTIAL: 0, LABEL_SELF: 0}
    for card in MEANINGS:
        counts[provenance(card)["provenance"]] += 1
    return counts


# ---------------------------------------------------------------- 原文块（界面用）
#
# 下面两个函数是"把原文送到界面"的唯一出口。四条纪律刻在这里，改之前先读：
#
# 1. **引文一字不改**：`quote` 原样搬 `waite-quotes.json` 里的字符串，不截断、
#    不改标点、不翻译。中文只出现在 `our_reading` 一栏，而且那一栏对外的名字就叫
#    「我们的概括」——它是对原句的读法，不是原文的译文。入库的 78 条引文一条都不带
#    省略号（`tests/test_tarot_waite_texts.py` 钉住了这一点），所以界面上出现 `…`
#    只可能是有人裁了它。
# 2. **没有就说没有**：`available=False` + `no_quote_reason`。绝不用"通行说法"
#    顶上原文的位置——那正是本项目反复要挡的那种"看起来有据"。
# 3. **档位只照数据**：`provenance` 直接来自 `provenance()`，这里不做任何抬升或
#    降级。P5-15 之后 78 张全都有引文，所以"没有原文"只发生在数据缺失或牌名不认识时，
#    **不**发生在 `adapted` 上（旧注释里那句"adapted 一条都不许有"已经作废）。
# 4. **抽到逆位时说清范围**：入仓引文全部取自 PKT 的正位段，PKT 的逆位段也不支撑
#    本盘的逆位口径（见模块说明）。所以逆位时另给 `provenance_scope="正位"`，
#    界面必须把范围写在档位旁边，否则「原典直引」会被读成"逆位解释也是书上的"。
SOURCE_LINE = f"A. E. Waite《The Pictorial Key to the Tarot》{SOURCE['year']}"


def _missing_quote_reason(card: str) -> str:
    """没有引文时的说明。两种原因分开说：牌不认识 / 账里没这条。"""
    if card not in MEANINGS:
        return "这张牌不在牌义底表里（牌名不认识），没有可引的原典原文。"
    return ("引文账里没有这张牌的条目（数据缺失或被裁掉）。没有就不引——"
            "不用通行说法顶替原典。")


def _reversed_note(card: str) -> str:
    """抽到逆位时随引文一起说的那句话。

    PKT 的 Reversed 段大多不是正位的反面或减弱（模块说明里有逐张例子），
    我们入仓的引文也全部取自正位段。所以引文只能证明"这张牌正位时 Waite 是怎么判的"，
    不能替我们的逆位读法作保。这句必须跟着引文一起出现。
    """
    note = ("这张抽到逆位。上面那句引文取自 PKT 的正位段，说的是 Waite 对这张牌"
            "正位的判语；逆位读法不出自 PKT——" + REVERSED_DOCTRINE)
    extra = NO_REFERENCE_REVERSED.get(card)
    return f"{note}{extra}" if extra else note


def card_text(card: str, orientation: str = "正位") -> dict:
    """一张牌的原文块：逐字引文 + 出处坐标 + 同向性档位 + 我们自己的中文概括。

    `provenance` 与 `keywords` 说的都是**正位**那一层：牌义底表（`meanings.py`）的正位
    关键词才是 PKT 校过的对象。抽到逆位时 `provenance_scope` 会写成 "正位"，
    `reversed_note` 把这件事讲明白——不新造第四档，也不把逆位读法悄悄算成原典。
    """
    entry = _quotes_index().get(card) or {}
    quote = str(entry.get("quote") or "")
    reversed_ = orientation == "逆位"
    known = card in MEANINGS
    prov = provenance(card) if known else {"provenance": "", "why": ""}
    return {
        "card": card,
        "orientation": orientation or "正位",
        "available": bool(quote),
        # 逐字原句。没有引文时是空串——空串就是"没有"，不是"取不到"。
        "quote": quote,
        "page": str(entry.get("page") or ""),
        "section": str(entry.get("section") or ""),
        "url": str(entry.get("url") or ""),
        "revision": entry.get("revision", ""),
        # 英文原句支持到哪一层（数据档）。与对外三档（`provenance`）不是一回事：
        # `weak` 的引文是真的，但原句讲的是另一回事。
        "english_support": str(entry.get("english_support") or ""),
        "alignment": alignment(card)["status"],
        "provenance": prov["provenance"],
        "provenance_why": prov["why"],
        "provenance_scope": "正位" if reversed_ else "",
        "keywords": list((MEANINGS.get(card) or {}).get("upright") or []),
        # 我们的概括：拿原句去对中文关键词的说明，**不是译文**。
        # 界面必须另起一栏并标明这是我们的读法，否则等于把自述混进引文。
        "our_reading": str(entry.get("zh_reading_for_quote") or ""),
        "note": str(entry.get("note") or ""),
        "no_quote_reason": "" if quote else _missing_quote_reason(card),
        "reversed_note": _reversed_note(card) if reversed_ else "",
    }


def texts_for(draw: dict) -> dict:
    """把一次抽牌结果逐张配成原文块：`cards` 与 `draw["cards"]` 同序、等长。

    为什么按位配而不是按牌名配：同一个牌阵里同一张牌只出现一次（`engine/tarot/` 的
    抽牌表保证），但"按名合并"这种写法一旦遇到重复牌阵（同一张牌两个位置）就会把
    两条引文混成一条，那一处只剩一份证据。按位配则天然对齐，错位也只错一格。
    """
    cards = list((draw or {}).get("cards") or [])
    blocks = [card_text(str(item.get("card") or ""),
                        str(item.get("orientation") or "正位"))
              for item in cards]
    return {
        "available": any(block["available"] for block in blocks),
        "source": SOURCE_LINE,
        "what_is_quoted": SOURCE["what_is_quoted"],
        "not_used_for": SOURCE["not_used_for"],
        "doctrine": REVERSED_DOCTRINE,
        # 78 张的三档张数：界面用它说明"档位不是给这一盘临时打的分"
        "scale": provenance_counts(),
        "cards": blocks,
    }

# -------------------------------------------------------------- 展示形状（两页共用）
#
# `card_text()` 给的是**证据形状**：带 url / revision（重取引文用的坐标）与 keywords。
# 界面有两处要用它——流式页的 chart 事件（`oneshot._card_payload`）与报告页的 view
# （`viewmodel.tarot_view`）——两处必须是**同一个裁剪**：同一个字段在两页长得不一样，
# 读者会以为其中一处更权威。
#
# 为什么把裁剪放在这里、而不是继续留在 `oneshot` 里让 `summary` 反向 import：
# `engine/orchestrator/oneshot.py` 顶层就 `from engine.orchestrator.summary import ...`，
# `summary` 再 import `oneshot` 会成环（先 import summary 时 oneshot 半初始化，
# 那一侧的 import 会当场 ImportError）。裁剪本身也只是"怎么砍 `card_text()` 的返回"，
# 与数据同处一个文件，加字段时不会只加一处；另有一组测试钉住两页逐字段相等
# （`tests/test_tarot_report_texts.py`）。
DISPLAY_FIELDS = ("card", "orientation", "available", "quote", "page", "section",
                  "english_support", "provenance", "provenance_why", "provenance_scope",
                  "our_reading", "note", "no_quote_reason", "reversed_note")


def display_block(block: dict) -> dict:
    """一张牌的原文块裁成展示形状。**quote 原样出去**——截断就是把证据变成摘要。

    只丢 url / revision / keywords：前两个是重取引文用的坐标（留在盘与报告里），
    后一个已经在中文读法里出现过（与 knowledge 卡片只发 `CARD_FIELDS` 同一条理由：
    证据形状 ≠ 展示形状）。
    """
    out = {key: block.get(key, "") for key in DISPLAY_FIELDS}
    out["available"] = bool(block.get("available"))
    return out


def texts_meta(texts: dict) -> dict:
    """`texts` 块里与具体牌无关的那三项：书名、引的是哪一段、逆位口径。"""
    return {"source": texts.get("source", ""),
            "what_is_quoted": texts.get("what_is_quoted", ""),
            "doctrine": texts.get("doctrine", "")}
