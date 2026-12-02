# -*- coding: utf-8 -*-
"""`quote:padding`：「依据」里引的原文**值不值钱**（P5-50）。

## 为什么要有这一条

P5-46 把「依据：」改成必填二选一，并在契约里点名三条**不许**：「挑最没信息量的那句
来凑数」「同一条原文在同一份输出里只许用一次」「不许掐半句」。第三条有
`quote:truncated`，必填有 `quote:slot_missing`，`quote:overweight` 管"贴太多"——
**"凑数"此前没有任何判据**，整批改动里只有这一格靠人眼。本判据把它变成可机检的。

## 这份测试钉的八件事

1. **词表从数据来**：`PAD_JUDGMENT_WORDS` 必须等于 `yijing.json` 按"分句在 ≥4 个
   不同卦里出现过且 ≤2 字"重算出来的那一份——手改常量会立刻红；
2. 三种形态各自的判法（`judgment_only` / `too_short` / `reused`）；
3. **不误伤**：8 个字以上、确实相关的原文一律不报（真样本里最短的真引用就是 8 字）；
4. 两条闸门：没引到的不报（那是 `slot_missing`）、弃权语在场的槽不报（P5-46 允许）；
5. 卡片路径与三段式路径同一个落点（依据行 / 依据段）、同一份实现；
6. 出口：`style`（不点亮「· 待核」）、advisory、**不触发重写**、进 metrics；
7. 跨卡复用必须**整份**才判得出来，同一张卡重复引不算，弃权语槽不算；
8. 不削弱既有口径：`_compact` / `_quote_hit` / `quote_slot` / `quote_audit` 的结论
   一个字没动（反证：判据本体只**读**它们）。
"""

from __future__ import annotations

import json
import pathlib
from collections import Counter

import pytest

from engine.orchestrator import answer, cards as cardmod, segment_check
from engine.orchestrator.cards import (QUOTE_PADDING_KIND, STYLE_KINDS, Card, CardsDoc,
                                       YAO_LABEL_RE, check_card, is_trust_finding,
                                       metrics, parse_cards)
from engine.reading.quote_match import (CLAUSE_MARKS, PAD_JUDGMENT_ONLY, PAD_JUDGMENT_WORDS,
                                        PAD_SHORT_CHARS, PAD_TOO_SHORT, QUOTE_MIN_CHARS,
                                        _compact, _judgment_only, _quote_hit, quote_audit,
                                        quote_padding, quote_padding_reuse, quote_slot)

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIND = QUOTE_PADDING_KIND

# 大有卦：卦辞只有「元亨」两个字，爻辞有内容——契约要的正是"改引爻辞或弃权"。
GUACI = "元亨。"
YAOCI = "初九：无交害，匪咎，艰则无咎。"
ANCHOR = "[卦.本卦=大有]"
SEGMENTS = [("卦辞", GUACI), ("爻辞（初九）", YAOCI[3:])]

SLOT_JUDGMENT = f"{ANCHOR}，卦辞「元亨」——大通。"
SLOT_YAOCI = f"{ANCHOR}，爻辞「无交害，匪咎，艰则无咎」——先别惹事，熬过去。"
SLOT_ABSTAIN = (f"{ANCHOR}，本盘无合适可引原文，原因：卦辞只有「元亨」二字，"
                "没有可承载的内容")
SLOT_ANCHOR_ONLY = f"{ANCHOR} [卦.变卦=乾]"

BASE = dict(
    observe="你开口前会先在心里改三遍句子。",
    scenes=["开会时想到一个问题又咽回去", "和家人分歧时说听你的"],
    tension="这让你成为很少说错话的人，代价是判断被当成没意见。",
    attempt="先把那句话写在便签上，不发送。",
    reflect=["如果只提一个很小的需求，你最希望对方怎么回应？"],
)


@pytest.fixture(scope="module")
def charts() -> dict:
    return {"gua": {"texts": {"available": True, "guaci": GUACI,
                              "yaoci": [{"position": 1, "text": YAOCI}]}}}


def _card(**overrides) -> Card:
    return Card(title="表达方式", **{**BASE, **overrides})


def _padding_findings(card: Card, chart: dict) -> list[dict]:
    return [finding for finding in check_card(card, chart) if finding["kind"] == KIND]


# ── 1. 词表必须是从 yijing.json 重算出来的那一份（防手拍） ────────────────────
def _yijing_segments() -> list[tuple[str, str, str]]:
    """450 条原文（卦辞 64 + 爻辞 386，爻名先剥掉）。与 `cards._yao_quotes` 同源。"""
    data = json.loads((ROOT / "engine/gua/data/yijing.json").read_text(encoding="utf-8"))
    rows: list[tuple[str, str, str]] = []
    for hexagram in data["hexagrams"]:
        name = str(hexagram.get("name") or "")
        if str(hexagram.get("guaci") or "").strip():
            rows.append((name, f"{name}·卦辞", str(hexagram["guaci"]).strip()))
        for line in hexagram.get("lines") or []:
            text = str(line or "").strip()
            hit = YAO_LABEL_RE.match(text)
            body = text[hit.end():].strip() if hit else text
            if body:
                rows.append((name, f"{name}·{hit.group(1) if hit else '爻辞'}", body))
    return rows


def _clauses(text: str) -> list[str]:
    """按 `CLAUSE_MARKS` 切分句，再用生产归一化 `_compact` 收口（不另写一套）。"""
    pieces: list[str] = []
    buf: list[str] = []
    for ch in str(text or ""):
        if ch in CLAUSE_MARKS:
            if _compact("".join(buf)):
                pieces.append(_compact("".join(buf)))
            buf = []
        else:
            buf.append(ch)
    if _compact("".join(buf)):
        pieces.append(_compact("".join(buf)))
    return pieces


class TestVocabularyComesFromTheData:
    """词表不是拍的：它等于"在 ≥4 个不同卦里出现过的 1–2 字分句"。

    这份重算**故意写在测试里**：`quote_match` 是纯文本逻辑，不该在 import 时读数据文件；
    而"常量与数据对得上"这件事必须有人盯着——手改常量而不改数据，这里就红。
    """

    MIN_HEX = 4
    MAX_CHARS = 2

    def test_the_frozen_set_is_what_the_data_yields(self):
        where: dict[str, set[str]] = {}
        for hexagram, _label, text in _yijing_segments():
            for piece in _clauses(text):
                where.setdefault(piece, set()).add(hexagram)
        derived = {piece for piece, seen in where.items()
                   if len(seen) >= self.MIN_HEX and len(piece) <= self.MAX_CHARS}
        assert derived == set(PAD_JUDGMENT_WORDS), \
            "词表与 yijing.json 重算的结果不一致（手改过常量，或数据变了）"

    def test_the_three_percent_threshold_is_documented_by_the_spread(self):
        """≥4 个卦是"反复出现"的证据：≥2 卦的 79 个里混着一篇一处的句子。"""
        where: dict[str, set[str]] = {}
        for hexagram, _label, text in _yijing_segments():
            for piece in _clauses(text):
                where.setdefault(piece, set()).add(hexagram)
        spread = Counter(len(seen) for seen in where.values())
        assert spread[1] >= 800, "内容句各不相同：绝大多数分句只出现一次"
        assert sum(1 for value in where.values() if len(value) >= 2) == 79
        assert sum(1 for value in where.values() if len(value) >= 4) == 27

    def test_judgment_words_are_pure_and_content_words_are_not(self):
        for word in ("元亨", "利贞", "无咎", "悔亡", "亨", "吉", "元亨利贞", "大吉无咎"):
            assert _judgment_only(_compact(word)), word
        for word in ("潜龙勿用", "黄裳元吉", "亢龙有悔", "利女贞", "飞龙在天",
                     "利涉大川", "利有攸往", "无不利", "包羞"):
            assert not _judgment_only(_compact(word)), word

    def test_the_two_char_cap_is_what_keeps_eight_char_quotes_out(self):
        """3–4 字的复现分句都带宾语/条件，收进词表会把 8–9 字的整条卦辞判成凑数。

        益卦辞「利有攸往，利涉大川」（8 字）与恒卦辞「亨，无咎，利贞，利有攸往」
        （9 字）正是用户点名的"8~12 字但确实相关"那一档。
        """
        assert not _judgment_only(_compact("利有攸往利涉大川"))
        assert not _judgment_only(_compact("亨无咎利贞利有攸往"))
        assert _judgment_only(_compact("元亨利贞无咎")), "随卦辞确实只有吉凶"

    def test_how_many_whole_segments_the_vocabulary_bites(self):
        """词表在 450 条原文上整段吃掉的正好这 10 条（多一条少一条都要有人解释）。"""
        whole = sorted((_compact(text), label) for _hexagram, label, text
                       in _yijing_segments() if _judgment_only(_compact(text)))
        assert whole == sorted([
            ("利贞", "大壮·卦辞"), ("元亨", "大有·卦辞"), ("贞吉", "大壮·九二"),
            ("悔亡", "恒·九二"), ("无咎", "解·初六"), ("亨利贞", "兑·卦辞"),
            ("元吉亨", "鼎·卦辞"), ("元亨利贞", "乾·卦辞"),
            ("大吉无咎", "萃·九四"), ("元亨利贞无咎", "随·卦辞")])
        assert max(len(text) for text, _label in whole) == 6, \
            "纯断语最长只有 6 字：更长的一律带宾语（益 8 字、恒 9 字）"

    def test_the_known_miss_is_recorded(self):
        """归妹卦辞通篇是占辞，但「无攸利」是 3 字词被 ≤2 字闸门挡住——已知少报。"""
        assert not _judgment_only(_compact("征凶无攸利"))

    def test_the_short_line_sits_below_the_shortest_real_quote(self):
        """真样本（P5-47 的 24 份，`p550_measure.py`）最短的真引用是 8 字。"""
        from engine.reading.quote_match import PAD_SHORT_CHARS as limit

        assert limit < 8, "取到 8 会把三条真引用（8 字）判成凑数"
        assert limit <= QUOTE_MIN_CHARS, "落在本模块早已定下的噪声带里（2–5 字不算证据）"
        assert limit > 2, "取 2 会误伤『本盘无合适可引原文，原因：卦辞『利女贞』…』"


# ── 2. 判据本体：三种形态 ──────────────────────────────────────────────────
class TestTheCriterion:
    def test_pure_judgment_word(self):
        hit = quote_padding(SLOT_JUDGMENT, SEGMENTS)
        assert hit is not None
        assert hit["code"] == PAD_JUDGMENT_ONLY
        assert hit["label"] == "卦辞"
        assert hit["quoted"] == "元亨"
        assert hit["pure"] is True

    def test_too_short_but_with_content(self):
        """「包羞」2 个字是内容，不是断语词——它栽在长度上（这条形态确实存在）。"""
        segments = [("爻辞（六三）", "包羞")]
        hit = quote_padding(f"{ANCHOR}，爻辞「包羞」——忍着。", segments)
        assert hit is not None
        assert hit["code"] == PAD_TOO_SHORT
        assert hit["pure"] is False and hit["short"] is True

    def test_both_at_once_reports_the_more_specific_code(self):
        """「元亨」既短又是断语词：报 `judgment_only`，它说清了"为什么短也值得报"。"""
        hit = quote_padding(SLOT_JUDGMENT, SEGMENTS)
        assert hit["short"] is True
        assert hit["code"] == PAD_JUDGMENT_ONLY

    def test_a_real_quote_is_quiet(self):
        assert quote_padding(SLOT_YAOCI, SEGMENTS) is None

    def test_an_eight_char_quote_is_not_touched(self):
        """用户点名的边界：8~12 字、确实相关的那一档**不许**因为短就报。

        真样本里最短的真引用就是 8 字（P5-47 的 24 份，`p550_measure.py`），
        所以 `PAD_SHORT_CHARS` 必须落在它下面。
        """
        segments = [("爻辞（九二）", "见龙在田，利见大人。")]
        hit = quote_padding(f"{ANCHOR}，爻辞「见龙在田，利见大人」——你已经被人看见了。",
                            segments)
        assert hit is None, "8 字、有内容、逐字照抄：这是真引用"

    def test_a_short_source_quoted_whole_still_reports(self):
        """短原文整段照抄**照样报**——这是刻意的，不是漏了豁免。

        材料里只有那一段（家人卦辞「利女贞」3 字）时，"能引"的原文本身当不了依据，
        正确写法是改引爻辞或写弃权语＋理由。判据要让写手看见这件事。
        """
        hit = quote_padding(f"{ANCHOR}，卦辞「利女贞」——先把家里的事理顺。",
                            [("卦辞", "利女贞")])
        assert hit is not None
        assert hit["code"] == PAD_TOO_SHORT

    def test_the_gate_that_makes_it_disjoint_from_slot_missing(self):
        """一个字都没引到 → 不判。那是 `quote:slot_missing` 的地盘。"""
        assert quote_padding(SLOT_ANCHOR_ONLY, SEGMENTS) is None
        assert quote_slot(SLOT_ANCHOR_ONLY, SEGMENTS)["state"] == "no_quote_no_abstain"

    def test_an_abstention_that_mentions_the_source_is_quiet(self):
        """P5-46 允许"不引但说明理由"，理由里顺带提到原文是合规写法。

        真样本里的形状：「本盘无合适可引原文，原因：卦辞『利女贞』只讲一家之内的
        持守之道…」——里面的『利女贞』是它在解释，不是它的依据。
        """
        assert quote_padding(SLOT_ABSTAIN, SEGMENTS) is None

    def test_empty_slot(self):
        assert quote_padding("", SEGMENTS) is None
        assert quote_padding(SLOT_JUDGMENT, []) is None

    def test_it_reads_the_same_normalisation(self):
        """标点/空白不算内容：`元 亨` 与 `元亨` 同一件事（`_compact` 的口径）。"""
        assert quote_padding(f"{ANCHOR}，卦辞「元 亨」——大通。", SEGMENTS)["code"] == \
            PAD_JUDGMENT_ONLY


# ── 3. 不削弱既有判据（只读，不改） ─────────────────────────────────────────
class TestItDoesNotWeakenTheOthers:
    def test_quote_hit_and_compact_keep_their_behaviour(self):
        assert _quote_hit("元亨", "卦辞「元亨」") == (True, 2)
        assert _quote_hit("元亨。", "卦辞「元」") == (False, 1)
        assert _compact("元 亨。") == "元亨"

    def test_slot_state_is_unchanged(self):
        assert quote_slot(SLOT_JUDGMENT, SEGMENTS)["state"] == "quoted"
        assert quote_slot(SLOT_ABSTAIN, SEGMENTS)["state"] == "quoted"

    def test_audit_keeps_its_own_gate(self):
        """短原文上 `quote_audit` 照旧 `judged=False`（本批没放宽它）。"""
        assert quote_audit([("卦辞", "元亨")], SLOT_JUDGMENT)["judged"] is False

    def test_padding_does_not_replace_the_other_quote_kinds(self, charts):
        """"一句没抄"的卡仍由 `quote:not_verbatim` 报，不会被本判据顶掉。"""
        kinds = [finding["kind"] for finding in
                 check_card(_card(anchors=[ANCHOR], basis=SLOT_ANCHOR_ONLY), charts)]
        assert "quote:not_verbatim" in kinds
        assert KIND not in kinds


# ── 4. 卡片路径接线 + 出口 ─────────────────────────────────────────────────
class TestCardPath:
    def test_pure_judgment_slot_reports_once(self, charts):
        findings = _padding_findings(_card(anchors=[ANCHOR], basis=SLOT_JUDGMENT), charts)
        assert len(findings) == 1, "依据行只有一行，修法只有一处"
        finding = findings[0]
        assert finding["code"] == PAD_JUDGMENT_ONLY
        assert finding["card"] == "表达方式"
        assert finding["system"] == "gua"
        assert finding["segment"] == "卦辞"
        assert "元亨" in finding["reason"], "reason 里要贴出被引的那一句"
        assert "弃权" in finding["reason"], "要给出修法：换一句，或弃权＋理由"

    def test_a_good_slot_is_quiet(self, charts):
        assert _padding_findings(_card(anchors=[ANCHOR], basis=SLOT_YAOCI), charts) == []

    def test_abstention_is_quiet(self, charts):
        assert _padding_findings(_card(anchors=[ANCHOR], basis=SLOT_ABSTAIN), charts) == []

    def test_nothing_was_given_means_no_obligation(self):
        assert _padding_findings(_card(anchors=[ANCHOR], basis=SLOT_JUDGMENT), {}) == []

    def test_a_card_anchoring_another_system_is_not_judged(self, charts):
        card = _card(anchors=["[八字.日主.强弱=身弱]"], basis=SLOT_JUDGMENT)
        assert _padding_findings(card, charts) == []

    def test_it_is_style_and_advisory(self, charts):
        assert KIND in STYLE_KINDS
        assert is_trust_finding({"kind": KIND}) is False
        finding = _padding_findings(_card(anchors=[ANCHOR], basis=SLOT_JUDGMENT), charts)[0]
        assert finding["severity"] == "advisory"

    def test_it_does_not_reach_quality(self, charts):
        from engine.orchestrator.answer import _card_event

        payload = _card_event(_card(anchors=[ANCHOR], basis=SLOT_JUDGMENT),
                              0, charts, check_card).data
        assert KIND not in [item["kind"] for item in payload["quality"]], \
            "「· 待核」不该被这条点亮：引文是逐字的，读者核得到"
        assert KIND in [item["kind"] for item in payload["style"]]

    def test_it_never_spends_a_rewrite(self, monkeypatch, charts):
        """P5-38 的血账：引用类度量一旦触发重写，重写会把英文原句塞进中文正文。"""
        assert KIND in answer.ADVISORY_KINDS
        # 只留这一条 finding：这片盘面是"只有 texts 的裸 chart"，锚点解析不了，
        # `anchor` / `quality:anchor_not_used` 会正常触发重写——那是另一档问题，
        # 本条测试量的只是"引用类度量花不花重写预算"。
        monkeypatch.setattr(answer, "check_segment",
                            lambda seg, text, charts, deep=False, **kw:
                            segment_check._padding_findings(seg, text, charts))

        class _Writer:
            def __init__(self):
                self.calls = 0

            def rewrite(self, seg, text, findings, ctx):
                self.calls += 1
                return text

        class _Tier:
            rewrites = 3

        writer = _Writer()
        flag = answer._Flag()
        events = list(answer._close_segment(
            writer, "reason", {"reason": SLOT_JUDGMENT}, {}, charts, _Tier(), flag))
        assert writer.calls == 0, "advisory 判据花掉了重写预算"
        assert flag.value is False, "advisory 不该让整份解读降级"
        assert KIND in [item["kind"] for item in events[0].data["detail"]]

    def test_metrics_counts_it(self, charts):
        text = ("<<<主题>>>\n## 卡\n"
                + "".join(f"{name}：{value}\n" for name, value in [
                    ("金句", "短句"), ("观察", "你开口前会先改三遍。"),
                    ("场景", ""), ("张力", "这让你很少说错话。"),
                    ("尝试", "先写在便签上。"), ("反思", "你希望怎样？"),
                    ("依据", SLOT_JUDGMENT)]) + "- 第一个场面\n- 第二个场面\n")
        facts = metrics(parse_cards(text), text, charts)
        assert facts["quote_padding"] == 1


# ── 5. 跨卡复用（必须整份才判得出来） ──────────────────────────────────────
def _doc(*slots: str) -> CardsDoc:
    return CardsDoc(cards=[Card(title=f"卡{index}", anchors=[ANCHOR], basis=slot, **BASE)
                           for index, slot in enumerate(slots, 1)])


class TestCrossCardReuse:
    def test_two_cards_quoting_the_same_line(self, charts):
        doc = _doc(SLOT_YAOCI, f"{ANCHOR}，爻辞「无交害，匪咎，艰则无咎」——先守。")
        findings = [finding for finding in
                    cardmod._padding_reuse_problems(doc, charts) if finding["kind"] == KIND]
        assert len(findings) == 1, "两段原文各被复用一次 → 一条"
        finding = findings[0]
        assert finding["code"] == "reused"
        assert sorted(finding["cards"]) == ["卡1", "卡2"]
        assert finding["segment"] == "爻辞（初九）"
        assert "只许用一次" in finding["reason"], "把契约原话贴出来"

    def test_it_reaches_check_cards_doc_half(self, charts):
        """整篇那一半（`check_cards(..., per_card=False)`）必须报得出来。"""
        doc = _doc(SLOT_YAOCI, f"{ANCHOR}，爻辞「无交害，匪咎，艰则无咎」——先守。")
        kinds = [finding["kind"] for finding in
                 cardmod.check_cards(doc, charts, per_card=False)]
        assert KIND in kinds

    def test_one_card_quoting_twice_is_not_reuse(self, charts):
        """同一张卡的依据行只有一行——重复指的是跨卡，不是"我自己说了两遍"。"""
        assert quote_padding_reuse([("卡1", SLOT_YAOCI, SEGMENTS),
                                    ("卡1", SLOT_YAOCI, SEGMENTS)]) == []

    def test_an_abstention_does_not_count_as_using_it(self, charts):
        """一张卡弃权时提到原文，不能算"它也拿这句当了依据"。"""
        doc = _doc(SLOT_YAOCI, f"{ANCHOR}，本盘无合适可引原文，原因："
                              "爻辞讲的是不惹事，与这条结论对不上")
        assert cardmod._padding_reuse_problems(doc, charts) == []

    def test_two_different_lines_are_not_reuse(self, charts):
        doc = _doc(SLOT_YAOCI, SLOT_JUDGMENT)
        assert cardmod._padding_reuse_problems(doc, charts) == []

    def test_reuse_is_reported_once_per_source_even_for_three_cards(self, charts):
        doc = _doc(SLOT_YAOCI, SLOT_YAOCI, SLOT_YAOCI)
        findings = [finding for finding in
                    cardmod._padding_reuse_problems(doc, charts) if finding["kind"] == KIND]
        assert len(findings) == 1
        assert len(findings[0]["cards"]) == 3, "三张卡一起点名，不刷三条"


# ── 6. 三段式路径（塔罗 / 星座走 `stream_answer`） ─────────────────────────
class TestSegmentPath:
    def test_it_sits_on_the_reason_segment_only(self, charts):
        for seg in ("verdict", "advice"):
            assert segment_check._padding_findings(seg, SLOT_JUDGMENT, charts) == []

    def test_pure_judgment_reports_once(self, charts):
        findings = segment_check._padding_findings("reason", SLOT_JUDGMENT, charts)
        assert len(findings) == 1
        assert findings[0]["code"] == PAD_JUDGMENT_ONLY
        assert findings[0]["segment_label"] == "依据"
        assert findings[0]["severity"] == "advisory"

    def test_it_goes_through_check_segment(self, charts):
        kinds = [finding["kind"] for finding in
                 segment_check.check_segment("reason", SLOT_JUDGMENT, charts)]
        assert KIND in kinds

    def test_a_good_reason_segment_is_quiet(self, charts):
        assert segment_check._padding_findings("reason", SLOT_YAOCI, charts) == []

    def test_nothing_given_means_no_obligation(self):
        assert segment_check._padding_findings("reason", SLOT_JUDGMENT, {}) == []

    def test_tarot_goes_through_the_same_whitelist_gate(self, monkeypatch):
        """塔罗的原文闸门仍是 `llm_writer.FIELDS["tarot"]`（与另外三条引用类判据同源）。"""
        from engine.orchestrator import llm_writer
        from engine.tarot.engine import build_tarot_draw

        chart = build_tarot_draw({"spread": "three", "question": "要不要换工作",
                                  "seed": 7, "time_factor": "morning"})
        charts = {"tarot": chart}
        body = "依据：牌面说的是先守住手里的东西。"
        monkeypatch.setitem(llm_writer.FIELDS, "tarot", ("draw", "positions", "analysis"))
        assert segment_check._padding_findings("reason", body, charts) == []


# ── 7. 只有一份实现 ────────────────────────────────────────────────────────
class TestSingleImplementation:
    def test_the_two_paths_share_one_function(self):
        """两条路径都调 `quote_match.quote_padding`，各自只留"哪一格、哪几段"，
        与另外四条引用类判据同一种分工（模块说明里写着为什么）。"""
        for name in ("engine/orchestrator/cards.py", "engine/orchestrator/segment_check.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            assert "quote_padding(" in source, name
            assert "PAD_JUDGMENT_WORDS" not in source, f"{name} 里又抄了一份断语词表"
            assert "PAD_SHORT_CHARS" not in source, f"{name} 里又定了一个引文下限"

    def test_the_contract_wording_exists_in_the_prompts(self):
        """判据量的三件事必须写在契约里，否则写手不知道该改什么。"""
        for name in ("engine/orchestrator/prompts/theme_cards.md",
                     "engine/orchestrator/prompts/gua_cards.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            assert "直接相关" in text, name
            assert "只许用一次" in text, name
