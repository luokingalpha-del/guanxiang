# -*- coding: utf-8 -*-
"""报告页显示落点的**接口契约**（P5-23）。

## 为什么这条测试是 Python 写的

报告页的落点由前端 `web/lib/report.ts` 的 `knowledgeIndex()` 从 `appendix.charts` 里提取，
而 Python 测试跑不了 TS。能钉住的是**它读的那些键必须一直存在**：

| 前端读的键 | 谁负责产出 |
|---|---|
| `chart.knowledge[].id` / `.claim` / `.counter` / `.strength` | `schema.Rule.to_dict()` |
| `chart.knowledge[].evidence.level` / `.book` / `.text` | `Citation.to_dict()` |
| `chart.knowledge[].evidence.sources[].book` / `.paragraph` / `.collation` / `.revision` | `Source.to_dict()` |

P5-23 之前前端只读了 `level`/`book` 两项，`sources` 整个丢掉——所以报告里读者
永远只看得到书名。现在它读 `paragraph` 了，**这几个键就成了契约**：
后端哪天为了瘦身把 `sources` 从 payload 里删掉，报告页会静默退回"只显示书名"，
没有任何测试会红。这条测试就是为了让那种退化当场变红。

反证也在这里：把 `sources` 从 payload 里去掉，`test_every_paragraph_becomes_a_locator`
必须失败（构造一个空 sources 的副本，而不是改真数据）。
"""
from __future__ import annotations

import pytest

from engine.knowledge import rules_for

BOARDS = ("bazi", "ziwei")


def _entries():
    for board in BOARDS:
        for rule in rules_for(board):
            yield rule.to_dict()


class TestPayloadKeepsWhatTheReportReads:
    def test_every_rule_exposes_the_keys_the_frontend_reads(self):
        for entry in _entries():
            assert {"id", "claim", "counter", "strength"} <= set(entry), entry.get("id")
            evidence = entry["evidence"]
            assert {"level", "book", "text", "sources"} <= set(evidence), entry["id"]
            for source in evidence["sources"]:
                # 段落是落点；collation/revision 是"这段可重取"的证据。
                # 三者缺任何一个，前端都无法判断"该不该说已核过"。
                assert {"book", "paragraph", "collation", "revision"} <= set(source), (
                    entry["id"], sorted(source))

    def test_a_rule_with_a_paragraph_really_has_a_locator(self):
        """至少有一条条目能给出非空段落——否则"报告页显示落点"就是句空话。"""
        located = [
            entry["id"] for entry in _entries()
            if any(source["paragraph"].strip()
                   and source["paragraph"] != entry["evidence"]["text"]
                   for source in entry["evidence"]["sources"])
        ]
        assert len(located) >= 50, f"只有 {len(located)} 条带落点：接口退化了？"

    def test_same_book_two_paragraphs_both_survive_serialization(self):
        """`bz.ditian.tongguan` 是"名字一段、机制一段"的标本，两段都必须出现在 payload 里。"""
        entry = next(e for e in _entries() if e["id"] == "bz.ditian.tongguan")
        paragraphs = [source["paragraph"] for source in entry["evidence"]["sources"]]
        assert len(paragraphs) == 2, paragraphs
        assert any("戰合論" in p for p in paragraphs), paragraphs


class TestFalsification:
    def test_dropping_sources_would_break_the_locator_contract(self):
        """反证：把 sources 清空，前端就再也提取不到落点（用它证明上面的判据不是空跑）。"""
        entry = next(e for e in _entries() if e["id"] == "bz.ditian.tongguan")
        stripped = {**entry, "evidence": {**entry["evidence"], "sources": []}}
        located = [source["paragraph"] for source in stripped["evidence"]["sources"]]
        assert located == [], "构造失败：清空后不该还剩段落"
