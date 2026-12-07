"""知识库条目的数据形状。

这一层的定位：**引擎算完盘之后，把"这颗星落在这一宫、按通行说法意味着什么"查成结构化条目**，
让模型做接线，而不是凭记忆回忆。所以它和 `engine/reading/prompts/*.md` 不是一回事——
提示词是写给模型的规矩，这里是喂给模型的数据。

一条规则必须同时具备四样东西，缺一样就不许进表（`tests/test_knowledge.py` 会逐条查）：

1. `when`：**结构化条件**，由代码对 chart_json 求值。不许写成自然语言让模型自己判断——
   那样"命中"就变成模型的口头功夫，也就无法复核。
2. `claim`：一句结构判断。写倾向与代价，不写吉凶宿命（"你会破财"这类一律不合格）。
3. `counter`：这条断语的**反例/失效条件**。没有反例的命理句子都是巴纳姆，
   而巴纳姆正是本项目明令禁止的东西。反例必须写成"什么情况下这条不成立"。
4. `citation`：依据。**这是最容易造假的一栏**，所以它自带依据分档与出处状态机（见下）。

关于依据分档（不要美化）：

- `口诀`：可以用来推表的短句（如天乙贵人「甲戊庚牛羊」）。表是由它推出来的，可复现。
- `通行说法`：命理界的通行解释，**我知道有这本书这么说，但没有核过影印原文**。
- `本工具推演`：我们自己的结构推理（例如"命宫空宫借对宫"），古籍未必这么讲。

## 出处权威度：一个状态机，不是一个布尔值

原本只有 `verified: bool`，而 49 条全是 `False`。**全 False 的布尔等于没有信息**：
它同时表示"没核过""不知道怎么核""也许永远核不了"，报告层与读者都无法区分这三种情况。
所以本轮把它拆成两层，一层是状态，一层是语料：

- `Citation.status`：四档（`draft` / `cited` / `corroborated` / `verified`）。
  **能不能出站由状态决定，不由调用方心情决定**——`OUTBOUND_STATUSES` 是唯一的判据。
- `Citation.sources`：`Source` 元组构成的语料链。状态不是自己声明的，而是被 sources 的
  数量、独立性与段落定位**推出来的**：`Citation.validate()` 就是这条推导。

四档的前置条件（`validate()` 逐条拦）：

| 状态 | 前置条件 | 档位含义 |
|---|---|---|
| `draft` | 不需要 Source；但**不许出站**（不在 `OUTBOUND_STATUSES` 里） | 只写了说法，出处还没落地 |
| `cited` | ≥1 个 Source（paragraph 可空） | 能指出"这书系统里这么讲" |
| `corroborated` | ≥2 个**独立来源**（`Source.independent`），`book` 两两不同，且每个独立来源的 `lineage` 写明、不全同 | 至少两个独立版本说过同一件事 |
| `verified` | 在 `corroborated` 之上：每个独立来源都有非空 `paragraph`、`retrieved=True`，且**申报了原典落点**（url + revision + retrieved_at + collation + 原文引文，见下节） | 与两个独立版本的文本逐字核过，能凭坐标重取 |

关于"独立源"：同一本书的不同印次/重排本**不算**第二个源。理由很实际——同书的两个印次
共享同一个祖本的讹误，拿它们互校等于自证。所以 `corroborated` 与 `verified` 都要求
`book` 两两不同，`validate()` 直接拦"同一 book 出现两次"。

关于 `Source.retrieved`：它说的是"**这段文本在手上**"，不是"核过版本"。
口诀（表由它推出）与本工具推演（文本就是我们自己写的）都是 `retrieved=True`；
而《紫微斗数全书》《子平通行读法》我们只有书名和"通行本"这个印象、没有影印本，
所以 `retrieved=False`。这不是偷懒，是这一轮的真实状态（见 docs/22、docs/56）。
`verified` 档要求每个来源 `retrieved=True`，因为没拿到文本就谈不上逐字核。

## 原典落点：可重取的坐标（P4-1 起）

**引文必须可凭字段重取**，所以一条"我指到某书某卷某段"的来源要带齐
`url` + `revision` + `retrieved_at` + 段落定位 + 原文引文（`quote`，≤ `QUOTE_LIMIT` 字），
再加 `collation` 说明这是什么本子（`影印本` / `電子本` / `未校勘`，见 `COLLATIONS`）。
判据落在 `Source.validate()`。

**这里与 docs/62 §8 第 1 条的字面写法有一处刻意的偏离，写在这里免得下一个人以为漏了**：
§8-1 写的是"`retrieved=True` → `url`、`revision` 非空"，照字面实现会让 9 条口诀来源
（`retrieved=True`，文本就是仓库里的韵文，没有任何页面可指）**必须去编一个 url**。
把"文本在我手上"当成"有出处页面"是范畴错误——`schema.py` 上一段已经把 `retrieved`
定义成前者。所以真正的守则换成两条，合起来比字面写法更严：

1. **凡申报了原典落点**（`url` / `revision` / `retrieved_at` / `collation` 任一非空）
   的来源，坐标与原文引文必须齐——不许"只填 url 不填 revision"这种半张证据；
2. **`verified` 要求每个来源都申报原典落点**——所以想升 `verified` 就一定绕不开坐标。

于是 `retrieved=True` 的口诀来源仍然合法（它没申报页面落点），而任何想装成
"某书某页"的条目都必须交出可重取的坐标。`tests/test_knowledge_schema_p41.py`
两条反证守着这个区分。

## 同祖本禁作第二来源：`lineage`

`book` 两两不同只挡得住"同一本书的两个印次"，挡不住"《紫微斗數》与《紫微斗數全書》
是同一祖本的异名"这种（docs/62 §2.1 里这两本现在就并排放着，判定还没做完）。
所以每个来源再带一个 `lineage`（如 `子平系/三命通會系`、`紫微斗數全書系`），
`corroborated` / `verified` 的判定加一条：**来源的 lineage 必须写明且不全同**。

为什么 lineage 挂在 `Source` 上、`Citation.lineage` 只是派生属性：一条依据可以有两个
来源，两个来源各有自己的 lineage，存到 `Citation` 上就只存得下一个值——那这条规矩
就永远落不了地。

## 标注式收录：`book` 写泛称、`independent=False`（D2）

有一类条目，原书**确实没有**论断段（明刊本该卷只有安星法，无入命入限吉凶诀，
记录见 docs/66 §6.4）。对这类星曜，本项目的口径不是"不许收"，而是**标注式收录**：
收条目，但把出处写成一句如实的标注，而不是借某本具体的书名。

它由 `Source.attributed_common=True` 表达，与另外两条工厂路径的区别是**它声明的东西不同**：

| 路径 | 它声明什么 | `independent` | 能不能提供段落定位 |
|---|---|---|---|
| `canonical()` / `from_index()` | 「我取过这一版，能凭 url+revision 重取到这段原文」 | True | 能，而且必须给 |
| `common(text, ZIPING_TONGXING)` | 「这一系通常这么讲，但我手上只有书名」 | True（八字侧的待核书） | 不能（`retrieved=False`） |
| `attributed_common(text)` | 「原书未收这条论断，我引用的是通行读法，书名只能写泛称」 | **False** | **不许给** |

为什么它永远不能升档（`validate()` 逐条拦，不靠人自觉）：

1. **它不是第二个来源**。`corroborated` / `verified` 要求 ≥2 个 `independent` 来源；
   标注式来源 `independent=False`，所以"一条标注式 + 一本真书"永远凑不出 2 个独立来源。
   若允许它是独立源，那么"两个泛称"（紫微系通行说法 + 子平通行读法）就能互证出一条
   `corroborated`——那正是本项目定义的自证。
2. **它不许有落点**。`paragraph` / `quote` 必须为空，`is_canonical` 必须为 False。
   K1 的分子判据是「`paragraph` 非空且不等于引文」——给它一个段落键，它就会混进 K1。
   它恰恰是"查过、原书里没有"的那一类，给它坐标等于把"没有"写成"有"。
3. **它只能是「通行说法」档**。改成口诀或推演会让它从 K6 的「通行说法但无落点」
   清点里消失，而 K6 存在的唯一目的就是让它**可见**。
4. **它必须独占来源链**。混进一个真实来源，主源会把 `book`/`paragraph` 指向那本书，
   K1 照常计数、K6 却看不见这条——两头都被美化。

为什么 `book` 必须泛称：书名是读者唯一能顺着查的东西。写《紫微斗數全書》就是替那本书
认领一句它没说过的话（这类说法在 P4 里已经出现过一次，见 `sources.ZIWEI_TONGXING` 的
注释）。机器判据是 `ATTRIBUTION_MARKERS`——**一本具体的书不会自称「通行说法」**，
所以书名里没有这几个字，就说明它想冒充某本具体的典籍。

判据挂在 `Source` 上、不挂在工厂上，是有意的：工厂可以被绕开（`cite()` / `common()` /
`cite_many()` 都能造 `Citation`），字段绕不过。所以无论哪条路径造出来的依据，
只要来源带着这个标记，`validate()` 就会按上面四条审它。

## 兼容字段与派生关系（不要两套各说各话）

`verified`（布尔）、`book`、`paragraph` 都保留，但它们的地位是**快捷键**：

- `verified` ≡ `status == "verified"`，两者不一致时 `validate()` 报错；
- `book` ≡ 主源（`sources[0]`）的 `label`（书名＋版本）；
- `paragraph` ≡ 主源（`sources[0]`）的 `paragraph`。

它们由 `engine/knowledge/sources.cite()` 统一派生，`validate()` 会核对派生结果。
为什么要留这三个字段：`to_dict()` 的 `book`/`verified` 已被报告层、视图层、
提示词与 `tests/test_citation_locality.py` 消费，删掉就是无谓的破坏性改动；
但它们**不再是一份独立的事实来源**。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 依据强度：只有这三档，新增档位要先想清楚它和现有三档的区别
LEVEL_MNEMONIC = "口诀"
LEVEL_COMMON = "通行说法"
LEVEL_DERIVED = "本工具推演"
LEVELS = (LEVEL_MNEMONIC, LEVEL_COMMON, LEVEL_DERIVED)

# 断语强度：主证＝可以支撑一段结论；旁证＝只能做补充（提示词里已按这条写死）
STRENGTH_MAIN = "主证"
STRENGTH_CORROBORATE = "旁证"
STRENGTHS = (STRENGTH_MAIN, STRENGTH_CORROBORATE)

# 出处状态：四档，顺序即强度（见模块 docstring 的状态机表）
STATUS_DRAFT = "draft"
STATUS_CITED = "cited"
STATUS_CORROBORATED = "corroborated"
STATUS_VERIFIED = "verified"

# 可以出现在报告/提示词/视图里的状态。draft 不在其中——这是"不许出站"的唯一判据。
OUTBOUND_STATUSES = (STATUS_CITED, STATUS_CORROBORATED, STATUS_VERIFIED)
STATUSES = (STATUS_DRAFT,) + OUTBOUND_STATUSES

# 强度排序。它不是权限表，只是"谁比谁强"的唯一说法：
# 报告层要按强度决定措辞时应该查这里，别在别处硬编码字符串比较。
STATUS_RANK = {
    STATUS_DRAFT: 0,
    STATUS_CITED: 1,
    STATUS_CORROBORATED: 2,
    STATUS_VERIFIED: 3,
}

# 校勘深度（docs/62 §6-4）：不新增第五档状态，用这三值表达"这文本是什么本子"。
# 决策 1 拍板：电子本可以算 verified，但**必须**标成電子本——否则页面没法回答
# "N 条 verified 但仅电子本"这个问题，而那正是这个字段存在的唯一理由。
COLLATION_PRINT = "影印本"       # 与扫描件/影印件对过
COLLATION_ELECTRONIC = "電子本"  # 志愿者录入的电子文本，未与影印本对校
COLLATION_UNCHECKED = "未校勘"   # 知道有这书、没有任何可对校的底本
COLLATIONS = (COLLATION_PRINT, COLLATION_ELECTRONIC, COLLATION_UNCHECKED)

# 「泛称」的机器判据（D2 标注式收录）。为什么用字符串标记而不是白名单：
# 白名单要靠数据层（`canon.SLUG_BY_BOOK`）才能判，而 schema 这一层不该依赖数据层；
# 而"一本具体的书不会自称通行说法"这件事本身就是判据——具体书名里不会出现这几个字，
# 想冒充就必然要写出来，一写出来就与"泛称"自相矛盾。详见模块 docstring 的"标注式收录"。
ATTRIBUTION_MARKERS = ("通行说法", "通行读法")

# 单条引文上限（docs/62 §6-1 决策 2）：整卷快照进仓，但**条目里只放自己那一条短引文**。
# 超过这个长度基本就是把书搬进 ruleset —— 那等于把整本古籍喂给模型，
# 与"事实层只给字段"的架构冲突（而且展示/出站都会失控）。
QUOTE_LIMIT = 300


@dataclass(frozen=True)
class Source:
    """一个出处：某本书的某个版本里的某一段。

    这个形状的每个字段都在回答一个"编造"问题，所以**宁可留空也不许猜**：

    - `book`：书名（或"本工具结构推演"这类可回指的对象）。不许带卷次页码——带卷次就要核过。
    - `edition`：版本描述，如「通行本，未校勘」。空字符串会被 `validate()` 拦，
      因为不写版本等于不说是哪个版本，而版本不同字句会不一样。
    - `paragraph`：段落/条目 ID，可空。空＝只知道有这段说法、不知道落点在哪，
      这种来源**不能**计入 `verified`（见 `Citation.validate()`）。
    - `url`：文本所在的公开地址，可空。没有就别填——填个搜不到结果的链接比空着更糟。
    - `retrieved`：**文本是否真的在手上**。True 表示这段文字本仓库里就有、可复现；
      False 表示只知道有这么本书。它不是"核过版本"的同义词。
    - `revision` / `retrieved_at` / `collation`：原典落点的另外半张证据（P4-1）。
      为什么 `revision` 是字符串而不是整数：维基类站点的 revision 是 id，影印本的
      "版本"可能是"中华書局 1936 年影印本"这种文字；用字符串才装得下两种。
    - `lineage`：这本书属于哪个文本谱系（`三命通會系`、`紫微斗數全書系`……）。
      同谱系的两个来源互校等于自证，见模块 docstring 末节。
    - `quote`：**这本书里那句话的原文**（≤ `QUOTE_LIMIT` 字），逐字照录、不改标点。
      为什么引文挂在 Source 上、而不是只留 `Citation.text` 一句：一条依据可以有两个来源，
      两个来源的原文往往**字句不同**（同一个说法在两本书里的措辞不一样）。
      把两段原文挤进一个字段，就只能存一段，另一段的"核过"无处可放——
      `verified` 也就退化成一个自我评价。`Citation.text` 仍是这条依据的主表述
      （口诀条目里就是那句韵文），`Source.quote` 是"这本书怎么说的"。
    - `independent`：这条来源能不能算"独立来源"。默认 True；**口诀汇编**
      （本仓库自己收的韵文）与**本工具结构推演**在实例化时设 False。
      为什么要这个字段：没有它，"神煞通行口诀 + 三命通會"会被 book 两两不同这条规则
      当成"两个独立来源"——可前者是我们自己编的册子，拿它互校仍是自证。
      判据放在字段上而不是书名白名单上，是因为白名单每加一本原典都得改代码，
      而"这是不是独立来源"本来就是这条来源自己的属性。
    - `attributed_common`：**标注式收录**（D2，见模块 docstring）。它说的是
      「原书未收这条论断，这条说法引用的是通行读法，书名只能写泛称」。
      它与 `common()` 的区别不是强弱，而是**声明的内容不同**：`common()` 说"这一系通常
      这么讲"（`book` 仍是可回指的对象，八字侧那本待核书 `independent=True`）；
      本字段说的是"这本书里没有，我只能指到泛称"。
      为什么必须由字段表达而不能只靠注释：升档判定要在 `validate()` 里跑，
      注释跑不了；而"永远不会被升档"这种话，只有落到字段上才有人替它守。
    """

    book: str
    edition: str = ""
    paragraph: str = ""
    url: str = ""
    retrieved: bool = False
    revision: str = ""
    retrieved_at: str = ""
    collation: str = ""
    lineage: str = ""
    quote: str = ""
    independent: bool = True
    attributed_common: bool = False

    @property
    def label(self) -> str:
        """报告里用的显示名：书名（版本）。`Citation.book` 就是它的快照。"""
        return f"{self.book}（{self.edition}）" if self.edition else self.book

    @property
    def is_canonical(self) -> bool:
        """这条来源是否**申报了原典落点**（而不只是"我知道有这本书"）。

        判据只看字段、不看书名：`url` / `revision` / `retrieved_at` / `collation`
        任一非空就算申报。这样新增一本原典不用改代码，也不会把
        "书名里带个卷字"误判成落点。
        """
        return any(value.strip() for value in
                   (self.url, self.revision, self.retrieved_at, self.collation))

    def validate(self) -> list[str]:
        """返回违规原因，空列表＝这条出处是诚实的。"""
        problems: list[str] = []
        if not self.book.strip():
            problems.append("book 为空：出处必须能回指到一本书或一个可复现的对象")
        if not self.edition.strip():
            problems.append("edition 为空：不写版本等于不说是哪一版，而字句会随版本变")
        if self.collation.strip() and self.collation not in COLLATIONS:
            problems.append(
                f"collation={self.collation!r} 不是已知的校勘深度：只允许 {COLLATIONS}，"
                "空字符串表示「这条不是原典」（口诀/自撰），不是第四种深度")

        # 申报了原典落点，就得把整张坐标交出来：半张证据比没有证据更难查
        if self.is_canonical:
            for name, value in (("url", self.url), ("revision", self.revision),
                                ("retrieved_at", self.retrieved_at),
                                ("paragraph", self.paragraph),
                                ("collation", self.collation),
                                ("quote", self.quote)):
                if not value.strip():
                    problems.append(
                        f"申报了原典落点却缺 {name}："
                        "url + revision + retrieved_at + 段落定位 + collation + 原文引文"
                        "要一起给，给一半等于把「可核」变成「看起来可核」")
            if len(self.quote.strip()) > QUOTE_LIMIT:
                problems.append(
                    f"引文 {len(self.quote.strip())} 字超过 {QUOTE_LIMIT} 字上限："
                    "整卷快照另存 snapshots/，条目里只放自己那一条短引文")
            if not self.retrieved:
                problems.append(
                    "申报了原典落点却 retrieved=False：能写出 revision id 就说明文本取到过，"
                    "这两件事不能同时为真")

        # 标注式收录（D2）：判定挂在 Source 上而不是工厂上——工厂可以被绕开
        # （`cite()` / `common()` / `cite_many()` 都能造 Citation），字段绕不过。
        # 所以下面六条是"它能不能升档/能不能进 K1"唯一的机器判据，与调用方是谁无关。
        if self.attributed_common:
            if self.independent:
                problems.append(
                    "标注式收录（attributed_common=True）的 independent 必须为 False："
                    "它是「通行说法」的泛称归属，不是第二个独立来源；"
                    "留着 True，一条标注式来源加一本真书就能凑出 corroborated，"
                    "两条泛称还能互相作证")
            if not any(marker in self.book for marker in ATTRIBUTION_MARKERS):
                problems.append(
                    f"标注式收录的 book 必须是泛称（须含 {ATTRIBUTION_MARKERS} 之一），"
                    f"现有 {self.book!r}：写具体书名就是替那本书认领一句它没说过的话")
            if self.is_canonical:
                problems.append(
                    "标注式收录不许申报原典落点（url / revision / retrieved_at / collation "
                    "任一非空）：它恰恰是「查过、原书里没有」的那一类，挂坐标就变成了原典")
            if self.paragraph.strip():
                problems.append(
                    f"标注式收录不许有段落定位（paragraph={self.paragraph!r}）："
                    "K1 的书页级定位判据就是「paragraph 非空且不等于引文」，"
                    "给它一个段落键，它就会混进 K1 分子")
            if self.quote.strip():
                problems.append(
                    "标注式收录不许有 quote：泛称没有原文可引，引一句就成了「某书这么说」")
            if self.retrieved:
                problems.append(
                    "标注式收录的 retrieved 必须为 False：泛称没有「文本在手上」这回事，"
                    "写 True 会让它看起来像一本取到过的底本")
            if self.lineage.strip():
                problems.append(
                    f"标注式收录不许写 lineage（现有 {self.lineage!r}）："
                    "lineage 是「这本书属于哪个文本谱系」的属性，而泛称不是一本书；"
                    "写了谱系，它就会被当成一个可互校的版本")
        return problems

    def to_dict(self) -> dict:
        return {
            "book": self.book,
            "edition": self.edition,
            "paragraph": self.paragraph,
            "url": self.url,
            "retrieved": self.retrieved,
            "revision": self.revision,
            "retrieved_at": self.retrieved_at,
            "collation": self.collation,
            "lineage": self.lineage,
            "quote": self.quote,
            "independent": self.independent,
            "attributed_common": self.attributed_common,
            "is_canonical": self.is_canonical,
            "label": self.label,
        }


@dataclass(frozen=True)
class Citation:
    """依据。`text` 是能复现的那句话；`book` 是可归的书名，不带卷次（带卷次就要核过）。

    `status` / `sources` / `paragraph` 是本轮新增的出处状态机（见模块 docstring）。
    默认 `status="cited"` 只是给旧构造方式一个占位：不给 `sources` 的 `cited`
    会被 `validate()` 判违规，所以它不会让"没出处"混过去。
    """

    level: str
    text: str
    book: str = ""
    verified: bool = False
    sources: tuple[Source, ...] = ()
    status: str = STATUS_CITED
    paragraph: str = ""

    def validate(self) -> list[str]:
        """返回违规原因，空列表＝这条依据合法。报告层出站前必须为空。"""
        problems: list[str] = []

        if self.level not in LEVELS:
            problems.append(f"未知的 level={self.level!r}：只允许 {LEVELS}")
        if not self.text.strip():
            problems.append("text 为空：没有可复现的那句话，依据栏就是空的")

        if self.status not in STATUSES:
            # 状态写错时后续每一条判断都无意义，直接返回，别产出一堆次生噪声
            problems.append(f"未知的 status={self.status!r}：只允许 {STATUSES}")
            return problems

        for index, source in enumerate(self.sources, start=1):
            for reason in source.validate():
                problems.append(f"第 {index} 个来源：{reason}")

        # 快捷字段必须是主源的派生结果，不许各说各话
        if self.sources:
            primary = self.sources[0]
            if self.book != primary.label:
                problems.append(
                    f"book={self.book!r} 与主源 label={primary.label!r} 不一致："
                    "book 只是 sources[0] 的显示快照，请用 sources.cite() 派生")
            if self.paragraph != primary.paragraph:
                problems.append(
                    f"paragraph={self.paragraph!r} 与主源 paragraph="
                    f"{primary.paragraph!r} 不一致：段落定位只能挂在具体来源上")
        elif self.paragraph:
            problems.append("没有 sources 却写了 paragraph：段落定位必须挂在一个来源上")

        # 标注式收录（D2）的三条**跨字段**判据。Source 那一侧已经保证"泛称 + 非独立 +
        # 无段落 + 无坐标"，这里守的是"它在依据上能被搬去的地方"：档位、状态、来源链长度。
        # 为什么这三条不放进 Source：它们说的不是来源自己的属性，而是"这条依据还能不能升档"。
        attributed = [source for source in self.sources if source.attributed_common]
        if attributed:
            if self.level != LEVEL_COMMON:
                problems.append(
                    f"标注式收录必须是「{LEVEL_COMMON}」档，现有 level={self.level!r}："
                    "改成口诀或推演会让它从 K6 的「通行说法但无落点」清点里消失，"
                    "而 K6 存在的唯一目的就是让它可见")
            if self.status in (STATUS_CORROBORATED, STATUS_VERIFIED):
                problems.append(
                    f"标注式收录与 {self.status} 不相容：泛称不是独立来源，"
                    "连第二个来源都算不上，不能参与互校")
            if len(self.sources) != 1:
                problems.append(
                    f"标注式收录的来源必须独占来源链（现有 {len(self.sources)} 个）："
                    "混进一个真实来源，主源就把 book/paragraph 指向那本书，"
                    "K1 会照常计数、K6 里却再也看不见这条——两头都被美化")

        # 同书同段出现两次＝把一段算成两个来源。它不会让 corroborated/verified 通过
        # （那两条要求两本不同书），但会把"依据有两段原文"这句话变成假话：
        # 读者以为找到了第二处佐证，其实还是同一段。
        located = [(source.book.strip(), source.paragraph.strip())
                   for source in self.sources if source.paragraph.strip()]
        duplicated = {pair for pair in located if located.count(pair) > 1}
        if duplicated:
            problems.append(
                f"同一段落出现了不止一次：{sorted(duplicated)}——"
                "同书不同段才是两处落点，同一段重复不构成第二个来源")

        books = [source.book for source in self.sources if source.book.strip()]
        distinct_books = set(books)
        # 独立来源：口诀汇编与本工具自撰在实例化时标了 independent=False，
        # 它们可以留在来源链里说明"这句口诀/这个推演的来历"，但不算"第二个独立来源"。
        independent = [source for source in self.sources
                       if source.independent and source.book.strip()]

        if self.status == STATUS_CITED and not self.sources:
            problems.append(
                "cited 至少要 1 个 Source：只有「知道有这书这么说」而没有落点的，"
                "属 draft 而不是 cited")
        if self.status in (STATUS_CORROBORATED, STATUS_VERIFIED):
            if len(independent) < 2:
                problems.append(
                    f"{self.status} 至少要 2 个独立来源，现有 {len(independent)} 个："
                    "口诀汇编与本工具推演都不是独立来源，拿自己编的册子互校等于自证")
            elif len({source.book for source in independent}) < 2:
                problems.append(
                    f"{self.status} 要求来源两两不同书，现有 book="
                    f"{sorted({source.book for source in independent})}："
                    "同一本书的不同印次共享同一祖本的讹误，互校等于自证，不算第二个源")
            lineages = [source.lineage.strip() for source in independent]
            if any(not value for value in lineages):
                problems.append(
                    f"{self.status} 要求每个独立来源写明 lineage："
                    "不写谱系就无法回答「这两本是不是同一个祖本」，"
                    "而同一个祖本互校等于自证")
            elif len({value.lower() for value in lineages}) < 2:
                problems.append(
                    f"{self.status} 的来源 lineage 全同（{sorted(set(lineages))}）："
                    "同祖本的异名/异版不算第二个独立来源，请换一个真的独立版本")
        if self.status == STATUS_VERIFIED:
            for index, source in enumerate(self.sources, start=1):
                if not source.paragraph.strip():
                    problems.append(
                        f"verified 要求每个来源都有段落定位，第 {index} 个来源"
                        f"（{source.book}）的 paragraph 为空")
                if not source.retrieved:
                    problems.append(
                        f"verified 要求每个来源的文本都在手上，第 {index} 个来源"
                        f"（{source.book}）retrieved=False")
            # P4-1：verified 不许只凭"书名对得上"。每个独立来源都要交出可重取的坐标，
            # 否则"核过原文"就退化成一句自我评价。
            for index, source in enumerate(independent, start=1):
                if not source.is_canonical:
                    problems.append(
                        f"verified 要求每个独立来源都能凭 url+revision 重取，第 {index} 个独立来源"
                        f"（{source.book}）没有申报原典落点（url/revision/retrieved_at/"
                        "collation/quote 全空）")

        if self.verified != (self.status == STATUS_VERIFIED):
            problems.append(
                f"verified={self.verified} 与 status={self.status!r} 自相矛盾："
                "verified 只是 status=='verified' 的兼容快捷键")

        return problems

    @property
    def lineage(self) -> str:
        """来源谱系的派生快照（去重、按出现次序，用 `/` 连接）。

        P4-1 之前 `Citation` 只有一个来源，所以"谱系"看起来像依据的属性；
        现在一条依据可以有两个来源、各属不同谱系，存到 `Citation` 上就只存得下一个值，
        「同一 lineage 不得用来凑 corroborated」这条规矩也就落不了地。
        所以真值挂在 `Source.lineage` 上，这里只做显示。
        """
        values: list[str] = []
        for source in self.sources:
            value = source.lineage.strip()
            if value and value not in values:
                values.append(value)
        return "/".join(values)

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "text": self.text,
            "book": self.book,
            "verified": self.verified,
            "status": self.status,
            "paragraph": self.paragraph,
            "lineage": self.lineage,
            "sources": [source.to_dict() for source in self.sources],
        }


@dataclass(frozen=True)
class Rule:
    """一条知识条目。`when` 是谓词列表，全部满足才算命中。"""

    id: str
    system: str                      # ziwei / bazi / astro（zodiac 另有自己的表）
    when: tuple[tuple, ...]
    claim: str
    counter: str
    citation: Citation
    strength: str = STRENGTH_CORROBORATE
    topic: str = ""                  # 性格/事业/财务/关系/健康/表达……用于分段
    tags: tuple[str, ...] = field(default=())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "claim": self.claim,
            "strength": self.strength,
            "topic": self.topic,
            "evidence": self.citation.to_dict(),
            "counter": self.counter,
            "when": [list(pred) for pred in self.when],
        }


CARD_FIELDS = ("id", "claim", "counter", "strength", "topic", "level", "book")


def card_view(item: dict) -> dict:
    """规则条目 → 界面与卡片用的 7 个字段（`CARD_FIELDS`）。

    为什么单独有这么一层：`to_dict()` 是**证据**的形状（含每条来源的 url / revision /
    quote / lineage），一张卡只需要**读法**与**失效条件**。把 `to_dict()` 原样塞进
    流式事件，等于把整份出处随每张卡发出去——A4 之后一张八字样例盘的卡片负载从
    ~4 KB 涨到 7.2 KB，就是"以证据形状当展示形状"的代价（`tests/test_report_charts`
    的 6 KB 预算就是这么被撞破的）。

    `api/viewmodel.knowledge_view()` 与本函数必须给出同一个形状：前端
    `ChartKnowledge` 只声明这 7 个字段，两边各写一份迟早漂移。所以投影只有这一处，
    视图层调用它，卡片也调用它。
    """
    evidence = item.get("evidence") or {}
    return {
        "id": item.get("id", ""),
        "claim": item.get("claim", ""),
        "counter": item.get("counter", ""),
        "strength": item.get("strength", ""),
        "topic": item.get("topic", ""),
        "level": evidence.get("level", ""),
        "book": evidence.get("book", ""),
    }
