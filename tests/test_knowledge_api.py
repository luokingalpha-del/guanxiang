"""知识库台账端点（`GET /api/knowledge`）：页面内容必须与 `engine/knowledge` 的真表一致。

这条测试防两种退化，两种都会让这一页从台账变成宣传页：

1. **清单被抄成常量**：49 条、39 通行说法、8 口诀……一旦在别处另写一份，
   改了真表页面也不会变，于是"我们的现状"变成一句谁都不用负责的话。
   所以这里的每个数字都与 `knowledge.rules_for()` / `knowledge.stats()` 现算比对。
2. **缺口被写死成一句免责声明**："尚未核校原文"这种固定句，在真补上第二个独立来源那天
   仍然会显示——于是没人知道该更新哪一行。所以最后一条断言：**改一条条目的出处状态，
   缺口数字与状态分布必须同时变化**（构造样例喂纯函数 `build_payload`，不动真表）。
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.routes.knowledge import build_payload
from engine import knowledge
from engine.knowledge.schema import (Citation, LEVELS, STATUSES, STATUS_RANK,
                                     STATUS_VERIFIED, Source)

BANNED = ("典籍原文", "古籍记载", "有据可查")

# 构造用例的书名必须一眼看出是假的：否则下一个人会把它们当成真书去核对
BOOK_A = "测试样书甲"
BOOK_B = "测试样书乙"
EDITION = "构造用例，非真实出版物"

KINDS = ("ziwei", "bazi", "astro")


def _all_rules() -> tuple:
    return tuple(rule for kind in KINDS for rule in knowledge.rules_for(kind))


def _rules_by_system() -> dict[str, tuple]:
    return {kind: knowledge.rules_for(kind) for kind in KINDS}


def _src(book: str, paragraph: str = "") -> Source:
    """构造用例来源：P4-1 起站 verified 必须有原典落点，所以四件套一起给。

    url 用保留域名 `example.invalid`：它是测试替身，不是真出处。
    """
    return Source(book=book, edition=EDITION, paragraph=paragraph,
                  url=f"https://example.invalid/{book}", retrieved=True,
                  revision="1001", retrieved_at="2026-01-01T00:00:00Z",
                  collation="電子本", lineage=f"{book}系",
                  quote="測試用原文，非任何真實古籍。")


@pytest.fixture()
def client():
    return TestClient(create_app())


@pytest.fixture()
def payload(client):
    response = client.get("/api/knowledge")
    assert response.status_code == 200
    return response.json()


class TestEveryEntryIsOnThePage:
    def test_no_entry_is_dropped_or_duplicated(self, payload):
        """49 条一条不漏，且没有一条被登记两次。"""
        returned = [item["id"] for item in payload["items"]]
        assert sorted(returned) == sorted(rule.id for rule in _all_rules())
        assert len(returned) == len(set(returned))

    def test_counts_match_engine_stats(self, payload):
        """按体系的计数必须等于 `knowledge.stats()`：同一个数不许有两种说法。"""
        assert payload["counts"]["by_system"] == knowledge.stats()

    def test_total_equals_the_sum_of_both_dimensions(self, payload):
        total = payload["counts"]["total"]
        assert total == sum(payload["counts"]["by_level"].values())
        assert total == sum(payload["counts"]["by_status"].values())
        assert total == sum(row["total"] for row in payload["counts"]["by_system"].values())

    def test_cross_tab_sums_back_to_the_totals(self, payload):
        """三层交叉（体系 × 档位 × 状态）不能自己长腿：加回来必须等于总计。"""
        counted = sum(value
                      for levels in payload["counts"]["cross"].values()
                      for statuses in levels.values()
                      for value in statuses.values())
        assert counted == payload["counts"]["total"]

    def test_status_and_level_meta_cover_every_tier(self, payload):
        """四档状态与三档依据各有一份口径说明；少一档前台就会出现没有解释的标签。"""
        assert [entry["value"] for entry in payload["statuses"]] == list(STATUSES)
        assert [entry["value"] for entry in payload["levels"]] == list(LEVELS)
        for entry in payload["statuses"] + payload["levels"]:
            assert entry["criteria"].strip(), entry["value"]
            assert entry["count"] >= 0

    def test_status_rank_and_outbound_come_from_the_state_machine(self, payload):
        for entry in payload["statuses"]:
            assert entry["rank"] == STATUS_RANK[entry["value"]]
            assert entry["outbound"] is (entry["value"] != "draft")


class TestItemFieldsAreCheckable:
    def test_every_item_carries_a_human_readable_condition(self, payload):
        """命中条件必须是人话：谓词名漏翻译时 `_when_label` 会抛错，这里兜住空串。"""
        for item in payload["items"]:
            assert item["when_summary"].strip(), item["id"]
            assert "(" not in item["when_summary"], item["id"]   # 不许漏出谓词元组
            assert item["claim"].strip() and item["counter"].strip(), item["id"]

    def test_item_sources_come_from_the_citation(self, payload):
        """来源链是 `Citation.sources` 的逐字快照，不许在接口层另编一份。"""
        by_id = {rule.id: rule for rule in _all_rules()}
        for item in payload["items"]:
            rule = by_id[item["id"]]
            assert item["level"] == rule.citation.level
            assert item["status"] == rule.citation.status
            assert item["status_rank"] == STATUS_RANK[rule.citation.status]
            assert [source["label"] for source in item["sources"]] == \
                [source.label for source in rule.citation.sources]


class TestLayerAttribution:
    """三层归属（P4-8）：原典／语料／自撰必须由来源自己的字段判，不许按书名白名单猜。"""

    def test_every_source_declares_a_known_layer(self, payload):
        allowed = {"原典", "语料", "自撰"}
        for item in payload["items"]:
            for source in item["sources"]:
                assert source["layer"] in allowed, (item["id"], source["layer"])
                assert source["layer_label"], (item["id"], source["book"])

    def test_layer_follows_the_coordinates_not_the_book_name(self, payload):
        """有 url+revision 才算原典；出处是自己那本才是自撰；其余一律语料。

        这条反证的是"按书名打标"的写法：`紫微斗數全書` 既有挂上卷次的原典条目，
        也有只有书名的语料条目（天刑/红鸾/孤辰/空亡那 4 条），按书名打标会把它们混成一类。
        """
        by_id = {rule.id: rule for rule in _all_rules()}
        seen = set()
        for item in payload["items"]:
            for source, original in zip(item["sources"], by_id[item["id"]].citation.sources):
                expected = ("原典" if original.is_canonical
                            else "自撰" if original.book == "本工具结构推演"
                            else "语料")
                assert source["layer"] == expected, (item["id"], source["book"])
                seen.add(expected)
        assert seen == {"原典", "语料", "自撰"}, f"三层应各自有样本，实际只有 {seen}"

    def test_one_book_can_have_two_layers_at_once(self, payload):
        """同一本书在"有落点"和"只有书名"两种状态下必须落在不同层。

        P4-8 写这条时靠的是真数据：`紫微斗數全書` 同时有 24 条挂卷次的与 4 条只有书名的。
        **回填轮把这 4 条搬走了**（查明那几颗星在原书里根本没有论断段，出处改成
        `紫微斗數系通行说法`），于是"真数据里有一本书跨两层"这个前提不存在了。

        判据没变，改的是取证方式：用一个**构造出来的同书两源**直接打在判层函数上——
        书名相同、坐标不同，必须落到不同层。这比靠真数据盯更严：
        将来谁把 `_layer_of` 改成按书名查表，这条立刻红。
        """
        from api.routes.knowledge import _layer_of
        from engine.knowledge.schema import Source

        book = "紫微斗數全書"
        with_locator = Source(book=book, edition="维基文库电子本，未与影印本对校",
                             retrieved=True, paragraph="卷一·问紫微星所主若何？",
                             quote="紫微屬土", url="https://zh.wikisource.org/wiki/紫微斗數全書/卷一",
                             revision=850734, retrieved_at="2026-11-30T00:00:00Z",
                             collation="電子本")
        without = Source(book=book, edition="通行本，未校勘", retrieved=False)
        layers = {_layer_of(with_locator), _layer_of(without)}
        assert layers == {"原典", "语料"}, layers

        # 真数据这一侧也不许出现"同一坐标状态被判成两个层"的漂移
        by_id = {rule.id: rule for rule in _all_rules()}
        for item in payload["items"]:
            for source, original in zip(item["sources"], by_id[item["id"]].citation.sources):
                assert (source["layer"] == "原典") == original.is_canonical, (
                    item["id"], source["book"], source["layer"])


class TestTransparencyListsIds:
    """K6 逐条可见：自撰条目与"通行说法但无落点"的条目必须**点名**，不能只给一个数。"""

    def test_derived_ids_match_the_table(self, payload):
        expected = sorted(rule.id for rule in _all_rules()
                          if rule.citation.level == "本工具推演")
        assert payload["transparency"]["derived"]["ids"] == expected
        assert payload["transparency"]["derived"]["count"] == len(expected)

    def test_common_without_locator_ids_match_the_table(self, payload):
        expected = sorted(rule.id for rule in _all_rules()
                          if rule.citation.level == "通行说法"
                          and not rule.citation.paragraph.strip())
        assert payload["transparency"]["common_without_locator"]["ids"] == expected
        assert payload["transparency"]["common_without_locator"]["count"] == len(expected)

    def test_each_list_says_what_it_means(self, payload):
        """给了 id 就得说清"这些 id 意味着报告里不许怎么写"，否则读者只看到一串符号。"""
        for key in ("derived", "common_without_locator"):
            block = payload["transparency"][key]
            assert len(block["note"]) >= 20, key
            assert "不许" in block["note"] or "必须" in block["note"], key


class TestSourceListIsDeduped:
    def test_one_row_per_book_and_edition(self, payload):
        keys = [(row["book"], row["edition"]) for row in payload["sources"]]
        assert len(keys) == len(set(keys))

    def test_rows_cover_exactly_the_books_in_the_table(self, payload):
        expected = {(source.book, source.edition)
                    for rule in _all_rules() for source in rule.citation.sources}
        returned = {(row["book"], row["edition"]) for row in payload["sources"]}
        assert returned == expected

    def test_each_row_lists_the_entries_that_cite_it(self, payload):
        rules = _all_rules()
        for row in payload["sources"]:
            expected = [rule.id for rule in rules
                        if any(source.book == row["book"] and source.edition == row["edition"]
                               for source in rule.citation.sources)]
            assert sorted(row["items"]) == sorted(expected), row["book"]
            assert row["count"] == len(expected)

    def test_rows_sum_to_one_row_per_citation(self, payload):
        """一行只算一次：行计数之和＝(条目, 书, 版本) 三元组的个数。

        P5-22 之前这条写的是「＝来源实例数」，隐含"每条条目的每个书只出现一次"。
        `bz.ditian.tongguan` 变成"同书两段合引"之后这个前提破了：它有两个 `Source`、
        同一个 book，而来源表按 (book, edition) 分行、每行按条目去重，于是
        实例数是 66、行计数之和是 65。
        新的判据比原来更严格——它明说"同一本书在同一行只算一次"，
        把"同书两段不该在来源表里重复计数"这件事变成断言，而不是让它悄悄差 1。
        """
        pairs = {(rule.id, source.book, source.edition)
                 for rule in _all_rules() for source in rule.citation.sources}
        assert sum(row["count"] for row in payload["sources"]) == len(pairs)

    def test_books_without_text_have_no_paragraph(self, payload):
        """没拿到文本的书不可能有段落落点——有的话就是编的。"""
        for row in payload["sources"]:
            if not row["retrieved"]:
                assert row["paragraphs"] == [], row["book"]
            if row["paragraph_is_text"]:
                # 段落等于正文本身：那是口诀的韵文，不是书页，仍算不上落点
                assert row["paragraphs"], row["book"]


class TestGapsAreComputed:
    def test_every_gap_states_a_fact_with_a_number(self, payload):
        assert payload["gaps"], "缺口是这一页最重要的字段，不许为空"
        for gap in payload["gaps"]:
            assert gap["title"].strip() and gap["need"].strip(), gap["key"]
            assert any(char.isdigit() for char in gap["statement"]), gap["key"]

    def test_gap_numbers_are_recounted_from_the_table(self, payload):
        """把缺口数字在测试里独立数一遍：接口里的数若是手写的，这里就对不上。"""
        rules = _all_rules()
        total = len(rules)
        gaps = {gap["key"]: gap for gap in payload["gaps"]}

        with_locator = sum(1 for rule in rules
                           if any(source.paragraph.strip()
                                  and source.paragraph != rule.citation.text
                                  for source in rule.citation.sources))
        # P5-22：缺口判据是"独立来源的 distinct book 数 < 2"，不是"来源个数 == 1"。
        # 复算必须用同一个判据，否则这条测试只是把接口的实现抄了一遍。
        single = sum(1 for rule in rules
                     if len({source.book for source in rule.citation.sources
                             if source.independent and source.book.strip()}) < 2)
        pending = sum(1 for rule in rules
                      if any(not source.retrieved for source in rule.citation.sources))

        assert gaps["page_locator"]["counts"]["with_locator"] == with_locator
        assert f"{with_locator}/{total}" in gaps["page_locator"]["statement"]
        assert gaps["single_source"]["counts"]["single_source"] == single
        assert gaps["unretrieved_books"]["counts"]["pending_items"] == pending
        assert gaps["independent_sources"]["counts"]["total"] == total

    def test_gaps_follow_the_data(self):
        """核心断言：把一条改成「已核原文」，缺口与分布必须一起变。

        用构造样例喂纯函数 `build_payload`，不 monkeypatch 真表——
        真表被改过就该是不可见的副作用，这类测试不该有。
        """
        before = {gap["key"]: gap for gap in build_payload(_rules_by_system())["gaps"]}
        # P4 起可能有条目已经有两条来源 / 有落点 / 已是 verified（八字那三条），
        # 所以每个基线都按真表现算，不写死 0——写死 0 就等于宣布"我们永远停在 P3"，
        # 而那正是 P4 要改的事。反过来也不能把断言放宽成"变多就行"：
        # 这里逐项断言"恰好 +1"，改动一条就得让每个缺口都动一格。
        baseline = sum(1 for rule in _all_rules()
                       if len({source.book for source in rule.citation.sources}) >= 2)
        baseline_locators = before["page_locator"]["counts"]["with_locator"]
        baseline_verified = before["status_ceiling"]["counts"].get(STATUS_VERIFIED, 0)

        # 挑一条**目前没有落点**的条目来替换：只有它从 0 变 1，缺口才会 +1。
        # 不能固定拿 `rules_for("ziwei")[0]`——P4-2 起紫微陆续挂上落点，
        # 固定挑第一条会让"已挂落点的那条被替换成另一条已挂落点的"变成 0 变化，
        # 而测试要证明的是"多一条有落点的，缺口就多一格"。
        def _has_locator(rule) -> bool:
            return any(source.paragraph.strip() and source.paragraph != rule.citation.text
                       for source in rule.citation.sources)

        pool = [rule for rule in knowledge.rules_for("ziwei") if not _has_locator(rule)]
        pool += [rule for rule in knowledge.rules_for("bazi") if not _has_locator(rule)]
        if not pool:
            pytest.skip("每条都已挂落点：本测试要的「从无到有」前提已不存在")
        original = pool[0]
        confirmed = replace(original, citation=Citation(
            level=original.citation.level,
            text=original.citation.text,
            book=_src(BOOK_A).label,
            verified=True,
            sources=(_src(BOOK_A, "甲-1"), _src(BOOK_B, "乙-9")),
            status=STATUS_VERIFIED,
            paragraph="甲-1",
        ))
        # 构造的样例自己也必须过状态机：否则测的是"伪造的 verified"
        assert confirmed.citation.validate() == []

        # 按 id 原位替换（原条目可能落在任一体系里，且不再假定是第 0 条）
        patched = {system: tuple(confirmed if rule.id == original.id else rule
                                 for rule in rules)
                   for system, rules in _rules_by_system().items()}
        after_payload = build_payload(patched)
        after = {gap["key"]: gap for gap in after_payload["gaps"]}

        assert before["independent_sources"]["counts"]["with_two_books"] == baseline
        assert after["independent_sources"]["counts"]["with_two_books"] == baseline + 1

        assert after["page_locator"]["counts"]["with_locator"] == baseline_locators + 1

        # 只有"一条来源"的条数要减 1（P4 起本来就不是全部单源，见上面的基线说明）
        baseline_single = before["single_source"]["counts"]["single_source"]
        assert after["single_source"]["counts"]["single_source"] == baseline_single - 1
        assert after["single_source"]["counts"]["total"] == \
            before["single_source"]["counts"]["total"]

        # 状态分布与最高档位同样跟着动，而不是只改一句话
        assert after["status_ceiling"]["counts"][STATUS_VERIFIED] == baseline_verified + 1
        assert after_payload["counts"]["by_status"][STATUS_VERIFIED] == baseline_verified + 1
        # 条目数没变，只是其中一条的出处状态变了
        assert after_payload["counts"]["total"] == sum(before["status_ceiling"]["counts"].values())


class TestCopyHasNoSelfPraise:
    def test_meta_copy_avoids_banned_words(self, payload):
        """口径与缺口都是我们自己的措辞，一个禁用词都不许有（数据字段另论）。"""
        copy = [entry["criteria"] for entry in payload["statuses"] + payload["levels"]]
        for gap in payload["gaps"]:
            copy += [gap["title"], gap["statement"], gap["need"]]
        for text in copy:
            for word in BANNED:
                assert word not in text, (word, text)
