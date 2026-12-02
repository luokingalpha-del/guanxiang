# -*- coding: utf-8 -*-
"""「依据段合规弃权」对**整份**生效（P5-52）：结论段不再吃兄弟段的误报。

## 这一条补的是 P5-48 自己写下的最脆弱假设

P5-48 让依据段自己的 `quote:not_verbatim` 闭嘴了，但 `_quote_findings` 逐段判、
拿不到兄弟段，所以一份「依据段合规弃权」的塔罗答案仍会在**结论段**吃一条
`quote:not_verbatim`——契约允许这一份不引，结论段却还被要求"整句照抄"。
P5-48 的 commit message 把这条路留成了下一批的入口，本文件就是把它走完。

## 豁免面只有一格，而且只有一种证明

- **只对合规弃权生效**：`quote_match.slot_abstained()` 返回 True 才豁免，与
  `quote:slot_missing` 同源（没有第二份弃权语正则）。
- **空槽 / 弃权没理由 / 只贴锚点一律照报**：那条 finding 说的是"你没引"，
  与"你的弃权不合规"是两个不同的事实，可以同时成立。
- **依据段引到了原文不等于弃权**（`SLOT_QUOTED` → `slot_abstained` False）：
  结论段该报还是报——"整份里有一句原话"不是"结论段可以不交代"。

## 为什么要动流式提交顺序（`answer.stream_answer`）

依据段总在结论段**之后**才到，不把结论段扣到依据段收齐，`_close_segment`
手里永远只有结论段自己，传兄弟段等于传了个空字典。所以本文件同时钉住接线：
暂扣只发生在「结论段 → 依据段」这一次切换，正文 deltas 照旧先流出去，
扣住的只是验收徽标；截断输出（没有依据段）在收尾时照旧提交并照旧报。
"""

from __future__ import annotations

import pytest

from engine.orchestrator import answer as answer_mod
from engine.orchestrator import events as ev
from engine.orchestrator import segment_check
from engine.orchestrator.cards import QUOTE_KIND

ANCHOR = "[卦.本卦=否]"
SLOT_KIND = "quote:slot_missing"

# P5-47 A 臂 g1 那句依据行，一字未改（与 `test_quote_abstain.py` 同一份真样本形状）。
P5_47_ABSTAIN = (f"{ANCHOR}，本盘无合适可引原文，原因：卦辞只讲否卦整体不通之象，"
                 "与\"节奏快慢\"这一层对不上，爻辞本盘为空（无动爻）。")
ABSTAIN_NO_REASON = f"{ANCHOR}，本盘无合适可引原文。"
ANCHOR_ONLY = f"{ANCHOR}"
# 结论段：带数字（过 `_has_substance`）但**不带锚点**——这里只测引文判据，
# 锚点核对是另一条判据（`gua_charts` 里没有 `anchors.本卦`，带上会多一条无关黄条）。
VERDICT = "2 周内你会反复想同一件事，先别急着下结论。"


@pytest.fixture(scope="module")
def fou_texts() -> dict:
    from engine.gua import texts as gua_texts

    return gua_texts.for_cast("否", [6])


@pytest.fixture(scope="module")
def gua_charts(fou_texts) -> dict:
    # `anchors.本卦` 与真盘同形：没有它，`[卦.本卦=否]` 会多报一条 `path_not_found`，
    # 那条判据会触发重写，把"引文豁免"这件事测糊。
    return {"gua": {"texts": fou_texts, "anchors": {"本卦": "否"}}}


def _kinds(findings: list[dict]) -> list[str]:
    return [finding.get("kind") for finding in findings]


def _quote_kinds(events: list) -> list[str]:
    out: list[str] = []
    for event in events:
        if event.type != ev.SEGMENT:
            continue
        for finding in event.data.get("detail") or []:
            if str(finding.get("kind") or "").startswith("quote:"):
                out.append(f"{event.data.get('seg')}:{finding['kind']}")
    return out


# ── 1. 判据本体：兄弟段合规弃权 → 结论段不报 ──────────────────────────────
class TestWholeDocumentExemption:
    def test_reason_abstention_excuses_the_verdict(self, gua_charts):
        """依据段合规弃权 → 结论段同一个体系不再报 `not_verbatim`。"""
        siblings = {"verdict": VERDICT, "reason": P5_47_ABSTAIN}
        findings = segment_check._quote_findings(
            "verdict", VERDICT, gua_charts, siblings=siblings)
        assert findings == []

    def test_without_the_sibling_the_same_verdict_still_reports(self, gua_charts):
        """**改的是"传不传兄弟段"，不是判据放宽了**：同一段正文、不给兄弟段 → 照报。"""
        findings = segment_check._quote_findings("verdict", VERDICT, gua_charts)
        assert _kinds(findings) == [QUOTE_KIND]

    def test_check_segment_passes_the_sibling_through(self, gua_charts):
        """接线（逐段入口）与本体（`_quote_findings`）是同一条路。"""
        def quotes(text: str, **kwargs) -> list[str]:
            return [kind for kind in _kinds(segment_check.check_segment(
                "verdict", text, gua_charts, **kwargs)) if kind.startswith("quote:")]

        siblings = {"reason": P5_47_ABSTAIN}
        assert quotes(VERDICT, siblings=siblings) == []
        assert quotes(VERDICT) == [QUOTE_KIND]

    def test_reason_itself_is_still_judged_by_its_own_text(self, gua_charts):
        """依据段自己的豁免没有变：它还是看自己写没写弃权语。"""
        siblings = {"reason": P5_47_ABSTAIN}
        assert segment_check._quote_findings(
            "reason", P5_47_ABSTAIN, gua_charts, siblings=siblings) == []
        assert _kinds(segment_check._quote_findings(
            "reason", VERDICT, gua_charts, siblings=siblings)) == [QUOTE_KIND]


# ── 2. 只对合规弃权生效：另外三种一律照报 ─────────────────────────────────
class TestOnlyCompliantAbstentionIsExcused:
    @pytest.mark.parametrize("reason_text", ["", ANCHOR_ONLY, ABSTAIN_NO_REASON])
    def test_not_an_abstention_still_reports(self, gua_charts, reason_text):
        """空槽 / 只贴锚点 / 弃权没理由：豁免一个字都不生效。"""
        findings = segment_check._quote_findings(
            "verdict", VERDICT, gua_charts, siblings={"reason": reason_text})
        assert _kinds(findings) == [QUOTE_KIND], reason_text

    def test_a_quoted_reason_is_not_an_abstention(self, gua_charts):
        """依据段引到了原文（`SLOT_QUOTED`）不是弃权：结论段该报还是报。"""
        quoted_reason = f"{ANCHOR}，卦辞「{gua_charts['gua']['texts']['guaci']}」——不当人。"
        findings = segment_check._quote_findings(
            "verdict", VERDICT, gua_charts, siblings={"reason": quoted_reason})
        assert _kinds(findings) == [QUOTE_KIND]

    def test_advice_is_still_outside_the_judged_segments(self, gua_charts):
        """建议段本来就不判，兄弟段也不该在这上面多开一道口子。"""
        assert segment_check._quote_findings(
            "advice", VERDICT, gua_charts,
            siblings={"reason": P5_47_ABSTAIN}) == []


# ── 3. 流式接线：扣住结论段，等依据段到了再判 ─────────────────────────────
class _Writer:
    """按给定顺序吐段；`rewrite` 记调用次数（advisory 不该花重写预算）。"""

    def __init__(self, pieces: list[tuple[str, str]], fixed: str = ""):
        self.pieces = pieces
        self.fixed = fixed
        self.rewrites = 0

    def stream(self, ctx):
        for seg, text in self.pieces:
            yield seg, text

    def rewrite(self, seg, text, findings, ctx):
        self.rewrites += 1
        return self.fixed


class _Tier:
    """与 `answer._close_segment` 读同一个属性（`getattr(tier, "rewrites", 0)`）。"""

    rewrites = 2


def _run(pieces, charts, *, fixed=""):
    writer = _Writer(pieces, fixed=fixed)
    events = list(answer_mod.stream_answer(writer, {"charts": charts},
                                           charts=charts, tier=_Tier()))
    return writer, events


class TestStreamWiring:
    def test_an_abstaining_reason_keeps_the_verdict_clean(self, gua_charts):
        """端到端：结论段先流、依据段后到，结论段的 `not_verbatim` 不再出现。

        这条同时钉住暂扣：不扣住结论段，`siblings` 里根本没有依据段。
        """
        writer, events = _run([("verdict", VERDICT),
                               ("reason", P5_47_ABSTAIN)], gua_charts)
        assert writer.rewrites == 0
        assert _quote_kinds(events) == [], _quote_kinds(events)
        verdicts = [event for event in events
                    if event.type == ev.SEGMENT and event.data.get("seg") == "verdict"]
        assert verdicts and verdicts[-1].data["status"] == "ok"

    def test_no_reason_segment_still_reports_at_the_end(self, gua_charts):
        """截断输出（只有结论段、没有依据段）：收尾时照旧提交、照旧报。"""
        _writer, events = _run([("verdict", VERDICT)], gua_charts)
        assert _quote_kinds(events) == ["verdict:" + QUOTE_KIND]

    def test_a_fatal_verdict_still_goes_through_rewrite(self, gua_charts):
        """暂扣不改变拦停行为：结论空心仍触发重写，且结论段事件只出一次。"""
        empty = "顺势而为，静待花开。"
        fixed = f"{ANCHOR}，这两周先把话说清楚。"
        writer, events = _run([("verdict", empty), ("reason", P5_47_ABSTAIN)],
                              gua_charts, fixed=fixed)
        assert writer.rewrites >= 1
        assert [event.type for event in events].count(ev.CORRECTED) == 1
        verdicts = [event for event in events
                    if event.type == ev.SEGMENT and event.data.get("seg") == "verdict"]
        assert len(verdicts) == 1, [event.data for event in verdicts]
