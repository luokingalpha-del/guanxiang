"""牌义出处层的测试：78 张逐张标了 `source`，且"自称原典"这句话必须挂得上页面坐标。

这一批要防的不是"写错一个词"，而是**含糊**：
- 把自撰说成原典（把现代读法标成 `waite-1911`，统计立刻好看，但那是假的）；
- 把"校过"说成"采自原典"（reference.py 记的是校对结论，不是出处）；
- 挂了个看起来像的页面名（页面不存在 / revision 拿不到 / 牌名页面上根本没有）。

所以每个断言都配一条反证：把数据改坏，检查必须红。
网络核对不进 CI（docs/62 §6-5）：`revision` / `timestamp` 是 `_tools/fetch_waite_revisions.py`
抓下来的离线坐标，这里只验离线可验的部分。
"""

from __future__ import annotations

import re
from datetime import datetime

import pytest

from api.viewmodel import view_for
from engine.reading.prompt_builder import prompt_view
from engine.tarot import meanings
from engine.tarot.engine import build_tarot_draw
from engine.tarot.meanings import (
    MEANINGS,
    SELF_AUTHORED_WHY,
    SOURCE_SELF,
    SOURCE_WAITE,
    SOURCES,
    claims_canon,
    coordinates,
    describe,
    page_of,
    source_of,
    why_self_authored,
)
from engine.tarot.reference import DIVERGENT
from engine.tarot.vendor import tarot_draw as draw

CHART = build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7})


def _self_authored_violations(table: dict[str, dict] | None = None) -> list[str]:
    """谁把 `reference.DIVERGENT` 那几张标成了原典。空表才算过。"""
    table = MEANINGS if table is None else table
    return [card for card in DIVERGENT if table[card]["source"] != SOURCE_SELF]


def _unmapped_canon_cards(pages: dict, table: dict[str, dict] | None = None) -> list[str]:
    """标了 `waite-1911`、却在 `pages` 里找不到自己那页的牌。空表才算过。"""
    table = MEANINGS if table is None else table
    return [
        card for card, item in table.items()
        if item["source"] == SOURCE_WAITE
        and page_of(card)["page"] not in pages
    ]


class TestEveryCardIsLabeled:
    def test_all_78_have_a_source_in_the_two_allowed_values(self):
        assert set(MEANINGS) == set(draw.CARDS)
        bad = {card: item.get("source") for card, item in MEANINGS.items()
               if item.get("source") not in SOURCES}
        assert not bad, f"这些牌的 source 缺失或不在两个值里：{bad}"
        assert SOURCES == {SOURCE_WAITE, SOURCE_SELF}, "只能两个值，不加第五档"

    def test_source_of_raises_on_an_unknown_card(self):
        """缺牌必须抛错：返回空串会被上层读成「有出处但没写」。"""
        with pytest.raises(KeyError):
            source_of("不存在的牌")

    def test_page_of_raises_on_an_unknown_card(self):
        with pytest.raises(KeyError):
            page_of("不存在的牌")

    def test_counts_in_the_module_docstring_are_true(self):
        """docstring 里写着"61 / 17"，那是给下一个人的账；它也是可以变假的。"""
        stated = re.search(r"`waite-1911` (\d+) 张 / `self-authored` (\d+) 张",
                           meanings.__doc__ or "")
        assert stated, "模块 docstring 里的分层账面不见了（别删，它是防漂移的锚）"
        by_source = meanings.coverage()["by_source"]
        assert (int(stated.group(1)), int(stated.group(2))) == (
            by_source[SOURCE_WAITE], by_source[SOURCE_SELF])


class TestDocumentedDivergencesStaySelfAuthored:
    """reference.py 里的"有意现代读法"必须落在 self-authored 上。"""

    def test_the_five_divergent_cards_are_self_authored(self):
        # 4 → 5：宝剑九 2026-12-01 升 divergent（PKT 说事情坏了，本盘读当事人睡不着），
        # 同时它的关键词来源也如实改成 self-authored（那句读法来自画面，不是 Waite 的判断）。
        assert len(DIVERGENT) == 5
        assert _self_authored_violations() == []

    @pytest.mark.parametrize("card", sorted(DIVERGENT))
    def test_flipping_one_to_waite_1911_is_caught(self, card, monkeypatch):
        """反证：把这四张里的任意一张改成 waite-1911，上面的检查必须红。"""
        monkeypatch.setitem(MEANINGS[card], "source", SOURCE_WAITE)
        assert _self_authored_violations() == [card]

    def test_divergent_cards_also_carry_a_one_line_reason(self):
        for card in DIVERGENT:
            assert why_self_authored(card), f"{card} 缺一句自撰理由"


class TestSelfAuthoredIsNeverCalledCanon:
    """`self-authored` 的牌不许出现在"有原典依据"的说法里。

    断言落在两处最靠近展示层的地方：`describe()`（进 prompt_view 的那一份）
    与 `api.viewmodel.view_for` 的 cards（web 报告页画的那一份）。
    用户可见的文案在 `api/report.py`（不在本批可改范围），见报告里的未闭合项。
    """

    def test_reasons_cover_every_self_authored_card(self):
        self_cards = {c for c, item in MEANINGS.items() if item["source"] == SOURCE_SELF}
        assert set(SELF_AUTHORED_WHY) == self_cards
        short = {c: why for c, why in SELF_AUTHORED_WHY.items() if len(why) < 20}
        assert not short, f"理由是「一句话」，不能是空话：{short}"

    def test_claims_canon_is_false_for_them(self):
        for card in SELF_AUTHORED_WHY:
            assert claims_canon(card) is False, card
            assert describe(card, "正位")["source"] == SOURCE_SELF, card

    def test_prompt_payload_carries_the_same_verdict(self):
        view = prompt_view("tarot", CHART)
        assert view["meanings"], "牌义必须随抽牌结果一起外发"
        for item in view["meanings"]:
            assert item["source"] in SOURCES, item
            assert item["source"] == source_of(item["card"])

    def test_display_viewmodel_carries_the_same_verdict(self):
        view = view_for("tarot", CHART)
        for card in view["cards"]:
            assert card["source"] in SOURCES, card
            assert card["source"] == source_of(card["name"])

    def test_no_self_authored_card_reads_as_original(self):
        """把它们写进"原典如此"的名单里就红——名单由 claims_canon 生成，不是手写的。"""
        canon = {c for c in MEANINGS if claims_canon(c)}
        assert canon & set(SELF_AUTHORED_WHY) == set()


class TestWaiteCoordinates:
    """坐标文件：每个页面四件套齐、每张自称原典的牌都挂得上页。"""

    @pytest.fixture()
    def coords(self) -> dict:
        return coordinates()

    def test_metadata_is_complete(self, coords):
        assert coords["book"] == "The Pictorial Key to the Tarot"
        assert "1911" in coords["edition"]
        assert coords["collation"] == "電子本"
        assert coords["source_url"].startswith("https://en.wikisource.org/")
        datetime.fromisoformat(coords["retrieved_at"].replace("Z", "+00:00"))

    def test_every_page_has_url_revision_and_timestamp(self, coords):
        assert coords["pages"], "一个页面都没有，等于没挂"
        for title, page in coords["pages"].items():
            assert page["url"].startswith("https://en.wikisource.org/wiki/"), title
            assert isinstance(page["revision"], int) and page["revision"] > 0, title
            # 没有 revision 的引用无法凭 url 重取核对（docs/62 §6-2）
            datetime.fromisoformat(page["timestamp"].replace("Z", "+00:00"))

    def test_the_five_structural_pages_are_the_ones_on_wikisource(self, coords):
        """页名是抓回来的，不是猜的：索引 + Preface / Part 1 / Part 2 / Part 3 / Bibliography。"""
        expected = {
            "The Pictorial Key to the Tarot",
            "The Pictorial Key to the Tarot/Preface",
            "The Pictorial Key to the Tarot/Part 1",
            "The Pictorial Key to the Tarot/Part 2",
            "The Pictorial Key to the Tarot/Part 3",
            "The Pictorial Key to the Tarot/Bibliography",
        }
        assert set(coords["pages"]) == expected

    def test_card_entries_point_at_real_sections(self, coords):
        assert set(coords["card_pages"]) == set(draw.CARDS)
        for card, entry in coords["card_pages"].items():
            page = coords["pages"][entry["page"]]
            assert entry["locator"], card
            assert entry["section"] in page["sections"], (
                f"{card} 挂的章节「{entry['section']}」不在 {entry['page']} 的章节表里")

    def test_every_claimed_card_has_a_page(self, coords):
        assert _unmapped_canon_cards(coords["pages"]) == []

    def test_claim_without_a_page_is_caught(self, coords):
        """反证：把 pages 清空，自称原典的牌立刻挂不上——挂不上就不许自称原典。"""
        assert _unmapped_canon_cards({}) != []

    def test_all_cards_are_anchored_in_part_3(self, coords):
        """我读到的结构：小牌占卜义在 Part III §2，大牌在 Part III §3，都在同一页上。"""
        part3 = coords["pages"]["The Pictorial Key to the Tarot/Part 3"]
        assert any("LESSER ARCANA" in s for s in part3["sections"])
        assert any("GREATER ARCANA" in s for s in part3["sections"])
        for entry in coords["card_pages"].values():
            assert entry["page"] == "The Pictorial Key to the Tarot/Part 3"
