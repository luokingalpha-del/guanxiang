"""出处状态机的守门测试。

`tests/test_knowledge.py` 守的是"条目内容与形状"；本文件守的是**权威度这一栏能不能骗人**：

1. 49 条条目在状态机下必须全部合法——也就是 `verified=False` 从"缺陷"变成"合法状态 cited"；
2. 四档状态的前置条件真的会拦（构造违规样本，断言它报错，而不是靠人自觉）；
3. **同书不同印次不算两个源**——这条是最容易被人情绕过的口子；
4. `draft` 不许出站：直接对本层唯一的两个出口（`rules_for` / `match`）断言，
   不另建一套出站管线；
5. `to_dict()` 要带新字段，否则前端与报告读不到状态，等于白做。

构造用例里的书名叫「测试样书甲/乙」，版本写明"构造用例，非真实出版物"：
测试替身也必须诚实，否则下一个人会把它们当成真书。
"""

from __future__ import annotations

import re

import pytest

from engine import knowledge
from engine.knowledge import canon, sources
from engine.knowledge.schema import (COLLATION_ELECTRONIC, COLLATION_PRINT,
                                     Citation, LEVEL_COMMON, LEVEL_DERIVED,
                                     LEVEL_MNEMONIC, OUTBOUND_STATUSES, STATUSES,
                                     STATUS_CITED, STATUS_CORROBORATED,
                                     STATUS_DRAFT, STATUS_RANK, STATUS_VERIFIED,
                                     Source)

BOOK_A = "测试样书甲"
BOOK_B = "测试样书乙"
EDITION = "构造用例，非真实出版物"


def _rules() -> tuple:
    return knowledge.rules_for("ziwei") + knowledge.rules_for("bazi")


def _print_page_is_verifiable(source) -> None:
    """影印本来源必须真的能在**人工转录**的页面快照里找到这段引文。

    判据比电子本更严一档：人工转录没有 sha 可信，唯一能做的复核是
    "引文是不是该页某一行里的连续子串"。跨行拼接＝把两行缝成一句原文，
    这正是人工转录最容易犯、也最难被读出来的一种编造。
    """
    page = source.paragraph.split("·", 1)[0]
    raw = canon.read_snapshot(source.book, page)
    quote = re.sub(r"\s+", "", source.quote)
    assert quote, f"{source.book}/{page} 声称核过影印本却没有引文"
    lines = [re.sub(r"\s+", "", line) for line in raw.splitlines()]
    assert any(quote in line for line in lines), \
        f"{source.book}/{page} 的影印引文不在任何一行里（或跨行拼接）：{quote[:24]}…"


def _src(book: str = BOOK_A, paragraph: str = "", retrieved: bool = True,
         *, canonical: bool = True) -> Source:
    """造一个构造用例来源。

    P4-1 起，想站到 `verified` 上的来源必须**申报原典落点**（url + revision +
    retrieved_at + collation），所以默认 `canonical=True` 就把四件套带上；
    要造"只有书名、没有页面可指"的来源就传 `canonical=False`。
    测试替身的 url 用保留域名 `example.invalid`：不指向任何真实页面，
    免得哪天有人把它当成真出处。
    """
    if not canonical:
        return Source(book=book, edition=EDITION, paragraph=paragraph,
                      retrieved=retrieved, lineage=f"{book}系")
    return Source(book=book, edition=EDITION, paragraph=paragraph,
                  url=f"https://example.invalid/{book}", retrieved=retrieved,
                  revision="1001", retrieved_at="2026-01-01T00:00:00Z",
                  collation="電子本", lineage=f"{book}系",
                  quote="測試用原文，非任何真實古籍。")


def _citation(*sources_: Source, status: str = STATUS_CITED,
              verified: bool = False) -> Citation:
    """按规矩构造一条依据：book/paragraph 从主源派生，与 sources.cite() 同形。"""
    primary = sources_[0]
    return Citation(level=LEVEL_COMMON, text="测试用的可复现句子",
                    book=primary.label, verified=verified,
                    sources=tuple(sources_), status=status,
                    paragraph=primary.paragraph)


class TestEveryRuleIsLegal:
    def test_all_entries_pass_validation(self):
        """全部条目合法：没有出处缺失，没有伪装成核过的。

        条数与 docs/22 的 49 绑定，A4（刑冲合会 ＋ 神煞）之后是 49 + 9 = 58，
        P5-13《滴天髓》三条之后是 49 + 9 + 3 = 61，P5-35 紫微官禄宫 15 条之后是 76，
        P5-58 八字格局六条之后是 82，紫微财帛/夫妻各 14 条之后是 82 + 28 = 110。
        P5-84 紫微疾厄宫 14 条之后是 110 + 14 = 124（六疾厄只有 12 颗主星有句子，
        另加文昌/文曲；不是 14 主星各一条）。
        学业批 3 条之后是 124 + 3 = 127（`topic="学业"`，科举语境的今译，
        三条全挂《全書》卷次段、同向性全判弱支持；加的是条目数，不是放宽判据）。
        八字健康批 4 条之后是 127 + 4 = 131（`topic="健康"`，落点《滴天髓》〈疾病論〉，
        同向性全判弱支持；同样只加条目数，不改任何判据）。
        八字学业 2 条之后是 131 + 2 = 133（正印/偏印在月，落点《三命通會》卷六·论印绶·月印纯粹）。
        加条目要同时改 docs/22 与本行，否则这里会红——这是有意的：
        状态机上线时先钉住存量，后来每加一批都得在这里报一次数。
        """
        rules = _rules()
        assert len(rules) == 49 + 9 + 3 + 15 + 6 + 28 + 14 + 3 + 4 + 2, (
            "条目数与 docs/22 记录不一致，先确认是加条目还是丢条目；"
            "P5-35 加了 15 条紫微官禄宫条目（十四主星 14 ＋ 空宫 1），"
            "P5-58 加了 6 条八字格局条目（正官/七杀/正印/正财/偏财/伤官 各 1），"
            "紫微财帛宫 14 条 ＋ 夫妻宫 14 条（十四主星各一条），"
            "P5-84 紫微疾厄宫 14 条（六疾厄有句的 12 主星 ＋ 文昌/文曲），"
            "学业批 3 条（紫微：文昌在命／文曲在命／昌逢煞，科举语境的今译），"
            "八字健康批 4 条（五行偏旺／五行偏弱／忌神／一处过一处虚）")
        problems = {rule.id: rule.citation.validate() for rule in rules}
        bad = {rid: why for rid, why in problems.items() if why}
        assert not bad, f"这些条目的依据不合法：{bad}"

    def test_nobody_is_above_cited(self):
        """档位不许超过来源链能支撑的档；影印本只在点名之处、且能逐字复核。

        P3 时这条是"一条都不许 above cited"——那时全部只有书名，升档无从谈起。
        P4 起可以升（决策 1：电子本可算 verified），但升档的代价是一整套坐标：
        `validate()` 已经逐条拦，这里再加两道数据侧的：影印本来源必须在点名清单里，
        verified 的独立来源只能是電子本或影印本。

        **P5-11 为什么改**：明刊本页面影印已经在手，天刑那一处已人工逐字核对（docs/66）。
        继续写"任何来源都不许是影印本"就成了**假的自律**——它挡的不再是浮夸，
        而是真实存在的那一处证据。所以改成"点名 + 可复核"：
        `_print_page_is_verifiable()` 会去快照里找引文（同一行连续子串），
        找不到就不是影印本，是编的。
        """
        allowed_print_ids = {"zw.tianxing.ming"}
        for rule in _rules():
            assert rule.citation.validate() == [], rule.id
            for source in rule.citation.sources:
                if source.collation == COLLATION_PRINT:
                    assert rule.id in allowed_print_ids, \
                        f"{rule.id} 声称核过影印本，但不在点名清单里（先补 docs/66 核对记录）"
                    _print_page_is_verifiable(source)
                if rule.citation.status == STATUS_VERIFIED and source.independent:
                    # 独立来源必须交代校勘对象；口诀汇编不在这一档的判定里。
                    assert source.collation in (COLLATION_ELECTRONIC, COLLATION_PRINT), rule.id
            if rule.citation.status == STATUS_VERIFIED:
                assert rule.citation.verified is True, rule.id

    def test_every_entry_carries_the_sources_its_status_needs(self):
        """来源数必须与档位匹配：cited 单段或同书多段，corroborated/verified 至少 2 个（跨书）。

        P3 时这条写死"恰好 1 个"，因为那时全部是 cited。P4 起紫微仍是 1 个来源（决策 4：
        上限就是 cited+卷次），八字那几条要凑两个独立来源才能升 verified——
        所以判据从"数字等于 1"改成"数字与档位一致"，否则升档要么被这条挡住，
        要么就得悄悄放宽。
        """
        for rule in _rules():
            citation = rule.citation
            assert citation.sources, f"{rule.id} 在 cited 档却没有 Source"
            if citation.status == STATUS_CITED:
                # P5-22 起 cited 允许"同书两段合引"（名字在一段、机制在另一段）。
                # 它不构成第二个独立来源，所以档位不动、K1/K2 不动；
                # 跨书两个来源仍然必须按 corroborated 申报——这条没放宽。
                if len(citation.sources) > 1:
                    books = {s.book for s in citation.sources}
                    paragraphs = [s.paragraph for s in citation.sources]
                    assert len(books) == 1, (
                        f"{rule.id} 是 cited 却引了 {len(books)} 本书："
                        "跨书的第二个来源必须按 corroborated 申报，否则就是没核对过的堆积")
                    assert len(set(paragraphs)) == len(paragraphs), (
                        f"{rule.id} 的多个来源里有重复段落 {paragraphs}："
                        "同一段不构成第二处落点")
                    assert all(p.strip() for p in paragraphs), (
                        f"{rule.id} 的同书合引里有来源缺段落定位：{paragraphs}")
            else:
                assert len(citation.sources) >= 2, rule.id
            for source in citation.sources:
                assert source.validate() == [], (rule.id, source.to_dict())
                assert source.retrieved is True or source.book in (sources.ZIWEI_QUANSHU.book,
                                                                   sources.ZIPING_TONGXING.book,
                                                                   sources.ZIWEI_TONGXING.book), \
                    f"{rule.id} 的来源 {source.book!r} 既没取到文本、也不是已知的待核书"

    def test_level_matches_source_chain(self):
        """档位与来源链必须自洽：口诀挂韵文，推演挂自证，通行说法挂典籍。

        这条防的是"档位说是口诀、来源却写成某书"这种悄悄抬高权威的做法。
        P4 起主源可以是原典（电子本），所以判据改成看**整条来源链**：
        口诀档里必须有那句韵文的来源，推演档里必须有自证来源，
        通行说法档的主源不许是这两种"非独立来源"。
        """
        for rule in _rules():
            books = {source.book for source in rule.citation.sources}
            primary = rule.citation.sources[0]
            if rule.citation.level == LEVEL_MNEMONIC:
                assert sources.SHENSHA_KOUJUE.book in books, rule.id
            elif rule.citation.level == LEVEL_DERIVED:
                assert sources.SELF_DERIVATION.book in books, rule.id
            elif rule.citation.level == LEVEL_COMMON:
                assert primary.book not in (sources.SELF_DERIVATION.book,
                                            sources.SHENSHA_KOUJUE.book), rule.id
                assert primary.edition.strip(), rule.id


class TestStateMachineRejectsBluff:
    """四档的前置条件必须真的会拦。每条断言都对着一个具体的编造路径。"""

    def test_verified_with_one_source_is_rejected(self):
        problems = _citation(_src(paragraph="卷一第 3 页"), status=STATUS_VERIFIED,
                             verified=True).validate()
        assert any("至少" in p for p in problems), problems

    def test_verified_without_paragraphs_is_rejected(self):
        problems = _citation(_src(BOOK_A), _src(BOOK_B), status=STATUS_VERIFIED,
                             verified=True).validate()
        assert any("段落定位" in p for p in problems), problems

    def test_verified_without_retrieved_text_is_rejected(self):
        """有段落号但没取到文本，等于给了一个自己都不确定的落点。"""
        problems = _citation(_src(BOOK_A, paragraph="甲-1", retrieved=False),
                             _src(BOOK_B, paragraph="乙-9"),
                             status=STATUS_VERIFIED, verified=True).validate()
        assert any("retrieved" in p for p in problems), problems

    def test_two_printings_of_the_same_book_are_not_two_sources(self):
        """同一本书的两个印次共享同一祖本讹误，互校等于自证——状态机直接拦。"""
        problems = _citation(_src(BOOK_A, paragraph="甲-1"), _src(BOOK_A, paragraph="甲-2"),
                             status=STATUS_CORROBORATED).validate()
        assert any("两两不同书" in p for p in problems), problems

        problems = _citation(_src(BOOK_A, paragraph="甲-1"), _src(BOOK_A, paragraph="甲-1"),
                             status=STATUS_VERIFIED, verified=True).validate()
        assert any("两两不同书" in p for p in problems), problems

    def test_corroborated_needs_two_sources(self):
        problems = _citation(_src(), status=STATUS_CORROBORATED).validate()
        assert any("至少" in p for p in problems), problems

    def test_corroborated_does_not_need_paragraphs(self):
        """正向对照：两个独立书、无段落定位，corroborated 是合法的。

        没有这条，上面的"会拦"就无法证明拦的是对的东西。
        P4-1 起这条要看 `lineage`：两本书必须写明**不同**的谱系，
        否则"《紫微斗數》与《紫微斗數全書》是否同祖本"这类事就绕过去了。
        """
        assert _citation(_src(BOOK_A, canonical=False), _src(BOOK_B, canonical=False),
                         status=STATUS_CORROBORATED).validate() == []

    def test_verified_with_two_independent_paragraphs_passes(self):
        assert _citation(_src(BOOK_A, paragraph="甲-1"), _src(BOOK_B, paragraph="乙-9"),
                         status=STATUS_VERIFIED, verified=True).validate() == []

    def test_cited_needs_a_source(self):
        problems = Citation(level=LEVEL_COMMON, text="只有说法，没有出处").validate()
        assert any("至少要 1 个 Source" in p for p in problems), problems

    def test_draft_needs_no_source_but_cannot_go_out(self):
        draft = Citation(level=LEVEL_COMMON, text="还没落地出处的说法",
                         status=STATUS_DRAFT)
        assert draft.validate() == []
        assert STATUS_DRAFT not in OUTBOUND_STATUSES
        assert set(STATUSES) == set(OUTBOUND_STATUSES) | {STATUS_DRAFT}

    def test_unknown_status_is_rejected(self):
        problems = _citation(_src(), status="核过了").validate()
        assert any("未知的 status" in p for p in problems), problems

    def test_verified_flag_must_agree_with_status(self):
        """`verified` 是快捷键，不是第二份事实：两边不一致就报错，不许各说各话。"""
        assert any("自相矛盾" in p for p in
                   _citation(_src(), status=STATUS_CITED, verified=True).validate())
        assert any("自相矛盾" in p for p in
                   _citation(_src(BOOK_A, paragraph="甲-1"), _src(BOOK_B, paragraph="乙-9"),
                             status=STATUS_VERIFIED, verified=False).validate())

    def test_hand_written_book_that_drifts_from_source_is_rejected(self):
        """`book`/`paragraph` 必须由主源派生；手写成另一个书名的分裂要被拦。"""
        citation = Citation(level=LEVEL_COMMON, text="句子", book="紫微斗數全書",
                            sources=(_src(BOOK_A, paragraph="甲-1"),), status=STATUS_CITED)
        problems = citation.validate()
        assert any("主源 label" in p for p in problems), problems
        assert any("主源 paragraph" in p for p in problems), problems

    def test_source_without_edition_is_rejected(self):
        """不写版本等于不说是哪个版本，而版本不同字句会不一样。"""
        source = Source(book=BOOK_A)
        assert source.validate()
        assert any("edition" in p for p in
                   _citation(source).validate())

    def test_source_without_book_is_rejected(self):
        assert Source(book="", edition=EDITION).validate()


class TestDraftNeverGoesOut:
    """`draft` 不许出站。判据直接挂在本层唯一的两个出口上，不另建管线。"""

    def test_rules_for_has_no_draft(self):
        for kind in ("ziwei", "bazi"):
            rules = knowledge.rules_for(kind)
            assert rules, kind
            for rule in rules:
                assert rule.citation.status in OUTBOUND_STATUSES, \
                    f"{kind}:{rule.id} 是 {rule.citation.status} 档，不能被 rules_for 发出去"

    def test_match_hits_have_no_draft(self, ziwei_chart, bazi_chart):
        """出站给模型的命中条目（`chart["knowledge"]` 与 `match()` 同源）逐条查。"""
        for kind, chart in (("ziwei", ziwei_chart), ("bazi", bazi_chart)):
            hits = knowledge.match(kind, chart)
            assert hits, kind
            for hit in hits:
                status = hit["evidence"]["status"]
                assert status in OUTBOUND_STATUSES, f"{kind}:{hit['id']} 以 {status} 出站"

    def test_stats_counts_statuses_not_zero_silently(self):
        """统计从表里数出来：各状态计数之和必须等于条目数，且没有 draft 混进来。"""
        stats = knowledge.stats()
        for kind in ("ziwei", "bazi"):
            by_status = stats[kind]["by_status"]
            assert set(by_status) <= set(OUTBOUND_STATUSES), (kind, by_status)
            assert sum(by_status.values()) == stats[kind]["total"], (kind, by_status)
            assert by_status.get(STATUS_DRAFT, 0) == 0, (kind, by_status)


class TestToDictCarriesTheMachine:
    def test_citation_to_dict_has_new_fields(self):
        data = _citation(_src(BOOK_A, paragraph="甲-1"),
                         status=STATUS_CORROBORATED).to_dict()
        for key in ("level", "text", "book", "verified", "status", "paragraph", "sources"):
            assert key in data, key
        assert data["status"] == STATUS_CORROBORATED
        assert data["paragraph"] == "甲-1"
        assert data["sources"][0]["book"] == BOOK_A
        assert data["sources"][0]["edition"] == EDITION
        assert data["sources"][0]["retrieved"] is True
        assert data["sources"][0]["label"] == f"{BOOK_A}（{EDITION}）"

    def test_rule_to_dict_evidence_has_status(self, ziwei_chart):
        hit = knowledge.match("ziwei", ziwei_chart)[0]
        evidence = hit["evidence"]
        assert evidence["status"] == STATUS_CITED
        assert evidence["sources"] and evidence["sources"][0]["edition"]
        assert evidence["book"] == evidence["sources"][0]["label"]


class TestCorpusLayerIsHonest:
    """语料层不许把"手上没有"写成"有"。"""

    def test_samples_are_wellformed(self):
        for source in sources.SOURCES:
            assert source.validate() == [], source.book

    def test_books_we_do_not_own_are_marked_unretrieved(self):
        """这几本只有书名：没有影印本，所以 retrieved=False、没有段落定位。

        `ZIWEI_TONGXING`（紫微斗數系通行说法）也是这一档：它不是某本具体的书，
        是"原书没有这段论断、我们采用的是通行读法"的如实标注，同样不该有段落定位。
        """
        for source in (sources.ZIWEI_QUANSHU, sources.ZIPING_TONGXING,
                       sources.ZIWEI_TONGXING):
            assert source.retrieved is False, source.book
            assert source.paragraph == "", source.book
            assert ("未校勘" in source.edition
                    or "未见" in source.edition), source.book

    def test_tongxing_sample_is_not_an_independent_source(self):
        """「原书没有这段」的通行读法不能充当第二个独立来源——否则就是拿通行说法自证。

        它也不许挂 url/revision：一旦挂了，它就会被判成原典层（`is_canonical`），
        而它恰恰是"查过、原书里没有"的那一类。
        """
        assert sources.ZIWEI_TONGXING.independent is False
        assert sources.ZIWEI_TONGXING.is_canonical is False

    def test_mnemonic_text_is_in_hand(self):
        """口诀的文本在仓库里（表由它推出），所以 retrieved=True。"""
        assert sources.SHENSHA_KOUJUE.retrieved is True
        assert sources.SHENSHA_KOUJUE.paragraph

    def test_mnemonic_factory_matches_the_sample(self):
        """样板与工厂产物必须同形，否则样板迟早变成一句没人核的话。"""
        assert sources.mnemonic_source(sources.SHENSHA_KOUJUE.paragraph) == sources.SHENSHA_KOUJUE
        other = sources.mnemonic_source("申子辰马在寅")
        assert other.book == sources.SHENSHA_KOUJUE.book
        assert other.paragraph != sources.SHENSHA_KOUJUE.paragraph

    def test_book_names_come_from_a_whitelist(self):
        """书名字符串必须来自白名单——同一本书的两种写法能凑出一次自证。

        背景（P4-2 真踩到过）：原典层的书名取自维基文库的**繁体**页面标题
        《紫微斗數全書》，而语料层样板原先写的是**简体**《紫微斗数全书》。
        两个字符串不等，`Citation.validate()` 判"来源两两不同书"靠的就是字符串比较，
        于是同一本《全書》能被算成两个独立来源、进而凑出 corroborated。
        命名不一致一步之遥就是自证，所以这里钉白名单：加新书要么登记进
        `canon.SLUG_BY_BOOK`，要么登记进本清单，不许随手拼一个近似写法。
        """
        registered = set(canon.SLUG_BY_BOOK)
        samples = {sources.ZIWEI_QUANSHU.book, sources.ZIPING_TONGXING.book,
                   sources.SHENSHA_KOUJUE.book, sources.SELF_DERIVATION.book,
                   sources.ZIWEI_TONGXING.book}
        allowed = registered | samples
        for rule in _rules():
            for source in rule.citation.sources:
                assert source.book in allowed, (
                    f"{rule.id} 的书名 {source.book!r} 不在白名单里："
                    "要么登记进 canon.SLUG_BY_BOOK，要么是拼成了另一种写法")

    def test_self_derivation_is_never_an_independent_source(self):
        """出处是自己的东西不能凑成"两个独立源"。

        P3 时靠"book 相同"拦（`两两不同书`）；P4-1 起多了一道更早的闸：
        `SELF_DERIVATION.independent=False`，所以连"一条自撰 + 一本真书"也凑不成
        corroborated——否则拿自己编的册子跟真书互校，一样是自证。
        """
        problems = _citation(sources.SELF_DERIVATION, sources.SELF_DERIVATION,
                             status=STATUS_CORROBORATED).validate()
        assert any("独立来源" in p for p in problems), problems

        # 更关键的一例：自撰 + 一本真书，仍然只有 1 个独立来源
        mixed = _citation(sources.SELF_DERIVATION, _src(BOOK_A),
                          status=STATUS_CORROBORATED).validate()
        assert any("独立来源" in p for p in mixed), mixed

    def test_no_volume_or_page_in_any_source(self):
        """书名字段里不许出现卷次页码：写得出"某书某卷"却核不到，才是编造。"""
        for rule in _rules():
            assert not any(token in rule.citation.book for token in ("卷", "页", "第")), \
                rule.id
            for source in rule.citation.sources:
                assert not any(token in source.book for token in ("卷", "页", "第")), rule.id

    def test_status_rank_is_a_total_order(self):
        assert [STATUS_RANK[s] for s in STATUSES] == sorted(STATUS_RANK.values())
        assert STATUS_RANK[STATUS_DRAFT] == 0
        assert STATUS_RANK[STATUS_VERIFIED] > STATUS_RANK[STATUS_CORROBORATED] \
            > STATUS_RANK[STATUS_CITED]


@pytest.mark.parametrize("kind", ["ziwei", "bazi"])
def test_hits_keep_the_same_count_after_adding_fields(kind, ziwei_chart, bazi_chart):
    """加字段不许改变命中行为：命中的 id 仍是 `rules_for` 里满足全部谓词的那些。

    这里不重算谓词（那是 match.py 的事），只钉住"条数＝逐条 when 求值后为真的条数"，
    这样新字段把某条悄悄挤掉时会立刻红。
    """
    from engine.knowledge.match import holds

    chart = ziwei_chart if kind == "ziwei" else bazi_chart
    expected = [rule.id for rule in knowledge.rules_for(kind)
                if all(holds(chart, rule.system, pred) for pred in rule.when)]
    assert [hit["id"] for hit in knowledge.match(kind, chart)] == expected
