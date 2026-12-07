# -*- coding: utf-8 -*-
"""P5-55：内部语言改成"整份一条"，并让产线卡片路径真的发得出来。

## 上一批留下的缺口

P5-54 的判据本体（`segment_check.internal_language_findings`）只在**逐卡**
`check_card` 与**逐段** `check_segment` 里报。后果不是"看不见"，是"看错了形状"：

- 卡片路径：3 张卡各漏一句内部话 → 卡片事件里 3 条同样的「· 待核」，
  而整篇出口（`check_cards(per_card=False)`）一条都不报。读者不会觉得
  "这里有三个问题"，只会觉得这个标记一直是亮的（噪声）。
- 三段式：同一句「本仓未收底本」在结论段、依据段各报一次，建议段再报两个 id。

## 这一轮改什么

1. 判据本体一个字没动，另加一个**整篇出口**：
   `internal_language_doc_findings(text)` 返回 0 或 1 条，`detail` 列全去重后的
   命中词/id（`terms` 给机器读，`term` 保留首次出现的那一个）。
2. 卡片路径：`cards.check_cards(per_card=False)` 扫整份（洞察 + 每张卡的
   `_card_text` + 边界）→ 走 P5-40 的 `answer._doc_level_findings` → 一条
   `SEG_FORM` 黄条。逐卡事件（`_card_event`）不再发它。
3. 三段式：`answer.stream_answer` 收尾扫终稿 `joined` → 同一条黄条；
   逐段出口（`_close_segment`）不再发它。
4. `keep()`：P5-29 的节形状豁免只按 `code` 挡 `SECTION_CODES` 两条
   （`too_few_sections` / `section_without_bullets`）。`internal_language`
   的 `code` 从来不在那份名单里（`card_form.keep` 对它恒 True）——这里把
   这个事实钉住：**只放这一条**，两条节判据照样挡。

## 这条判据不做什么

- 不触发重写（P5-38 血账：改文章越改越糟）；
- 不改 kind 名（`quality:internal_language`，台账与既有测试按它记）；
- 不按卡/按段重复报（一份只一条，detail 里列全）。
"""
from __future__ import annotations

import types

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator import answer as answer_mod
from engine.orchestrator.answer import (ADVISORY_KINDS, _doc_level_findings,
                                        _is_fatal)
from engine.orchestrator.cards import Card, check_cards, parse_cards
from engine.orchestrator.segment_check import (
    INTERNAL_LANGUAGE_KIND,
    internal_language_doc_findings,
    internal_language_hits,
)
from engine.reading import card_form

ANCHOR = "[八字.日主.强弱=身弱]"
KIND = INTERNAL_LANGUAGE_KIND

# 原样沿用 test_internal_language.py 的三句真样本（c1 / z1）。
DIRTY = f"{ANCHOR}，本盘无合适可引原文，原因：判据卡里的禄神一条 verdict 为「无对应」"
DIRTY_ID = "依据：zd.shizi.temper 的 counter"
DIRTY_IMPL = "原因：本仓未收西方占星底本，只有通行读法"
CLEAN = (f"{ANCHOR}，本盘无合适可引原文，"
         "原因：这一条只有通行说法，找不到可逐字核对的原著出处")


# ── 构造器（与 test_card_form.py 同形）───────────────────────────────────────


def _card(title: str, basis: str, scenes: int = 2) -> Card:
    return Card(
        title=title,
        takeaway="先开口的人先赢一半。",
        observe="你常在开口前把话在心里改三遍。",
        scenes=[f"场景{index + 1}" for index in range(scenes)],
        tension="这让你很少说错话，代价是判断被当成没意见。",
        attempt="先把那句话写在便签上，放一晚上再看。",
        reflect=["如果只提一个很小的需求，你最希望对方怎么回应？"],
        anchors=[ANCHOR],
        basis=basis,
        raw=f"{ANCHOR}，{basis}",
    )


def _block(card: Card) -> str:
    lines = [f"## {card.title}", f"金句：{card.takeaway}", f"观察：{card.observe}", "场景："]
    lines += [f"- {scene}" for scene in card.scenes]
    lines += [f"张力：{card.tension}", f"尝试：{card.attempt}"]
    lines += [f"反思：{question}" for question in card.reflect]
    lines += [f"依据：{card.basis}"]
    return "\n".join(lines) + "\n"


def _doc_text(cards: list[Card], *, insight: str = "你开口前会先把自己筛一遍。") -> str:
    text = f"<<<洞察>>>\n{insight}\n\n<<<主题>>>\n"
    text += "\n".join(_block(card) for card in cards)
    text += "\n<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n"
    return text


class _ChunkWriter:
    name = "fake"

    def __init__(self, body: str, size: int = 9) -> None:
        self.body = body
        self.size = size

    def stream_cards(self, ctx: dict):
        for index in range(0, len(self.body), self.size):
            yield self.body[index:index + self.size]


class _SegmentWriter:
    name = "fake"

    def __init__(self, segs, size: int = 13) -> None:
        self.segs = segs
        self.size = size

    def stream(self, ctx: dict):
        for seg, text in self.segs:
            for index in range(0, len(text), self.size):
                yield seg, text[index:index + self.size]

    def rewrite(self, seg, text, findings, ctx):
        raise AssertionError("内部语言判据不该触发重写")


def _run_cards(body: str) -> list:
    generator = answer_mod.stream_cards(_ChunkWriter(body), {"charts": {}}, charts={})
    out = []
    while True:
        try:
            out.append(next(generator))
        except StopIteration:
            return out


def _run_segments(segs) -> list:
    generator = answer_mod.stream_answer(
        _SegmentWriter(segs), {"charts": {}}, charts={},
        tier=types.SimpleNamespace(rewrites=2))
    out = []
    while True:
        try:
            out.append(next(generator))
        except StopIteration:
            return out


def _internal(findings) -> list[dict]:
    return [f for f in (findings or []) if f.get("kind") == KIND]


def _form_detail(events: list) -> list[dict]:
    return [finding for event in events
            if isinstance(event.data, dict) and event.data.get("seg") == ev.SEG_FORM
            for finding in (event.data.get("detail") or [])]


def _segment_detail(events: list) -> list[dict]:
    return [finding for event in events
            if isinstance(event.data, dict) and event.data.get("seg") in ev.SEGMENTS
            for finding in (event.data.get("detail") or [])]


# ── 1. 判据：整份一条，detail 列全 ───────────────────────────────────────────


class TestDocLevelFindingIsOne:
    def test_three_hits_become_exactly_one_finding(self):
        text = "\n".join([DIRTY, DIRTY_ID, DIRTY_IMPL])
        findings = internal_language_doc_findings(text)
        assert len(findings) == 1, findings
        finding = findings[0]
        assert finding["kind"] == KIND
        assert finding["severity"] == "advisory"
        assert finding["card"] == ""

    def test_detail_names_every_term_not_just_the_first(self):
        text = "\n".join([DIRTY, DIRTY_ID, DIRTY_IMPL])
        finding = internal_language_doc_findings(text)[0]
        terms = set(finding["terms"])
        assert {"判据卡", "verdict", "zd.shizi.temper", "counter",
                "本仓", "底本"} == terms, terms
        for term in terms:
            assert term in finding["detail"], (term, finding["detail"])
            assert term in finding["reason"], (term, finding["reason"])

    def test_the_same_term_in_three_cards_is_counted_once(self):
        text = "\n".join([DIRTY, DIRTY, DIRTY])
        finding = internal_language_doc_findings(text)[0]
        assert finding["terms"].count("verdict") == 1, finding["terms"]
        assert len(finding["terms"]) == 2, finding["terms"]  # 判据卡 + verdict

    def test_clean_text_reports_nothing(self):
        assert internal_language_doc_findings(CLEAN) == []
        assert internal_language_doc_findings("") == []

    def test_the_kind_name_and_advisory_bucket_are_unchanged(self):
        """kind 名是台账与既有测试的键：不许借"整份一条"改名。"""
        assert KIND == "quality:internal_language"
        assert KIND in ADVISORY_KINDS
        assert _is_fatal(internal_language_doc_findings(DIRTY)) is False


# ── 2. 卡片路径：产线事件里恰好一条 ─────────────────────────────────────────


class TestCardProductionPath:
    def test_three_cards_with_internal_language_produce_one_warning(self):
        cards = [_card("收入入口", DIRTY), _card("表达", DIRTY + "，" + DIRTY_ID),
                 _card("关系", DIRTY_IMPL)]
        events = _run_cards(_doc_text(cards))
        hits = _internal(_form_detail(events))
        assert len(hits) == 1, hits
        assert {"判据卡", "verdict", "zd.shizi.temper", "counter",
                "本仓", "底本"} == set(hits[0]["terms"])

    def test_the_warning_is_a_form_segment_event_the_client_sees(self):
        """反向证据：产线事件流里真的能收到，而不是只有内部函数返回。"""
        cards = [_card("收入入口", DIRTY), _card("表达", DIRTY)]
        events = _run_cards(_doc_text(cards))
        form_events = [event for event in events
                       if isinstance(event.data, dict)
                       and event.data.get("seg") == ev.SEG_FORM]
        assert form_events, [event.type for event in events]
        assert form_events[-1].type == ev.SEGMENT
        assert form_events[-1].data.get("status") == "warn"
        assert len(_internal(form_events[-1].data.get("detail"))) == 1

    def test_per_card_events_do_not_repeat_it(self):
        """逐卡那半不再各报一遍：3 张卡 → 0 条逐卡条目。"""
        cards = [_card("甲", DIRTY), _card("乙", DIRTY_ID), _card("丙", DIRTY_IMPL)]
        events = _run_cards(_doc_text(cards))
        per_card = [finding for event in events if event.type == ev.CARD
                    for finding in (event.data.get("quality") or [])
                    + (event.data.get("style") or [])]
        assert _internal(per_card) == []

    def test_a_clean_reading_stays_quiet(self):
        cards = [_card("甲", CLEAN), _card("乙", CLEAN), _card("丙", CLEAN)]
        events = _run_cards(_doc_text(cards))
        assert _internal(_form_detail(events)) == []
        assert _internal(_segment_detail(events)) == []

    def test_the_doc_level_half_owns_it(self):
        """`per_card=False`（P5-40 的整篇出口）必须带上这条；逐卡那半不重复。"""
        cards = [_card("甲", DIRTY), _card("乙", CLEAN)]
        doc = parse_cards(_doc_text(cards))
        whole = _internal(check_cards(doc, {}, per_card=False))
        assert len(whole) == 1, whole
        assert _internal(_doc_level_findings(doc, {}, "")) == whole

    def test_it_is_advisory_and_never_degrades_the_reading(self):
        cards = [_card("甲", DIRTY), _card("乙", CLEAN)]
        generator = answer_mod.stream_cards(_ChunkWriter(_doc_text(cards)),
                                            {"charts": {}}, charts={})
        out = []
        while True:
            try:
                out.append(next(generator))
            except StopIteration as stop:
                _text, degraded, _facts, doc = stop.value
                break
        assert degraded is False
        assert doc.get("cards"), "只提示，不改内容"
        # 允许的 `corrected` 只有一种：删掉内部 id（P1-7 的 scrub）；重写不允许。
        for event in (e for e in out if e.type == ev.CORRECTED):
            assert "citation:" not in event.data.get("text", "")


# ── 3. 三段式路径：同样只一条 ───────────────────────────────────────────────


class TestThreePartProductionPath:
    SEGS = [
        ("verdict", "12 月 3 日前把方案写完，原因：本仓未收底本。"),
        ("reason", "原典这一格：本仓未收西方占星底本，只有通行读法、无底本可校。"),
        ("advice", "1. [12 月 10 日前] 挑一个方案先写清标准（自检：能说出否的是哪条）\n"
                   "   依据：zd.shizi.temper 的 counter"),
    ]
    CLEAN_SEGS = [
        ("verdict", "12 月 3 日前把方案写完，因为这一条只有通行说法。"),
        ("reason", "原典这一格：这一条只有通行说法，找不到可逐字核对的原著出处。"),
        ("advice", "1. [12 月 10 日前] 挑一个方案先写清标准（自检：能说出否的是哪条）"),
    ]

    def test_one_finding_for_the_whole_reading(self):
        events = _run_segments(self.SEGS)
        hits = _internal(_form_detail(events))
        assert len(hits) == 1, hits
        assert {"本仓", "底本", "zd.shizi.temper", "counter"} == set(hits[0]["terms"])

    def test_segments_no_longer_each_report_their_own_copy(self):
        events = _run_segments(self.SEGS)
        assert _internal(_segment_detail(events)) == [], _segment_detail(events)

    def test_clean_segments_stay_quiet(self):
        events = _run_segments(self.CLEAN_SEGS)
        assert _internal(_form_detail(events)) == []
        assert _internal(_segment_detail(events)) == []

    def test_no_rewrite_is_spent_on_it(self):
        events = _run_segments(self.SEGS)
        # 允许的 `corrected` 只有一种：删掉内部 id（P1-7 的 scrub）；重写不允许。
        for event in (e for e in events if e.type == ev.CORRECTED):
            assert "citation:" not in event.data.get("text", "")


# ── 4. 机器语法不是内部语言：`判据：` 行与 `[citation:…]` 同一档 ────────────


class TestContractMachineSyntaxIsNotLeakage:
    """卡片契约**要求**每张卡写一行 `判据：bz.x、bz.y`（theme_cards.md:183-188）。

    这一行由 `_parse_card` 解析进 `Card.judgments`，界面展示的是解析后的原文/出处，
    不是这行的 id。若不先摘掉，每张挂了判据的卡都会因为它被判内部语言——一份
    解读必报一条，本轮"整份一条"的出口就变成常驻噪声。这和 `[citation:…]`
    是同一个口径：机器语法先摘，判的才是读者看到的散文。
    """

    def test_the_judgment_line_is_stripped_before_scanning(self):
        line = "判据：bz.zhengyin.yuegan、zw.tianji.guanlu"
        assert internal_language_hits(line) == []
        assert internal_language_doc_findings(line) == []

    def test_an_id_in_prose_is_still_caught(self):
        """只摘机器行，不摘散文：读者真会看到的 id 照旧要报。"""
        assert [term for term, _snippet in
                internal_language_hits("这条依据来自 bz.zhengyin.yuegan")] == \
            ["bz.zhengyin.yuegan"]

    def test_a_realistic_card_with_a_judgment_line_stays_clean(self):
        block = _block(_card("甲", CLEAN)).rstrip() + "\n判据：zw.tianji.guanlu\n"
        body = ("<<<洞察>>>\n你开口前会先把自己筛一遍。\n\n<<<主题>>>\n" + block
                + "\n<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n")
        events = _run_cards(body)
        assert _internal(_form_detail(events)) == []

    def test_the_judgment_id_is_not_listed_among_the_hits(self):
        block = _block(_card("甲", DIRTY)).rstrip() + "\n判据：zw.tianji.guanlu\n"
        body = ("<<<洞察>>>\n你开口前会先把自己筛一遍。\n\n<<<主题>>>\n" + block
                + "\n<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n")
        hits = _internal(_form_detail(_run_cards(body)))
        assert len(hits) == 1, hits
        assert "zw.tianji.guanlu" not in hits[0]["terms"], hits[0]["terms"]


# ── 5. keep()：只放这一条，P5-29 的两条节判据照样挡 ────────────────────────


class TestKeepExemptionIsNotWidened:
    def test_internal_language_passes_the_card_exemption(self):
        """P5-29 的 `keep()` 按 `code` 判；这条的 code 从来不在 SECTION_CODES 里。"""
        assert card_form.keep({"kind": KIND, "code": "internal_language"}) is True

    @pytest.mark.parametrize("code", ["too_few_sections", "section_without_bullets"])
    def test_the_two_section_codes_are_still_exempted(self, code):
        """只放这一条：3 张卡够不到 4 节，这两条在卡片路径上仍然不该常驻。"""
        assert card_form.keep({"kind": f"form:{code}", "code": code}) is False
