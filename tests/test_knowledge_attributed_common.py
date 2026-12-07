"""标注式收录（D2）的守门测试：原书确实没有论断段的星，条目怎么收才不算冒充原典。

为什么要单独一个文件：`test_knowledge_sources.py` 守的是状态机的**通用**门槛，
而"标注式收录"是用户拍板的产品口径（D2），它有自己的四条硬要求，每条都得机器判：

1. `book` 必须是**泛称**（含 `ATTRIBUTION_MARKERS` 之一，且是登记过的泛称）；
2. `independent=False`：不许充当第二来源，永远不能让任何条目因此升到
   `corroborated` / `verified`；
3. `counter` 必须点名「原书未收 / 该卷只有安星法，无入命入限吉凶诀」；
4. K1 永远不认它，K6 必须看得见它。

每条正断言都配一条反证：用 `dataclasses.replace` 造出"下一个人最容易写出来的坏版本"，
断言它当场红。反证**不改模块常量、不 monkeypatch**：模块常量被测试改过的副作用会漏到
下一条测试里，那正是"测试自己制造假绿"的来源（同 `test_knowledge_metrics.py` 的理由）。

为什么反证要覆盖"给一条标注式来源补段落"：K1 的分子判据是「`paragraph` 非空且不等于
引文」，它**不查原典索引**。所以只要给这条泛称来源补一个像样的段落键，K1 就会 +1，
而"原书没有这段"这件事在 K1 上完全看不出来——这是本口径最容易被用来悄悄升档的口子。
"""

from __future__ import annotations

import importlib.util
from dataclasses import replace
from pathlib import Path

import pytest

from engine.knowledge import rules_for, sources
from engine.knowledge.schema import (ATTRIBUTION_MARKERS, LEVEL_COMMON,
                                     LEVEL_DERIVED, LEVEL_MNEMONIC, STATUS_CITED,
                                     STATUS_CORROBORATED, STATUS_RANK,
                                     STATUS_VERIFIED)

ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = ROOT / "_tools" / "knowledge_metrics.py"


def _load_metrics():
    spec = importlib.util.spec_from_file_location("knowledge_metrics_attributed",
                                                  METRICS_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


metrics = _load_metrics()

# 这批条目的 id **点名**，不靠"数出来是 3 条"：数字会随批次漂移，
# 而"哪三条是标注式收录"是产品口径，换一条就得同时改 counter 与文档。
ATTRIBUTED_IDS = {"zw.guchen.fude", "zw.hongluan.fuqi", "zw.kongwang.fude"}

# `counter` 里必须能读到的两件事：一是"原书未收"，二是"该卷只有安星法、
# 没有入命入限吉凶诀"。第二个用两组词各取一个即可（安星 / 入命 / 入限）。
MUST_NOT_HAVE = ("原书未收",)
WHAT_THE_BOOK_DOES_HAVE = ("安星",)


def _rules():
    # 星盘（P5-81）也进 K1；这里数的是"全表"，漏了它 K1 分母就对不上。
    return [rule for kind in ("ziwei", "bazi", "astro") for rule in rules_for(kind)]


def _by_id():
    return {rule.id: rule for rule in _rules()}


def _attributed_rules():
    """带标注式来源的条目（既有条目，不含构造用例）。"""
    return [rule for rule in _rules()
            if any(source.attributed_common for source in rule.citation.sources)]


# ── 1. 正断言：这批条目确实按标注式收录写 ──────────────────────────────────

class TestTheThreeEntriesAreLabelled:
    def test_the_attributed_set_is_exactly_these_ids(self):
        """点名：这 3 条是「原书未收」的那一批，多一条少一条都要改这里与 docs。

        为什么用集合而不是数字：数字挡不住"把别的条目也悄悄改成标注式"——
        那会让一条本来有落点的条目从 K1 里掉出去，而总数不变。
        """
        ids = {rule.id for rule in _attributed_rules()}
        assert ids == ATTRIBUTED_IDS, (
            f"标注式收录的条目变了：现 {sorted(ids)}，"
            "改这里之前先确认每一条都核过原书、且 counter 写明了「原书未收」")

    def test_book_is_a_generic_phrase_not_a_specific_title(self):
        """`book` 必须是泛称：写具体书名就是替那本书认领一句它没说过的话。"""
        for rule in _attributed_rules():
            source = rule.citation.sources[0]
            assert any(marker in source.book for marker in ATTRIBUTION_MARKERS), (
                rule.id, source.book)
            assert source.book in sources.ATTRIBUTED_BOOKS, (
                f"{rule.id} 的泛称 {source.book!r} 没有登记在 "
                "sources.ATTRIBUTED_BOOKS：泛称不许随手拼，否则"
                "「紫微斗數系通行说法（據紫微斗數全書）」这种写法就能绕过去")
            for token in ("卷", "页", "第", "全書"):
                assert token not in source.book, (rule.id, source.book)

    def test_source_is_never_an_independent_source(self):
        """独立源这条是**最容易被改回去**的：改成 True 就能凑第二来源。"""
        for rule in _attributed_rules():
            source = rule.citation.sources[0]
            assert source.attributed_common is True, rule.id
            assert source.independent is False, rule.id
            assert source.validate() == [], (rule.id, source.validate())

    def test_source_declares_no_locator_and_no_text(self):
        """不许有段落、引文、坐标：它恰恰是"查过、原书里没有"的那一类。"""
        for rule in _attributed_rules():
            source = rule.citation.sources[0]
            assert source.paragraph == "", rule.id
            assert source.quote == "", rule.id
            assert source.is_canonical is False, rule.id
            assert source.retrieved is False, rule.id
            assert source.lineage == "", rule.id

    def test_level_and_status_stay_at_the_floor(self):
        """档位只能是「通行说法」、状态只能停在 cited 或更弱。"""
        for rule in _attributed_rules():
            citation = rule.citation
            assert citation.level == LEVEL_COMMON, rule.id
            assert STATUS_RANK[citation.status] <= STATUS_RANK[STATUS_CITED], rule.id
            assert citation.verified is False, rule.id
            assert citation.status != STATUS_VERIFIED, rule.id

    def test_one_source_only(self):
        """标注式来源必须独占来源链：混进真来源就会两头都被美化（见 schema 注释）。"""
        for rule in _attributed_rules():
            assert len(rule.citation.sources) == 1, rule.id

    def test_counter_names_what_the_original_book_lacks(self):
        """`counter` 必须点名「原书未收」与「该卷只有安星法，无入命入限吉凶诀」。

        为什么落在 counter 而不是 claim：claim 是断语（受 docs/62 §7 保护，不许改），
        出处缺口属于"读者必须知道的反证"，counter 就是反例栏。
        """
        for rule in _attributed_rules():
            text = rule.counter
            for marker in MUST_NOT_HAVE:
                assert marker in text, f"{rule.id} 的 counter 没点名 {marker!r}"
            assert any(marker in text for marker in WHAT_THE_BOOK_DOES_HAVE), (
                f"{rule.id} 的 counter 没写清原书那卷只有什么（至少要出现 "
                f"{WHAT_THE_BOOK_DOES_HAVE} 之一）")
            assert any(marker in text for marker in ("入命", "入限")), (
                f"{rule.id} 的 counter 没写清原书缺的是哪一类论断（入命/入限吉凶诀）")
            assert any(marker in text for marker in ATTRIBUTION_MARKERS), (
                f"{rule.id} 的 counter 没交代书名为什么是泛称")

    def test_the_derived_entry_is_not_filed_as_attributed_common(self):
        """`zw.kong.palace.ming` 是**本工具推演**，不是「通行说法」。

        把一条自撰读法改成标注式通行说法，不是"如实标注"，而是给它抬一档权威；
        它该在 K6 的"自撰"一栏里，而不是"通行说法但无落点"里。
        """
        rule = _by_id()["zw.kong.palace.ming"]
        assert rule.citation.level == LEVEL_DERIVED, rule.citation.level
        assert not any(source.attributed_common
                       for source in rule.citation.sources), "自撰条目不许挂泛称来源"


# ── 2. 反证：每一条升档路径都必须当场红 ────────────────────────────────────

class TestUpgradePathsAreRejected:
    """反证的写法统一：拿真实的泛称来源 `replace` 出一个坏版本，断言 `validate()` 红。"""

    @staticmethod
    def _cite(source, level: str = LEVEL_COMMON):
        return sources.cite("测试用法的一句话。", level, source)

    def test_a_specific_book_name_is_rejected(self):
        """把 `book` 改成《紫微斗數全書》= 冒充原典，当场红。"""
        fake = replace(sources.ZIWEI_TONGXING, book="紫微斗數全書")
        problems = fake.validate()
        assert any("泛称" in problem for problem in problems), problems
        # 依据侧也必须红：Source 合法不合法，Citation 不许自己放行
        assert self._cite(fake).validate(), "来源冒充原典，依据侧却过了"

    def test_marker_only_whitelist_is_checked_by_the_registry(self):
        """塞进具体书名的"伪泛称"由登记表挡：它含标记，但不在 `ATTRIBUTED_BOOKS` 里。"""
        fake = replace(sources.ZIWEI_TONGXING,
                       book=f"{sources.ZIWEI_TONGXING.book}（據紫微斗數全書）")
        assert any(marker in fake.book for marker in ATTRIBUTION_MARKERS)
        assert fake.book not in sources.ATTRIBUTED_BOOKS, (
            "这条反证的前提是登记表里没有它；若哪天登记了，请换一个写法再造反例")
        # `Source.validate()` 只看字段、不认登记表（schema 不依赖语料层），
        # 所以真正的拦口是上面那条 `in ATTRIBUTED_BOOKS` 的断言与
        # `test_knowledge_sources.py` 的书名白名单——两处都必须红。此处断言白名单口径：
        from engine.knowledge import canon
        allowed = set(canon.SLUG_BY_BOOK) | {source.book for source in sources.SOURCES}
        assert fake.book not in allowed, "伪泛称必须落在书名白名单之外"

    def test_independent_true_is_rejected(self):
        """改回 `independent=True`：一条标注式 + 一本真书就能凑 corroborated。"""
        fake = replace(sources.ZIWEI_TONGXING, independent=True)
        problems = fake.validate()
        assert any("independent 必须为 False" in problem for problem in problems), problems

    def test_two_generic_books_cannot_corroborate(self):
        """两条泛称互证仍是自证：corroborated 要求 ≥2 个**独立**来源。"""
        other = replace(sources.ZIWEI_TONGXING, book="子平通行读法")
        citation = sources.cite_many("测试用法的一句话。", LEVEL_COMMON,
                                     sources.ZIWEI_TONGXING, other,
                                     status=STATUS_CORROBORATED)
        problems = citation.validate()
        assert problems
        assert any("至少" in problem for problem in problems), (
            "两条泛称被判成两个独立来源了", problems)

    def test_a_paragraph_would_inflate_k1_so_the_schema_forbids_it(self):
        """**K1 的口子**：给它一个段落键，K1 分子就会 +1。

        判据写在这里而不是别处：`knowledge_metrics.compute()` 的 K1 只看
        「`paragraph` 非空且不等于引文」，不查原典索引——所以"给它补个段落"
        是让这批条目混进 K1 最省力的一步。字段侧必须先把这一步拦住，
        下面两句同时断言"拦住了"与"不拦会怎样"。
        """
        real = _by_id()["zw.kongwang.fude"]
        fake = replace(sources.ZIWEI_TONGXING, paragraph="卷一·安孤辰寡宿訣")
        assert any("段落定位" in problem for problem in fake.validate()), (
            "标注式来源带着段落却通过了 Source.validate()")
        citation = sources.cite(real.citation.text, LEVEL_COMMON, fake)
        # K1 的字面判据（与 `_tools/knowledge_metrics.py` 里那段一致）：
        would_count = bool(citation.paragraph.strip()) \
            and citation.paragraph.strip() != citation.text.strip()
        assert would_count is True, (
            "反证失效：这段构造并没有让 K1 判据为真，那就证明不了 schema 拦的是这个口子")

    def test_coordinates_quotes_and_text_are_rejected(self):
        """补 url/revision、补引文、改 retrieved：每一种都会让它"看起来像原典"。

        断言里要同时出现「标注式收录」与各自的关键词：只断言关键词的话，
        url/revision/collation 那三种会被**既有**的"半张坐标"规则拦下，
        于是这条测试会在"标注式判据被删掉"的情况下依然绿——那就是假绿。
        """
        for fake, keyword in (
            (replace(sources.ZIWEI_TONGXING,
                     url="https://zh.wikisource.org/wiki/x"), "原典落点"),
            (replace(sources.ZIWEI_TONGXING, revision="123456"), "原典落点"),
            (replace(sources.ZIWEI_TONGXING, collation="電子本"), "原典落点"),
            (replace(sources.ZIWEI_TONGXING, quote="空亡入限破田庄"), "quote"),
            (replace(sources.ZIWEI_TONGXING, retrieved=True), "retrieved"),
            (replace(sources.ZIWEI_TONGXING, lineage="紫微斗數全書系"), "lineage"),
        ):
            problems = fake.validate()
            assert any(keyword in problem for problem in problems), (keyword, problems)
            assert any("标注式收录" in problem for problem in problems), (
                f"{keyword} 这一例是被别的规则拦下的，标注式判据没有生效", problems)

    def test_changing_the_level_hides_it_from_k6_so_it_is_rejected(self):
        """改成口诀档会让它从 K6 的「通行说法但无落点」里消失——那正是美化。"""
        for level in (LEVEL_MNEMONIC, LEVEL_DERIVED):
            problems = self._cite(sources.ZIWEI_TONGXING, level).validate()
            assert any(LEVEL_COMMON in problem for problem in problems), (level, problems)

    def test_mixing_with_a_real_source_is_rejected(self):
        """混进一个真实来源：主源把 book/paragraph 指向那本书，K1 照常计数、K6 看不见。"""
        real_source = _by_id()["zw.ziwei.ming"].citation.sources[0]
        citation = sources.cite_many("测试用法的一句话。", LEVEL_COMMON,
                                     real_source, sources.ZIWEI_TONGXING)
        problems = citation.validate()
        assert any("独占来源链" in problem for problem in problems), problems

    def test_the_factory_refuses_an_unmarked_source(self):
        """工厂只收已标记的泛称：拿它去包一条真书来源，当场炸。"""
        with pytest.raises(ValueError, match="不是标注式收录"):
            sources.attributed_common("测试用法的一句话。", sources.ZIWEI_QUANSHU)

    def test_factory_output_is_valid(self):
        """正向对照：正常用法必须合法，否则上面的"会拦"就成了"什么都拦"。"""
        citation = sources.attributed_common("测试用法的一句话。")
        assert citation.validate() == []
        assert citation.book == sources.ZIWEI_TONGXING.label
        assert citation.paragraph == ""


# ── 3. 指标：K1 不认它、K6 必须看见它（全部现算，不写字面数） ──────────────

class TestMetricsStayHonest:
    def test_k1_numerator_never_counts_the_attributed_entries(self):
        """K1 的分子里不能有这 3 条：它们的 `paragraph` 必须是空的。

        "这批改动没有改变 K1 分子"在这里的直接机制就是这一条：K1 判据要求
        `paragraph` 非空，而标注式来源的 `paragraph` 一律为空（schema 拦着不让填）。
        """
        report = metrics.compute()
        attributed_ids = {rule.id for rule in _attributed_rules()}
        assert attributed_ids, "反证：这批条目必须还在表里，否则这条测试是空的"
        counted = set(report["K1"]["ids"])
        assert not (counted & attributed_ids), (
            f"这些标注式条目被算进 K1 了：{sorted(counted & attributed_ids)}")

        # 现算的恒等式：K1 分子 = 分母里"段落非空且不等于引文、且同向性判定不是不对题"的那些。
        # 不写 56/52 这样的字面数——数字会随批次变，判据不会。
        offtopic = set(report["K1"]["offtopic"])
        expected = {rule.id for rule in _rules()
                    if rule.citation.paragraph.strip()
                    and rule.citation.paragraph.strip() != rule.citation.text.strip()
                    and rule.id not in offtopic}
        assert counted == expected
        assert report["K1"]["total"] == len(_rules())

    def test_k6_lists_every_attributed_entry(self):
        """K6 的「通行说法但无落点」必须逐条点名这 3 条——不许被平均成一句话。"""
        report = metrics.compute()
        attributed_ids = {rule.id for rule in _attributed_rules()}
        listed = set(report["K6"]["common_no_locator_ids"])
        assert attributed_ids <= listed, (
            f"这些条目在 K6 里看不见了：{sorted(attributed_ids - listed)}")
        assert report["K6"]["common_no_locator"] == len(listed)

    def test_the_derived_entry_is_still_counted_as_derived(self):
        """自撰那条仍在 K6 的"自撰"栏里，不许被挪进"通行说法但无落点"来凑数。"""
        report = metrics.compute()
        derived = set(report["K6"]["derived_ids"])
        assert "zw.kong.palace.ming" in derived, "自撰条目从 K6 的自撰栏里掉了"
        assert not (derived & {rule.id for rule in _attributed_rules()}), (
            "标注式条目被算成自撰了：两栏都数它等于重复计数")

    def test_k2_does_not_count_the_generic_book_as_an_independent_one(self):
        """K2 的独立来源分桶不许把泛称算成"1 部书"。"""
        report = metrics.compute()
        assert sources.ZIWEI_TONGXING.book in report["K2"]["non_independent_books"]
        for rule in _attributed_rules():
            independent_books = {source.book for source in rule.citation.sources
                                 if source.book.strip() and source.independent}
            assert not independent_books, (rule.id, independent_books)


# ── 4. 全局不变量：不许自称核过原文 ────────────────────────────────────────

class TestNobodyClaimsVerified:
    def test_verified_flag_agrees_with_status_everywhere(self):
        """`verified` 只是 `status` 的快捷键；两边不一致就是"自称核过"。

        这条是既有全局不变量（`test_knowledge.py` 的 `test_nobody_claims_...` 与
        `schema.Citation.validate()`）的独立复述：加字段之后它必须仍然成立。
        """
        for rule in _rules():
            citation = rule.citation
            assert citation.verified == (citation.status == STATUS_VERIFIED), rule.id
            assert citation.validate() == [], (rule.id, citation.validate())

    def test_no_attributed_entry_claims_verified_or_corroborated(self):
        for rule in _attributed_rules():
            assert rule.citation.status not in (STATUS_CORROBORATED, STATUS_VERIFIED), (
                f"{rule.id} 是泛称收录却报 {rule.citation.status}：那就是把它当成了独立来源")
            assert rule.citation.verified is False, rule.id

    def test_the_upgrade_would_be_machine_detectable(self):
        """反证：若有人把某条标注式条目的状态改成 verified，校验必须红。

        用真实来源造一条 verified 依据，断言它不是空的——否则"不许 verified"
        就只是口头约定，说明不了任何东西。
        """
        citation = sources.cite("测试用法的一句话。", LEVEL_COMMON,
                                sources.ZIWEI_TONGXING, status=STATUS_VERIFIED)
        problems = citation.validate()
        assert problems, "一条只有泛称来源的依据被判成 verified 却没人拦"
        assert any("标注式收录" in problem or "至少" in problem for problem in problems), (
            problems)
