"""知识库的语料层：把"出处"写成可核的形状，并说清每本书到底在不在手上。

**这一层只做一件事：不许把手上没有的东西写成有。** 本轮的真实状态（不美化）：

- 《紫微斗数全书》《子平通行读法》：只有书名，以及"这是通行本、我们没校勘过"这个印象。
  没有影印本、没有校勘本、没有页码，甚至没有 PDF，所以 `retrieved=False`、`paragraph=""`。
  于是挂这两本书的条目**最多只能到 `cited` 档**。报「这一系里通常这么讲」是诚实的，
  报「某书某卷这么写」就是编造（`engine/reading/verify.check_citation_locality` 会拦）。
- 神煞口诀（天乙贵人、羊刃、驿马、华盖、孤辰、魁罡、桃花、天德）：本盘的神煞表就是由这些
  韵文推出来的（`engine/bazi/shensha.py`），文本在仓库里、可复现，所以 `retrieved=True`。
  但要注意这只说明"这句话我们有"，**不说明它出自哪本影印本**——所以它单独也只能到 `cited`。
- 本工具推演：出处就是我们自己的结构推论，文本在本仓库（`retrieved=True`）。
  它天然不可能成为"独立源"，所以挂它的条目永远升不到 `corroborated` 以上。

## 为什么是 `.py` 而不是 docs/56 设想的"每本书一个 JSON（含 sha256）"

因为 sha256 只能算在**真实拿到的文本**上。手上没有校勘本时，JSON 里放空 hash 会被下一个人
读成"有副本"，放一个自己拼的 hash 就是造假。等真取到文本再迁成 JSON，那时 sha256 才有意义。
同理，`url` 一律留空：填一个搜不到结果的链接比空着更糟。

**P4-1 之后这条改了一半**：原典层（L0）来了，它的 url 不是"搜得到"的猜测，
而是**抓取当时记下来的页面 + revision id**，所以 `canonical()` 造的来源必须带 url。
区别在于证据强度：留空的是"我知道有这本书"，带 url+revision 的是"我取过这一版"。
两者仍不许混用——`Source.validate()` 拦"只填 url 不填 revision"这种半张证据。

## 三个样板与实际用法

`ZIWEI_QUANSHU` / `ZIPING_TONGXING` / `SHENSHA_KOUJUE` 是本轮的三类样板（外加
`SELF_DERIVATION` 这一类"出处就是自己"）。神煞口诀的韵文每颗不同，所以条目侧走
`mnemonic_source(韵文)` 逐条实例化；`SHENSHA_KOUJUE` 里的 `paragraph` 是节引
（带省略号），只作样板，`tests/test_knowledge_sources.py` 会核对它与工厂产物同形。
"""

from __future__ import annotations

from engine.knowledge.schema import (COLLATION_ELECTRONIC, COLLATION_PRINT,
                                     COLLATION_UNCHECKED, COLLATIONS, Citation,
                                     LEVEL_COMMON, LEVEL_DERIVED, LEVEL_MNEMONIC,
                                     QUOTE_LIMIT as _QUOTE_LIMIT, STATUS_CITED,
                                     STATUS_VERIFIED, Source)

# ── 样板一：只有书名，没有校勘本 ────────────────────────────────────────────
ZIWEI_QUANSHU = Source(
    book="紫微斗数全书",
    edition="通行本，未校勘",
    retrieved=False,
)

# ── 样板二：同上，八字侧的读法来源 ──────────────────────────────────────────
ZIPING_TONGXING = Source(
    book="子平通行读法",
    edition="通行本，未校勘",
    retrieved=False,
)

# ── 样板三：口诀，表由它推出（文本在仓库里，但没有影印本可校） ──────────────
SHENSHA_KOUJUE = Source(
    book="神煞通行口诀",
    edition="通行口诀，本盘神煞表即由此推出",
    paragraph="甲戊庚牛羊…",
    retrieved=True,
)

# ── 样板四：出处就是我们自己。它诚实，但永远不是"独立源" ────────────────────
SELF_DERIVATION = Source(
    book="本工具结构推演",
    edition="本仓库的结构推论，非典籍原文",
    retrieved=True,
)

# 语料层的全部样板。测试逐条 validate，新增样板必须能被同一条规矩审。
SOURCES = (ZIWEI_QUANSHU, ZIPING_TONGXING, SHENSHA_KOUJUE, SELF_DERIVATION)


def mnemonic_source(paragraph: str) -> Source:
    """按韵文实例化一条口诀来源。

    为什么不是让所有神煞共用一个 Source：`paragraph` 是段落/条目定位，
    八颗神煞的韵文各不相同，共用同一个 paragraph 就等于给其中七颗安错了落点。
    """
    return Source(book=SHENSHA_KOUJUE.book, edition=SHENSHA_KOUJUE.edition,
                  paragraph=paragraph, retrieved=SHENSHA_KOUJUE.retrieved)


def cite(text: str, level: str, source: Source, status: str = STATUS_CITED) -> Citation:
    """从语料层构造一条依据。

    `book` / `paragraph` **一律从主源派生**，调用方不许另填：
    两个地方各写一份书名，迟早会出现"依据栏说 A 书、来源链说 B 书"的分裂。
    """
    return cite_many(text, level, source, status=status)


def cite_many(text: str, level: str, *sources_: Source,
              status: str = STATUS_CITED) -> Citation:
    """多来源版 `cite()`：`book` / `paragraph` 仍从**主源**派生。

    状态由调用方申报、`Citation.validate()` 负责核对门槛——这里不替它猜。
    猜的坏处很具体：一旦这里"自动升档"，validate 就从守门人变成盖章机。
    """
    if not sources_:
        raise ValueError("至少要给一个来源：没有来源的依据应当写成 draft，不是 cited")
    primary = sources_[0]
    # `verified` 是 `status` 的兼容快捷键（schema.py 里写着），所以这里从 status 派生，
    # 调用方不许再单独填——两处各填一次，迟早出现"标志说核过、状态说没核过"。
    return Citation(level=level, text=text, book=primary.label,
                    verified=(status == STATUS_VERIFIED),
                    sources=tuple(sources_), status=status, paragraph=primary.paragraph)


def common(text: str, source: Source = ZIPING_TONGXING) -> Citation:
    """通行说法档的简写（八字侧默认子平，紫微侧显式传紫微那本）。"""
    return cite(text, LEVEL_COMMON, source)


def mnemonic(text: str) -> Citation:
    """口诀档：`text` 同时是韵文本身，所以段落定位就是它。"""
    return cite(text, LEVEL_MNEMONIC, mnemonic_source(text))


def derived(text: str) -> Citation:
    """本工具推演档：出处是本仓库的结构推论。"""
    return cite(text, LEVEL_DERIVED, SELF_DERIVATION)


# ── 原典来源（P4-1）：申报"某书某卷某段"，四件套必须齐 ──────────────────────

# 校勘深度决定 edition 怎么写。这段话会原样出现在报告与 `/knowledge` 上，
# 所以"未与影印本对校"必须自己说出来，而不是等人去问。
EDITION_BY_COLLATION = {
    COLLATION_PRINT: "影印本，已与扫描件对校",
    COLLATION_ELECTRONIC: "维基文库电子本，未与影印本对校",
    COLLATION_UNCHECKED: "未见底本，未校勘",
}

# 单条引文上限（docs/62 §6-1 决策 2）：整卷快照进仓，条目里只放自己那一条短引文。
# 真值定义在 schema.QUOTE_LIMIT，这里只做转出口——两处各写一个数字，迟早一边改另一边不动。
QUOTE_LIMIT = _QUOTE_LIMIT


def canonical(book: str, juan: str, quote: str, url: str, revision: str | int,
              retrieved_at: str, *, collation: str = COLLATION_ELECTRONIC,
              lineage: str = "", edition: str = "") -> Source:
    """构造一条**原典**来源：能凭 url + revision 重取，靠 paragraph 指到具体卷段。

    - `juan` 是"卷次＋段"的定位键（如 `卷一·論太極星`），它会成为 `Source.paragraph`。
      docs/62 §8 第 6 条要求条目里的段落必须能在 `data/canon/<书>.json` 里找到同名键，
      所以定位键不许自由发挥：索引里有什么键，这里才能写什么。
    - `quote` 是**这本书里那句话的原文**，逐字照录。它进 `Source.quote`，
      并在测试里被三方核对（键在索引里 / sha256 对得上 / 能在整卷快照里 `in` 到）。
      超长与空串当场报错：决策 2 明确否决"把整卷塞进条目"。
    - `revision` 用字符串接整数：维基类站点给 id，影印本给的是"某年某社影印本"，
      两种都得装得下。
    """
    if collation not in COLLATIONS:
        raise ValueError(f"collation={collation!r} 不属于 {COLLATIONS}")
    if not quote.strip():
        raise ValueError("quote 为空：原典来源必须同时给出这本书里的原文引文")
    if len(quote.strip()) > QUOTE_LIMIT:
        raise ValueError(
            f"引文 {len(quote.strip())} 字超过 {QUOTE_LIMIT} 字上限：整卷快照另存快照目录，"
            "条目里只放自己那一条短引文")
    if not str(revision).strip():
        raise ValueError("revision 为空：没有 revision 就没有可重取的坐标")
    return Source(
        book=book,
        edition=edition or EDITION_BY_COLLATION[collation],
        paragraph=juan,
        url=url,
        retrieved=True,
        revision=str(revision),
        retrieved_at=retrieved_at,
        collation=collation,
        lineage=lineage,
        quote=quote,
    )
