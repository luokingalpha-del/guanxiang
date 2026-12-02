# -*- coding: utf-8 -*-
"""`quote:slot_missing`：「依据」这一格到底填了哪一个（P5-46）。

## 为什么要有这一条（不是"再加一个引文判据"）

判据侧已经到边界了：`quote:not_verbatim` 判"一句没抄"、`quote:truncated` 判"抄了半句"，
两条都在、都 advisory。6 份真样本里前者 16 条，另做一次**不靠判据**的独立复核
（枚举原文所有窗口、只去空白、纯 `in`），35 对（原文 × 正文）里 32 对零字重合——
真模型一句原文都不抄。再加第三条"抄没抄"的判据只会扩误报面。

所以 P5-46 动的是**契约**：`依据：` 行从"贴锚点"改成必填二选一——抄一句原文，
或写一句弃权语**并给出理由**。本判据只回答一件事：**写手躲没躲**。

## 这份测试钉的六件事

1. 五种状态各自的判法（空 / 抄了 / 弃权＋理由 / 弃权没理由 / 都没写）；
2. 短原文不设 `judged` 闸门——"槽里没交代"在任何原文长度下都是真话；
3. 卡片路径与三段式路径同一个落点（依据行 / 依据段），同一条判据、同一份实现；
4. 出口：`style`（不点亮「· 待核」）、advisory、**不触发重写**；
5. `依据：` 行的全文必须留得下来（`Card.basis`），否则进程外量不到这一格；
6. 契约的措辞在提示词里真的存在（口径写在文档里而代码里没有，等于没写）。
"""

from __future__ import annotations

import pathlib

import pytest

from engine.orchestrator import answer, cards as cardmod, segment_check
from engine.orchestrator.cards import Card, check_card, is_trust_finding, metrics, parse_cards
from engine.reading import quote_match
from engine.reading.quote_match import quote_slot

SLOT_KIND = "quote:slot_missing"
ROOT = pathlib.Path(__file__).resolve().parents[1]

GUACI = "否之匪人，不利君子贞，大往小来。"
YAOCI = "上九：倾否，先否后喜。"


@pytest.fixture(scope="module")
def gua_charts() -> dict:
    """否卦（静卦之外的动卦形态）：卦辞 + 上九爻辞，直接从数据层取。"""
    return {"gua": {"texts": {"available": True, "guaci": GUACI,
                              "yaoci": [{"position": 6, "text": YAOCI}]}}}


@pytest.fixture(scope="module")
def tarot_chart() -> dict:
    from engine.tarot.engine import build_tarot_draw

    return build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7,
                             "time_factor": "morning"})


SEGMENTS = [("卦辞", GUACI), ("爻辞（上九）", YAOCI[3:])]
# 依据段里只有锚点、什么也没交代——就是实测里写手的形状。
SEGMENTS_BODY_ANCHOR_ONLY = "依据：[卦.本卦=否]"

BASE = dict(
    observe="你开口前会先在心里改三遍句子。",
    scenes=["开会时想到一个问题又咽回去", "和家人分歧时说听你的"],
    tension="这让你成为很少说错话的人，代价是判断被当成没意见。",
    attempt="先把那句话写在便签上，不发送。",
    reflect=["如果只提一个很小的需求，你最希望对方怎么回应？"],
)
ANCHOR = "[卦.本卦=否]"
QUOTED_SLOT = f"{ANCHOR}，爻辞「倾否，先否后喜」——先闭着，后来才开。"
ABSTAIN_SLOT = f"{ANCHOR}，本盘无合适可引原文，原因：卦辞只讲大体趋势，与本卡结论无关。"


def _card(**overrides) -> Card:
    return Card(title="表达方式", **{**BASE, **overrides})


def _slot_findings(card: Card, charts: dict) -> list[dict]:
    return [finding for finding in check_card(card, charts)
            if finding["kind"] == SLOT_KIND]


# ── 1. 五种状态 ───────────────────────────────────────────────────────────
class TestStates:
    def test_empty_slot(self):
        state = quote_slot("", SEGMENTS)
        assert state["state"] == quote_match.SLOT_EMPTY
        assert state["code"] == "empty_slot"

    def test_verbatim_quote(self):
        state = quote_slot(QUOTED_SLOT, SEGMENTS)
        assert state["state"] == quote_match.SLOT_QUOTED
        assert state["code"] == ""
        assert state["label"] == "爻辞（上九）", "要报出引的是哪一段"

    def test_whole_quote_counts_too(self):
        """整句卦辞逐字抄进来（标点一个不差）也算引。"""
        assert quote_slot(f"{ANCHOR}，卦辞「{GUACI}」——不当人。",
                          SEGMENTS)["state"] == quote_match.SLOT_QUOTED

    def test_abstention_with_reason(self):
        state = quote_slot(ABSTAIN_SLOT, SEGMENTS)
        assert state["state"] == quote_match.SLOT_ABSTAINED
        assert state["abstain"] == "无合适可引原文"
        assert state["has_reason"] is True

    def test_abstention_without_reason(self):
        """只有弃权语、没有理由：同一句话能写在每张卡上，它就等于什么都没说。"""
        state = quote_slot(f"{ANCHOR}，本盘无合适可引原文。", SEGMENTS)
        assert state["state"] == quote_match.SLOT_ABSTAIN_NO_REASON
        assert state["code"] == "abstain_without_reason"
        assert state["has_reason"] is False

    def test_reason_after_the_abstention_counts_without_a_conjunction(self):
        """没有「因为/原因」也可以，只要弃权语后面真说了八个字以上。"""
        state = quote_slot(f"{ANCHOR}，本盘无合适可引原文（原文表里没有这一卦的落点）",
                           SEGMENTS)
        assert state["state"] == quote_match.SLOT_ABSTAINED

    def test_only_anchors_is_dodging(self):
        state = quote_slot(f"{ANCHOR} [卦.变卦=天山遁]", SEGMENTS)
        assert state["state"] == quote_match.SLOT_DODGED
        assert state["code"] == "no_quote_no_abstain"
        assert state["head"], "报告里要带原文开头几个字，写手才知道该抄哪句"


# ── 2. 短原文：不设 judged 闸门（与 quote_audit 的边界不同） ────────────────
class TestShortSources:
    """`quote_audit` 在原文全短于 6 字时闭嘴（"没引"分不清是引用还是凑巧）。

    本判据不一样：它问的是"槽里填了哪个"，而短原文被整段抄进来时 `_quote_hit`
    照样认（`run == len(want)`）。所以"槽里既没有原文也没有弃权语"在 2 字的原文上
    仍然是一句真话——不需要长度门槛。这条差异是刻意的，不是漏写。
    """

    SHORT = [("卦辞", "利贞")]

    def test_short_quote_still_proves_a_quote(self):
        assert quote_slot("依据：卦辞「利贞」——该硬的时候硬。", self.SHORT)["state"] \
            == quote_match.SLOT_QUOTED

    def test_short_source_does_not_silence_the_slot(self):
        assert quote_slot("依据：[卦.本卦=大壮]", self.SHORT)["state"] \
            == quote_match.SLOT_DODGED

    def test_the_audit_keeps_its_own_gate(self):
        """反证：本判据没有顺手放宽 `quote_audit` 的口径。"""
        from engine.reading.quote_match import quote_audit

        assert quote_audit(self.SHORT, "依据：[卦.本卦=大壮]")["judged"] is False


# ── 3. 卡片路径接线 ───────────────────────────────────────────────────────
class TestCardPath:
    def test_only_anchors_reports_once(self, gua_charts):
        findings = _slot_findings(_card(anchors=[ANCHOR], basis=ANCHOR), gua_charts)
        assert len(findings) == 1, "依据行只有一行，修法只有一处"
        assert findings[0]["code"] == "no_quote_no_abstain"
        assert findings[0]["card"] == "表达方式"

    def test_quote_is_quiet(self, gua_charts):
        assert _slot_findings(_card(anchors=[ANCHOR], basis=QUOTED_SLOT), gua_charts) == []

    def test_abstention_with_reason_is_quiet(self, gua_charts):
        assert _slot_findings(_card(anchors=[ANCHOR], basis=ABSTAIN_SLOT), gua_charts) == []

    def test_abstention_without_reason_says_what_is_missing(self, gua_charts):
        findings = _slot_findings(_card(anchors=[ANCHOR],
                                        basis=f"{ANCHOR}，本盘无合适可引原文"), gua_charts)
        assert len(findings) == 1
        assert findings[0]["code"] == "abstain_without_reason"
        assert "理由" in findings[0]["reason"], "reason 里要写明缺的是理由"
        assert "无合适可引原文" in findings[0]["reason"], "贴出它写的那句弃权语"

    def test_empty_basis_line_still_counts_as_missing(self, gua_charts):
        """依据行空着 = 这一格没交代。它与 `card:no_anchor` 问的不是同一件事。"""
        findings = check_card(_card(anchors=[], basis=""), gua_charts)
        kinds = [finding["kind"] for finding in findings]
        assert SLOT_KIND in kinds
        assert "card:no_anchor" in kinds
        assert "empty_slot" in [f.get("code") for f in findings if f["kind"] == SLOT_KIND]

    def test_nothing_was_given_means_no_obligation(self):
        """没给过原文就不要求引、也不要求弃权语（与 `quote:not_verbatim` 同一条边界）。"""
        assert _slot_findings(_card(anchors=[ANCHOR], basis=ANCHOR), {}) == []
        assert _slot_findings(_card(anchors=[], basis=""), {}) == []

    def test_a_card_anchoring_another_system_is_not_required(self, gua_charts):
        """一张只挂八字锚点的卡没有义务抄卦辞（与 `_quote_problems` 边界 2 同构）。"""
        card = _card(anchors=["[八字.日主.强弱=身弱]"], basis="[八字.日主.强弱=身弱]")
        assert _slot_findings(card, gua_charts) == []

    def test_the_basis_line_survives_parsing(self):
        """`Card.basis` 要在：依据行里锚点以外的字不落在任何字段上，留不下来就量不到。"""
        text = ("<<<主题>>>\n## 卡\n" + "".join(f"{name}：{value}\n" for name, value in [
            ("金句", "短句"), ("观察", "你开口前会先改三遍。"),
            ("场景", ""), ("张力", "这让你很少说错话。"), ("尝试", "先写在便签上。"),
            ("反思", "你希望怎样？"), ("依据", QUOTED_SLOT)]))
        card = parse_cards(text).cards[0]
        assert card.basis == QUOTED_SLOT
        assert card.anchors == [ANCHOR], "锚点照旧只收方括号那几段"
        assert card.to_dict()["basis"] == QUOTED_SLOT, "卡片事件里要能看到依据行"


# ── 4. 三段式路径接线（塔罗走 `stream_answer`） ───────────────────────────
class TestSegmentPath:
    def test_it_sits_on_the_reason_segment_only(self, gua_charts):
        """依据段是「依据：」行在三段式里的对应物；结论段不判（理由见 `SLOT_SEGMENT`）。"""
        assert segment_check.SLOT_SEGMENT == "reason"
        assert segment_check._slot_findings("verdict", SEGMENTS_BODY_ANCHOR_ONLY,
                                            gua_charts) == []
        assert segment_check._slot_findings("advice", SEGMENTS_BODY_ANCHOR_ONLY,
                                            gua_charts) == []

    def test_only_anchors_reports_once(self, gua_charts):
        findings = segment_check._slot_findings("reason", SEGMENTS_BODY_ANCHOR_ONLY, gua_charts)
        assert len(findings) == 1
        assert findings[0]["code"] == "no_quote_no_abstain"
        assert findings[0]["segment_label"] == "依据"

    def test_it_goes_through_check_segment(self, gua_charts):
        kinds = [finding["kind"] for finding in
                 segment_check.check_segment("reason", SEGMENTS_BODY_ANCHOR_ONLY, gua_charts)]
        assert SLOT_KIND in kinds

    def test_quote_or_abstention_is_quiet(self, gua_charts):
        for body in (f"依据是这样：{QUOTED_SLOT}", f"依据：{ABSTAIN_SLOT}"):
            assert segment_check._slot_findings("reason", body, gua_charts) == []

    def test_nothing_given_means_no_obligation(self):
        assert segment_check._slot_findings("reason", SEGMENTS_BODY_ANCHOR_ONLY, {}) == []

    def test_tarot_gate_is_the_same_whitelist(self, tarot_chart, monkeypatch):
        """闸门读 `llm_writer.FIELDS["tarot"]`，与 `quote:not_verbatim` 同一个开关。"""
        from engine.orchestrator import llm_writer

        charts = {"tarot": tarot_chart}
        assert segment_check._slot_findings("reason", "依据：牌面说的是先守住。", charts)
        monkeypatch.setitem(llm_writer.FIELDS, "tarot", ("draw", "positions", "analysis"))
        assert segment_check._slot_findings("reason", "依据：牌面说的是先守住。", charts) == []


# ── 5. 出口：style / advisory / 不重写 ────────────────────────────────────
class TestExit:
    def test_finding_shape(self, gua_charts):
        finding = _slot_findings(_card(anchors=[ANCHOR], basis=ANCHOR), gua_charts)[0]
        assert finding["severity"] == "advisory", "不 fatal：契约允许弃权"
        assert finding["kind"] == SLOT_KIND
        assert finding["system"] == "gua"

    def test_it_is_not_a_trust_finding(self):
        """「· 待核」量的是"读者无法核实"；这一格不见的是写手的自述，不是可核的东西。"""
        assert cardmod.STYLE_KINDS >= {SLOT_KIND, "quote:not_verbatim"}
        assert is_trust_finding({"kind": SLOT_KIND}) is False

    def test_it_does_not_reach_quality(self, gua_charts):
        from engine.orchestrator.answer import _card_event

        card = _card(anchors=[ANCHOR], basis=ANCHOR)
        payload = _card_event(card, 0, gua_charts, check_card).data
        assert not [item for item in payload["quality"] if item["kind"].startswith("quote:")], \
            "「· 待核」不该被这条点亮（同 P5-32 的分桶口径）"
        assert any(item["kind"] == SLOT_KIND for item in payload["style"])

    def test_it_never_spends_a_rewrite(self, gua_charts):
        """P5-38 的血账：引用类度量一旦触发重写，重写会把英文原句塞进中文正文。"""
        assert SLOT_KIND in answer.ADVISORY_KINDS

        class _Writer:
            def __init__(self):
                self.calls = 0

            def rewrite(self, seg, text, findings, ctx):
                self.calls += 1
                return text

        class _Tier:
            rewrites = 3

        # 这段不带锚点：锚点是**另一档**问题（`path_not_found` 会正常触发重写），
        # 这条测试量的只是"引用类度量花不花重写预算"。
        body = "依据：盘面说完了，但没有交代原典。"
        writer = _Writer()
        flag = answer._Flag()
        events = list(answer._close_segment(
            writer, "reason", {"reason": body}, {}, gua_charts, _Tier(), flag))
        assert writer.calls == 0, "advisory 判据花掉了重写预算"
        assert flag.value is False, "advisory 不该让整份解读降级"
        assert events[0].data["status"] == "warn"
        assert SLOT_KIND in [item["kind"] for item in events[0].data["detail"]]

    def test_metrics_counts_it(self, gua_charts):
        text = ("<<<洞察>>>\n一句话\n<<<主题>>>\n## 卡\n"
                + "".join(f"{name}：{value}\n" for name, value in [
                    ("金句", "短句"), ("观察", "你开口前会先改三遍。"),
                    ("场景", ""), ("张力", "这让你很少说错话。"),
                    ("尝试", "先写在便签上。"), ("反思", "你希望怎样？"),
                    ("依据", ANCHOR)]) + "- 第一个场面\n- 第二个场面\n<<<边界>>>\n- 一条\n")
        facts = metrics(parse_cards(text), text, gua_charts)
        assert facts["quote_slot_missing"] == 1


# ── 6. 只有一份实现 + 契约措辞在提示词里 ─────────────────────────────────
class TestSingleImplementationAndWording:
    def test_no_second_abstention_regex(self):
        """弃权语与"理由算不算给了"只许长在 `quote_match` 里。

        两侧各写一遍的话，"什么算弃权语"会立刻分叉，而分叉之后两边都"看起来对"
        （本仓为"两份裁剪逻辑"付过一次返工的代价，见 `quote_match` 的模块说明）。
        """
        for name in ("engine/orchestrator/cards.py", "engine/orchestrator/segment_check.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            assert "quote_slot(" in source, name
            assert "SLOT_ABSTAIN_RE" not in source, f"{name} 里又写了一份弃权语正则"
            assert "SLOT_REASON_RE" not in source, f"{name} 里又写了一份理由判据"

    def test_theme_cards_prompt_states_the_contract(self):
        text = (ROOT / "engine/orchestrator/prompts/theme_cards.md").read_text(encoding="utf-8")
        assert "必填二选一" in text
        assert "本盘无合适可引原文" in text, "弃权语的写法要给出，否则模型只能自己编"
        assert "直接相关" in text, "「引哪一句」不写，模型就会挑最没信息量的那句来凑"
        assert "只许用一次" in text, "同一条原文反复引用是最容易识别的凑数写法"
        assert "允许弃权" in text, "「不要求每张卡都引」这条既有口径不许被本批抵消"
        assert "整句照抄" in text

    def test_gua_cards_prompt_states_the_contract(self):
        text = (ROOT / "engine/orchestrator/prompts/gua_cards.md").read_text(encoding="utf-8")
        assert SLOT_KIND in text
        assert "必填二选一" in text
        assert "直接相关" in text
        assert "只许用一次" in text

    def test_tarot_rules_keep_the_old_wording_and_add_the_slot(self):
        """「不要求每张牌都引」必须留着，但"允许不引"不等于"允许沉默"。"""
        from engine.reading.prompt_builder import anchor_rules

        rules = anchor_rules(("tarot",))
        assert "不要求每张牌都引" in rules
        assert "不许沉默" in rules
        assert SLOT_KIND in rules
        assert "原因" in rules
