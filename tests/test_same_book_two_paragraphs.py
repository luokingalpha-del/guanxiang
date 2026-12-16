# -*- coding: utf-8 -*-
"""同书两段合引（P5-22）：`bz.ditian.tongguan` 的名字与机制分在两段。

## 要钉住什么

1. **正数据**：这条规则的依据确实有两个来源，同书、不同段，两段都能在索引与快照里逐字核到。
2. **同书两段 ≠ 两个独立来源**：它不能把档位推成 corroborated/verified，也不能把 K2 的
   "1 部"变成"2 部"。这一点如果没人钉，下一个人会以为"多挂一个来源就更硬"。
3. **反证**（每条都必须被真实代码路径抓到，不许 mock）：
   - 同一段给两次 → `cite_same_book()` 抛错，`Citation.validate()` 也报；
   - 混进另一本书 → `cite_same_book()` 抛错（跨书要走 `cite_many()`/`_two_books()`）；
   - 段落键写错 → `from_index()` 抛错（不许静默退化成"只有书名"）；
   - 第二段的引文改一个字 → `canon.verify_entry()` 报摘要对不上。
"""
from __future__ import annotations

import pytest

from engine.knowledge import canon, direction
from engine.knowledge.provenance import direction_grade
from engine.knowledge.rules_bazi import RULES as BAZI_RULES
from engine.knowledge.schema import STATUS_CITED, STATUS_CORROBORATED, Citation
from engine.knowledge.sources import cite_same_book, from_index

RULE_ID = "bz.ditian.tongguan"
BOOK = "滴天髓"
FIRST = "通隔論·關隔與通關"
SECOND = "戰合論·動局有能合而靜"


def _rule():
    return next(rule for rule in BAZI_RULES if rule.id == RULE_ID)


class TestRealData:
    def test_rule_carries_both_paragraphs_of_one_book(self):
        citation = _rule().citation
        assert len(citation.sources) == 2, "这条应当是同书两段合引"
        books = {source.book for source in citation.sources}
        paragraphs = [source.paragraph for source in citation.sources]
        assert books == {BOOK}, books
        assert paragraphs == [FIRST, SECOND], (
            "主源必须是〈通隔論〉：`citation.paragraph` 与 `book` 都从主源派生，"
            "顺序一变，报告里的落点就跟着变")

    def test_both_sources_pass_the_three_way_check(self):
        for source in _rule().citation.sources:
            assert canon.verify_entry(BOOK, source.paragraph, source.quote) == [], (
                source.paragraph, "引文必须与索引、快照逐字一致")

    def test_citation_is_legal(self):
        assert _rule().citation.validate() == []

    def test_grade_still_comes_from_direction_not_source_count(self):
        """档位只由同向性判定决定：多挂一段原文不会让它变成 corroborated。

        Fact：本仓 `direction_grade()` 读 `direction.json`；`citation.status` 是另一条轴
        （出处状态机）。这条测试把两条轴的独立性钉住——否则"加一个来源就升档"会混进来。
        """
        citation = _rule().citation
        assert citation.status == STATUS_CITED
        records = direction.load()[RULE_ID]
        assert [record["paragraph"] for record in records] == [FIRST, SECOND]
        assert [record["verdict"] for record in records] == ["弱支持", "弱支持"]
        assert direction_grade(RULE_ID) == "原典部分支持"

    def test_k2_counts_one_book_not_two(self):
        """K2 数的是 distinct book：同书两段仍然只算 1 部。"""
        citation = _rule().citation
        independent_books = {source.book for source in citation.sources
                             if source.independent and source.book.strip()}
        assert independent_books == {BOOK}


class TestFactory:
    def test_same_paragraph_twice_is_refused(self):
        first = from_index(BOOK, FIRST)
        with pytest.raises(ValueError, match="段落各不相同"):
            cite_same_book("x", "通行说法", first, from_index(BOOK, FIRST))

    def test_two_books_are_refused(self):
        with pytest.raises(ValueError, match="不该混进另一本书"):
            cite_same_book("x", "通行说法", from_index(BOOK, FIRST),
                           from_index("三命通會", "卷七·论六亲"))

    def test_unknown_key_raises_instead_of_degrading(self):
        with pytest.raises(KeyError, match="索引里没有段落"):
            from_index(BOOK, "不存在的段落·編造的键")

    def test_factory_keeps_primary_derived_fields(self):
        citation = cite_same_book("x", "通行说法", from_index(BOOK, FIRST),
                                  from_index(BOOK, SECOND))
        assert citation.paragraph == FIRST
        assert citation.book == from_index(BOOK, FIRST).label
        assert citation.status == STATUS_CITED


class TestFalsification:
    def test_duplicate_paragraph_is_reported_by_validate(self):
        """绕过工厂直接构造：validate 也必须报（字段层面的守门人）。"""
        first = from_index(BOOK, FIRST)
        citation = Citation(level="通行说法", text="x", book=first.label,
                            sources=(first, first), status=STATUS_CITED,
                            paragraph=first.paragraph)
        problems = citation.validate()
        assert any("同一段落出现了不止一次" in p for p in problems), problems

    def test_same_book_pair_cannot_be_declared_corroborated(self):
        """同书两段即便申报 corroborated 也过不去：两本不同书是硬门槛。"""
        citation = cite_same_book("x", "通行说法", from_index(BOOK, FIRST),
                                  from_index(BOOK, SECOND),
                                  status=STATUS_CORROBORATED)
        problems = citation.validate()
        assert any("两两不同书" in p or "独立来源" in p for p in problems), problems

    def test_changed_character_breaks_the_second_quote(self):
        second = from_index(BOOK, SECOND)
        mutated = second.quote.replace("靜者", "動者", 1)
        assert mutated != second.quote
        problems = canon.verify_entry(BOOK, SECOND, mutated)
        assert any("sha256" in p for p in problems), problems


class TestAnchorIsReachable:
    """最强判定的那段必须是这条依据引过的段之一（P5-22 立的口径）。

    为什么这条比"两段都合法"更重要：登记表（`direction.json`）与依据（`rules_*.py`）
    是两份独立数据，各自自洽，但**没人保证它们指向同一段**。P5-21 就撞到过：
    最强判定在〈戰合論〉、依据只引〈通隔論〉，于是"原文说的是……"那句话引的是一段
    读者在依据里查不到的原文。修法是补依据，不是把判定挪回去迎合依据。
    """

    def test_every_rule_has_its_strongest_paragraph_cited(self):
        from engine.knowledge import rules_for

        problems = []
        for board in ("bazi", "ziwei"):
            for rule in rules_for(board):
                cited = {(source.book, source.paragraph) for source in rule.citation.sources}
                found = direction.uncited(rule.id, cited)
                if found:
                    problems.append(found)
        assert not problems, "\n".join(problems)

    def test_the_check_catches_a_planted_mismatch(self):
        """反证：把当前档位所依据的那段从依据里拿掉，检查必须点名这条条目。

        用户 2026-12-16 审定后两条同名记录均为「弱支持」，`verdict_for` 的
        同档并列取首条，因此现在的最强落点是〈通隔論〉。
        """
        found = direction.uncited(RULE_ID, {("滴天髓", SECOND)})
        assert found and RULE_ID in found and FIRST in found, found

    def test_the_check_is_silent_when_the_paragraph_is_cited(self):
        cited = {("滴天髓", FIRST), ("滴天髓", SECOND)}
        assert direction.uncited(RULE_ID, cited) is None
