# -*- coding: utf-8 -*-
"""塔罗**逐张牌**的依据槽（`quote:card_slot_missing`，P5-52）。

## 这一条补的漏判

`quote:slot_missing` 是**整段**依据的槽：一段里引了任意一张牌的原文就整段通过。
P5-47 A 臂 t4 是漏判的实物：三张牌里两张引了 PKT 原文，第三张「权杖侍从」
244 字原文在手，只按牌面读、一句弃权语都没有，而 `slot_missing=0`——它被同段
其它牌的引用盖住了。契约不需要改（`prompt_builder.TAROT_QUOTE_RULES` 早写着
"这一张不引必须在「依据」里写出来"），缺的是把同一问下沉到一张牌一格。

## 口径全部复用，不另起一套

- 原文与"写手到底拿到没有"的闸门：`cards._tarot_quotes`（读 `llm_writer.FIELDS`）；
- 弃权语与理由：`quote_match.quote_slot()` / `slot_abstained()`（没有第二份正则）；
- "引到没有"与连续对齐字数：`quote_match._quote_hit()`；
- 分句：`barnum.split_sentences()`（不另写分句正则）。

## 这份测试钉的六件事

1. t4 的真实形状：只有「逆位·权杖侍从」报，报的是**哪一张**（label/position）；
2. 同一段上 `_slot_findings` 仍然是 0（证明这确实是"整段通过、单张漏掉"的格子）；
3. 逐张牌的合规弃权只豁免它自己；弃权没理由照报（code 对得上）；
4. 整段没交代（既没引也没弃权）时逐牌闭嘴——同一件事不刷三遍；
5. 整段合规弃权 / 不点名任何牌的全盘弃权 → 全部免责；
6. 出口：`STYLE_KINDS` ＋ `ADVISORY_KINDS` ＋ advisory ＋ **绝不触发重写**。
"""

from __future__ import annotations

import pytest

from engine.orchestrator import answer as answer_mod
from engine.orchestrator import segment_check
from engine.orchestrator.answer import _is_fatal
from engine.orchestrator.cards import QUOTE_CARD_SLOT_KIND, STYLE_KINDS
from engine.reading import quote_match

KIND = "quote:card_slot_missing"

# ── P5-47 A 臂 t4 的真实形状，一字未改（文本来自 `_tools/_scratch/p547/A/t4_*.json`）──
T4_REASON = (
    "过去位是节制正位，关键词落在「调和」「中道」——你原本有一套自己的节奏"
    "[塔罗.位置.过去.牌=节制]。原典这一格：Waite 给这张牌正位的判语是 "
    '"Economy, moderation, frugality, management, accommodation."'
    "（《The Pictorial Key to the Tarot》），讲的正是调度与节制，不是空。"
    "现在位星币骑士逆位，那套「按部就班、可靠」的推进方式此刻卡住了，土的能量没接上"
    "[塔罗.位置.现在.牌=星币骑士][塔罗.位置.现在.位=逆位]。"
    "未来位权杖侍从逆位，火的那点好奇与冲动也向内收着，暂时没变成行动"
    "[塔罗.位置.未来.牌=权杖侍从]。"
    "星币骑士这张的引文取自 PKT 正位段（"
    '"Utility, serviceableness, interest, responsibility, rectitude'
    '—all on the normal and external plane."），逆位读法不出自原典，'
    '是同一主题的内化与阻滞，这里不当作"问题已解决"来读。\n'
)
T4_CARDS = [
    ("节制", "过去", "正位",
     "Economy, moderation, frugality, management, accommodation."),
    ("星币骑士", "现在", "逆位",
     "Utility, serviceableness, interest, responsibility, rectitude"
     "—all on the normal and external plane."),
    ("权杖侍从", "未来", "逆位",
     "Dark young man, faithful, a lover, an envoy, a postman. Beside a man, "
     "he will bear favourable testimony concerning him. A dangerous rival, "
     "if followed by the Page of Cups. Has the chief qualities of his suit. "
     "He may signify family intelligence."),
]


def _charts(cards=T4_CARDS, *, available: bool = True, texts: bool = True) -> dict:
    """按生产形状造一份塔罗盘：`texts.cards[]`（引文）与 `draw.cards[]`（牌位）同序。"""
    chart = {
        "draw": {"cards": [{"card": name, "position": position,
                            "orientation": orientation}
                           for name, position, orientation, _quote in cards]},
    }
    if texts:
        chart["texts"] = {
            "available": available,
            "cards": [{"card": name, "orientation": orientation,
                       "available": available, "quote": quote}
                      for name, _position, orientation, quote in cards],
        }
    return {"tarot": chart}


def _cards(findings: list[dict]) -> list[dict]:
    return [finding for finding in findings if finding.get("kind") == KIND]


@pytest.fixture(scope="module")
def charts() -> dict:
    return _charts()


# ── 1. 真实形状 ────────────────────────────────────────────────────────────
class TestRealT4Shape:
    def test_only_the_card_without_a_slot_is_reported(self, charts):
        findings = segment_check._tarot_card_findings("reason", T4_REASON, charts)
        assert len(findings) == 1, [finding.get("card") for finding in findings]
        finding = findings[0]
        assert (finding["card"], finding["position"]) == ("逆位·权杖侍从", "未来")
        assert finding["code"] == "no_quote_no_abstain"
        assert finding["system"] == "tarot"
        assert finding["severity"] == "advisory"
        assert "244 字" in finding["reason"]

    def test_the_segment_level_slot_still_passes(self, charts):
        """**这就是漏判那一格**：整段有别的牌引到了 → 整段槽通过 → 旧判据安静。"""
        assert segment_check._slot_findings("reason", T4_REASON, charts) == []
        assert segment_check._quote_findings("reason", T4_REASON, charts) == []

    def test_it_goes_through_check_segment(self, charts):
        kinds = [finding["kind"] for finding in
                 segment_check.check_segment("reason", T4_REASON, charts)]
        assert KIND in kinds

    @pytest.mark.parametrize("seg", ["verdict", "advice", "form"])
    def test_only_the_reason_segment_is_judged(self, charts, seg):
        assert segment_check._tarot_card_findings(seg, T4_REASON, charts) == []


# ── 2. 合规弃权只豁免自己 / 没理由照报 ───────────────────────────────────
class TestCardAbstention:
    # 把 t4 的权杖侍从那一句换成"弃权语＋理由"，其余一字不动。
    # 锚点留在弃权语**之前**：`quote_slot` 把弃权语之后的 8 个实字也算理由，
    # 锚点若排在后面会替"没理由"那一档凑够字数（这里要与生产形状一致）。
    CARD_ABSTAIN = T4_REASON.replace(
        "暂时没变成行动[塔罗.位置.未来.牌=权杖侍从]。",
        "暂时没变成行动[塔罗.位置.未来.牌=权杖侍从]；"
        "这一张我不引原文，原因是逆位读法不出自 PKT，原文只覆盖正位那一层。")
    CARD_ABSTAIN_NO_REASON = T4_REASON.replace(
        "暂时没变成行动[塔罗.位置.未来.牌=权杖侍从]。",
        "暂时没变成行动[塔罗.位置.未来.牌=权杖侍从]；这一张我不引原文。")

    def test_a_compliant_card_abstention_excuses_only_that_card(self, charts):
        findings = segment_check._tarot_card_findings(
            "reason", self.CARD_ABSTAIN, charts)
        assert [finding["card"] for finding in findings] == []

    def test_an_abstention_without_a_reason_still_reports(self, charts):
        findings = _cards(segment_check._tarot_card_findings(
            "reason", self.CARD_ABSTAIN_NO_REASON, charts))
        assert [finding["code"] for finding in findings] == ["abstain_without_reason"]
        assert findings[0]["card"] == "逆位·权杖侍从"


# ── 3. 整段的三种状态：不重复报、全免责、照旧 ────────────────────────────
class TestWholeSegmentStates:
    def test_a_dodging_segment_is_left_to_slot_missing(self):
        """整段既没引也没弃权：`slot_missing` 已经报了一条，逐牌不再刷三遍。"""
        charts = _charts()
        text = "三张牌都在讲同一件事，但一句原文都没有引。"
        assert segment_check._tarot_card_findings("reason", text, charts) == []
        assert len(segment_check._slot_findings("reason", text, charts)) == 1

    def test_a_whole_segment_abstention_excuses_every_card(self):
        """P5-46 契约给的例子：一句话覆盖全盘。"""
        text = ("本盘无合适可引原文，原因：这三张牌都是「本工具推演」，"
                "PKT 没有对应原句。")
        assert segment_check._tarot_card_findings("reason", text, _charts()) == []

    def test_a_global_abstention_excuses_the_rest_when_one_card_quoted(self):
        """一张引到了、其余用一句不点名任何牌的话交代 → 全部免责。"""
        text = T4_REASON + ("另外两张本盘无合适可引原文，原因：逆位读法不出自 PKT，"
                            "原文只覆盖正位那一层。")
        assert segment_check._tarot_card_findings("reason", text, _charts()) == []

    def test_a_card_specific_abstention_does_not_silence_the_others(self):
        """一句只点了某一张的弃权语，不能替整段免责（P5-46 的漏判不许在逐张这一层复活）。"""
        text = "权杖侍从这一张我不引原文，原因是逆位读法不出自 PKT。"
        findings = _cards(segment_check._tarot_card_findings(
            "reason", text, _charts()))
        assert sorted(finding["card"] for finding in findings) == \
            ["正位·节制", "逆位·星币骑士"]
        assert {finding["code"] for finding in findings} == {"card_not_mentioned"}


# ── 4. 闸门：没给过原文就不判 ──────────────────────────────────────────────
class TestMaterialGates:
    def test_unavailable_texts_are_not_judged(self):
        charts = _charts(available=False)
        assert segment_check._tarot_card_findings("reason", T4_REASON, charts) == []

    def test_no_texts_block_is_not_judged(self):
        charts = _charts(texts=False)
        assert segment_check._tarot_card_findings("reason", T4_REASON, charts) == []

    def test_a_non_tarot_session_is_not_judged(self):
        assert segment_check._tarot_card_findings(
            "reason", T4_REASON, {"gua": {"texts": {}}}) == []


# ── 5. 出口：style + advisory + 绝不重写 ─────────────────────────────────
class TestExit:
    def test_it_is_registered_in_both_lists(self):
        assert QUOTE_CARD_SLOT_KIND == KIND
        assert KIND in STYLE_KINDS
        assert KIND in answer_mod.ADVISORY_KINDS

    def test_it_is_not_fatal(self):
        finding = {"kind": KIND, "code": "no_quote_no_abstain"}
        assert _is_fatal([finding]) is False

    def test_it_never_spends_a_rewrite(self, charts):
        from engine.orchestrator.answer import _Flag, _close_segment

        class _Writer:
            def __init__(self):
                self.calls = 0

            def rewrite(self, seg, text, findings, ctx):
                self.calls += 1
                return text

        class _Tier:
            rewrites = 3

        writer = _Writer()
        events = list(_close_segment(writer, "reason", {"reason": T4_REASON},
                                     {}, charts, _Tier(), _Flag()))
        assert writer.calls == 0, "advisory 判据花掉了重写预算"
        # 英文 scrub 会先发一条 `corrected`（P1-7），段事件不一定是第 0 条。
        segment = next(e for e in events if e.type == "segment")
        detail = segment.data["detail"]
        assert KIND in [finding["kind"] for finding in detail]

    def test_the_same_source_has_no_second_regex(self):
        """弃权语 / 理由 / 归一化都只许长在 `quote_match` 里。"""
        import inspect

        source = inspect.getsource(segment_check)
        assert "SLOT_ABSTAIN_RE" not in source
        assert "SLOT_REASON_RE" not in source
        helper = inspect.getsource(segment_check._tarot_card_findings)
        assert "quote_slot(" in helper and "slot_abstained(" in helper
        assert "_quote_hit(" in helper
        assert quote_match.SLOT_ABSTAINED == "abstained"
