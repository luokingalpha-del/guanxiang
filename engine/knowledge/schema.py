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
| `corroborated` | ≥2 个 Source，且 `book` 两两不同 | 至少两个独立版本说过同一件事 |
| `verified` | ≥2 个 Source，`book` 两两不同，**每个都有非空 paragraph，且 `retrieved=True`** | 与两个独立版本的文本逐字核过，能指到段落 |

关于"独立源"：同一本书的不同印次/重排本**不算**第二个源。理由很实际——同书的两个印次
共享同一个祖本的讹误，拿它们互校等于自证。所以 `corroborated` 与 `verified` 都要求
`book` 两两不同，`validate()` 直接拦"同一 book 出现两次"。

关于 `Source.retrieved`：它说的是"**这段文本在手上**"，不是"核过版本"。
口诀（表由它推出）与本工具推演（文本就是我们自己写的）都是 `retrieved=True`；
而《紫微斗数全书》《子平通行读法》我们只有书名和"通行本"这个印象、没有影印本，
所以 `retrieved=False`。这不是偷懒，是这一轮的真实状态（见 docs/22、docs/56）。
`verified` 档要求每个来源 `retrieved=True`，因为没拿到文本就谈不上逐字核。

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
    """

    book: str
    edition: str = ""
    paragraph: str = ""
    url: str = ""
    retrieved: bool = False

    @property
    def label(self) -> str:
        """报告里用的显示名：书名（版本）。`Citation.book` 就是它的快照。"""
        return f"{self.book}（{self.edition}）" if self.edition else self.book

    def validate(self) -> list[str]:
        """返回违规原因，空列表＝这条出处是诚实的。"""
        problems: list[str] = []
        if not self.book.strip():
            problems.append("book 为空：出处必须能回指到一本书或一个可复现的对象")
        if not self.edition.strip():
            problems.append("edition 为空：不写版本等于不说是哪一版，而字句会随版本变")
        return problems

    def to_dict(self) -> dict:
        return {
            "book": self.book,
            "edition": self.edition,
            "paragraph": self.paragraph,
            "url": self.url,
            "retrieved": self.retrieved,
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

        books = [source.book for source in self.sources if source.book.strip()]
        distinct_books = set(books)

        if self.status == STATUS_CITED and not self.sources:
            problems.append(
                "cited 至少要 1 个 Source：只有「知道有这书这么说」而没有落点的，"
                "属 draft 而不是 cited")
        if self.status in (STATUS_CORROBORATED, STATUS_VERIFIED):
            if len(self.sources) < 2:
                problems.append(
                    f"{self.status} 至少要 2 个 Source，现有 {len(self.sources)} 个")
            elif len(distinct_books) < 2:
                problems.append(
                    f"{self.status} 要求来源两两不同书，现有 book={sorted(distinct_books)}："
                    "同一本书的不同印次共享同一祖本的讹误，互校等于自证，不算第二个源")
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

        if self.verified != (self.status == STATUS_VERIFIED):
            problems.append(
                f"verified={self.verified} 与 status={self.status!r} 自相矛盾："
                "verified 只是 status=='verified' 的兼容快捷键")

        return problems

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "text": self.text,
            "book": self.book,
            "verified": self.verified,
            "status": self.status,
            "paragraph": self.paragraph,
            "sources": [source.to_dict() for source in self.sources],
        }


@dataclass(frozen=True)
class Rule:
    """一条知识条目。`when` 是谓词列表，全部满足才算命中。"""

    id: str
    system: str                      # ziwei / bazi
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
