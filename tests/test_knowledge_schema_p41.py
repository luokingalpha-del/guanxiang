"""P4-1：schema 扩展的守门测试（docs/62 §7，对应 §8 第 1、3、4、5 条）。

每条断言都对着一个具体的编造路径，而不是"看起来对不对"：

1. 只填 `url` 不填 `revision`（半张坐标）→ 拦；
2. `collation` 写成第四个值 → 拦（枚举只有三值）；
3. 想升 `verified` 却用一条没有页面的来源 → 拦；
4. 两个来源 `lineage` 全同（同祖本换个书名）→ 拦；
5. `lineage` 干脆不写 → 也拦（不给"留空就绕过"的口子）；
6. 存量 49 条在新 schema 下仍全部合法（加字段不许把存量弄坏）。

并且每条"会拦"都配一条"合规样本真的能过"：只证明会拦，证明不了拦的是对的东西。

## 与 docs/62 §8 第 1 条字面写法的偏离（写在这里，免得下一个人以为漏了）

§8-1 写的是"`retrieved=True` → `url`、`revision` 非空"。照字面实现会让 9 条口诀来源
（`retrieved=True`，文本就是仓库里的韵文，没有任何页面可指）必须编一个 url 才合法——
那是为了让测试变绿而伪造出处，比不做更糟。这里换成两条合起来更严的守则：

- 凡**申报了原典落点**（url/revision/retrieved_at/collation 任一非空）→ 四件套必须齐；
- `verified` → 每个来源都必须申报落点。

于是"口诀来源合法、想升 verified 就必须交出可重取坐标"两件事同时成立。
`TestQuadrupleIsAllOrNothing` 与 `TestVerifiedNeedsCoordinates` 守这两条。
"""

from __future__ import annotations

import pytest

from engine import knowledge
from engine.knowledge import sources
from engine.knowledge.schema import (COLLATION_ELECTRONIC, COLLATION_PRINT,
                                     COLLATION_UNCHECKED, COLLATIONS, Citation,
                                     LEVEL_COMMON, LEVEL_MNEMONIC, STATUS_CITED,
                                     STATUS_CORROBORATED, STATUS_VERIFIED, Source)

BOOK_A = "测试样书甲"
BOOK_B = "测试样书乙"
EDITION = "构造用例，非真实出版物"
AT = "2026-01-01T00:00:00Z"


def _canonical(book: str = BOOK_A, paragraph: str = "卷一·甲之一",
               lineage: str = "甲系", **over) -> Source:
    """一条坐标齐的来源。`over` 用来逐项抽掉一件，验证"缺一件就拦"。"""
    fields = dict(book=book, edition=EDITION, paragraph=paragraph,
                  url=f"https://example.invalid/{book}", retrieved=True,
                  revision="1001", retrieved_at=AT,
                  collation=COLLATION_ELECTRONIC, lineage=lineage,
                  quote="甲書云：此說通行。")
    fields.update(over)
    return Source(**fields)


def _citation(*sources_, status: str = STATUS_CITED) -> Citation:
    primary = sources_[0]
    return Citation(level=LEVEL_COMMON, text="测试用的可复现句子",
                    book=primary.label, verified=(status == STATUS_VERIFIED),
                    sources=tuple(sources_), status=status,
                    paragraph=primary.paragraph)


class TestQuadrupleIsAllOrNothing:
    """申报了落点就必须交出整张坐标：给一半等于把"可核"变成"看起来可核"。"""

    @pytest.mark.parametrize("dropped", ["url", "revision", "retrieved_at",
                                         "paragraph", "collation", "quote"])
    def test_each_missing_coordinate_is_rejected(self, dropped):
        source = _canonical(**{dropped: ""})
        problems = source.validate()
        assert any(dropped in p for p in problems), (dropped, problems)

    def test_complete_coordinates_pass(self):
        """正向对照：四件套齐的来源必须真的合法。"""
        assert _canonical().validate() == []

    def test_canonical_source_cannot_claim_unretrieved_text(self):
        """写了 revision id 又说"文本没取到"，两件事不能同时为真。"""
        problems = Source(book=BOOK_A, edition=EDITION, paragraph="卷一·甲之一",
                          url="https://example.invalid/a", retrieved=False,
                          revision="1001", retrieved_at=AT,
                          collation=COLLATION_ELECTRONIC).validate()
        assert any("retrieved" in p for p in problems), problems

    def test_source_without_coordinates_needs_no_url(self):
        """反证的另一半：口诀/自撰来源不申报落点，url 留空是**合法**的。

        没有这条，上面那些"缺 url 就拦"会被读成"所有来源都必须有 url"，
        于是下一个人会给口诀编链接——这正是 §8-1 字面版会造成的后果。
        """
        mnemonic = sources.mnemonic_source("甲戊庚牛羊")
        assert mnemonic.url == "" and mnemonic.revision == ""
        assert mnemonic.is_canonical is False
        assert mnemonic.validate() == []
        assert sources.SELF_DERIVATION.validate() == []


class TestCollationEnum:
    def test_only_three_values_are_accepted(self):
        for value in COLLATIONS:
            assert _canonical(collation=value).validate() == [], value

    @pytest.mark.parametrize("bad", ["电子本", "電子本 ", "影印", "", "数字本"])
    def test_other_values_are_rejected(self, bad):
        source = _canonical(collation=bad)
        assert any("collation" in p for p in source.validate()), (bad, source.validate())

    def test_electronic_and_print_editions_read_differently(self):
        """版本串要跟着校勘深度走：电子本不能冒充"已对校"。"""
        electronic = sources.canonical(BOOK_A, "卷一·甲之一", "甲" * 10,
                                       "https://example.invalid/a", 1001, AT,
                                       collation=COLLATION_ELECTRONIC)
        printed = sources.canonical(BOOK_A, "卷一·甲之一", "甲" * 10,
                                    "https://example.invalid/a", 1001, AT,
                                    collation=COLLATION_PRINT)
        assert electronic.edition != printed.edition
        assert "未与影印本对校" in electronic.edition
        assert "未与影印本对校" not in printed.edition
        assert COLLATION_UNCHECKED in sources.EDITION_BY_COLLATION


class TestLineageCannotBeSkipped:
    """同祖本禁作第二来源：留空 ≠ 独立。"""

    def test_same_lineage_cannot_corroborate(self):
        problems = _citation(_canonical(BOOK_A, lineage="紫微斗數全書系"),
                             _canonical(BOOK_B, lineage="紫微斗數全書系"),
                             status=STATUS_CORROBORATED).validate()
        assert any("lineage" in p for p in problems), problems

    def test_missing_lineage_cannot_corroborate(self):
        problems = _citation(_canonical(BOOK_A, lineage=""),
                             _canonical(BOOK_B, lineage=""),
                             status=STATUS_CORROBORATED).validate()
        assert any("lineage" in p for p in problems), problems

    def test_lineage_comparison_ignores_case_and_padding(self):
        problems = _citation(_canonical(BOOK_A, lineage="ZiWei"),
                             _canonical(BOOK_B, lineage=" ziwei "),
                             status=STATUS_CORROBORATED).validate()
        assert any("lineage" in p for p in problems), problems

    def test_distinct_lineages_corroborate(self):
        """正向对照：两个真的不同谱系必须能过。"""
        assert _citation(_canonical(BOOK_A, lineage="子平系"),
                         _canonical(BOOK_B, lineage="三命通會系"),
                         status=STATUS_CORROBORATED).validate() == []


class TestVerifiedNeedsCoordinates:
    def test_verified_with_a_book_only_source_is_rejected(self):
        """`retrieved=True` + 有段落名，但一个页面坐标都没有 → 不算核过原文。"""
        bare = Source(book=BOOK_A, edition=EDITION, paragraph="卷一·甲之一",
                      retrieved=True, lineage="甲系")
        problems = _citation(bare, _canonical(BOOK_B, lineage="乙系"),
                             status=STATUS_VERIFIED).validate()
        assert any("原典落点" in p for p in problems), problems

    def test_verified_with_full_coordinates_passes(self):
        assert _citation(_canonical(BOOK_A, lineage="甲系"),
                         _canonical(BOOK_B, lineage="乙系"),
                         status=STATUS_VERIFIED).validate() == []

    def test_mnemonic_source_can_never_be_verified(self):
        """口诀来源没有页面坐标，所以它单独永远站不到 verified 上。"""
        citation = _citation(sources.mnemonic_source("甲戊庚牛羊"),
                             status=STATUS_VERIFIED)
        problems = citation.validate()
        assert any("至少" in p or "原典落点" in p for p in problems), problems


class TestDictsCarryTheNewFields:
    def test_citation_dict_has_lineage_and_coordinates(self):
        data = _citation(_canonical(BOOK_A, lineage="甲系"),
                         _canonical(BOOK_B, lineage="乙系"),
                         status=STATUS_VERIFIED).to_dict()
        assert data["lineage"] == "甲系/乙系"
        for key in ("revision", "retrieved_at", "collation", "lineage", "quote",
                    "is_canonical"):
            assert key in data["sources"][0], key
        assert data["sources"][0]["collation"] == COLLATION_ELECTRONIC
        assert data["sources"][0]["is_canonical"] is True
        assert data["sources"][0]["quote"] == "甲書云：此說通行。"

    def test_two_sources_keep_their_own_quotes(self):
        """两个来源的原文各存一份：挤进 `Citation.text` 就只能留一段，另一段无处可核。"""
        citation = _citation(_canonical(BOOK_A, quote="甲書原文。"),
                             _canonical(BOOK_B, quote="乙書原文，字句不同。"),
                             status=STATUS_VERIFIED)
        assert [source.quote for source in citation.sources] == \
            ["甲書原文。", "乙書原文，字句不同。"]

    def test_lineage_is_derived_from_sources_not_stored_on_citation(self):
        """`Citation.lineage` 是派生快照：改来源的 lineage，它就跟着变。"""
        first = _canonical(BOOK_A, lineage="甲系")
        citation = _citation(first)
        assert citation.lineage == "甲系"
        moved = _citation(_canonical(BOOK_A, lineage="另一系"))
        assert moved.lineage == "另一系"


class TestExistingTableSurvives:
    def test_all_49_entries_still_validate(self):
        """加字段不许把存量弄坏：49 条在 P4-1 之后仍必须逐条合法。

        总数一路在长，这里就把加式写清楚：49（P4-1 基线）＋ 9（A4 的刑冲合会与神煞）
        ＋ 3（P5-13《滴天髓》三条）＝ 61。加条目时改这个加式，别把它换成一个大数字——
        加式能看出"上一次是谁加的、加了几条"。
        """
        rules = knowledge.rules_for("ziwei") + knowledge.rules_for("bazi")
        assert len(rules) == 49 + 9 + 3 + 15 + 6 + 28 + 14 + 3 + 4 + 2, (
            "49（P4-1）＋ 9（A4）＋ 3（P5-13 滴天髓）＋ 15（P5-35 紫微官禄宫：十四主星 14 ＋ 空宫 1）"
            "＋ 6（P5-58 八字格局：正官/七杀/正印/正财/偏财/伤官 各 1）"
            "＋ 28（紫微财帛宫 14 ＋ 夫妻宫 14，十四主星各一条）"
            "＋ 14（P5-84 紫微疾厄宫：六疾厄有句的 12 主星 ＋ 文昌/文曲）"
            "＋ 3（学业批：紫微文昌在命／文曲在命／昌逢煞，科举语境的今译）"
            "＋ 4（八字健康批：五行偏旺／五行偏弱／忌神／一处过一处虚，"
            "落点《滴天髓》〈疾病論〉）"
            "＋ 2（P5-92 八字学业：正印在月／偏印在月，落点《三命通會》卷六·论印绶·月印纯粹）"
            "＝ 133：这是计数口径，不是放宽下限，别改成 >=")
        bad = {rule.id: rule.citation.validate() for rule in rules
               if rule.citation.validate()}
        assert not bad, bad

    def test_existing_sources_declare_no_coordinates(self):
        """存量的四本来源本来就是"只有书名"，不许因为新字段而看起来像有落点。"""
        for source in sources.SOURCES:
            assert source.is_canonical is False, source.book


class TestCanonicalFactory:
    def test_factory_output_is_legal(self):
        source = sources.canonical("紫微斗數全書", "卷一·太極星", "太極星在命宮",
                                   "https://zh.wikisource.org/wiki/x", 123456, AT,
                                   lineage="紫微斗數全書系")
        assert source.validate() == []
        assert source.paragraph == "卷一·太極星"
        assert source.retrieved is True
        assert source.revision == "123456"

    def test_quote_longer_than_limit_is_rejected(self):
        """条目里只放自己那一条短引文：超长应当当场报错，而不是悄悄落库。"""
        with pytest.raises(ValueError, match="300"):
            sources.canonical("紫微斗數全書", "卷一·太極星", "甲" * 301,
                              "https://zh.wikisource.org/wiki/x", 1, AT)

    def test_empty_quote_and_revision_are_rejected(self):
        with pytest.raises(ValueError):
            sources.canonical("紫微斗數全書", "卷一·太極星", "  ",
                              "https://zh.wikisource.org/wiki/x", 1, AT)
        with pytest.raises(ValueError):
            sources.canonical("紫微斗數全書", "卷一·太極星", "太極星在命宮",
                              "https://zh.wikisource.org/wiki/x", "", AT)

    def test_quote_at_the_limit_is_accepted(self):
        source = sources.canonical("紫微斗數全書", "卷一·太極星", "甲" * 300,
                                   "https://zh.wikisource.org/wiki/x", 1, AT)
        assert source.validate() == []

    def test_mnemonic_level_can_carry_canonical_source(self):
        """神煞那三条要升 verified：档位是「口诀」，落点是原典——两者不冲突。"""
        citation = sources.cite_many(
            "甲戊庚牛羊", LEVEL_MNEMONIC,
            sources.canonical("三命通會", "卷二·論天乙貴人", "甲戊庚牛羊",
                              "https://zh.wikisource.org/wiki/x", 1, AT,
                              lineage="三命通會系"),
            sources.canonical("淵海子平", "卷一·天乙貴人", "甲戊庚牛羊",
                              "https://zh.wikisource.org/wiki/y", 2, AT,
                              lineage="子平系"),
            status=STATUS_VERIFIED)
        assert citation.validate() == []
        assert citation.level == LEVEL_MNEMONIC
        assert citation.status == STATUS_VERIFIED
