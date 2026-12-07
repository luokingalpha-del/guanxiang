# -*- coding: utf-8 -*-
"""外文原句不许出现在读者正文里（P5-86）。

背景：P5-84 真样本（love 场景）4 张卡里 2 张把 250 字英文抄进 `依据：` 行。
提示词加了两轮规则仍压不住——`theme_cards.md` 另一处"能引就必引"更硬。
于是在**发出去之前**换掉：外文段 → 「原文见《书名》」，中文引文一个字符不动。

本文件钉三件事：
1. 外文引文被替换、书名保留；
2. 中文引文**不**被误伤（这是最容易写错的方向）；
3. 真卡片的 `_card_event` 出口确实换了，并记一条 advisory。
"""
from __future__ import annotations

from engine.orchestrator.answer import _card_event
from engine.orchestrator.cards import (FOREIGN_QUOTE_KIND, Card, check_card,
                                        scrub_foreign_quotes)

EN = ("The consideration of circumstances relating to marriage, or the cohabitation "
      "of husband and wife, as sanctioned by law")
ZH = "七杀在月干为当令之杀，主压力与魄力并存"


class TestScrub:
    def test_english_quote_is_replaced_and_book_kept(self):
        text = f"依据：[占星.火星.宫位=7]，原文「{EN}」——《Ptolemy's Tetrabiblos》"
        cleaned, hits = scrub_foreign_quotes(text)
        assert hits == 1
        assert "The consideration" not in cleaned
        assert "原文见《Ptolemy's Tetrabiblos》" in cleaned
        assert "[占星.火星.宫位=7]" in cleaned

    def test_chinese_quote_is_untouched(self):
        text = f"依据：[八字.日主=乙]，原文「{ZH}」——《三命通會》"
        cleaned, hits = scrub_foreign_quotes(text)
        assert hits == 0
        assert cleaned == text

    def test_no_tail_falls_back_to_the_block_name(self):
        cleaned, hits = scrub_foreign_quotes(f"原文「{EN}」")
        assert hits == 1 and cleaned == "原文见原典依据"

    def test_plain_text_is_returned_unchanged(self):
        assert scrub_foreign_quotes("没有引文的一句话") == ("没有引文的一句话", 0)
        assert scrub_foreign_quotes("") == ("", 0)


def _card(**overrides) -> Card:
    base = dict(
        title="关系里你先算靠不靠得住",
        takeaway="心动先过审。",
        observe="你会先查他的稳定性。",
        scenes=["你先翻完他半年的朋友圈"],
        tension="谨慎拖成错过。",
        attempt="今晚把担心直接说一句。",
        reflect=["你在等确认，还是在等别人先动？"],
        anchors=["[占星.火星.宫位=7]"],
    )
    base.update(overrides)
    return Card(**base)


class TestCardEvent:
    def test_event_scrubs_basis_and_reports_it(self):
        card = _card(basis=f"依据：[占星.火星.宫位=7]，原文「{EN}」——《Ptolemy's Tetrabiblos》")
        event = _card_event(card, 0, {}, check_card)
        data = event.data
        assert "The consideration" not in str(data)
        assert "原文见《Ptolemy's Tetrabiblos》" in str(data)
        kinds = [item["kind"] for item in data.get("style") or []]
        assert FOREIGN_QUOTE_KIND in kinds, kinds

    def test_chinese_basis_is_untouched_and_quiet(self):
        card = _card(basis=f"依据：[八字.日主=乙]，原文「{ZH}」——《三命通會》")
        event = _card_event(card, 0, {}, check_card)
        data = event.data
        assert ZH in str(data)
        kinds = [item["kind"] for item in data.get("style") or []]
        assert FOREIGN_QUOTE_KIND not in kinds, kinds
