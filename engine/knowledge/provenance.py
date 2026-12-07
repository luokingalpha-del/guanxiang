"""五板块统一的**出处协议**：八字 / 紫微 / 星盘 / 塔罗 / 卦。

## 这一层解决什么

`engine/knowledge/schema.Citation` 是八字/紫微的依据形状（四级状态机 + 语料链），
塔罗的依据形状是 `engine/tarot/reference.provenance()` 算出来的三档，卦则连"读法依据"
都还没有。三种形状各自诚实，但一旦要回答**同一个问题**——"这个板块有多少条真能指到原文"——
就得同时读三份代码，而在读代码之前，报告层只能含糊过去（"多数条目都有出处"）。

星盘（P5-81）与八字/紫微共用 `Citation` 形状：12 条都挂了 Tetrabiblos 的段落键，
所以它走同一个 `_rule_entries()` 适配器。加它之前这里是"四板块"，加之后是五板块——
`BOARDS` / `STATS_POLICY` / `_ADAPTERS` 三处必须同时登记，漏一处就会让
`entries("astro")` 抛"未知板块"（而不是静默返回空）。

本模块只做**统一回答**，不做统一存储。它对任一板块的任一条目回答同一组问题：

| 问题 | 字段 | 取值 |
|---|---|---|
| 属于哪一层 | `layer` | `L0` 原典 / `L1` 结构化库 / `L2` 自撰 |
| 出处档位 | `grade` | 见下表 `GRADES` |
| 状态 | `status` | `draft` < `cited` < `corroborated` < `verified`（与 `schema` 同一套词） |
| 几个独立来源 | `independent_sources` | 整数（同书不同印次算一个，口径同 K2） |
| 能不能进 K1 / K5 | `counts_in_k1` / `counts_in_k5` | 由板块决定（`STATS_POLICY`），不接受调用方传值 |
| 读法落点是什么 | `locator` / `locator_kind` | 段落键 / 校对页 / 无 |
| 文本层坐标在不在手上 | `text_coordinate` | 布尔（与"读法落点"是两件事） |

## 五板块各自的数据真身（不搬家）

| 板块 | 依据的真身 | 适配函数 | 读法落点长什么样 |
|---|---|---|---|
| 八字 | `Citation`（状态机 + 语料链） | `_rule_entries()` | `Source.paragraph`＝原典索引的键（`卷六·论正财`） |
| 紫微 | 同上 | `_rule_entries()` | 同上 |
| 星盘 | 同上（Tetrabiblos，P5-81） | `_rule_entries()` | `Source.paragraph`＝索引键（`Book IV·Ch. IV`） |
| 塔罗 | `reference.provenance()` 三档 + 校对页坐标 | `_tarot_entries()` | `Page:The Pictorial Key to the Tarot.pdf/191`（**校对页**） |
| 卦 | 没有落点（读法尚未接线） | `_gua_entries()` | 无（只有 64 卦的文本层 url+revision） |

### 塔罗为什么不搬进 `Citation`

`Citation` 的 `corroborated` / `verified` 门槛建立在 `Source.paragraph` 上，而
`paragraph` 的判据是"**原典索引里的键**"（`canon.load_index()` 的 `entries` 键即定位，
`_tools/knowledge_metrics.py` 的 `canon_hit()` 直接按这个判）。塔罗的原文坐标是维基文库的
**校对页**（`Page:…/191`）：一页是 PDF 的一页，英文正文按行排，切成"段落"是我们的排版动作，
不是底本的事实。要把它塞进 `Source.paragraph`，只有两条路：

1. 编一个段落键（"看起来像段落名"的字符串）——这正是 docs/62 §8 第 6 条点名要防的编造，
   而且 `Source.validate()` 会要求它同时给出 `url + revision + retrieved_at + collation + quote`，
   其中 `collation` 只有 `影印本/電子本/未校勘` 三值，塔罗是**英文**底本，套进去就开始说错话；
2. 把 `paragraph` 留空、只留 url+revision——那 `Citation` 就没有页级定位，却还在状态机里，
   "塔罗有多少条能出站"会变成一句没有分母的话。

更要紧的是第三点：一旦塔罗有了 `Citation`，`verified` 的门槛（两个独立来源 + 每个来源
都有段落定位）就会逼着人去凑"两个来源"，而 PKT 只有一本。**数据层保持各自诚实，协议层做统一回答**：
塔罗这里 `locator_kind == "校对页"`，`locates_page` 于 K1 永不成立（K1 只认段落）。

### 为什么"不计入 K1/K5"必须是字段，不能是约定

D3 拍板：塔罗与卦一律不计入 K1（书页级定位率）与 K5（术语挂载率）。这件事用文档写一句
"塔罗不算 K1"是守不住的——约定在第 5 个调用点就失效，而字段在第 1 个调用点就生效。所以：

- `counts_in_k1` / `counts_in_k5` 是 `Entry` 的字段，值**只由板块决定**（`STATS_POLICY`），
  适配器经由唯一的私有构造口 `_entry()` 写入，公开签名里根本没有这两个参数；
- 统计函数 `counted(entries, metric)` **先校验再过滤**：字段与政策不一致的条目，
  `validate()` 当场报出来，`counted()` 抛 `ProvenanceError`——统计是**红**，不是静默半算；
- 传错也没事：把塔罗/卦的条目丢给 `counted(..., METRIC_K1)`，它们天然被过滤掉。

反证在 `tests/test_knowledge_provenance.py`：把某条塔罗的 `counts_in_k1` 手动改成 True，
`counted()` 必须抛错（而不是"少算一条"这种没人会发现的错法）。

## 档位（`GRADES`）与五板块的映射，逐条写下来

星盘与八字/紫微同形：有同向性判定就用判定，没判过才退回「原典有落点」；
12 条星盘条目全部判 `弱支持` → `原典部分支持`。

| 档位 | 八字/紫微 | 星盘 | 塔罗 | 卦 |
|---|---|---|---|---|
| `原典直引` | **不给**（见下） | **不给**（同向性判为弱支持） | `aligned` + `english_support=strong` | — |
| `原典部分支持` | **不给** | 12 条（Tetrabiblos 主题级 + 本工具合读） | `aligned` + `partial` | — |
| `原典有落点` | 有来源申报了原典落点（`Source.is_canonical`） | 同左 | — | — |
| `通行说法` | `level=通行说法` 且无落点 | — | — | — |
| `口诀` | `level=口诀` 且无落点 | — | — | — |
| `本工具推演` | `level=本工具推演` | — | `weak` / `divergent` / `adapted` | 全部读法 |

**「原典直引」只给判 `支持` 的条目**：它声称的是"这段原文**直接说了**这句读法"。
八字/紫微/星盘的档位都跟 `engine.knowledge.direction` 的判定走：
判 `支持` → 直引、`弱支持` → 部分支持、`反向` → 反证入仓、`无对应` → 落点不对题；
只有没判过的才退回「原典有落点」（那正是 P5-5 当初不敢给「原典直引」的理由）。
星盘 12 条全判 `弱支持`，所以一条 `原典直引` 都没有——**有坐标 ≠ 原文支持这句话**。

## L1 恒为 0，这是事实不是缺陷

`L1 结构化库`（第三方整理好的规则库）按 docs/62 §2-1 的规定**只读、只做对照清单，
一个字节的文本都不进仓库**。所以本协议里 `layer=L1` 的条目永远是 0 条，
它出现在词表里是为了让"我们用的依据全在 L0 与 L2"这句话可被测量，而不是缺一档。
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.knowledge import rules_for
from engine.knowledge.schema import (LEVEL_COMMON, LEVEL_DERIVED, LEVEL_MNEMONIC,
                                     STATUS_CITED, STATUS_CORROBORATED,
                                     STATUS_DRAFT, STATUS_VERIFIED, STATUSES)

# ── 板块 ────────────────────────────────────────────────────────────────────

BOARD_BAZI = "bazi"
BOARD_ZIWEI = "ziwei"
BOARD_ASTRO = "astro"
BOARD_TAROT = "tarot"
BOARD_GUA = "gua"
BOARDS = (BOARD_BAZI, BOARD_ZIWEI, BOARD_ASTRO, BOARD_TAROT, BOARD_GUA)

BOARD_NAMES = {
    BOARD_BAZI: "八字",
    BOARD_ZIWEI: "紫微",
    BOARD_ASTRO: "星盘",
    BOARD_TAROT: "塔罗",
    BOARD_GUA: "卦",
}

# ── 条目类型：同一条协议，不同板块的"一条"是不同东西，所以要说出来 ──────────

KIND_RULE = "断语"        # 八字/紫微：一条「盘上结构 → 倾向＋代价＋反例」
KIND_CARD = "牌义"        # 塔罗：一张牌的读法
KIND_HEXAGRAM = "卦"      # 卦：一卦（文本层坐标在仓，读法层无落点）
KIND_READING = "读法"     # 卦：体用五关系那一档解释文字
KINDS = (KIND_RULE, KIND_CARD, KIND_HEXAGRAM, KIND_READING)

# ── 三层 ────────────────────────────────────────────────────────────────────

LAYER_L0 = "L0"   # 原典：能给出可重取的页/卷段落定位
LAYER_L1 = "L1"   # 结构化库（只读对照，按 docs/62 §2-1 不进仓库，故恒为 0 条）
LAYER_L2 = "L2"   # 自撰/本仓库自持文本：没有可重取的原典坐标
LAYERS = (LAYER_L0, LAYER_L1, LAYER_L2)

# ── 档位 ────────────────────────────────────────────────────────────────────

GRADE_VERBATIM = "原典直引"
GRADE_PARTIAL = "原典部分支持"
GRADE_REVERSE = "反证入仓"
GRADE_OFFTOPIC = "落点不对题"
GRADE_ANCHORED = "原典有落点"
GRADE_MNEMONIC = "口诀"
GRADE_COMMON = "通行说法"
GRADE_DERIVED = "本工具推演"
GRADES = (GRADE_VERBATIM, GRADE_PARTIAL, GRADE_REVERSE, GRADE_OFFTOPIC, GRADE_ANCHORED,
          GRADE_MNEMONIC, GRADE_COMMON, GRADE_DERIVED)

# `反证入仓`：所引段落确实在讲这件事，但**方向与我们相反**（`docs/67` 判定 `反向`）。
# `落点不对题`：段落指得到、引文也不假，但那一段**不在讲这件事**（判定 `无对应`）。
#   两者必须分开：反证是"原文说了反话"（这是证据），不对题是"原文没说这个"（不是证据）。
#   混成一个档位，等于把"我引错了"说成"原文反对我"。
# 两者都不是"支持"，所以不在 `CANON_GRADES` 里。
# 声称"原文给了这句读法"的档位：必须有原典坐标 + 至少一个独立来源，
# 否则它就只是一句没有坐标的自我评价。
CANON_GRADES = (GRADE_VERBATIM, GRADE_PARTIAL, GRADE_ANCHORED)

# K1 分子认可的档位：只要原文**在讲这件事**（支持/部分支持/反证）就算指到了落点。
# `落点不对题` 不在里面——假落点不该拿页级定位的分。
# 分母仍按 `counts_in_k1` 走（61 条不变），所以这一条只降分子，不缩分母，
# 与 `docs/67 §5` 写死的口径一致。
LOCATING_GRADES = (GRADE_VERBATIM, GRADE_PARTIAL, GRADE_REVERSE, GRADE_ANCHORED)

# 八字/紫微的 `level` → 档位。**没有把 `level` 直接当档位用**：两套词表混用会让
# "档位"这个字段一半是证据强度、一半是依据类型，汇总时就无法比较。
_GRADE_BY_LEVEL = {
    LEVEL_MNEMONIC: GRADE_MNEMONIC,
    LEVEL_COMMON: GRADE_COMMON,
    LEVEL_DERIVED: GRADE_DERIVED,
}

# ── 读法落点的形态 ──────────────────────────────────────────────────────────

LOCATOR_PARAGRAPH = "段落"      # 原典索引里的键（八字/紫微）
LOCATOR_PAGE = "校对页"         # 维基文库 Page 命名空间的一页（塔罗）
LOCATOR_NONE = "无"
LOCATOR_KINDS = (LOCATOR_PARAGRAPH, LOCATOR_PAGE, LOCATOR_NONE)

# ── 指标与 D3 政策 ──────────────────────────────────────────────────────────

METRIC_K1 = "K1"
METRIC_K5 = "K5"
METRICS = (METRIC_K1, METRIC_K5)

# 板块 → (能不能进 K1, 能不能进 K5)。**这是唯一的真源**：
# `Entry` 的两个布尔字段由它派生，`K1_BOARDS` / `K5B_BOARDS` 也由它派生。
# D3：塔罗/卦不进 K1 与 K5（K5 的分母另设 K5b，见 `split_terms()`）。
STATS_POLICY: dict[str, tuple[bool, bool]] = {
    BOARD_BAZI: (True, True),
    BOARD_ZIWEI: (True, True),
    # 星盘（P5-81）：12 条都挂了 Tetrabiblos 的段落键，所以它**进** K1——
    # 不进就等于把"有坐标的条目"从书页级定位率里藏起来。K5（术语挂载率）
    # 的分子分母来自术语表，不由条目数决定，标 True 只是与"它属于本命盘体系"一致。
    BOARD_ASTRO: (True, True),
    BOARD_TAROT: (False, False),
    BOARD_GUA: (False, False),
}

K1_BOARDS = tuple(board for board in BOARDS if STATS_POLICY[board][0])
K5_BOARDS = tuple(board for board in BOARDS if STATS_POLICY[board][1])
# K5b 的板块**不是**另写一份名单，而是"不进 K5 的那些"——两边各写一份，迟早分叉。
K5B_BOARDS = tuple(board for board in BOARDS if not STATS_POLICY[board][1])

# D3 的字面约束：这两个板块**永远**不进 K1/K5。它与 `STATS_POLICY` 各写一遍是
# 刻意的冗余，因为真正要防的场景就是"有人把 STATS_POLICY 改成 (True, True) 让它悄悄混进去"：
# 单一真源防不住"改真源"。两处同时改就不再是疏忽，而是一次必须写进报告的决策变更
# （`tests/test_knowledge_provenance.py` 里有一条测试专门钉住这两处必须一致）。
DECISION_D3_EXCLUDED = (BOARD_TAROT, BOARD_GUA)

# ── K5b 的两条术语分母 ──────────────────────────────────────────────────────

TAROT_TERM_GROUP = "塔罗"     # `engine.reading.lexicon.GLOSSARY` 里的分组名
GUA_TERM_GROUP = "卦"         # 该分组目前**不存在**（卦还没进过术语表），预留给它

# 卦的结构词：取自 `engine.gua.record.GuaRecord._anchors()` 的键，并在
# `tests/test_knowledge_provenance.py` 里拿一份真起卦记录逐字核对。
# 为什么不是"从教科书抄一份卦术语表"：抄来的词库会让人以为我们已经用到它们，
# 而 K5b 的分母虚高与虚低都是骗（K5 的 docstring 已经为此写过一次）。
GUA_STRUCTURAL_TERMS = ("本卦", "互卦", "变卦", "动爻", "体", "用", "体用")

# 体用五关系：直接从 `engine.gua.meihua.RELATION_TONE` **派生**，不抄写。
# 这五档是卦板块目前唯一会外发到解读里的术语取值（`锚点.体用` 就是它的键），
# 抄一份到这里的下场是：`RELATION_TONE` 加了第六档，K5b 的分母还停在三档。
def _gua_reading_terms() -> tuple[str, ...]:
    from engine.gua import meihua
    return tuple(meihua.RELATION_TONE)


GUA_READING_TERMS = _gua_reading_terms()

GUA_TERMS = GUA_STRUCTURAL_TERMS + GUA_READING_TERMS

# 卦术语的**词形别名**：术语表（`lexicon.GLOSSARY`）里只能收两字以上的词形
# （单字「体」「用」在中文里到处都是，收了会把每一句都判成黑话），所以术语表里
# 它们记作「体卦」「用卦」。这两个词形**只用来把卦的黑话从 K5 分母里剔出去**，
# **不进 K5b 的分子分母**——K5b 量的是锚点键（体／用），别名不是第二个指标。
# 混在一起的后果很具体：K5b 会从 12/12 变成 14/14，分母悄悄换了却没人报。
GUA_GLOSSARY_ALIASES = ("体卦", "用卦")


class ProvenanceError(ValueError):
    """申报不自洽的出处。统计遇到它必须炸，不许算出一个"看起来还行"的数。"""


@dataclass(frozen=True)
class Entry:
    """一条条目的出处回答。**只读**：字段值都是现算的，没有一处手写标签。

    `counts_in_k1` / `counts_in_k5` 的默认值取 `False`（默认**不计**）：
    漏申报的条目不会悄悄混进分子，只会让 `validate()` 红一次——失败方向必须朝"少算"，
    而不是朝"多算一条看起来更好看"。
    """

    board: str
    kind: str
    entry_id: str
    layer: str
    grade: str
    status: str
    independent_sources: int
    locator: str = ""
    locator_kind: str = LOCATOR_NONE
    text_coordinate: bool = False
    counts_in_k1: bool = False
    counts_in_k5: bool = False
    why: str = ""

    @property
    def locates_page(self) -> bool:
        """是否给出**书页级段落定位**（K1 的判据就是这一个）。

        为什么不把 K1 的那条 `paragraph != text` 也塞进来：那一条属于"这个坐标是不是
        真落点"的判断，已经在适配器里做完了（`_rule_entries()` 里写着为什么），
        到这里只认坐标**类型**——多存一个布尔，就多一个能被改坏的地方。
        """
        return self.locator_kind == LOCATOR_PARAGRAPH and bool(self.locator.strip())

    @property
    def credits_k1(self) -> bool:
        """**这条能不能拿 K1 的分**：在分母里、有段落坐标、且档位在 `LOCATING_GRADES`。

        为什么与 `counts_in_k1` 分开：两者答的不是同一个问题。
        `counts_in_k1` 答"这个板块该不该进 K1"（政策层，D3 定的）；
        `credits_k1` 答"这一条算不算命中"（证据层：同向性判为 `落点不对题` 的段落
        虽然指得到，但不在讲这件事，算它就是给假落点记分）。
        合在一起会让**分母**随判定而漂移，那样"判之前 56/61"与"判之后 56/61"就不再可比——
        而我恰恰要让人看见判定让分子掉了多少。
        """
        return (self.counts_in_k1 and self.locates_page
                and self.grade in LOCATING_GRADES)

    def validate(self) -> list[str]:
        """返回违规原因，空列表＝这条出处的申报自洽。"""
        problems: list[str] = []
        if self.board not in BOARDS:
            # 板块写错时后面的政策查询都没有意义，直接返回，别产出一堆次生噪声
            return [f"未知的 board={self.board!r}：只允许 {BOARDS}"]
        if self.kind not in KINDS:
            problems.append(f"未知的 kind={self.kind!r}：只允许 {KINDS}")
        if not self.entry_id.strip():
            problems.append("entry_id 为空：没有 id 的条目无法回指到报告里的那句话")
        if self.layer not in LAYERS:
            problems.append(f"未知的 layer={self.layer!r}：只允许 {LAYERS}")
        if self.grade not in GRADES:
            problems.append(f"未知的 grade={self.grade!r}：只允许 {GRADES}")
        if self.status not in STATUSES:
            problems.append(f"未知的 status={self.status!r}：只允许 {STATUSES}")
        if self.locator_kind not in LOCATOR_KINDS:
            problems.append(f"未知的 locator_kind={self.locator_kind!r}：只允许 {LOCATOR_KINDS}")
        if self.independent_sources < 0:
            problems.append(f"independent_sources={self.independent_sources}：独立来源数不能为负")

        # 状态机的最小义务（`Citation.validate()` 的同一套规矩，这里只抄门槛不抄实现）
        if self.status in (STATUS_CORROBORATED, STATUS_VERIFIED) \
                and self.independent_sources < 2:
            problems.append(
                f"status={self.status} 却只有 {self.independent_sources} 个独立来源："
                "corroborated / verified 至少要两个独立来源互校，凑不出就只能停在 cited")

        # 档位与坐标的对应关系：声称原典给了这句读法，就得交出坐标
        if self.grade in (GRADE_VERBATIM, GRADE_PARTIAL):
            if self.layer != LAYER_L0:
                problems.append(f"grade={self.grade} 必须在 L0，现在是 {self.layer}")
            if self.locator_kind == LOCATOR_NONE or not self.locator.strip():
                problems.append(
                    f"grade={self.grade} 却没有读法落点："
                    "声称原文直说/部分支持，就必须能指到那一页或那一段")
            if self.independent_sources < 1:
                problems.append(f"grade={self.grade} 却没有独立来源：引文不可能来自零本书")
        if self.grade in (GRADE_REVERSE, GRADE_OFFTOPIC):
            # 这两个档位目前只由同向性判定产出（`docs/67`），而判定只跑在八字/紫微的
            # 原典索引键上——所以它们**必须**是段落键。放宽成"校对页也行"就等于允许
            # 给塔罗编一个同向性判定，而塔罗的判定是 `reference.provenance()` 在做的事。
            if self.layer != LAYER_L0:
                problems.append(f"grade={self.grade} 必须在 L0，现在是 {self.layer}")
            if self.locator_kind != LOCATOR_PARAGRAPH:
                problems.append(
                    f"grade={self.grade} 的落点必须是段落键（原典索引的键），"
                    f"现在是 {self.locator_kind}：反证/不对题都要指得出是哪一段")
            if self.independent_sources < 1:
                problems.append(f"grade={self.grade} 却没有独立来源：引文不可能来自零本书")
        if self.grade == GRADE_ANCHORED:
            if self.layer != LAYER_L0:
                problems.append(f"grade={self.grade} 必须在 L0，现在是 {self.layer}")
            if self.locator_kind != LOCATOR_PARAGRAPH:
                problems.append(
                    f"grade={self.grade} 的落点必须是段落键（原典索引的键），"
                    f"现在是 {self.locator_kind}：塔罗的校对页坐标不能冒充段落定位")
            if self.independent_sources < 1:
                problems.append(f"grade={self.grade} 却没有独立来源：落点必须挂在某个来源上")
        if self.grade in (GRADE_MNEMONIC, GRADE_COMMON) and self.layer == LAYER_L0:
            problems.append(
                f"grade={self.grade} 却挂在 L0：口诀/通行说法没有可重取的原典落点，"
                "挂 L0 就等于说它是原典原文")
        if self.grade == GRADE_DERIVED and self.layer != LAYER_L2:
            problems.append(f"grade={self.grade} 必须在 L2（自撰），现在是 {self.layer}")

        # 落点字段自身不能自相矛盾
        if self.locator_kind == LOCATOR_NONE and self.locator.strip():
            problems.append(f"locator_kind=无 却写了 locator={self.locator!r}：类型与坐标不一致")
        if self.locator_kind != LOCATOR_NONE and not self.locator.strip():
            problems.append(f"locator_kind={self.locator_kind} 却给了空 locator")

        # D3：可计入标志不得超出板块政策。**这条就是"用字段而不是约定"的落点**：
        # 谁把塔罗标成 counts_in_k1=True，这里当场红，而不是让 K1 多算一条。
        #
        # 注意是"不得超出"，不是"必须相等"：同向性判定为 `无对应` 的条目，
        # 段落虽然指得到、但那一段并不在讲这件事 —— 它的档位落成 `本工具推演`，
        # 而假落点不该拿 K1 的分（`docs/67 §5`）。于是 `counts_in_k1` 允许为假，
        # **但只允许在 grade=本工具推演 时为假**，其余为假一律红（防止有人靠改这个布尔
        # 悄悄把某条从分子里剔除来粉饰分母）。
        want_k1, want_k5 = STATS_POLICY[self.board]
        if self.counts_in_k1 != want_k1:
            problems.append(
                f"counts_in_k1={self.counts_in_k1} 与板块政策不符（{self.board} 应为 {want_k1}）："
                "塔罗/卦不进 K1（D3），标志只能由 STATS_POLICY 派生")
        if self.counts_in_k5 != want_k5:
            problems.append(
                f"counts_in_k5={self.counts_in_k5} 与板块政策不符（{self.board} 应为 {want_k5}）："
                "塔罗/卦不进 K5（D3），它们的术语在 K5b 里单独量")
        # D3 的字面约束再查一遍：即使有人把 `STATS_POLICY` 改宽，这一条也会拦住。
        if self.board in DECISION_D3_EXCLUDED and (self.counts_in_k1 or self.counts_in_k5):
            problems.append(
                f"{self.board} 被标成可计入 K1/K5：D3 拍板的是"
                "「塔罗与卦一律不计入」，要改它得先改这条注释与对应测试，不能只在政策表里改一个 True")
        return problems

    def to_dict(self) -> dict:
        """协议回答的**固定形状**。各板块共用它，测试逐字段比对。"""
        return {
            "board": self.board,
            "kind": self.kind,
            "entry_id": self.entry_id,
            "layer": self.layer,
            "grade": self.grade,
            "status": self.status,
            "independent_sources": self.independent_sources,
            "locator": self.locator,
            "locator_kind": self.locator_kind,
            "text_coordinate": self.text_coordinate,
            "counts_in_k1": self.counts_in_k1,
            "counts_in_k5": self.counts_in_k5,
            "why": self.why,
        }


# 协议回答的字段清单：测试断言四板块的 `to_dict()` 键集与它一字不差，
# 于是"给塔罗单独加一个字段"这种漂移当场红。
PROTOCOL_FIELDS = tuple(Entry.__dataclass_fields__)


def _entry(board: str, kind: str, entry_id: str, **rest) -> Entry:
    """唯一的构造口：可计入标志从 `STATS_POLICY` 派生，调用方没有机会传错。

    公开签名里**没有** `counts_in_k1` / `counts_in_k5`——不是"记得别传"，是"传不进来"。

    唯一的例外也是派生的：档位是 `本工具推演` 的条目不计入 K1。
    这一条不是给人留的后门——它对应一个具体事实：**同向性判定为 `无对应` 时档位就是
    `本工具推演`**（`docs/67 §5`），而"引的段落并不在讲这件事"不该拿页级定位的分。
    调用方仍然传不进来，因为它由 `grade` 推出，而 `grade` 由登记表推出。
    """
    in_k1, in_k5 = STATS_POLICY[board]
    return Entry(board=board, kind=kind, entry_id=entry_id,
                 counts_in_k1=in_k1, counts_in_k5=in_k5, **rest)


def counts_flag(entry: Entry, metric: str) -> bool:
    """这条条目能不能进 `metric`（K1/K5）的统计。唯一判据是字段，不是调用方。"""
    if metric == METRIC_K1:
        return entry.counts_in_k1
    if metric == METRIC_K5:
        return entry.counts_in_k5
    raise ProvenanceError(f"未知指标 {metric!r}：只允许 {METRICS}")


def direction_grade(rule_id: str) -> str | None:
    """同向性判定 → 档位（没判过返回 None）。

    函数级导入而不是模块级：`engine.knowledge.direction` 会读典籍索引（`canon`），
    而索引读取依赖包初始化完成——模块级导入会把"包还没装好就先去读盘"这一步带进来，
    P5-12 那次 import 死锁就是这么来的。
    """
    from engine.knowledge import direction

    return direction.grade_for(rule_id)


# ── 适配器：八字 / 紫微 ─────────────────────────────────────────────────────

def _rule_entries(board: str) -> tuple[Entry, ...]:
    """八字 / 紫微 / 星盘：直接读既有 `Citation`，不重新判断任何一条依据。

    落点判据与 K1 一字不差（`paragraph` 非空**且不等于**引文本身）：
    口诀档把韵文当段落定位，那只说明"这段文本在我们手上"，不说明"能指到某书某段"。
    两处各写一份判据迟早分叉，所以这里与 `_tools/knowledge_metrics.py` 的 K1 共用同一个条件
    （`tests/test_knowledge_provenance.py` 对着 K1 的实际输出核对）。

    `board` 必须传进来、不许在函数里遍历两个板块：适配器按板块缓存，
    一个函数返回两个板块的条目会让缓存把同一批条目算两遍（K1 分母直接翻倍）。
    """
    out: list[Entry] = []
    for rule in rules_for(board):
        citation = rule.citation
        canonical = [source for source in citation.sources if source.is_canonical]
        # 档位优先取同向性登记表（`engine.knowledge.direction`）：
        # 判 `支持`→原典直引、`弱支持`→原典部分支持、`反向`→反证入仓、`无对应`→本工具推演。
        # **没判过的条目退回 `原典有落点`**——那正是它现在的真实处境："有落点，但没判同向"，
        # 不许它冒充"直引"。这条 fallback 就是 P5-5 当初不给八字/紫微「原典直引」的理由，
        # 现在有了判定就直接用判定。
        verdict_grade = direction_grade(rule.id)
        grade = verdict_grade or (GRADE_ANCHORED if canonical else _GRADE_BY_LEVEL.get(
            citation.level, GRADE_DERIVED))
        paragraph = citation.paragraph.strip()
        located = bool(paragraph) and paragraph != citation.text.strip()
        independent = {source.book.strip() for source in citation.sources
                       if source.independent and source.book.strip()}
        out.append(_entry(
            board, KIND_RULE, rule.id,
            layer=LAYER_L0 if canonical else LAYER_L2,
            grade=grade,
            status=citation.status,
            independent_sources=len(independent),
            locator=paragraph if located else "",
            locator_kind=LOCATOR_PARAGRAPH if located else LOCATOR_NONE,
            # 文本层坐标：有来源申报了 url+revision（`Source.is_canonical`），
            # 与"读法落点"是两件事，分开记。
            text_coordinate=bool(canonical),
            why=(f"{len(citation.sources)} 个来源、{len(canonical)} 个申报了原典落点；"
                 f"level={citation.level}、status={citation.status}"),
        ))
    return tuple(out)


# ── 适配器：塔罗 ────────────────────────────────────────────────────────────

def _tarot_entries(board: str) -> tuple[Entry, ...]:
    """塔罗：读 `reference.provenance()` 的三档，**不**造 `Citation`。

    三档到协议字段的映射（判据全在 `reference.py`，这里只翻译，不重判）：

    - `原典直引` / `原典部分支持` → L0、`cited`、1 个独立来源（PKT）；
    - `本工具推演` → L2、`draft`、0 个独立来源。**为什么不是 cited**：这一档里
      有引文是真的、但引文是反证或"说了另一回事"的，也有关键词一个都指不到的；
      引文再真，只要它不支持这句读法，就不能算"这句读法有出处"。
      （具体张数以 `reference.provenance_counts()` 为准，别在这里抄死——P5-71 之前
      这里写着"31 张里 12 张…19 张"，一次重判就对不上了。）

    落点类型固定是**校对页**（`Page:…/191`），不是段落——所以 `locates_page` 恒为 False，
    K1 里永远看不到塔罗（这不是遗漏，是 D3 + 坐标形态共同决定的）。
    """
    from engine.tarot import reference
    from engine.tarot.meanings import MEANINGS, coordinates

    coords = coordinates()
    out: list[Entry] = []
    for card in MEANINGS:
        verdict = reference.provenance(card)
        grade = verdict["provenance"]
        quoted = reference.quote_coordinate(card)
        page = quoted["page"].strip()
        supported = grade in CANON_GRADES
        out.append(_entry(
            board, KIND_CARD, f"tarot.{card}",
            layer=LAYER_L0 if supported else LAYER_L2,
            grade=grade,
            status=STATUS_CITED if supported else STATUS_DRAFT,
            independent_sources=1 if supported else 0,
            locator=page,
            locator_kind=LOCATOR_PAGE if page else LOCATOR_NONE,
            text_coordinate=bool((coords["card_pages"].get(card) or {}).get("page")),
            why=f"{verdict['why']}；校对状态 {reference.alignment(card)['status']}",
        ))
    return tuple(out)


# ── 适配器：卦 ──────────────────────────────────────────────────────────────

def _gua_entries(board: str) -> tuple[Entry, ...]:
    """卦：如实返回「有 url/revision、无读法落点」。

    两类条目，因为卦板块本来就有两种东西：

    - 64 卦（`KIND_HEXAGRAM`）：卦辞/爻辞逐卦入仓，`source_url + revision +
      retrieved_at` 都在 `engine/gua/data/yijing.json` 里——**文本层坐标齐**；
      但本盘的读法（体用生克的白话）没有任何原典落点；
    - 5 条体用关系（`KIND_READING`）：`engine/gua/meihua.RELATION_TONE` 里的解释文字，
      就是 `engine/gua/` 下全部的"解释"，一条来源都没挂。

    两者都落 `draft`：状态机里 draft 的含义正是"只写了说法，出处还没落地"。
    `《梅花易數》` 卷二〈占卜總決〉〈體用總訣〉的索引键与整卷快照**已经在仓**
    （`engine/knowledge/data/canon/meihua-yishu.json`），但读法没接上去——
    这是缺口，不是"没底本"。所以 `text_coordinate=True` 与 `locator_kind=无` 同时成立，
    两个字段一起说出来的才是实话。
    """
    from engine.gua import meihua, texts

    out: list[Entry] = []
    for name in texts.hexagram_names():
        item = texts.entry(name) or {}
        out.append(_entry(
            board, KIND_HEXAGRAM, f"gua.{name}",
            layer=LAYER_L2,
            grade=GRADE_DERIVED,
            status=STATUS_DRAFT,
            independent_sources=0,
            text_coordinate=bool(str(item.get("source_url") or "").strip()
                                 and str(item.get("revision") or "").strip()),
            why="卦辞/爻辞有可重取的页面坐标，但读法层没有原典落点",
        ))
    for kind in GUA_READING_TERMS:
        out.append(_entry(
            board, KIND_READING, f"gua.体用.{kind}",
            layer=LAYER_L2,
            grade=GRADE_DERIVED,
            status=STATUS_DRAFT,
            independent_sources=0,
            # 底本在仓（梅花易數 卷二），读法没接线：坐标在、落点无。
            text_coordinate=True,
            why="体用关系的解释文字是本盘自撰；《梅花易數》卷二有对应段落，但尚未挂上去",
        ))
    return tuple(out)


_ADAPTERS = {
    BOARD_BAZI: _rule_entries,
    BOARD_ZIWEI: _rule_entries,
    BOARD_ASTRO: _rule_entries,
    BOARD_TAROT: _tarot_entries,
    BOARD_GUA: _gua_entries,
}

_CACHE: dict[str, tuple[Entry, ...]] = {}


def entries(board: str | None = None) -> tuple[Entry, ...]:
    """取条目。`board=None` 时返回五板块全量。

    结果按板块缓存：塔罗 78 张的 `provenance()` 每张都要读引文账，重复算会让
    `--verbose` 下的指标脚本慢一倍；而条目本身是**数据驱动的**（改数据才变），
    所以缓存不会把"今天的状态"钉死——`Entry` 是冻结的，改数据要重新导入模块。
    """
    if board is None:
        out: list[Entry] = []
        for name in BOARDS:
            out.extend(entries(name))
        return tuple(out)
    if board not in BOARDS:
        raise ProvenanceError(f"未知板块 {board!r}：只允许 {BOARDS}")
    if board not in _CACHE:
        _CACHE[board] = _ADAPTERS[board](board)
    return _CACHE[board]


def counted(items, metric: str = METRIC_K1) -> tuple[Entry, ...]:
    """按 `counts_in_k1` / `counts_in_k5` 过滤，并在过滤前逐条校验。

    **校验必须发生在过滤之前**：先过滤再校验的话，一条被改坏的塔罗条目会被
    "过滤掉"从而永远看不到——那正是"静默半算"，比算错更难发现。
    """
    if metric not in METRICS:
        raise ProvenanceError(f"未知指标 {metric!r}：只允许 {METRICS}")
    out: list[Entry] = []
    for entry in items:
        problems = entry.validate()
        if problems:
            raise ProvenanceError(
                f"{BOARD_NAMES.get(entry.board, entry.board)}/{entry.entry_id} 的出处申报不自洽："
                + "；".join(problems))
        if counts_flag(entry, metric):
            out.append(entry)
    return tuple(out)


def summary(items=None) -> dict:
    """每板块的账面：条目数、层/档/状态分布、读法落点数、文本坐标数、能否进 K1/K5。

    "卦有多少条有读法落点"这类问题只能靠这里的 `locator_kinds` 回答——
    卦的 64 卦全都有 url+revision，若只看 `text_coordinate` 会得出 100% 的假象。
    """
    if items is None:
        items = entries()
    out: dict[str, dict] = {}
    for board in BOARDS:
        rows = [entry for entry in items if entry.board == board]
        in_k1, in_k5 = STATS_POLICY[board]
        out[board] = {
            "name": BOARD_NAMES[board],
            "entries": len(rows),
            "by_kind": _tally(entry.kind for entry in rows),
            "by_layer": {layer: _tally(entry.layer for entry in rows).get(layer, 0)
                         for layer in LAYERS},
            "by_grade": {grade: _tally(entry.grade for entry in rows).get(grade, 0)
                         for grade in GRADES},
            "by_status": {status: _tally(entry.status for entry in rows).get(status, 0)
                          for status in STATUSES},
            "locator_kinds": {kind: _tally(entry.locator_kind for entry in rows).get(kind, 0)
                              for kind in LOCATOR_KINDS},
            "reading_locators": sum(1 for entry in rows if entry.locator_kind != LOCATOR_NONE),
            "page_locators": sum(1 for entry in rows if entry.locates_page),
            "text_coordinates": sum(1 for entry in rows if entry.text_coordinate),
            "independent_sources_2plus": sum(1 for entry in rows
                                             if entry.independent_sources >= 2),
            "counts_in_k1": in_k1,
            "counts_in_k5": in_k5,
        }
    return out


def _tally(values) -> dict:
    out: dict = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return out


# ── K5b：塔罗与卦的术语，两条分开的分母 ────────────────────────────────────

def board_terms(board: str, glossary: dict | None = None) -> tuple[str, ...]:
    """某板块的术语清单（K5b 的分母）。

    - 塔罗：`lexicon.GLOSSARY` 里 `group="塔罗"` 的词——那是塔罗板块真正会外发、
      且被要求翻成白话的黑话；
    - 卦：`GUA_STRUCTURAL_TERMS + GUA_READING_TERMS`（锚点键 + 体用五关系）。
      术语表里没有卦这一组，因为卦板块从没进过术语表——这正是 K5b 要量的缺口。

    `glossary` 只给 `split_terms()` 用：**分母必须跟着同一张表走**。
    两份报表若一份用真表、一份用调用方传进来的表，"K5 剔了哪些词"与
    "K5b 数了哪些词"就会各说各话——那正是"两条分母不相交"这条承诺烂掉的样子。
    """
    if board == BOARD_TAROT:
        table = _glossary() if glossary is None else glossary
        return tuple(sorted(term for term, item in table.items()
                            if item.get("group") == TAROT_TERM_GROUP))
    if board == BOARD_GUA:
        return GUA_TERMS
    raise ProvenanceError(
        f"{BOARD_NAMES.get(board, board)} 不走 K5b：它的术语本来就在 K5 的分母里"
        f"（K5b 只收不进 K5 的两个板块：{K5B_BOARDS}）")


def _glossary() -> dict:
    """报告口径术语表。导入失败就抛错——静默按 0 词会让 K5b 看起来"全空"。"""
    from engine.reading.lexicon import GLOSSARY
    return GLOSSARY


def split_terms(glossary: dict) -> tuple[dict, dict[str, tuple[str, ...]]]:
    """把报告口径术语表切成 K5 与 K5b 两条分母（D3：塔罗/卦术语不并入 K5）。

    返回 `({K5 分母}, {板块: K5b 分母})`。为什么要在这里切、而不是让指标脚本自己挑：
    分母口径只该有一处定义，否则"K5 含不含塔罗词"会在两个文件里各有一个答案。

    切法只认两件事：术语的分组（`group="塔罗"` / `"卦"`）、以及 `GUA_TERMS` 里点名的词。
    两处都空的时候（现状），K5 分母不变——**它不该因为 K5b 上线而缩水**；
    但只要某个塔罗/卦术语真的进了术语表，它就**一定**从 K5 里移出去，不会两边都算。
    """
    k5b: dict[str, tuple[str, ...]] = {board: board_terms(board, glossary)
                                       for board in K5B_BOARDS}
    excluded = set()
    for board, names in k5b.items():
        if board == BOARD_TAROT:
            excluded.update(names)
        else:
            # 卦术语只有真正进了术语表的那些才需要"减掉"，没进的本来就不在分母里
            excluded.update(name for name in names if name in glossary)
            # 词形别名同样是卦的黑话（体卦/用卦），不进 K5 的分母；
            # 但它们不是 K5b 的计量对象，所以只从分母里剔，不往分子里加。
            excluded.update(alias for alias in GUA_GLOSSARY_ALIASES
                            if alias in glossary)
    return {term: item for term, item in glossary.items() if term not in excluded}, k5b
