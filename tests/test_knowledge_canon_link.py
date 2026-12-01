"""知识库条目 ↔ 原典索引的联动校验（docs/62 §8 第 2、6 条）。

`tests/test_canon.py` 验的是机制（临时样本）；这里验的是**真数据**：

1. 条目的 `Source.paragraph` 必须能在对应书的索引里找到同名键（§8-6）；
2. 条目里的那句引文（`Citation.text`）必须能在对应卷的**快照里 `in` 到**（§8-2，
   决策 2 换来的离线可验）；
3. 索引里记的 sha256 必须与条目那句引文一致（防落库后改字）；
4. `collation` / `lineage` 必须在枚举与谱系表里（防"随手写个第四值"）。

现在（P4-1 刚落地）还没有任何 `<slug>.json`，所以这些测试是 **skip** 而不是 pass：
"没有数据"和"数据全对"必须区分开——否则 CI 全绿就等于宣布一件没发生的事。
P4-2/P4-3 把索引与快照落进来之后，它们会自动开始生效，不需要改测试。
"""

from __future__ import annotations

import pytest

from engine import knowledge
from engine.knowledge import canon
from engine.knowledge.schema import COLLATIONS

BOOKS_WITH_INDEX = canon.load_all_indexes()


def _rules():
    return knowledge.rules_for("ziwei") + knowledge.rules_for("bazi")


def _located_sources():
    """所有"申报了原典落点"的来源及其条目——只有这些才该被索引回查。"""
    for rule in _rules():
        for source in rule.citation.sources:
            if source.is_canonical:
                yield rule, source


def test_every_declared_locator_has_an_index_entry():
    """段落定位必须是索引里的键：不许"看起来像段落名"。"""
    entries = list(_located_sources())
    if not entries:
        pytest.skip("还没有条目申报原典落点（P4-2/P4-3 之前）")
    problems: list[str] = []
    for rule, source in entries:
        index = BOOKS_WITH_INDEX.get(source.book)
        if index is None:
            problems.append(f"{rule.id}：{source.book} 没有索引文件")
            continue
        if source.paragraph not in index:
            problems.append(f"{rule.id}：{source.book} 的索引里没有 {source.paragraph!r}")
    assert not problems, problems


def test_every_quote_verifies_against_index_and_snapshot():
    """三方核对：键在索引里 + sha256 对得上 + `Source.quote` 能在快照里 find 到。"""
    checked = 0
    problems: list[str] = []
    for rule, source in _located_sources():
        if source.book not in BOOKS_WITH_INDEX:
            continue
        checked += 1
        problems.extend(f"{rule.id}：{p}"
                        for p in canon.verify_entry(source.book, source.paragraph,
                                                    source.quote))
    if not checked:
        pytest.skip("还没有可回查的原典条目（P4-2/P4-3 之前）")
    assert not problems, problems


def test_quotes_within_300_chars():
    """条目里只放自己那一条短引文（决策 2 的另一半：整卷进快照，不进入条目）。"""
    over = [f"{rule.id}/{source.book}：{len(source.quote)} 字"
            for rule, source in _located_sources() if len(source.quote) > 300]
    assert not over, over


def test_collation_and_lineage_are_known_values():
    for rule, source in _located_sources():
        assert source.collation in COLLATIONS, (rule.id, source.collation)
        assert source.lineage.strip(), f"{rule.id} 申报了原典落点却没写 lineage"


def test_no_l1_repository_text_leaked_in():
    """L1 的两个无许可仓库，名字都不许出现在知识库来源链里（docs/62 §6-6）。

    这条是廉价的护栏：真正的防线是"没人去复制"，但至少名字一出现就先红。
    """
    banned = ("liangxiangrun", "ziwei-doushu-dataset", "Renhuai123")
    for rule, source in _located_sources():
        blob = f"{source.book} {source.edition} {source.url} {source.lineage}".lower()
        for token in banned:
            assert token.lower() not in blob, (rule.id, token)
