"""出处协议（`engine.knowledge.provenance`）的验收：四板块答同一组问题，且不许互相冒充。

这一层最容易骗人的地方不是"某个字段填错"，而是**用统一的外观掩盖不统一的证据**：

- 四板块都报"有坐标"，可塔罗的坐标是校对页、卦的坐标只是原文页、八字的是原典索引的键，
  三者在 K1 里根本不是一回事；
- 塔罗与卦只要混进 K1/K5 的统计，比率立刻变好看（78 张牌 + 64 卦都是分母），
  而它们**读法层**一条原典落点都没有（卦）或一条段落都没有（塔罗）；
- "可计入"如果靠调用方记得别传，第 5 个调用点就会有人忘。

所以这里的断言分三类：结构一致（同形）、坐标诚实（同形不同质要写清）、
反证（手动把某条标成可计入，统计必须**报错**而不是少算一条）。

数字不钉死（`10 / 32 / 36` 那组除外——它是 `reference.py` 的账，2026-12-03 按「断言」
重判 54 张 aligned 得到；同日的收窄试点曾把高塔抬到 strong（`11 / 31 / 36`），
当晚按 `docs/72` §8 回退两张、只留圣杯五，所以回到 `10 / 32 / 36`；此前是 `20 / 22 / 36`，
再往前是 `26 / 22 / 30`。数据一变就该红，`tests/test_tarot_quotes.py` 已经这么守了一次）。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from engine.gua import meihua, texts
from engine.gua import record as gua_record
from engine.knowledge import provenance as prov
from engine.knowledge import rules_for
from engine.reading.lexicon import GLOSSARY
from engine.tarot import reference
from engine.tarot.meanings import MEANINGS
from engine.tarot.vendor import tarot_draw as draw


def _entries(board: str):
    return prov.entries(board)


class TestFourBoardsAnswerTheSameQuestions:
    """同一组问题、同一个形状——这是"协议"这个词唯一的实质内容。"""

    def test_every_board_is_represented(self):
        for board in prov.BOARDS:
            assert _entries(board), f"{board} 一条条目都没有：协议对它就是空话"

    def test_answer_shape_is_identical_across_boards(self):
        for board in prov.BOARDS:
            entry = _entries(board)[0]
            assert tuple(entry.to_dict()) == prov.PROTOCOL_FIELDS, board
            # 五个问题都要有答案，而且答案要在词表里（空字符串不是答案）
            assert entry.layer in prov.LAYERS, board
            assert entry.grade in prov.GRADES, board
            assert entry.status in prov.STATUSES, board
            assert isinstance(entry.independent_sources, int), board
            assert entry.counts_in_k1 is False or entry.board in prov.K1_BOARDS, board
            assert entry.locator_kind in prov.LOCATOR_KINDS, board

    def test_entry_ids_are_unique(self):
        ids = [entry.entry_id for entry in prov.entries()]
        assert len(ids) == len(set(ids)), "条目 id 重复：报告里就没法回指到唯一一条"

    def test_no_entry_is_internally_inconsistent(self):
        bad = {entry.entry_id: entry.validate() for entry in prov.entries()
               if entry.validate()}
        assert not bad, f"这些条目的出处申报不自洽：{bad}"

    def test_every_canon_grade_has_a_locator(self):
        """档位表的横切不变量：声称原典给了依据的条目，必须都有坐标。

        这条与 `validate()` 的单条检查不重复：它证明**适配器整体**没有漏，
        而不是"逐条校验恰好没报错"。
        """
        assert set(prov.CANON_GRADES) == {prov.GRADE_VERBATIM, prov.GRADE_PARTIAL,
                                          prov.GRADE_ANCHORED}
        for entry in prov.entries():
            if entry.grade in prov.CANON_GRADES:
                assert entry.locator_kind != prov.LOCATOR_NONE, entry.entry_id
                assert entry.layer == prov.LAYER_L0, entry.entry_id
                assert entry.independent_sources >= 1, entry.entry_id

    def test_entries_are_derived_from_the_real_tables(self):
        """条目数必须跟着数据走，不是手写的清单。"""
        assert len(_entries(prov.BOARD_BAZI)) == len(rules_for("bazi"))
        assert len(_entries(prov.BOARD_ZIWEI)) == len(rules_for("ziwei"))
        assert len(_entries(prov.BOARD_ASTRO)) == len(rules_for("astro")) == 18
        assert len(_entries(prov.BOARD_TAROT)) == len(MEANINGS) == len(draw.CARDS)
        gua = _entries(prov.BOARD_GUA)
        hexagrams = [entry for entry in gua if entry.kind == prov.KIND_HEXAGRAM]
        readings = [entry for entry in gua if entry.kind == prov.KIND_READING]
        assert len(hexagrams) == len(texts.hexagram_names()) == 64
        assert len(readings) == len(prov.GUA_READING_TERMS)

    def test_layer_l1_is_empty_and_that_is_the_point(self):
        """L1 结构化库按 docs/62 §2-1 只读对照、文本不进仓库，所以恒为 0 条。"""
        assert not [entry for entry in prov.entries() if entry.layer == prov.LAYER_L1]


class TestTarotAndGuaNeverCountInK1OrK5:
    """D3：塔罗与卦一律不计入 K1/K5，且这件事由**字段**保证，不由约定保证。"""

    def test_only_boards_that_carry_locators_survive_the_filter(self):
        """P5-81 起星盘也进 K1（18 条都有 Tetrabiblos 段落键）；塔罗/卦仍然不进。"""
        for metric in prov.METRICS:
            boards = {entry.board for entry in prov.counted(prov.entries(), metric)}
            assert boards == set(prov.K1_BOARDS) == {
                prov.BOARD_BAZI, prov.BOARD_ZIWEI, prov.BOARD_ASTRO}, metric

    def test_tarot_and_gua_flags_are_off(self):
        for board in prov.K5B_BOARDS:
            for entry in _entries(board):
                assert entry.counts_in_k1 is False, entry.entry_id
                assert entry.counts_in_k5 is False, entry.entry_id

    def test_passing_tarot_entries_to_k1_counts_nothing(self):
        """正常路径：调用方**不需要**记得别传塔罗——传进来也进不了分母。"""
        assert prov.counted(_entries(prov.BOARD_TAROT), prov.METRIC_K1) == ()
        assert prov.counted(_entries(prov.BOARD_GUA), prov.METRIC_K5) == ()

    @pytest.mark.parametrize("metric,field", [(prov.METRIC_K1, "counts_in_k1"),
                                              (prov.METRIC_K5, "counts_in_k5")])
    def test_marking_one_tarot_entry_countable_turns_the_stats_red(self, metric, field):
        """反证：手动把某条塔罗标成"可计入"，统计必须**抛错**。

        为什么要求抛错而不是"过滤掉它"：过滤掉正是最坏的失败方式——数字看起来正常，
        只是少了一条，没有人会发现。字段被改坏时，唯一安全的反应是停下。
        """
        entry = next(item for item in _entries(prov.BOARD_TAROT)
                     if item.grade == prov.GRADE_VERBATIM)
        forged = replace(entry, **{field: True})
        # 字段本身确实"生效"了（否则下面的抛错可能只是别的原因造成的）
        assert prov.counts_flag(forged, metric) is True
        problems = forged.validate()
        assert problems, "把塔罗标成可计入却没有被 validate() 抓住"
        with pytest.raises(prov.ProvenanceError):
            prov.counted([forged], metric)

    def test_marking_one_gua_entry_countable_turns_the_stats_red(self):
        entry = _entries(prov.BOARD_GUA)[0]
        forged = replace(entry, counts_in_k5=True)
        assert prov.counts_flag(forged, prov.METRIC_K5) is True
        with pytest.raises(prov.ProvenanceError):
            prov.counted([forged], prov.METRIC_K5)

    def test_a_board_outside_the_policy_is_rejected(self):
        """`synastry` 不在板块表里——改成 `astro` 会变成"合法板块"，测不到这条纪律。"""
        entry = _entries(prov.BOARD_BAZI)[0]
        with pytest.raises(prov.ProvenanceError):
            prov.counted([replace(entry, board="synastry")], prov.METRIC_K1)

    def test_the_policy_still_matches_decision_d3(self):
        """政策表被改宽也要红：D3 是拍板结论，不是可调的参数默认值。"""
        assert prov.DECISION_D3_EXCLUDED == (prov.BOARD_TAROT, prov.BOARD_GUA)
        for board in prov.DECISION_D3_EXCLUDED:
            assert prov.STATS_POLICY[board] == (False, False), board

    def test_widening_the_policy_alone_is_caught_by_validate(self, monkeypatch):
        """反证：只把政策表改成"塔罗可计入"，条目自己就不再自洽——字段与政策不能各说各话。"""
        entry = _entries(prov.BOARD_TAROT)[0]
        monkeypatch.setitem(prov.STATS_POLICY, prov.BOARD_TAROT, (True, True))
        forged = replace(entry, counts_in_k1=True, counts_in_k5=True)
        problems = forged.validate()
        assert any("D3" in problem for problem in problems), problems
        with pytest.raises(prov.ProvenanceError):
            prov.counted([forged], prov.METRIC_K1)


class TestBaziAndZiweiReadTheExistingCitation:
    def test_k1_denominator_and_hits_match_the_literal_definition(self):
        """协议里的 K1 就是 K1 的字面定义，不许多算也不许少算。"""
        rules = [rule for kind in ("bazi", "ziwei", "astro") for rule in rules_for(kind)]
        literal = [rule.id for rule in rules
                   if rule.citation.paragraph.strip()
                   and rule.citation.paragraph.strip() != rule.citation.text.strip()]
        counted = prov.counted(prov.entries(), prov.METRIC_K1)
        assert len(counted) == len(rules)
        assert sorted(entry.entry_id for entry in counted if entry.locates_page) == sorted(literal)

    def test_grades_come_from_level_and_canonical_locator(self):
        """有原典坐标的条目：档位由**同向性判定**定，没判过的才退回「原典有落点」。

        P5-15 之前这条断言写的是"有一律 `原典有落点`"——那时八字/紫微的 61 条
        一条都没判过同向性。现在判过了（`docs/67`），档位跟着判定走：
        `支持`→原典直引、`弱支持`→原典部分支持、`反向`→反证入仓、`无对应`→落点不对题。
        断言改成"有判定就用判定、没判定退回 anchored"——**不是放宽**，是把
        "判定必须被用上"这件事钉住。
        """
        from engine.knowledge import direction

        judged_grades = {prov.GRADE_VERBATIM, prov.GRADE_PARTIAL,
                         prov.GRADE_REVERSE, prov.GRADE_OFFTOPIC}
        by_id = {entry.entry_id: entry for entry in
                 _entries(prov.BOARD_BAZI) + _entries(prov.BOARD_ZIWEI)
                 + _entries(prov.BOARD_ASTRO)}
        for rule in [r for kind in ("bazi", "ziwei", "astro") for r in rules_for(kind)]:
            entry = by_id[rule.id]
            if any(source.is_canonical for source in rule.citation.sources):
                expected = direction.grade_for(rule.id) or prov.GRADE_ANCHORED
                assert entry.grade == expected, rule.id
                if direction.grade_for(rule.id):
                    assert entry.grade in judged_grades, rule.id
                assert entry.layer == prov.LAYER_L0
                assert entry.locator_kind == prov.LOCATOR_PARAGRAPH
            else:
                assert entry.grade in (prov.GRADE_MNEMONIC, prov.GRADE_COMMON,
                                       prov.GRADE_DERIVED)
                assert entry.layer == prov.LAYER_L2

    def test_status_and_independent_sources_follow_the_citation(self):
        by_id = {entry.entry_id: entry for entry in
                 _entries(prov.BOARD_BAZI) + _entries(prov.BOARD_ZIWEI)
                 + _entries(prov.BOARD_ASTRO)}
        for rule in [r for kind in ("bazi", "ziwei", "astro") for r in rules_for(kind)]:
            entry = by_id[rule.id]
            assert entry.status == rule.citation.status
            books = {source.book.strip() for source in rule.citation.sources
                     if source.independent and source.book.strip()}
            assert entry.independent_sources == len(books)

    def test_the_paragraph_that_equals_the_mnemonic_is_not_a_locator(self):
        """口诀档把韵文本身当 `paragraph`：那不算书页级定位，协议里必须落"无"。"""
        by_id = {entry.entry_id: entry for entry in
                 _entries(prov.BOARD_BAZI) + _entries(prov.BOARD_ZIWEI)
                 + _entries(prov.BOARD_ASTRO)}
        for rule in [r for kind in ("bazi", "ziwei", "astro") for r in rules_for(kind)]:
            if rule.citation.paragraph.strip() == rule.citation.text.strip():
                assert by_id[rule.id].locator_kind == prov.LOCATOR_NONE
                assert by_id[rule.id].locates_page is False


class TestTarotKeepsItsOwnCoordinates:
    """塔罗的落点是校对页，不是段落——这正是不把它搬进 `Citation` 的理由。"""

    def test_three_grades_match_the_tarot_data(self):
        stated = reference.provenance_counts()
        assert stated == {prov.GRADE_VERBATIM: 10, prov.GRADE_PARTIAL: 32,
                          prov.GRADE_DERIVED: 36}
        assert sum(stated.values()) == len(MEANINGS) == 78
        tally = prov.summary()["tarot"]["by_grade"]
        for grade in (prov.GRADE_VERBATIM, prov.GRADE_PARTIAL, prov.GRADE_DERIVED):
            assert tally[grade] == stated[grade], grade

    def test_locators_are_correction_pages_and_never_paragraphs(self):
        """78 张牌全部有校对页坐标（P5-15 起；之前是 59 张）。

        **校对页不是书页级段落定位**：这条断言没变，也不许变——
        塔罗的坐标是 PDF 校对页，不是某书某卷某段，所以 `locates_page` 恒 False。
        """
        located = [entry for entry in _entries(prov.BOARD_TAROT)
                   if entry.locator_kind != prov.LOCATOR_NONE]
        assert len(located) == 78, "78 张牌全部有引文（P5-15 把 19 张 adapted 的判语也抽了进来）"
        for entry in located:
            assert entry.locator_kind == prov.LOCATOR_PAGE
            assert entry.locator.startswith("Page:The Pictorial Key to the Tarot.pdf/")
            assert entry.locates_page is False, "校对页不是书页级段落定位，不许冒充 K1"

    def test_supported_cards_are_cited_and_the_rest_are_draft(self):
        for entry in _entries(prov.BOARD_TAROT):
            if entry.grade in (prov.GRADE_VERBATIM, prov.GRADE_PARTIAL):
                assert entry.status == prov.STATUS_CITED
                assert entry.independent_sources == 1
                assert entry.layer == prov.LAYER_L0
            else:
                assert entry.status == prov.STATUS_DRAFT
                assert entry.independent_sources == 0
                assert entry.layer == prov.LAYER_L2

    def test_all_78_cards_have_a_text_coordinate(self):
        """文本层坐标（哪一页哪一节）78 张齐——但支持读法的只有 42 张，两件事分开记。

        42 = 原典直引 11 + 原典部分支持 31，与 `provenance_counts()` 同源；
        另外 36 张（12 张 weak + 5 divergent + 19 adapted）读了引文也不算原典支持。
        """
        entries = _entries(prov.BOARD_TAROT)
        assert len(entries) == 78
        assert all(entry.text_coordinate for entry in entries)
        assert prov.summary()["tarot"]["text_coordinates"] == 78

    def test_adapted_cards_have_a_quote_but_still_read_as_our_own(self):
        """19 张 adapted：**有**校对页坐标，但**仍然是**本工具推演。

        这是 P5-15 之后最容易被误解的一格，所以要单独立一条：
        "有引文"与"原典支持"是两件事。引文的作用是让读者看见原句讲的是什么、
        我们多说了哪一层；档位仍由 P4-5 的口径（三个正位关键词至少两个能指到）决定，
        而这 19 张一条也没到。
        """
        for card in reference.coverage()["adapted_cards"]:
            entry = next(item for item in _entries(prov.BOARD_TAROT)
                         if item.entry_id == f"tarot.{card}")
            assert entry.locator_kind == prov.LOCATOR_PAGE, card
            assert entry.grade == prov.GRADE_DERIVED, card
            assert entry.layer == prov.LAYER_L2, card


class TestGuaIsHonestAboutWhatItHas:
    """卦：64 卦有 url+revision，读法层一条落点都没有——这两个数必须分开出现。"""

    def test_all_64_hexagrams_have_text_coordinates(self):
        hexagrams = [entry for entry in _entries(prov.BOARD_GUA)
                     if entry.kind == prov.KIND_HEXAGRAM]
        assert len(hexagrams) == 64
        for entry in hexagrams:
            assert entry.text_coordinate is True, entry.entry_id
            assert entry.locator_kind == prov.LOCATOR_NONE, entry.entry_id
            assert entry.layer == prov.LAYER_L2
            assert entry.status == prov.STATUS_DRAFT

    def test_gua_reading_layer_has_zero_locators(self):
        part = prov.summary()["gua"]
        assert part["reading_locators"] == 0
        assert part["page_locators"] == 0
        # 文本层坐标 69/69，读法落点 0/69：两个数一起读才是实话
        assert part["text_coordinates"] == part["entries"] == 69

    def test_a_hexagram_without_a_source_url_is_not_text_coordinated(self, monkeypatch):
        """反证：把 `source_url` 抹掉，`text_coordinate` 必须跟着掉——它不是写死的 True。"""
        payload = texts._payload()
        target = payload["hexagrams"][0]
        monkeypatch.setitem(target, "source_url", "")
        prov._CACHE.pop(prov.BOARD_GUA, None)
        try:
            entry = next(item for item in prov.entries(prov.BOARD_GUA)
                         if item.entry_id == f"gua.{target['name']}")
            assert entry.text_coordinate is False
        finally:
            prov._CACHE.pop(prov.BOARD_GUA, None)

    def test_gua_structural_terms_are_real_anchor_keys(self):
        record = gua_record.build(gua_record.GuaRequest(
            method="数字卦", when="2026-11-30 15:22", place="北京",
            numbers=[8, 8, 1])).to_dict()
        anchors = set(record["anchors"])
        missing = [term for term in prov.GUA_STRUCTURAL_TERMS if term not in anchors]
        assert not missing, f"这些卦术语不在起卦记录的锚点里，等于凭空造词：{missing}"

    def test_gua_reading_terms_are_derived_from_the_engine(self):
        assert prov.GUA_READING_TERMS == tuple(meihua.RELATION_TONE)
        assert len(prov.GUA_TERMS) == len(set(prov.GUA_TERMS)), "卦术语里有重复"


class TestK5bDenominatorsAreSeparate:
    """K5b 的两条分母与 K5 不相交——这是 D3 的实质，不只是"另立一个指标"。"""

    def test_split_terms_keeps_tarot_and_gua_out_of_k5(self):
        k5, k5b = prov.split_terms(GLOSSARY)
        assert set(k5b) == set(prov.K5B_BOARDS) == {"tarot", "gua"}
        for board, names in k5b.items():
            assert not (set(names) & set(k5)), f"{board} 的术语还在 K5 分母里"
        # 塔罗分母就是术语表里 group="塔罗" 的那几个词（现算，不另抄一份）
        assert set(k5b["tarot"]) == {term for term, item in GLOSSARY.items()
                                     if item.get("group") == prov.TAROT_TERM_GROUP}

    def test_a_gua_term_that_enters_the_glossary_leaves_k5(self):
        """反证：卦术语一旦真进了术语表，K5 分母必须当场把它剔掉（而不是两边都算）。"""
        term = prov.GUA_STRUCTURAL_TERMS[0]
        fake = dict(GLOSSARY)
        fake[term] = {"plain": "测试用", "group": prov.GUA_TERM_GROUP}
        k5, _k5b = prov.split_terms(fake)
        assert term not in k5, "进了术语表的卦术语必须从 K5 分母里剔除，否则一个词算两次"
        assert term in prov.GUA_TERMS

    def test_a_new_tarot_term_moves_from_k5_to_k5b(self):
        fake = dict(GLOSSARY)
        fake["测试塔罗词"] = {"plain": "测试用", "group": prov.TAROT_TERM_GROUP}
        k5, k5b = prov.split_terms(fake)
        assert "测试塔罗词" not in k5
        assert "测试塔罗词" in k5b["tarot"]

    def test_board_terms_refuses_boards_that_belong_to_k5(self):
        for board in prov.K5_BOARDS:
            with pytest.raises(prov.ProvenanceError):
                prov.board_terms(board)
