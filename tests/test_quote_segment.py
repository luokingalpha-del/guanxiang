# -*- coding: utf-8 -*-
"""`quote:not_verbatim` 在三段式路径上：结论 / 依据里那句原话到底有没有被抄出来。

## 为什么这条判据必须补到三段式

四个入口里，`chart` 与 `gua` 走 `stream_cards`（卡片路径），**塔罗与星座走
`stream_answer`**（三段式）。而 `answer.py` 里只有一处 `check_card(...)`——三段式
一条引文判据都没有。于是 P5-37 把韦特原文、星座 36 条读法送进材料之后，
**没有任何机械判据能看它们有没有被用上**。验不了等于没做（P5-38）。

判据要回答的不是"补齐了没有",而是：**我们把原文交出去了，写手有没有真的交给读者。**

## 这份测试钉的四件事

1. 比对逻辑只有一份（`engine/reading/quote_match.py`），卡片路径只是再出口；
2. 只查"确实发出去过的原文"——没发出去的要求引用就是逐条误报；
3. 一个体系只报一条；全段太短判不了就不报；
4. 只在结论 / 依据两段上判，**建议段不计**（建议里引原话是正常的）。
"""

from __future__ import annotations

import pathlib

import pytest

from engine.orchestrator import cards as cardmod
from engine.orchestrator import events as ev
from engine.orchestrator import llm_writer, segment_check
from engine.orchestrator.segment_check import (QUOTE_SEGMENTS, _quote_findings,
                                               _quote_sources_for_segment, check_segment)
from engine.reading import quote_match

QUOTE_KIND = "quote:not_verbatim"
ROOT = pathlib.Path(__file__).resolve().parent.parent

REWRITE = "2026 年这一卦说的是先坏后好，眼下还在坏的那半段，先把手里的三件事稳住。"
QUOTED = "爻辞「上九，倾否，先否后喜」——先闭着，后来才开。"


@pytest.fixture(scope="module")
def fou_texts() -> dict:
    """否卦的卦辞与上九爻辞——直接从真数据层取，不是手写字符串。"""
    from engine.gua import texts as gua_texts

    return gua_texts.for_cast("否", [6])


@pytest.fixture(scope="module")
def gua_charts(fou_texts) -> dict:
    return {"gua": {"texts": fou_texts}}


@pytest.fixture(scope="module")
def tarot_chart() -> dict:
    from engine.tarot.engine import build_tarot_draw

    return build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7,
                             "time_factor": "morning"})


@pytest.fixture(scope="module")
def zodiac_chart() -> dict:
    from engine.zodiac import knowledge as zodiac

    return zodiac.facts("金牛", 5, 10)


@pytest.fixture(scope="module")
def bazi_chart() -> dict:
    from engine.bazi.engine import build_bazi_chart

    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                       "tz_offset_minutes": 480},
    })


def _quotes(findings: list[dict]) -> list[dict]:
    return [finding for finding in findings if finding.get("kind") == QUOTE_KIND]


# ── 1. 比对逻辑只有一份 ────────────────────────────────────────────────────
class TestSingleImplementation:
    """`cards.py` 只再出口，不许再留一份实现。

    P5-37 已经为"两份裁剪逻辑"返工过一次（`6a1166a` 写了一份展示裁剪，
    `490c9e1` 又要写第二份，最后靠 `reference.display_block()` 合并）。判据比裁剪
    更危险：阈值与"短段算不算引过"分叉之后，两条路径都会"看起来对"。
    """

    def test_cards_reexports_the_same_objects(self):
        assert cardmod._longest_common_run is quote_match._longest_common_run
        assert cardmod.QUOTE_RATIO is not None and cardmod.QUOTE_RATIO == quote_match.QUOTE_RATIO
        assert cardmod.QUOTE_MIN_CHARS == quote_match.QUOTE_MIN_CHARS

    def test_thresholds_are_the_stated_numbers(self):
        assert (quote_match.QUOTE_RATIO, quote_match.QUOTE_MIN_CHARS) == (0.6, 6)

    def test_cards_does_not_define_the_comparison_again(self):
        source = (ROOT / "engine/orchestrator/cards.py").read_text(encoding="utf-8")
        for name in ("def _compact(", "def _longest_common_run(", "def _quote_hit("):
            assert name not in source, f"cards.py 里又长出了第二份 `{name}`"
        assert "from engine.reading.quote_match import" in source

    def test_segment_check_does_not_reimplement_it_either(self):
        source = (ROOT / "engine/orchestrator/segment_check.py").read_text(encoding="utf-8")
        for name in ("def _compact(", "def _longest_common_run(", "def _quote_hit("):
            assert name not in source, f"segment_check.py 里长出了 `{name}`"
        assert "quote_audit(" in source


# ── 2. 卦：引了不报、改写才报 ─────────────────────────────────────────────
class TestGuaSegment:
    def test_paraphrase_in_verdict_is_reported(self, gua_charts):
        findings = _quote_findings("verdict", REWRITE, gua_charts)
        assert len(findings) == 1, findings
        finding = findings[0]
        assert finding["system"] == "gua"
        assert finding["code"] == "not_verbatim"
        assert finding["segments"] == ["卦辞", "爻辞（上九）"], "要报出缺的是哪几段"
        assert finding["severity"] == "advisory"
        assert "倾否" in finding["reason"], "要报出原文前几个字，才核得动"

    def test_verbatim_quote_in_verdict_is_quiet(self, gua_charts):
        assert _quote_findings("verdict", QUOTED, gua_charts) == []

    def test_the_two_segments_are_judged_separately(self, gua_charts):
        """结论段与依据段各判各的：这是"逐段验收"的粒度，不是整篇一次。

        两段都不带原话 → 两条（**每段一个体系一条**）；一段引到了 → 只剩另一段那条。
        """
        assert len(_quote_findings("verdict", REWRITE, gua_charts)) == 1
        assert len(_quote_findings("reason", REWRITE, gua_charts)) == 1
        assert _quote_findings("reason", f"依据是这样：{QUOTED}", gua_charts) == []

    def test_one_system_reports_once_even_with_two_sources(self, gua_charts):
        """卦辞 + 爻辞都不算引过，也只报一条——引了卦辞没引爻辞不算问题。"""
        findings = _quote_findings("reason", REWRITE, gua_charts)
        assert len(findings) == 1
        assert len(findings[0]["segments"]) == 2

    def test_short_sources_are_not_judged(self):
        """全段 < 6 字判不了：`利贞`（2 字）任何一句中文都可能顺带出现。"""
        charts = {"gua": {"texts": {"available": True, "guaci": "利贞", "yaoci": []}}}
        # 原文表里**有**这一段（不是没给过原文），但 2 字短于下限，判不了：
        # 那是 quote_audit 的 judged=False，不是引到了。
        assert [label for label, _q in _quote_sources_for_segment(charts)["gua"]] == ["卦辞"]
        assert _quote_findings("verdict", REWRITE, charts) == []

    def test_texts_unavailable_means_nothing_was_given(self, gua_charts, fou_texts):
        charts = {"gua": {"texts": {**fou_texts, "available": False}}}
        assert _quote_findings("verdict", REWRITE, charts) == []

    def test_the_ratio_is_real_on_this_path_too(self, gua_charts):
        """13 字（去标点）的否卦卦辞要求连续对上 8 个字：7 过不了、8 过得了。

        与卡片路径同一套阈值——这条断言防的是"两处各定一个数"。

        **P5-45 口径修正（这条测试原先断言 `== []`）**：那 8 个字断在「君子|贞」
        中间（原文是「不利君子贞」），引文按原样在原文里查不到。旧断言之所以成立，
        靠的是"截断判据当时对 13 字的原文根本开不了工"（尾巴门槛 6 > 可剩的 5），
        也就是说它把"8 字过线即安静"钉成了契约——**而那不是契约**，是漏报的另一种
        写法。现在拆成两条断言，比原来更严：**不报** `not_verbatim`（ratio 确实过了，
        报它就是假话），**要报** `quote:truncated`（断点落在字中间）。
        """
        short = "卦辞「否之匪人不利君」——眼下这一步不合适。"       # 7 字
        enough = "卦辞「否之匪人不利君子」——眼下这一步不合适。"      # 8 字
        assert [finding["kind"] for finding in
                _quote_findings("verdict", short, gua_charts)] == [QUOTE_KIND]
        kinds = [finding["kind"] for finding in _quote_findings("verdict", enough, gua_charts)]
        assert QUOTE_KIND not in kinds, "8 个字已经过了 QUOTE_RATIO，不许再报'一句原话都没照抄'"
        assert kinds == ["quote:truncated"], kinds
        hit = _quote_findings("verdict", enough, gua_charts)[0]
        assert hit["quoted"] == "否之匪人，不利君子"
        assert hit["tail"] == "贞，大往小来。"


# ── 3. 星座：36 条读法没有底本，整条不参与 ────────────────────────────────
class TestZodiacHasNoBottomText:
    """星座 36 条（P5-37）的 `evidence.text` 是**我们自己的通行说法**。

    `rules_zodiac` 全部 `is_canonical=False`（`tests/test_knowledge_zodiac.py` 钉着
    "这类条目不许挂 url/revision"），所以星座整条不参与"逐字引原文"：
    要求写手逐字引用我们写的概括，测的是**复读**，不是引用（P5-38 定案 2）。
    """

    def test_every_zodiac_rule_lacks_a_canonical_source(self):
        from engine.knowledge import rules_for

        index = cardmod._canonical_ids("zodiac")
        assert index, "星座条目表不该是空的"
        assert not any(index.values()), [k for k, v in index.items() if v]
        assert len(index) == len(rules_for("zodiac")) == 36

    def test_zodiac_contributes_no_sources(self, zodiac_chart):
        assert _quote_sources_for_segment({"zodiac": zodiac_chart}) == {}

    def test_a_zodiac_paraphrase_is_not_reported(self, zodiac_chart):
        """真实样本的形状：写手用了读法的意思、没照抄字面 → 不报（这不是引用事故）。"""
        text = ("通行读法说报价按最坏情况留余量、交付稳，改主意也慢；"
                "这条在对手方按市场价硬压时不成立。")
        assert _quote_findings("reason", text, {"zodiac": zodiac_chart}) == []

    def test_the_reading_text_is_still_in_the_interface(self, zodiac_chart):
        """不判 ≠ 不发：36 条读法照样在 payload 里（判据范围与投喂无关）。"""
        from engine.orchestrator.llm_writer import build_payload

        payload = build_payload({"kind": "zodiac", "charts": {"zodiac": zodiac_chart},
                                 "user_text": "金牛座"})
        quote = zodiac_chart["knowledge"][0]["evidence"]["text"]
        assert quote in repr(payload)


# ── 3b. 只有申报了原典落点的条目才参与判定 ────────────────────────────────
class TestOnlyCanonicalTextIsJudged:
    """没有原典落点的条目一律不参与——哪怕它确实发给了写手（P5-38 定案 2）。

    理由：`evidence.text` 不全是原文。第一类是星座那 36 条，第二类是八字/紫微里
    走"通行读法"的推演条目（如 `bz.sanhe.huo`，《子平》通行读法、无段落落点）。
    拿我们自己的话去要求模型逐字引用，会把度量变成复读检查。
    """

    def test_bazi_index_separates_the_two_kinds(self):
        index = cardmod._canonical_ids("bazi")
        assert index["bz.tiande"] is True, "《三命通會》有天德条：有坐标"
        assert index["bz.sanhe.huo"] is False, "《子平》通行读法：没有段落落点"
        assert any(index.values()) and not all(index.values())

    def test_non_canonical_item_is_skipped_even_when_sent(self):
        charts = {"bazi": {"knowledge": [
            {"id": "bz.sanhe.huo", "claim": "三合会局",
             "evidence": {"text": "子平通行读法：三合化局，取其势顺"}},
            {"id": "bz.tiande", "claim": "天德在盘",
             "evidence": {"text": "天德：十二位宫，回凶作善",
                          "sources": [{"quote": "天德者，五行福德之神也。"}]}},
            {"id": "bz.not.in.rules", "claim": "表外的条目",
             "evidence": {"text": "没有坐标的一段话"}},
        ]}}
        segments = _quote_sources_for_segment(charts)["bazi"]
        assert [label for label, _quote in segments] == ["判据 bz.tiande"]

    def test_the_send_limit_is_applied_before_the_canonical_filter(self):
        """顺序不能反：先按 `cards_from` 的口径截断，再挑有底本的。

        反过来的话，第 7、8 条（没发给写手）会挤进来源表——那是"查它没见过的原文"。
        """
        from engine.reading.judgment_cards import MAX_PER_SYSTEM

        knowledge = [{"id": "bz.tiande", "claim": f"第 {index} 条",
                      "evidence": {"text": f"天德：十二位宫（第 {index} 条）",
                                   "sources": [{"quote": f"天德者，五行福德之神也（第 {index} 条）。"}]}}
                     for index in range(MAX_PER_SYSTEM + 2)]
        segments = _quote_sources_for_segment({"bazi": {"knowledge": knowledge}})["bazi"]
        assert len(segments) == MAX_PER_SYSTEM
        quotes = [quote for _label, quote in segments]
        assert all(f"第 {MAX_PER_SYSTEM} 条" not in quote for quote in quotes)
        assert all(f"第 {MAX_PER_SYSTEM + 1} 条" not in quote for quote in quotes)


# ── 4. 八字：真盘 6 条判据卡 ──────────────────────────────────────────────
class TestKnowledgeSystems:
    def test_cards_actually_sent_are_the_only_sources(self, bazi_chart):
        """每个体系最多 `MAX_PER_SYSTEM` 条：查第 7 条等于要求模型引用它没见过的原文。"""
        from engine.reading.judgment_cards import MAX_PER_SYSTEM

        sources = _quote_sources_for_segment({"bazi": bazi_chart})["bazi"]
        assert len(bazi_chart["knowledge"]) > len(sources)
        assert len(sources) == MAX_PER_SYSTEM

    def test_one_finding_per_system(self, bazi_chart):
        from engine.reading.judgment_cards import MAX_PER_SYSTEM

        findings = _quote_findings("reason", "原典讲的是这种位置带来的体面，你身上也有。",
                                   {"bazi": bazi_chart})
        assert len(findings) == 1
        assert len(findings[0]["segments"]) == MAX_PER_SYSTEM


# ── 5. 塔罗：闸门是"写手到底有没有拿到" ────────────────────────────────────
class TestTarotGate:
    """塔罗的原文闸门读的是 `llm_writer.FIELDS["tarot"]`——写手**真实收到**的白名单。

    时间线要说清（这是判据能不能开的前提）：
    - P5-37 把韦特 1911 逐字引文送到的只是**界面**（`oneshot._card_payload` 的 chart
      事件），写手提示词里一句都没有；
    - P5-39 才把 `texts` 补进 `llm_writer.TAROT_KEYS`，写手第一次真的看到原文。

    所以判据读白名单、不读手写开关：白名单有 `texts` 就判，没有就不判。
    **两个方向都钉**——否则白名单一改，测试要么假绿要么假红。
    """

    def test_gate_follows_the_whitelist(self, tarot_chart):
        charts = {"tarot": tarot_chart}
        has = "texts" in llm_writer.FIELDS["tarot"]
        assert bool(_quote_sources_for_segment(charts)) is has

    def test_payload_and_sources_agree(self, tarot_chart):
        """"发出去过的原文"与"判据查的原文"必须是同一份：payload 里有 ⟺ 判据会查。"""
        from engine.orchestrator.llm_writer import build_payload

        payload = repr(build_payload({"kind": "tarot", "charts": {"tarot": tarot_chart},
                                      "user_text": "要不要换工作"}))
        quotes = [block["quote"] for block in tarot_chart["texts"]["cards"]
                  if block["quote"]]
        assert quotes, "前提：引擎侧确实有引文"
        assert any(quote in payload for quote in quotes) is \
            ("texts" in llm_writer.FIELDS["tarot"])

    def test_closed_gate_reports_nothing(self, tarot_chart, monkeypatch):
        """写手白名单里没有 `texts`（P5-37 那会儿）→ 一条都不许报。

        写手没见过那句英文，要求它逐字复现等于要求它猜——那是逐条误报。
        """
        monkeypatch.setitem(llm_writer.FIELDS, "tarot", ("draw", "positions", "analysis"))
        charts = {"tarot": tarot_chart}
        assert _quote_sources_for_segment(charts) == {}
        assert _quote_findings("verdict", "圣杯九逆位，隐士，说的是你先把自己关起来。",
                               charts) == []

    def test_open_gate_judges_and_accepts_a_verbatim_quote(self, tarot_chart, monkeypatch):
        """白名单补上 `texts`（P5-39）→ 同一段立刻开判，真引了就不报。"""
        monkeypatch.setitem(llm_writer.FIELDS, "tarot",
                            ("draw", "positions", "analysis", "texts"))
        charts = {"tarot": tarot_chart}
        sources = _quote_sources_for_segment(charts)["tarot"]
        assert len(sources) == 3, sources
        assert sources[0][0].startswith(("正位·", "逆位·")), sources[0]

        findings = _quote_findings("verdict", "圣杯九逆位，隐士，说的是你先把自己关起来。",
                                   charts)
        assert len(findings) == 1, findings
        assert findings[0]["system"] == "tarot"

        # 反方向：整句英文原样抄出来 → 不报（判的是引用，不是"必须写英文"）
        quote = tarot_chart["texts"]["cards"][0]["quote"]
        assert _quote_findings("reason", f"韦特原句「{quote}」——先站稳再谈换。",
                               charts) == []

    def test_it_stays_off_without_a_quote_ledger(self, tarot_chart, monkeypatch):
        """`texts.available=false`（牌名不认识 / 账里没这条）也不判。"""
        monkeypatch.setitem(llm_writer.FIELDS, "tarot",
                            ("draw", "positions", "analysis", "texts"))
        unavailable = {**tarot_chart, "texts": {"available": False, "cards": []}}
        assert _quote_findings("verdict", "牌面说的是先守住。", {"tarot": unavailable}) == []


# ── 6. 建议段不计 ─────────────────────────────────────────────────────────
class TestAdviceSegmentIsNotJudged:
    def test_advice_is_outside_the_checked_segments(self, gua_charts):
        advice = "- 【两周内】把「倾否，先否后喜」写进笔记（自检：看是否用过一次）。"
        assert QUOTE_SEGMENTS == ("verdict", "reason")
        assert _quote_findings("advice", advice, gua_charts) == []
        assert _quotes(check_segment("advice", advice, gua_charts)) == []

    def test_form_check_is_not_judged(self, gua_charts):
        """整篇形态检查（`form`）判的是排版，与引用无关。"""
        assert _quote_findings(ev.SEG_FORM, REWRITE, gua_charts) == []

    def test_advice_quoting_the_classic_is_normal(self, gua_charts):
        """建议里出现原文片段是正常写法（引用原话给建议），在那里报就是误报。"""
        advice = ("- 【今晚】原文说「倾否，先否后喜」，先做一件最不想做的小事"
                  "（自检：记录做之前的犹豫秒数）。")
        findings = check_segment("advice", advice, gua_charts)
        assert _quotes(findings) == []
        assert findings == [], "这三要素齐全的建议不该有任何 finding"


# ── 7. 出口：advisory，不 fatal ───────────────────────────────────────────
class TestExit:
    def test_finding_shape_and_bucket(self, gua_charts):
        from engine.orchestrator.answer import _is_fatal
        from engine.orchestrator.segment_check import summarize

        findings = check_segment("verdict", REWRITE, gua_charts)
        hits = _quotes(findings)
        assert len(hits) == 1
        assert _is_fatal(findings) is False, "材料没被引用不是编造，不许判死整段"
        # `summarize` 拼的是 reason（不是 kind）：界面上的黄条就是这句话。
        assert "一句原话都没照抄" in summarize(findings)

    def test_it_sits_in_the_advisory_set(self):
        """**定案 1**：`answer.ADVISORY_KINDS` 里有它，所以它只记 warn、不重写。"""
        from engine.orchestrator.answer import ADVISORY_KINDS, _is_advisory

        assert QUOTE_KIND in ADVISORY_KINDS
        assert _is_advisory({"kind": QUOTE_KIND}) is True

    def test_it_does_not_spend_a_rewrite(self, gua_charts):
        """不豁免的代价是实测出来的，所以这条必须钉死。

        不豁免时（P5-38 实测）：塔罗样本那条 finding 触发整段重写，重写把一个
        100+ 词的英文 PKT 原句塞进了中文结论段；星座样本重写两次仍然报（只对上 5 个字）。
        用改文章去满足一个风格度量，代价由读者承担。
        """
        from engine.orchestrator.answer import _Flag, _close_segment

        class _Writer:
            def __init__(self):
                self.calls: list[str] = []

            def rewrite(self, seg, text, findings, ctx):
                self.calls.append(seg)
                return text

        class _Tier:
            rewrites = 3

        writer = _Writer()
        events = list(_close_segment(writer, "verdict", {"verdict": REWRITE},
                                     {}, gua_charts, _Tier(), _Flag()))
        assert writer.calls == [], "advisory 判据花掉了重写预算"
        assert events[0].data["status"] == "warn"
        assert [item["kind"] for item in events[0].data["detail"]] == [QUOTE_KIND]

    def test_the_segment_event_carries_it(self, gua_charts):
        """段事件里能看到它（`detail`），且不是 fatal——`degraded` 不该被点亮。"""
        from engine.orchestrator.answer import _Flag, _close_segment

        flag = _Flag()
        events = list(_close_segment(None, "verdict", {"verdict": REWRITE},
                                     {}, gua_charts, None, flag))
        assert [event.type for event in events] == [ev.SEGMENT]
        assert events[0].data["status"] == "warn"
        assert [item["kind"] for item in events[0].data["detail"]] == [QUOTE_KIND]
        assert flag.value is False, "advisory 不该让整份解读降级"


# ── 8. 回归：塔罗 / 星座不再被判 hollow ──────────────────────────────────
class TestHollowRegression:
    """`_has_substance` 的词表在 `ec8ce5e` 补过塔罗牌名与十二星座名。

    此前实测 t3/t6 两份塔罗满篇「圣杯九」「隐士」「逆位」却被判 `hollow_verdict`，
    并因此 `degraded=true`（2/6 误判降级）。这里是回归验证，不是新功能。
    """

    @pytest.mark.parametrize("text", [
        "圣杯九逆位，隐士逆位，中间夹着一张权杖四——你把自己关得挺舒服。",
        "抽到星币七正位，跟宝剑三逆位挨着，说的是等而不动。",
    ])
    def test_tarot_verdict_with_card_names_is_not_hollow(self, tarot_chart, text):
        kinds = {finding["kind"] for finding in check_segment("verdict", text,
                                                             {"tarot": tarot_chart})}
        assert "quality:hollow_verdict" not in kinds
        assert segment_check._has_substance(text, {"tarot": tarot_chart}) is True

    @pytest.mark.parametrize("text", [
        "你是金牛座，土象的稳，跟处女的较真不一样，倒有点像摩羯能熬。",
        "白羊先动、天秤后想，你夹在中间，双子的快和双鱼的软都在。",
    ])
    def test_zodiac_verdict_with_sign_names_is_not_hollow(self, zodiac_chart, text):
        kinds = {finding["kind"] for finding in check_segment("verdict", text,
                                                             {"zodiac": zodiac_chart})}
        assert "quality:hollow_verdict" not in kinds

    def test_a_hollow_verdict_is_still_flagged(self):
        """反证：词表没被放宽成"什么都有内容"——真空话照样判。"""
        kinds = {finding["kind"] for finding in check_segment("verdict", "顺势而为，静待花开。",
                                                             {})}
        assert "quality:hollow_verdict" in kinds
