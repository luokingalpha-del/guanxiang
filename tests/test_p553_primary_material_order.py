# -*- coding: utf-8 -*-
"""P5-53：判据卡（写手看到的 `judgment_cards`）的**体系顺序**与**截断账**。

## 这一批钉什么

1. **顺序由 `ctx["kind"]` 决定，不由 `charts` 的键序决定。**
   `oneshot.CHART_KINDS = ("bazi", "ziwei", "astro")`，所以八字首轮本来就"看起来"
   八字在前；那是插入顺序的偶然，不是契约。这里把 `charts` 故意反着拼，
   断言主体系仍然在前——否则哪天拼法一换，材料顺序就悄悄翻过来，而没有任何测试会红。
2. **次要体系只靠后、不被删。** 跨体系互证是有价值的（P5-42 合参），
   主体系优先不等于把别的体系扔掉。
3. **截断不再静默。** 每体系 `MAX_PER_SYSTEM` 那道上限会少条，
   以前写手与复盘脚本都看不出来少了多少；现在 `stats["dropped"]` 逐体系记账，
   `build_payload(metrics=...)` 把它交给写手（`last_meta`）。

## 不钉什么

不钉"顺序能提高引用率"。P5-53 的六份真样本显示八字入口的判据卡**本来就是八字在前**
（`charts` 键序 = `bazi, ziwei, astro`），却仍然八字原典 0/8 被引——原因在条目相关性
（那盘命中的 4 条八字条目全是神煞/关系，见 `_tools/_scratch/p553/results.md`），
不在顺序。本文件只保证"顺序这件事从此是确定的"，不假装它能改变模型的选择。
"""
from __future__ import annotations

from engine.orchestrator.llm_writer import build_payload
from engine.reading.judgment_cards import MAX_PER_SYSTEM, cards_from


def _knowledge(prefix: str, count: int, *, topic: str = "关系") -> list[dict]:
    """造 `count` 条能裁成判据卡的知识条目（有 id / claim / evidence.text）。"""
    return [{"id": "%s.%d" % (prefix, index), "claim": "第 %d 条" % index,
             "topic": topic,
             "evidence": {"text": "原典第 %d 句" % index, "book": "三命通會"},
             "origin": {"verdict": "弱支持", "grade": "原典部分支持"}}
            for index in range(count)]


def _ids(cards: list[dict]) -> list[str]:
    return [card["id"] for card in cards]


class TestPrimaryFirst:
    def test_bazi_entry_puts_bazi_first_even_when_charts_are_reversed(self):
        """八字入口：`charts` 反着拼（紫微在先），判据卡仍须八字在前。"""
        charts = {"ziwei": {"knowledge": _knowledge("zw", 2)},
                  "bazi": {"knowledge": _knowledge("bz", 2)}}
        payload = build_payload({"kind": "bazi", "charts": charts})
        assert _ids(payload["judgment_cards"]) == ["bz.0", "bz.1", "zw.0", "zw.1"]

    def test_ziwei_entry_puts_ziwei_first(self):
        """紫微为主时反过来——旧实现完全没有这个能力（它只按 `charts.values()`）。

        今天 `mode=chart` 恒以八字为主，所以这条在真流量上碰不到；
        但 `build_payload` 是公开函数（报告、合参、将来的入口都直接调它），
        口径不能只靠"调用方恰好把 bazi 排第一"。
        """
        charts = {"bazi": {"knowledge": _knowledge("bz", 2)},
                  "ziwei": {"knowledge": _knowledge("zw", 2)}}
        payload = build_payload({"kind": "ziwei", "charts": charts})
        assert _ids(payload["judgment_cards"]) == ["zw.0", "zw.1", "bz.0", "bz.1"]

    def test_unknown_primary_falls_back_to_caller_order(self):
        """`primary` 不在这批盘里（星座/单盘）：退回插入顺序，不猜。"""
        charts = {"ziwei": {"knowledge": _knowledge("zw", 1)},
                  "bazi": {"knowledge": _knowledge("bz", 1)}}
        assert _ids(cards_from(charts, primary="astro")) == ["zw.0", "bz.0"]

    def test_secondary_system_is_not_dropped(self):
        """主体系优先 ≠ 只发主体系：别的体系的条目一条都不许少。"""
        charts = {"ziwei": {"knowledge": _knowledge("zw", 2)},
                  "bazi": {"knowledge": _knowledge("bz", 2)}}
        cards = cards_from(charts, primary="bazi")
        assert len(cards) == 4
        assert {ident.split(".")[0] for ident in _ids(cards)} == {"bz", "zw"}


class TestTruncationLedger:
    def test_per_system_limit_records_what_was_dropped(self):
        charts = {"bazi": {"knowledge": _knowledge("bz", MAX_PER_SYSTEM + 3)}}
        stats: dict = {}
        cards = cards_from(charts, primary="bazi", stats=stats)
        assert len(cards) == MAX_PER_SYSTEM
        assert stats["by_system"] == {"bazi": MAX_PER_SYSTEM}
        assert stats["dropped"] == {"bazi": 3}, "截了 3 条必须留账，不许静默"
        assert stats["total"] == MAX_PER_SYSTEM
        assert stats["primary"] == "bazi"

    def test_truncation_reaches_the_writer_metrics(self):
        """`build_payload` 把同一份账交给写手（`LLMWriter.last_meta`）。"""
        charts = {"bazi": {"knowledge": _knowledge("bz", MAX_PER_SYSTEM + 1)}}
        metrics: dict = {}
        build_payload({"kind": "bazi", "charts": charts}, metrics=metrics)
        assert metrics["judgment_cards"]["dropped"] == {"bazi": 1}

    def test_no_truncation_is_recorded_as_an_empty_ledger(self):
        charts = {"bazi": {"knowledge": _knowledge("bz", 2)}}
        metrics: dict = {}
        build_payload({"kind": "bazi", "charts": charts}, metrics=metrics)
        assert metrics["judgment_cards"]["dropped"] == {}
        assert metrics["judgment_cards"]["total"] == 2

    def test_items_without_quote_are_not_counted_as_dropped(self):
        """没有原文的条目本来就不放行，不能算成"被上限截掉"。"""
        knowledge = _knowledge("bz", 2) + [
            {"id": "bz.noquote", "claim": "没有原文", "evidence": {"text": ""}}]
        stats: dict = {}
        cards = cards_from({"bazi": {"knowledge": knowledge}}, primary="bazi", stats=stats)
        assert len(cards) == 2
        assert stats["dropped"] == {}


class TestRealCharts:
    def test_real_bazi_reading_orders_bazi_before_ziwei(self, bazi_chart, ziwei_chart):
        """真盘（引擎产出）+ 反拼键序：八字入口的判据卡先八字后紫微。"""
        charts = {"ziwei": ziwei_chart, "bazi": bazi_chart}
        payload = build_payload({"kind": "bazi", "charts": charts})
        ids = _ids(payload["judgment_cards"])
        assert ids, "前提：这两张真盘都有判据卡"
        first_ziwei = next(index for index, ident in enumerate(ids)
                           if ident.startswith("zw."))
        assert all(not ident.startswith("zw.") for ident in ids[:first_ziwei])
        assert any(ident.startswith("bz.") for ident in ids)

    def test_real_ziwei_reading_orders_ziwei_first(self, bazi_chart, ziwei_chart):
        charts = {"bazi": bazi_chart, "ziwei": ziwei_chart}
        payload = build_payload({"kind": "ziwei", "charts": charts})
        ids = _ids(payload["judgment_cards"])
        assert ids and ids[0].startswith("zw."), ids
