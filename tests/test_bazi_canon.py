"""八字三条 `verified` 的守门测试（P4-3）。

这三条是全项目**唯一**能站在 `verified` 上的条目（docs/62 §3：八字是四个板块里
唯一有三部独立著作的），所以它们值得一组专门的断言。这里守四件事：

1. **档位不是自称**：`status == "verified"` 的条目的 `validate()` 必须空——
   两个独立来源、book 两两不同、谱系写明且不全同、每本都有段落定位与坐标；
2. **坐标能重取**：`paragraph` 必须是原典索引里的键，`quote` 必须能在快照里 `in` 到，
   sha256 要对得上（`canon.verify_entry` 是三方核对，不是"键存在就算"）；
3. **数量不许悄悄长**：`verified` 的集合就是这三条。多一条就得改这份清单，
   逼着改的人说明"新升档的那条凭什么"；
4. **口诀留在链上但不顶数**：`bz.kuigang` 的韵文来源 `independent=False`，
   它解释表格来历，不参与"两个独立来源"的计数。

第 3 条是这份文件存在的主要理由：`verified` 是这个项目里最容易被"顺手改成 True"的字段。
"""

from __future__ import annotations

import pytest

from engine import knowledge
from engine.knowledge import canon, sources
from engine.knowledge.schema import (COLLATION_ELECTRONIC, QUOTE_LIMIT,
                                     STATUS_CITED, STATUS_VERIFIED)

VERIFIED_IDS = ("bz.qisha.yuegan", "bz.zhengguan.yuegan", "bz.kuigang")
# (id, 期望的两本书, 期望的档位)
EXPECTED = {
    "bz.zhengguan.yuegan": (("三命通會", "淵海子平"), "通行说法"),
    "bz.qisha.yuegan": (("三命通會", "淵海子平"), "通行说法"),
    "bz.kuigang": (("三命通會", "淵海子平"), "口诀"),
}


def _bazi() -> dict[str, object]:
    return {rule.id: rule for rule in knowledge.rules_for("bazi")}


def _verified() -> list:
    return [rule for rule in knowledge.rules_for("bazi")
            if rule.citation.status == STATUS_VERIFIED]


def test_exactly_three_entries_are_verified():
    """升档清单是白名单：改它就得改这份测试，改的人必须说清凭什么。"""
    assert sorted(rule.id for rule in _verified()) == sorted(VERIFIED_IDS)
    assert all(rule.id in _bazi() for rule in _verified())


def test_every_other_bazi_entry_stays_cited():
    """其余条目仍在 cited：升级要两个独立版本，不是"看着像"。"""
    others = [rule for rule in knowledge.rules_for("bazi")
              if rule.id not in VERIFIED_IDS]
    assert others, "八字条目不该只剩三条"
    for rule in others:
        assert rule.citation.status == STATUS_CITED, rule.id


@pytest.mark.parametrize("rule_id", VERIFIED_IDS)
def test_verified_entries_pass_the_state_machine(rule_id):
    rule = _bazi()[rule_id]
    assert rule.citation.validate() == []
    assert rule.citation.verified is True
    books, level = EXPECTED[rule_id]
    assert rule.citation.level == level
    independent = [source for source in rule.citation.sources if source.independent]
    assert tuple(source.book for source in independent) == books
    assert len({source.lineage for source in independent}) == 2, \
        "两个独立来源的谱系必须不同，否则就是同一祖本的异名"


@pytest.mark.parametrize("rule_id", VERIFIED_IDS)
def test_verified_quotes_survive_the_three_way_check(rule_id):
    """键在索引 + sha256 对得上 + 引文能在快照里 `in` 到。"""
    rule = _bazi()[rule_id]
    for source in rule.citation.sources:
        if not source.is_canonical:
            continue
        assert source.collation == COLLATION_ELECTRONIC
        assert len(source.quote) <= QUOTE_LIMIT
        assert source.paragraph in canon.load_index(source.book)["entries"]
        assert canon.verify_entry(source.book, source.paragraph, source.quote) == []


@pytest.mark.parametrize("rule_id", VERIFIED_IDS)
def test_two_books_say_different_things(rule_id):
    """两条引文必须是两本书各自的原文——同一句抄两遍就不算互校。"""
    quotes = [source.quote for source in _bazi()[rule_id].citation.sources
              if source.is_canonical]
    assert len(quotes) == 2
    assert quotes[0] != quotes[1]


def test_mnemonic_verse_does_not_count_as_an_independent_source():
    """`bz.kuigang` 的韵文来源仍在链上，但 `independent=False`，不顶第二个源。"""
    rule = _bazi()["bz.kuigang"]
    verses = [source for source in rule.citation.sources
              if source.book == sources.SHENSHA_KOUJUE.book]
    assert verses, "口诀档的条目应当保留韵文来源，否则'表由哪句口诀推出'就断了"
    assert all(source.independent is False for source in verses)
    assert sources.SHENSHA_KOUJUE.independent is False


def test_snapshots_exist_and_are_not_empty():
    """整卷快照在仓（决策 2）：索引里出现的每一卷都必须有对应的纯文本。"""
    for book in ("三命通會", "淵海子平"):
        index = canon.load_index(book)
        assert index, f"{book} 的索引不存在"
        juans = {entry["juan"] for entry in index["entries"].values()}
        assert juans, book
        for juan in juans:
            path = canon.snapshot_path(book, juan)
            assert path.is_file(), f"缺快照：{path}"
            assert path.stat().st_size > 10_000, f"{book}/{juan} 快照太小，像是没抓全"


def test_no_l1_repository_leaked_into_the_index():
    """L1 结构化库只读对照：名字与内容都不许进仓（docs/62 §6-6）。"""
    banned = ("liangxiangrun", "ziwei-doushu-dataset", "Renhuai123")
    for book in ("三命通會", "淵海子平"):
        blob = canon.index_path(book).read_text(encoding="utf-8").lower()
        for token in banned:
            assert token.lower() not in blob, token
