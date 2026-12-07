"""塔罗原文进界面（P5-37）：每张牌带 PKT 逐字引文 + 出处 + 同向性档位。

这一批要防的不是"界面上没显示原文"，而是四件更贵的事，每件都配一条反证：

1. **引文被截断或改写后当原文展示**——一个省略号就把原文变成摘要，而摘要和
   "我们概括的"在界面上长得一样。`TestQuoteIsVerbatim` 对 78 张逐字比对，
   并钉住"引文里不许出现省略号"（入仓数据一条都不带，出现就是被裁了）。
2. **档位被抬升**——`weak` / `divergent` / `adapted` 的牌挂上「原典直引」，
   等于让一句它没说过的话给它作保。`TestTierNeverRaised` 不从 `provenance()`
   抄答案，而是照 `engine/tarot/reference.py` 模块说明那张表**从数据重算一遍**。
3. **没有原文时用通行说法顶替**——`TestMissingQuoteSaysSo`。
4. **抽到逆位时拿正位引文冒充逆位依据**——`TestReversedScope`。

数据侧的真源仍是 `engine/tarot/data/waite-quotes.json`；这里不另建一份账，
所有断言都对着那个文件与 `reference.py` 的公开出口。
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.orchestrator.oneshot import _card_payload      # noqa: E402
from engine.tarot import reference                          # noqa: E402
from engine.tarot.engine import build_tarot_draw            # noqa: E402
from engine.tarot.meanings import MEANINGS                  # noqa: E402

INDEX = ROOT / "engine" / "tarot" / "data" / "waite-quotes.json"
PAYLOAD = {"spread": "three", "question": "要不要换工作", "seed": 7, "time_factor": "night"}


def _index() -> dict:
    """引文账（`cards` 部分）：每次现读，不缓存——缓存会把"我改了数据"藏起来。"""
    return json.loads(INDEX.read_text(encoding="utf-8"))["cards"]


@pytest.fixture()
def chart() -> dict:
    return build_tarot_draw(dict(PAYLOAD))


def _expected_tier(card: str, entry: dict | None = None) -> str:
    """按 `reference.py` 模块说明那张表，从**数据**重算这张牌该是哪一档。

    刻意不调 `reference.provenance()`：拿被测函数给被测函数作证等于没测。
    这里只读两个数据字段（`alignment` 状态 + `english_support`）：

    - `weak`（无论 aligned 还是 divergent/adapted）→ 本工具推演；
    - `divergent` / `adapted` → 本工具推演（引文是反证或只支持一层）；
    - `aligned` + `strong` → 原典直引；`aligned` + `partial` → 原典部分支持。
    """
    entry = _index()[card] if entry is None else entry
    status = reference.alignment(card)["status"]
    support = entry.get("english_support")
    if support == "weak" or status in ("divergent", "adapted", "unknown"):
        return reference.LABEL_SELF
    if support == "strong":
        return reference.LABEL_VERBATIM
    if support == "partial":
        return reference.LABEL_PARTIAL
    return reference.LABEL_SELF


class TestEngineEmitsTexts:
    """引擎结果自带原文块：界面与报告不必各自再去查一次底表。"""

    def test_every_drawn_card_gets_a_block_in_draw_order(self, chart):
        cards = chart["draw"]["cards"]
        blocks = chart["texts"]["cards"]
        assert len(blocks) == len(cards)
        assert [(b["card"], b["orientation"]) for b in blocks] == \
               [(c["card"], c["orientation"]) for c in cards]
        # 78 张全都有引文（P5-15 起），所以这三张必须 available
        assert [b["available"] for b in blocks] == [True] * len(blocks)
        assert chart["texts"]["available"] is True

    def test_the_block_carries_the_four_facts_the_ui_needs(self, chart):
        for block in chart["texts"]["cards"]:
            assert block["card"] and block["orientation"]
            assert block["quote"], "有引文的牌必须带原句"
            assert block["page"] and block["section"], "出处坐标不能缺"
            assert block["provenance"] in (reference.LABEL_VERBATIM,
                                           reference.LABEL_PARTIAL,
                                           reference.LABEL_SELF)
            # 中文那一栏是账里的"我们的读法"，不是译文：逐字取过来，不在这里另编
            assert block["our_reading"] == _index()[block["card"]]["zh_reading_for_quote"]
            assert block["our_reading"] != block["quote"]

    def test_the_shared_metadata_says_what_is_quoted(self, chart):
        texts = chart["texts"]
        assert texts["source"].startswith("A. E. Waite")
        assert "1910" in texts["source"]
        assert "正位" in texts["what_is_quoted"]
        assert "逆位" in texts["not_used_for"]
        assert texts["scale"] == reference.provenance_counts()


class TestQuoteIsVerbatim:
    """**本批重点**：引文逐字等于 `waite-quotes.json` 里的原文（78 张全覆盖）。"""

    @pytest.mark.parametrize("card", sorted(MEANINGS))
    def test_card_text_returns_the_index_quote_unchanged(self, card):
        quote = _index()[card]["quote"]
        got = reference.card_text(card)["quote"]
        assert got == quote, f"{card} 的引文与账里不一致（被截断或改写）"
        # 长度也要相等：单靠 == 已经够了，这条是给人看的第二道闸
        assert len(got) == len(quote)

    def test_no_quote_carries_an_ellipsis(self):
        """入仓引文一条都不带省略号——界面上出现 `…` 只可能是有人裁的。"""
        missing = {card: entry["quote"] for card, entry in _index().items()
                   if "…" in entry["quote"] or "..." in entry["quote"]}
        assert missing == {}, f"这些引文带省略号，已被裁过：{sorted(missing)}"

    @pytest.mark.parametrize("spread", ["three", "celtic"])
    def test_the_display_payload_ships_the_same_bytes(self, spread):
        """到前端的那一份也必须是原文：截断最容易发生在"发事件"这一层。"""
        chart = build_tarot_draw({"spread": spread, "question": "要不要换工作",
                                  "seed": 13, "time_factor": "night"})
        payload = _card_payload("tarot", chart)
        index = _index()
        for card in payload["cards"]:
            ref = card["reference"]
            assert ref["quote"] == index[card["name"]]["quote"], card["name"]
            assert "…" not in ref["quote"] and "..." not in ref["quote"], card["name"]

    def test_truncating_the_ledger_is_what_this_assertion_catches(self, monkeypatch):
        """**反证**：把账里的引文裁成前 40 字，上面那条"逐字相等"就必须失效。

        代码这一侧不做任何裁剪（喂什么出什么），所以"没被裁"只能靠
        `test_card_text_returns_the_index_quote_unchanged` 这种与账逐字比对的断言来保证。
        """
        card = "宝剑十"
        original = _index()[card]["quote"]
        doctored = copy.deepcopy(_index())
        doctored[card]["quote"] = original[:40] + "…"
        monkeypatch.setattr(reference, "_QUOTES_CACHE", doctored)
        assert reference.card_text(card)["quote"] == doctored[card]["quote"]
        assert reference.card_text(card)["quote"] != original


class TestTierNeverRaised:
    """档位照数据走：不许把推演说成原典，也不许新造第四档。"""

    @pytest.mark.parametrize("card", sorted(MEANINGS))
    def test_tier_matches_the_data_for_every_card(self, card):
        assert reference.card_text(card)["provenance"] == _expected_tier(card), card

    def test_only_three_tiers_exist(self):
        tiers = {reference.card_text(card)["provenance"] for card in MEANINGS}
        assert tiers == {reference.LABEL_VERBATIM, reference.LABEL_PARTIAL,
                         reference.LABEL_SELF}, sorted(tiers)

    def test_weak_and_divergent_never_read_as_canon(self, chart):
        """抽到的牌里凡是 weak / divergent / adapted，一律不许出现在「原典直引」下。"""
        index = _index()
        for block in chart["texts"]["cards"]:
            entry = index[block["card"]]
            weak = entry.get("english_support") == "weak"
            if weak or block["alignment"] in ("divergent", "adapted"):
                assert block["provenance"] == reference.LABEL_SELF, block["card"]
            if block["provenance"] == reference.LABEL_VERBATIM:
                assert entry["english_support"] == "strong", block["card"]
                assert block["alignment"] == "aligned", block["card"]

    def test_the_named_weak_cards_are_not_promoted(self):
        """`reference.py` 模块说明点名的 12 张 aligned+weak，一张都不许升档。

        P5-72 按 `docs/72` 的尺子重判后，这份名单从 6 张扩到 12 张（世界/命运之轮/审判/
        权杖三/圣杯八/宝剑十降回 weak，皇帝从 partial 降下来）。命运之轮两次改判都记在
        `reference.py` 的说明里：P5-71 升 partial、P5-72 降回 weak——**降级也要有依据**，
        所以这条反过来钉住：不能悄悄升到 strong 或直引。
        """
        for card in ("世界", "倒吊人", "命运之轮", "圣杯八", "太阳", "宝剑十", "审判",
                     "战车", "星币七", "星币九", "权杖三", "皇帝"):
            assert reference.card_text(card)["provenance"] == reference.LABEL_SELF, card
            assert "另一回事" in reference.card_text(card)["provenance_why"], card

    def test_raising_the_tier_needs_the_data_not_the_code(self, monkeypatch):
        """**反证**：档位是算出来的，把数据改了它就跟着动（说明它不是写死的好看话）。

        改数据这条路走不通：`adapted` 标 `strong` 会被
        `_tools/verify_waite_quotes.py` 点名（见 `tests/test_tarot_quotes.py:298`），
        `aligned` + `weak` 的 7 张则由上一族测试按名字钉住。
        """
        card = "战车"
        assert reference.card_text(card)["provenance"] == reference.LABEL_SELF
        doctored = copy.deepcopy(_index())
        doctored[card]["english_support"] = "strong"
        monkeypatch.setattr(reference, "_QUOTES_CACHE", doctored)
        assert reference.card_text(card)["provenance"] == reference.LABEL_VERBATIM
        assert reference.card_text(card)["provenance"] != reference.LABEL_SELF


class TestMissingQuoteSaysSo:
    """没有原文就说没有：不用"通行说法"顶替。"""

    def test_absent_entry_yields_an_empty_quote_and_a_reason(self, monkeypatch):
        doctored = copy.deepcopy(_index())
        doctored.pop("愚者")
        monkeypatch.setattr(reference, "_QUOTES_CACHE", doctored)
        block = reference.card_text("愚者")
        assert block["available"] is False
        assert block["quote"] == "", "没有原文时 quote 必须是空串，不许拿读法填空"
        assert "通行说法" in block["no_quote_reason"]
        # 中文关键词还在（那是我们的读法），但它不许跑到 quote 里
        assert block["keywords"] and block["keywords"][0] not in block["quote"]

    def test_unknown_card_claims_no_tier(self):
        block = reference.card_text("不存在的牌")
        assert block["available"] is False and block["quote"] == ""
        assert block["provenance"] == "", "不认识的牌不许被安上任何一个档位"
        assert block["no_quote_reason"]
        assert block["alignment"] == "unknown"

    def test_a_whole_missing_ledger_is_not_borrowed_from_somewhere(self, monkeypatch):
        monkeypatch.setattr(reference, "_QUOTES_CACHE", {})
        texts = reference.texts_for({"cards": [{"card": "愚者", "orientation": "正位"}]})
        assert texts["available"] is False
        assert texts["cards"][0]["quote"] == ""
        assert texts["cards"][0]["no_quote_reason"]

    def test_the_payload_says_it_too(self, monkeypatch):
        monkeypatch.setattr(reference, "_QUOTES_CACHE", {})
        draw = {"cards": [{"position": "过去", "card": "愚者",
                           "orientation": "正位", "is_major": True}]}
        chart = {"draw": draw, "texts": reference.texts_for(draw)}
        payload = _card_payload("tarot", chart)
        ref = payload["cards"][0]["reference"]
        assert ref["available"] is False and ref["quote"] == ""
        assert ref["no_quote_reason"]
        # 书名还在：来源说明不依赖某一张牌有没有引文
        assert payload["texts"]["source"].startswith("A. E. Waite")


class TestReversedScope:
    """抽到逆位：引文只在正位那一层算数，范围必须写在档位旁边。"""

    def test_reversed_marks_the_scope_and_keeps_the_upright_quote(self):
        block = reference.card_text("星星", "逆位")
        assert block["quote"] == _index()["星星"]["quote"], "逆位不许换一条逆位引文"
        assert block["provenance_scope"] == "正位"
        assert "不出自 PKT" in block["reversed_note"]
        # 档位照数据，不因为抽到逆位就被降成自撰或抬成原典
        assert block["provenance"] == _expected_tier("星星")

    def test_upright_has_no_scope_qualifier(self):
        block = reference.card_text("星星", "正位")
        assert block["provenance_scope"] == ""
        assert block["reversed_note"] == ""

    def test_the_card_without_a_reversed_section_says_so(self):
        note = reference.card_text("圣杯二", "逆位")["reversed_note"]
        assert reference.NO_REFERENCE_REVERSED["圣杯二"] in note

    def test_a_reversed_draw_reaches_the_payload_with_its_caveat(self):
        draw = {"cards": [{"position": "现在", "card": "星星",
                           "orientation": "逆位", "is_major": True}]}
        chart = {"draw": draw, "texts": reference.texts_for(draw)}
        ref = _card_payload("tarot", chart)["cards"][0]["reference"]
        assert ref["orientation"] == "逆位"
        assert ref["provenance_scope"] == "正位"
        assert ref["reversed_note"]


class TestCardPayloadShape:
    """事件是给"画一张卡"用的：只发展示形状，不发证据形状。"""

    def test_cards_carry_the_reference(self, chart):
        payload = _card_payload("tarot", chart)
        for card, block in zip(payload["cards"], chart["texts"]["cards"]):
            assert card["reference"]["card"] == block["card"] == card["name"]
            assert card["reference"]["quote"] == block["quote"]
            assert card["reference"]["provenance"] == block["provenance"]

    def test_the_evidence_coordinates_stay_in_the_chart(self, chart):
        payload = _card_payload("tarot", chart)
        for card in payload["cards"]:
            ref = card["reference"]
            # url / revision / keywords 留在盘里：卡片带 url 只是把证据当缓存用
            assert "url" not in ref and "revision" not in ref and "keywords" not in ref

    def test_the_shared_metadata_travels_with_the_cards(self, chart):
        texts = _card_payload("tarot", chart)["texts"]
        assert set(texts) == {"source", "what_is_quoted", "doctrine"}
        assert all(texts.values())

    def test_a_chart_without_texts_degrades_to_no_block(self):
        """老盘（P5-37 之前存进会话的那张）没有 `texts`：卡片照画，原文块不渲染。"""
        chart = {"draw": {"cards": [{"position": "过去", "card": "愚者",
                                     "orientation": "正位", "is_major": True}]}}
        payload = _card_payload("tarot", chart)
        assert payload["cards"][0]["name"] == "愚者"
        assert "reference" not in payload["cards"][0]
        assert "texts" not in payload

    def test_a_misaligned_block_is_dropped_not_misattached(self):
        """反证：原文块按位配之后还要核牌名，名字对不上就**不挂**。

        把 A 牌的引文挂到 B 牌名下，比"这一张没有原文"贵得多：读者会照着一段
        不相干的英文去核对结论，而且看不出错。所以这里宁可整张缺原文块。
        """
        draw = {"cards": [{"position": "过去", "card": "愚者",
                           "orientation": "正位", "is_major": True}]}
        chart = {"draw": draw, "texts": {"cards": [reference.card_text("魔术师")]}}
        payload = _card_payload("tarot", chart)
        assert payload["cards"][0]["name"] == "愚者"
        assert "reference" not in payload["cards"][0]

    @pytest.mark.parametrize("spread,budget", [("three", 3500), ("celtic", 9000)])
    def test_payload_stays_within_budget(self, spread, budget):
        """实测：三张 2605 B、凯尔特十字 8129 B。

        预算卡在"再多带一份证据形状就超"的位置上（url + revision + keywords 十张牌
        约 +1.3 KB），不是随口定的整数：下次有人"顺手把证据也带上"，这里会红。
        """
        chart = build_tarot_draw({"spread": spread, "question": "要不要换工作",
                                  "seed": 11, "time_factor": "night"})
        size = len(json.dumps(_card_payload("tarot", chart), ensure_ascii=False))
        assert size < budget, f"{spread} 的卡片负载 {size} 字节，超出预算 {budget}"
