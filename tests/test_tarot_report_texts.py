"""报告页也要看到塔罗的韦特原文（P5-37 T1b）：两个页面共用一个形状。

阅读页拿的是 SSE `chart` 事件里 `oneshot._card_payload` 组的那份 payload，
报告页拿的是 `api/viewmodel.py::tarot_view` 组的 view，`/session/[id]/report` 的
「附 · 盘面」就从后者渲染。两份都由 `engine/orchestrator/summary.py::tarot_cards()`
供牌，所以牌上的原文块必须**同一个形状、同一份数据**。

为什么要逐字段比对而不是两边各断言"有 quote"：同一件事写两套裁剪，改一处忘一处
就会漂移，而漂移的表现是"报告页的引文少了出处"这种没人会立刻察觉的缺口；
更糟的是两页对同一张牌给出不同的档位，读者会以为其中一处更权威。
所以 `TestBothPagesShareOneShape` 直接比 dict 相等——加字段、改字段、换顺序都过不去。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.report import build_report_sections                  # noqa: E402
from api.viewmodel import view_for                             # noqa: E402
from engine.orchestrator.oneshot import _card_payload          # noqa: E402
from engine.orchestrator.summary import tarot_cards            # noqa: E402
from engine.tarot import reference                             # noqa: E402
from engine.tarot.engine import build_tarot_draw               # noqa: E402

INDEX = ROOT / "engine" / "tarot" / "data" / "waite-quotes.json"
PAYLOAD = {"spread": "three", "question": "要不要换工作", "seed": 7, "time_factor": "night"}


def _index() -> dict:
    return json.loads(INDEX.read_text(encoding="utf-8"))["cards"]


@pytest.fixture()
def chart() -> dict:
    return build_tarot_draw(dict(PAYLOAD))


@pytest.fixture()
def reversed_chart() -> dict:
    """真抽牌不保证出逆位，而"这一档只及正位"是必须覆盖的分支。

    只改第一张牌：抽牌结果与 `texts` 一起改，两块仍然同序同名——否则测的就是
    "错挂"那条守卫，而不是两页的形状一致性。
    """
    built = build_tarot_draw(dict(PAYLOAD))
    first = built["draw"]["cards"][0]
    first["orientation"] = "逆位"
    built["texts"]["cards"][0] = reference.card_text(first["card"], "逆位")
    return built


def _ts_interface_fields(name: str) -> set[str]:
    """从 `web/lib/charttypes.ts` 读一个 interface 的字段名。

    前端的类型与后端的展示形状是同一件事的两次声明；少一个字段就是界面上缺一栏，
    多一个字段就是后端没发、组件永远拿到 undefined。两边都不报错，所以在这里钉住。
    """
    text = (ROOT / "web" / "lib" / "charttypes.ts").read_text(encoding="utf-8")
    marker = f"export interface {name} {{"
    assert marker in text, f"charttypes.ts 里没有 {name}"
    body = text.split(marker, 1)[1]
    body = re.split(r"^\}", body, flags=re.M)[0]
    return set(re.findall(r"^\s{2}(\w+)\??:", body, re.M))


class TestTheReportViewCarriesTheQuotes:
    def test_every_card_has_a_reference_with_the_verbatim_quote(self, chart):
        view = view_for("tarot", chart)
        index = _index()
        assert len(view["cards"]) == len(chart["draw"]["cards"])
        for card in view["cards"]:
            ref = card["reference"]
            assert ref["quote"] == index[card["name"]]["quote"], card["name"]
            # 报告页也不许把档位"调好看"：与数据算出来的一致
            assert ref["provenance"] == reference.provenance(card["name"])["provenance"]
            assert ref["page"] and ref["section"]

    def test_the_shared_metadata_is_there_too(self, chart):
        texts = view_for("tarot", chart)["texts"]
        assert set(texts) == {"source", "what_is_quoted", "doctrine"}
        assert texts["source"].startswith("A. E. Waite")

    def test_the_report_appendix_is_what_the_report_page_draws(self, chart):
        """/session/[id]/report 的「附 · 盘面」读的就是 appendix.views.tarot。"""
        report = build_report_sections(
            session_id="s1", slots={}, charts={"tarot": chart},
            summaries={"tarot": ""}, messages=[])
        view = report["appendix"]["views"]["tarot"]
        assert view["cards"] and all(card["reference"]["quote"] for card in view["cards"])
        assert view["texts"]["doctrine"]


class TestBothPagesShareOneShape:
    """重点：阅读页与报告页的 reference **逐字段相等**，不是"都非空"。"""

    @pytest.mark.parametrize("fixture", ["chart", "reversed_chart"])
    def test_the_same_card_has_the_same_reference_on_both_pages(self, fixture, request):
        chart = request.getfixturevalue(fixture)
        payload = _card_payload("tarot", chart)
        view = view_for("tarot", chart)
        assert len(payload["cards"]) == len(view["cards"])
        for stream_card, report_card in zip(payload["cards"], view["cards"]):
            assert stream_card["name"] == report_card["name"]
            assert "reference" in stream_card and "reference" in report_card
            assert set(stream_card["reference"]) == set(report_card["reference"]), \
                "两页的字段集合不一致"
            assert stream_card["reference"] == report_card["reference"], \
                f"{stream_card['name']} 在阅读页与报告页上不是同一个形状/同一份数据"

    def test_the_meta_is_identical_on_both_pages(self, chart):
        assert _card_payload("tarot", chart)["texts"] == view_for("tarot", chart)["texts"]

    def test_the_shape_is_exactly_the_declared_display_fields(self, chart):
        for source in ("payload", "view"):
            cards = (_card_payload("tarot", chart)["cards"] if source == "payload"
                     else view_for("tarot", chart)["cards"])
            for card in cards:
                assert set(card["reference"]) == set(reference.DISPLAY_FIELDS), source

    def test_the_display_fields_match_the_typescript_type(self):
        """后端 `DISPLAY_FIELDS` 与前端 `TarotCardReference` 必须一一对应。"""
        assert _ts_interface_fields("TarotCardReference") == set(reference.DISPLAY_FIELDS)

    def test_the_meta_fields_match_the_typescript_type(self):
        assert _ts_interface_fields("TarotTextsMeta") == set(reference.texts_meta({}))


class TestEvidenceCoordinatesAreStrippedOnBothPages:
    def test_the_report_view_drops_url_revision_and_keywords(self, chart):
        for card in view_for("tarot", chart)["cards"]:
            ref = card["reference"]
            assert "url" not in ref and "revision" not in ref and "keywords" not in ref
            # quote 是逐字原文，不是摘要：省略号只可能来自裁剪
            assert "…" not in ref["quote"] and "..." not in ref["quote"]


class TestOlderSessionsDoNotBreak:
    def test_a_chart_without_texts_has_no_reference_and_no_meta(self):
        """P5-37 之前存进会话的老盘没有 `texts` 键：卡片照画，原文块整块不渲染。"""
        old = {"draw": {"cards": [{"position": "过去", "card": "愚者",
                                   "orientation": "正位", "is_major": True}]}}
        view = view_for("tarot", old)
        assert view["cards"][0]["name"] == "愚者"
        assert "reference" not in view["cards"][0]
        assert "texts" not in view
        # 报告层也要能拿这份老盘生成附录，而不是 500
        report = build_report_sections(session_id="s2", slots={}, charts={"tarot": old},
                                       summaries={"tarot": ""}, messages=[])
        assert report["appendix"]["views"]["tarot"]["cards"][0]["name"] == "愚者"

    def test_an_empty_draw_is_still_empty(self):
        view = view_for("tarot", {"draw": {}})
        assert view["cards"] == [] and "texts" not in view

    def test_a_stored_chart_round_trips_through_json(self, chart):
        """会话里存的是 JSON 文本（`api/store.py` 的 charts 列），报告页读的是那一份。

        原文块要能过一遍序列化——中文、`§`、`—`、英文引号都在里面，
        编码或转义坏了，报告页就会拿到空引文而没人报错。
        """
        restored = json.loads(json.dumps(chart, ensure_ascii=False))
        live = view_for("tarot", chart)
        stored = view_for("tarot", restored)
        assert stored["texts"] == live["texts"]
        for a, b in zip(live["cards"], stored["cards"]):
            assert a["reference"] == b["reference"]

    def test_a_misaligned_block_is_dropped_not_misattached(self):
        """反证：原文块按位配之后要核牌名，对不上就**不挂**（不许张冠李戴）。"""
        draw = {"cards": [{"position": "过去", "card": "愚者",
                           "orientation": "正位", "is_major": True}]}
        chart = {"draw": draw, "texts": {"cards": [reference.card_text("魔术师")],
                                         "source": reference.SOURCE_LINE}}
        cards = tarot_cards(chart)
        assert cards[0]["name"] == "愚者"
        assert "reference" not in cards[0]
        # 报告页与阅读页都走这个函数，所以两边同样不挂
        assert "reference" not in view_for("tarot", chart)["cards"][0]
        assert "reference" not in _card_payload("tarot", chart)["cards"][0]
