"""知识库的语料层：把"出处"写成可核的形状，并说清每本书到底在不在手上。

**这一层只做一件事：不许把手上没有的东西写成有。** 本轮的真实状态（不美化）：

- 《紫微斗數全書》《子平通行读法》：只有书名，以及"这是通行本、我们没校勘过"这个印象。
  没有影印本、没有校勘本、没有页码，甚至没有 PDF，所以 `retrieved=False`、`paragraph=""`。
  于是挂这两本书的条目**最多只能到 `cited` 档**。报「这一系里通常这么讲」是诚实的，
  报「某书某卷这么写」就是编造（`engine/reading/verify.check_citation_locality` 会拦）。
  注意：P4-2 之后《紫微斗數全書》**已经有**原典层（`data/canon/ziwei-quanshu.json`），
  挂上卷次定位的条目走 `canonical()` / `from_index()`，与本样板（只有书名、无落点）是两回事。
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

第五类样板 `ZIWEI_TONGXING` 是**标注式收录**（D2）：原书确实没有论断段的星，
出处只能写泛称，且它永远不能充当独立来源。这一类由工厂 `attributed_common()` 造，
判据落在 `Source.attributed_common` 字段上（详见 `schema.py` 的"标注式收录"一节）。
"""

from __future__ import annotations

from engine.knowledge.schema import (COLLATION_ELECTRONIC, COLLATION_PRINT,
                                     COLLATION_UNCHECKED, COLLATIONS, Citation,
                                     LEVEL_COMMON, LEVEL_DERIVED, LEVEL_MNEMONIC,
                                     QUOTE_LIMIT as _QUOTE_LIMIT, STATUS_CITED,
                                     STATUS_VERIFIED, Source)

# ── 样板一：只有书名，没有校勘本 ────────────────────────────────────────────
# 书名用**繁体原题**《紫微斗數全書》，与 `canon.SLUG_BY_BOOK` 登记的键一字不差。
# 为什么不能写简体：P4-2 把 24 条挂到原典层时用的书名字符串来自维基文库的页面标题（繁体），
# 若这里保留简体"紫微斗数全书"，同一本书就会以两个字符串存在——
# 而 `Citation.validate()` 判"两两不同书"靠的正是字符串比较，
# 于是同一本书的两种写法能凑成"两个独立来源"。这不是命名洁癖，是防自证。
ZIWEI_QUANSHU = Source(
    book="紫微斗數全書",
    edition="通行本，未校勘",
    retrieved=False,
)

# ── 样板二：同上，八字侧的读法来源 ──────────────────────────────────────────
ZIPING_TONGXING = Source(
    book="子平通行读法",
    edition="通行本，未校勘",
    retrieved=False,
    # `independent=False` 是 P5-8 之后补的，原来默认 True。理由：书名是**泛称**
    # （"子平通行读法"指不出任何一本著作），而 K2「独立来源分布」问的是
    # "这条断语有几本**独立著作**撑腰"——泛称既指不出著作，就不该记成"1 部"。
    # 副作用是挂它的条目（当前只有 `bz.sanhe.huo`）从「1 部」落到「0 部」，
    # 而那是实话：这条断语一本可指的著作都没有。
    # 与 `ZIWEI_TONGXING`（紫微通行说法）是同一类东西；那边由 `attributed_common()`
    # 工厂 + `attributed_common=True` 字段把话说死，这边只改 `independent`，
    # 因为 `bz.sanhe.huo` 的 level 与字段还不满足标注式的全部判据（见 schema.py）。
    independent=False,
)

# ── 样板三：口诀，表由它推出（文本在仓库里，但没有影印本可校） ──────────────
SHENSHA_KOUJUE = Source(
    book="神煞通行口诀",
    edition="通行口诀，本盘神煞表即由此推出",
    paragraph="甲戊庚牛羊…",
    retrieved=True,
    independent=False,
)

# ── 样板四：出处就是我们自己。它诚实，但永远不是"独立源" ────────────────────
SELF_DERIVATION = Source(
    book="本工具结构推演",
    edition="本仓库的结构推论，非典籍原文",
    retrieved=True,
    independent=False,
)

# ── 样板五：紫微侧「原书没有这段论断」的星 ──────────────────────────────────
# 孤辰 / 紅鸞 / 空亡 这三条以前把出处写成《紫微斗數全書》，且 `independent=True`。
# 查证结果（P4 回填轮，两层都查了）：
#   ① 維基文庫《紫微斗數全書》卷一/二/三 电子本：孤辰 0 次、紅鸞 0 次（只有同形词）；
#      空亡有 38 处但全是安星与赋句，没有论断段；天刑有专段但通篇是孤刑凶断。
#   ② Internet Archive《新鋟希夷陳先生紫微斗數全書》七卷明刊本（公有领域）影印：
#      n12–n61 逐页查看，卷一的「諸星問答論」止于天哭天虛，其间**没有**「問孤辰」
#      「問紅鸞」「問空亡」三段；天刑有独立问答段（n36 右）。
# 结论：这三颗星的"论述"在原书里不存在，我们引的其实是**通行读法**。
# 所以书名如实写成"紫微斗數系通行说法"，并标 `independent=False`——
# 它不能充当第二个独立来源，也不该被 K2 数成"1 部独立来源"。
#
# **D2（标注式收录）把这件事从注释升级成字段**：`attributed_common=True`。
# 以前"永远不能升档"只写在注释里，而注释判不了档；现在 `Source.validate()` 与
# `Citation.validate()` 会拦住六条升档路径（独立源、具体书名、坐标、段落、引文、
# retrieved、lineage），见 `schema.py` 模块 docstring 的"标注式收录"一节。
ZIWEI_TONGXING = Source(
    book="紫微斗數系通行说法",
    edition="通行读法；《紫微斗數全書》未见这些星的独立论断段",
    retrieved=False,
    independent=False,
    attributed_common=True,
)

# 语料层的全部样板。测试逐条 validate，新增样板必须能被同一条规矩审。
SOURCES = (ZIWEI_QUANSHU, ZIPING_TONGXING, SHENSHA_KOUJUE, SELF_DERIVATION,
           ZIWEI_TONGXING)

# 泛称来源的登记表：只有登记在这里的 `book` 才配 `attributed_common=True`。
# 为什么还要一张表：`ATTRIBUTION_MARKERS`（schema 侧）只挡"没写通行说法"的冒充，
# 挡不住"紫微斗數系通行说法（據紫微斗數全書）"这种**把具体书名塞进泛称**的写法。
# 白名单放在这一层（而非 schema）是因为它要数 SOURCES，而 schema 不该反过来依赖语料层。
ATTRIBUTED_BOOKS = tuple(source.book for source in SOURCES if source.attributed_common)


def mnemonic_source(paragraph: str) -> Source:
    """按韵文实例化一条口诀来源。

    为什么不是让所有神煞共用一个 Source：`paragraph` 是段落/条目定位，
    八颗神煞的韵文各不相同，共用同一个 paragraph 就等于给其中七颗安错了落点。

    `independent=False`：这是我们自己收的韵文集，没有著作归属。
    它可以留在来源链里说明"这条规则的口诀是哪句"，但**不能**充当"第二个独立来源"。
    """
    return Source(book=SHENSHA_KOUJUE.book, edition=SHENSHA_KOUJUE.edition,
                  paragraph=paragraph, retrieved=SHENSHA_KOUJUE.retrieved,
                  independent=False)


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


def cite_same_book(text: str, level: str, *sources_: Source,
                   status: str = STATUS_CITED) -> Citation:
    """同书多段合引：一本书里的两处原文各说一半时用它。

    为什么需要这个入口：`cite_many()` 能装任意多来源，但"两个来源属于同一本书"这件事
    没有在类型上表达出来，而它恰恰有一条**很容易被误解**的性质——
    同书两段**不算两个独立来源**（`Citation.validate()` 里 corroborated/verified
    要求两本不同书，同祖本互校等于自证）。开一个名字里带 `same_book` 的工厂，
    是要让"我知道这不是两个独立来源"写在调用处，而不是靠读者自己推断。

    代价是多一段原文要核：两段的 url/revision/quote 都会在报告里出现，
    任一段改字都会让 `verify_canon_index` 抓出来。
    """
    if len({(source.book, source.paragraph) for source in sources_}) < len(sources_):
        raise ValueError(
            "同书多段合引必须段落各不相同：同一段给两次不构成两处落点")
    if len({source.book for source in sources_}) > 1:
        raise ValueError(
            "同书多段合引不该混进另一本书：跨书合引用 cite_many()/cite_two_books()，"
            "两者对档位的含义不同（跨书才可能 corroborated）")
    return cite_many(text, level, *sources_, status=status)


def common(text: str, source: Source = ZIPING_TONGXING) -> Citation:
    """通行说法档的简写（八字侧默认子平，紫微侧显式传紫微那本）。

    它声明的是「这一系通常这么讲」：`book` 仍是可回指的对象（哪怕只是一本待核书）。
    **若原书根本没有这条论断**（书名只能写泛称、且永不算独立来源），别用这个函数，
    走 `attributed_common()`：两者档位相同（都是「通行说法」），但声明的东西不同，
    判据也不同（后者带 `attributed_common=True`，由 `Source.validate()` 逐条拦升档）。
    """
    return cite(text, LEVEL_COMMON, source)


def attributed_common(text: str, source: Source = ZIWEI_TONGXING) -> Citation:
    """**标注式收录**（D2）：原书确实没有论断段的星，出处写泛称、并标明它不是独立来源。

    与另外两条路径的区别（**声明的内容不同，不是强弱不同**）：

    - `canonical()` / `from_index()`：声明「我取过这一版，能凭 url+revision 重取到这段原文」，
      `independent=True`，**必须**给段落定位。适用于原文确实说了这句话的地方。
    - `common()`：声明「这一系通常这么讲，我手上只有书名」。
    - 本函数：声明「**原书未收**这条论断（该卷只有安星法，无入命入限吉凶诀），
      我引用的是通行读法，所以书名只能写泛称」。

    为什么它永远升不了档：`source.attributed_common=True` 会触发
    `Source.validate()` 的六条判据（`independent` 必须 False、`book` 必须含泛称标记、
    不许有坐标/段落/引文、`retrieved` 必须 False、不许写 lineage）与
    `Citation.validate()` 的三条（只能是「通行说法」档、不许 corroborated/verified、
    必须独占来源链）。也就是说"拿一条标注式来源当第二个源"这条路在 `validate()` 就断了，
    而不是靠谁记得别这么干。

    为什么 `book` 必须泛称：书名是读者唯一能顺着查的东西。写《紫微斗數全書》就是替
    那本书认领一句它没说过的话——P4 之前这三条正是这么挂的，回填轮才查明原书没有。
    所以这里**不接受书名参数**：调用方连"填一个具体书名"的机会都没有；传别的来源也会
    当场炸（见下面的检查），免得有人拿它包一条真书来源来假装"标注式"。

    `text` 只写说法本身（`Citation.text`），**不要**在这里写原书引文——泛称没有原文可引，
    这是"原书未收"这一事实的自然结果，不是疏忽。
    """
    if not source.attributed_common:
        raise ValueError(
            f"来源 {source.book!r} 不是标注式收录（attributed_common=False）："
            "这个工厂只给「原书未收这条论断」的泛称来源用；原书真有这段就走 "
            "canonical()/from_index()，只有书名就写 common()")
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


def from_index(book: str, key: str) -> Source:
    """从原典索引里取一条来源：`<book>` 的 `<key>` 段。

    坐标（url / revision / retrieved_at / edition / collation / lineage / 原文引文）
    **只存在索引文件里**，条目这边不另抄一份——抄一份的下场是索引更新了、条目没跟上，
    于是"引文"与"底本"各说各话，而测试只会证明索引自己自洽。

    索引文件不存在或没有这个键就直接抛错：宁可导入时炸，也不要安静地退化成
    "这本书我们只有书名"——那正好是 P4 要消灭的状态。
    """
    from engine.knowledge import canon          # 延迟导入：canon 是数据层，避免顶层耦合

    index = canon.load_index(book)
    if index is None:
        raise RuntimeError(
            f"原典索引缺失：{canon.index_path(book)}。"
            "规则里引用了这本书的段落，就必须把索引与快照一起入仓（docs/62 §7）")
    entry = index["entries"].get(key)
    if entry is None:
        raise KeyError(
            f"{book} 的索引里没有段落 {key!r}：段落定位必须是索引里的键，"
            f"现有键：{sorted(index['entries'])}")
    return canonical(book, key, entry["quote"], canon.page_url(entry["url"]),
                     entry["revision"],
                     entry.get("retrieved_at") or index.get("retrieved_at", ""),
                     collation=index.get("collation") or COLLATION_ELECTRONIC,
                     lineage=index.get("lineage", ""),
                     edition=index.get("edition", ""))
