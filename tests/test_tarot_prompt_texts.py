"""塔罗原文与档位必须真的到写手手里（P5-39）。

## 为什么这组断言必须存在

`prompt_view("tarot", …)` 以前只发 `draw/positions/analysis/meanings`，而 `meanings`
只有 keywords + source——**原文与三档档位都没发**。同时现役写手
（`orchestrator/llm_writer.py` 的 `TAROT_KEYS`）连 `texts` 键都没有，
于是两条路径都没把原文送到模型前面，"这张牌的牌义来自 PKT 原典"只能是写手自己的宣称。

这里钉住三件事：
1. 引文**逐字**（与 `reference.card_text()` 的账相等，不截断、不加省略号）；
2. 档位**不许抬升**（视图里的 `provenance` 与数据算出来的那一档完全相等）；
3. 写手 payload 里确实有 `texts`，且 `cards[].quote` 与账一致。
"""

from __future__ import annotations

import json

import pytest

from engine.orchestrator.llm_writer import FIELDS, build_payload
from engine.reading.prompt_builder import anchor_rules, prompt_view
from engine.tarot import reference as tarot_reference
from engine.tarot.engine import build_tarot_draw

TIERS = (tarot_reference.LABEL_VERBATIM, tarot_reference.LABEL_PARTIAL,
         tarot_reference.LABEL_SELF)


def _draw(spread: str = "three") -> dict:
    return build_tarot_draw({"spread": spread, "question": "要不要换工作",
                             "seed": 20261123, "time_factor": "night"})


class TestPromptViewShipsTheQuote:
    @pytest.mark.parametrize("spread", ["three", "celtic"])
    def test_quotes_are_verbatim_and_aligned_with_draw(self, spread):
        chart = _draw(spread)
        blocks = prompt_view("tarot", chart)["texts"]["cards"]
        cards = chart["draw"]["cards"]
        assert len(blocks) == len(cards)
        assert [(b["card"], b["orientation"]) for b in blocks] == \
               [(c["card"], c["orientation"]) for c in cards]
        for block, card in zip(blocks, cards):
            ledger = tarot_reference.card_text(card["card"], card["orientation"])
            assert block["quote"] == ledger["quote"], "引文被改写过（一字不改是硬约束）"
            assert len(block["quote"]) == len(ledger["quote"])
            assert "…" not in block["quote"], "引文里出现了省略号：被截断过"
            assert block["available"] is True

    def test_tiers_are_not_raised(self):
        """档位只照数据：视图里那一档必须等于 `reference.card_text()` 算出来的那一档。"""
        chart = _draw()
        blocks = prompt_view("tarot", chart)["texts"]["cards"]
        assert blocks, "视图里没有原文块"
        for block in blocks:
            ledger = tarot_reference.card_text(block["card"], block["orientation"])
            assert block["provenance"] in TIERS
            assert block["provenance"] == ledger["provenance"], block["card"]
            # `本工具推演` 的牌就算带着引文也不许被说成原典支持
            if block["english_support"] == "weak":
                assert block["provenance"] == tarot_reference.LABEL_SELF, block["card"]

    def test_reversed_card_says_the_quote_covers_upright_only(self):
        chart = _draw("three")
        block = next(b for b in prompt_view("tarot", chart)["texts"]["cards"]
                     if b["orientation"] == "逆位")
        assert block["provenance_scope"] == "正位"
        assert block["reversed_note"], "逆位时必须在引文旁说清范围"

    def test_our_reading_is_labelled_as_ours(self):
        """中文那一栏是「我们的概括」，不是译文——它必须与 quote 分开成两栏。"""
        chart = _draw()
        block = prompt_view("tarot", chart)["texts"]["cards"][0]
        assert block["quote"] and block["our_reading"]
        assert block["quote"] != block["our_reading"]

    def test_metadata_names_the_book(self):
        texts = prompt_view("tarot", _draw())["texts"]
        assert "Pictorial Key" in texts["source"]
        assert texts["what_is_quoted"]
        assert texts["doctrine"]

    def test_chart_without_texts_falls_back_to_the_ledger(self):
        """旧盘/手工构造的 chart 没有 `texts` 时也要能发原文（`texts_for()` 是纯函数）。"""
        chart = dict(_draw())
        chart.pop("texts")
        blocks = prompt_view("tarot", chart)["texts"]["cards"]
        assert len(blocks) == len(chart["draw"]["cards"])
        for block, card in zip(blocks, chart["draw"]["cards"]):
            ledger = tarot_reference.card_text(card["card"], card["orientation"])
            assert block["quote"] == ledger["quote"]

    def test_provenance_metadata_is_trimmed(self):
        """展示形状不带 url/revision/keywords：写手看到的与读者看到的是同一份裁剪。"""
        block = prompt_view("tarot", _draw())["texts"]["cards"][0]
        assert set(block) == set(tarot_reference.DISPLAY_FIELDS)
        assert "url" not in block and "revision" not in block and "keywords" not in block


class TestWriterActuallyReceivesIt:
    """现役写手路径（`llm_writer` 白名单）必须包含 `texts`，否则等于没接。"""

    def test_tarot_keys_ship_texts(self):
        assert "texts" in FIELDS["tarot"]

    @pytest.mark.parametrize("spread", ["three", "celtic"])
    def test_payload_carries_verbatim_quotes(self, spread):
        chart = _draw(spread)
        payload = build_payload({"kind": "tarot", "charts": {"tarot": chart},
                                 "user_text": "要不要换工作"})
        texts = payload["charts"]["tarot"]["texts"]
        assert len(texts["cards"]) == len(chart["draw"]["cards"])
        for block, card in zip(texts["cards"], chart["draw"]["cards"]):
            ledger = tarot_reference.card_text(card["card"], card["orientation"])
            assert block["quote"] == ledger["quote"]
            assert block["provenance"] == ledger["provenance"]

    def test_payload_stays_finite(self):
        """体量要留住：凯尔特十张带原文后仍在一次解读的输入预算内（实测见注释）。"""
        chart = _draw("celtic")
        payload = build_payload({"kind": "tarot", "charts": {"tarot": chart},
                                 "user_text": "要不要换工作"})
        size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        assert size < 24000, f"凯尔特十字的写手 payload 已到 {size} 字节"


class TestPromptWording:
    """提示词措辞：引文是"要引就整句照抄"，不是"每张都要引"。"""

    @pytest.fixture()
    def tarot_rules(self):
        return anchor_rules(("tarot",))

    def test_quote_is_verbatim_only(self, tarot_rules):
        assert "要引就整句照抄" in tarot_rules
        assert "不改词、不加省略号" in tarot_rules
        # 真实跑测抓到过一次"抄到一半就收"（`…for the Querent` 后面整段丢了），
        # 所以"不掐半句"必须写在提示词里，而不是只靠闸门事后抓。
        assert "不掐半句" in tarot_rules

    def test_not_every_card_must_be_quoted(self, tarot_rules):
        assert "不要求每张牌都引" in tarot_rules
        assert "每张都贴一句" in tarot_rules

    def test_chinese_is_our_summary_not_the_source(self, tarot_rules):
        assert "「我们的概括」" in tarot_rules
        assert "不许写成「原典说" in tarot_rules

    def test_tiers_must_not_be_raised(self, tarot_rules):
        assert "档位照抄，不许抬升" in tarot_rules

    def test_trace_coordinates_stay_out_of_the_report(self, tarot_rules):
        assert "溯源坐标不进正文" in tarot_rules

    def test_rules_are_tarot_only(self):
        """别的体系不该看到"塔罗原文怎么引"——两套口径混在一份提示里会互相干扰。"""
        assert "塔罗原文（`texts`）怎么用" in anchor_rules(("tarot",))
        assert "塔罗原文（`texts`）怎么用" not in anchor_rules(("bazi",))
        assert "塔罗原文（`texts`）怎么用" not in anchor_rules(("bazi", "ziwei", "astro"))
