# -*- coding: utf-8 -*-
"""P5-32 测试：卡片 findings 分两桶（信任 / 风格），以及两处规格对齐。

## 为什么必须钉住这个

界面上那个「· 待核」标记（`ThemeCards.tsx:124`）只看 `quality` 非空。
审计实测：44 张卡里 31 张挂着它，绝大多数原因是"金句比规格长了三个字"。
信任信号被风格意见污染之后，用户学到的只有"标题旁边一直有个点"，
于是**真正需要他核实的依据问题也一起被忽略**。

所以这里的断言是双向的：
- 风格类**不许**进 `quality`（否则标记又变成噪声）；
- 溯源类**必须**进 `quality`（否则这次修法把真问题一起藏了）。
"""
from __future__ import annotations

from pathlib import Path

from engine.orchestrator.answer import _card_event
from engine.orchestrator.cards import (INSIGHT_MAX, TAKEAWAY_MAX, Card, check_cards,
                                       is_trust_finding, parse_cards)

GOOD_CARD = dict(
    title="表达方式",
    takeaway="话到嘴边先改三遍",
    observe="你开口前会把句子在心里改三遍。",
    scenes=["开会时想到一个问题又咽回去", "和家人分歧时说听你的"],
    tension="这让你成为很少说错话的人，代价是判断被当成没意见。",
    attempt="先把那句话写在便签上，不发送。",
    reflect=["如果只提一个很小的需求，你最希望对方怎么回应？"],
    anchors=["[八字.日主.强弱=身弱]"],
)


def _payload(**overrides) -> dict:
    card = Card(**{**GOOD_CARD, **overrides})
    return _card_event(card, 0, {}, lambda card, charts: _findings_for(card)) .data


def _findings_for(card: Card) -> list[dict]:
    """用真实判据跑一遍，不伪造 finding。"""
    from engine.orchestrator.cards import check_card
    return check_card(card, {})


class TestTrustClassification:
    def test_anchor_findings_are_trust(self):
        for kind in ("card:no_anchor", "anchor:path_not_found", "anchor:value_mismatch",
                     "anchor:kb_not_matched", "quote:mismatch"):
            assert is_trust_finding({"kind": kind}) is True, kind

    def test_jargon_counts_as_trust(self):
        """术语没解释等于读者看不懂——和"没依据"对读者的后果同级。"""
        assert is_trust_finding({"kind": "insight:jargon"}) is True

    def test_style_findings_are_not_trust(self):
        for kind in ("card:takeaway_too_long", "card:no_takeaway", "card:repeated_frame",
                     "card:missing_field", "card:one_sided_tension", "tone:absolute",
                     "tone:harsh", "card:thin_scene", "card:no_reflection"):
            assert is_trust_finding({"kind": kind}) is False, kind

    def test_plan_findings_are_not_trust(self):
        """计划对账是"写给人看的生产建议"，不是"读者无法核实"。"""
        for kind in ("plan:uniform", "plan:mismatch"):
            assert is_trust_finding({"kind": kind}) is False, kind


class TestCardPayloadSplit:
    def test_long_takeaway_does_not_mark_the_card(self):
        """金句超长只进 `style`：「· 待核」不该因为多了三个字亮起来。"""
        payload = _payload(takeaway="一" * (TAKEAWAY_MAX + 3))
        assert payload["quality"] == [], payload["quality"]
        assert any(item["kind"] == "card:takeaway_too_long" for item in payload["style"])

    def test_missing_anchor_still_blocks(self):
        """没有锚点是 fatal，仍进 `blocked`——那一层没被动过。"""
        payload = _payload(anchors=[])
        assert payload["blocked"], payload
        assert payload["quality"] == []

    def test_trust_finding_reaches_quality(self):
        """有锚点但引了不存在的体系 → 进 `quality`（这才是「待核」该有的样子）。

        用真实判据造：`charts` 里给了 ziwei，卡却引 `[紫微.命宫=辰]` 之外的东西不好造，
        所以直接走 `insight:jargon` 那条信任类——它是卡片事件里唯一能做出来的信任类 finding。
        构造方式：观察句里带术语，且盘面在场（jargon 需要 kind 才能判）。
        """
        from engine.orchestrator.cards import check_card
        card = Card(**{**GOOD_CARD, "observe": "你的紫微命宫里火星很硬。"})
        findings = check_card(card, {"ziwei": {}})
        trust = [f for f in findings if is_trust_finding(f)]
        assert trust, findings
        payload = _card_event(card, 0, {"ziwei": {}}, check_card).data
        assert payload["quality"], payload
        assert all(item["kind"] in {f["kind"] for f in trust} for item in payload["quality"])

    def test_style_is_always_present_as_a_list(self):
        payload = _payload()
        assert isinstance(payload["style"], list)
        assert isinstance(payload["quality"], list)


class TestSpecAlignment:
    def test_takeaway_cap_matches_the_prompt(self):
        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        assert f"≤{TAKEAWAY_MAX} 字" in text, f"提示词里的金句上限与代码里的 {TAKEAWAY_MAX} 不一致"

    def test_insight_cap_message_matches_the_threshold(self):
        """`shape:long_insight`：文案里的数字必须等于触发阈值（原来是 ≤40 文案 / >60 触发）。"""
        long_insight = "一" * (INSIGHT_MAX + 1)
        text = (f"<<<洞察>>>\n{long_insight}\n\n<<<主题>>>\n## 卡\n"
                "金句：短句\n观察：x\n场景：\n- a\n- b\n张力：y\n尝试：z\n反思：q？\n"
                "依据：[八字.日主=乙]\n<<<边界>>>\n- 一条\n")
        findings = [f for f in check_cards(parse_cards(text), {})
                    if f["kind"] == "shape:long_insight"]
        assert findings, "超过上限的洞察句必须报"
        assert f"≤{INSIGHT_MAX}" in findings[0]["reason"]

    def test_insight_at_the_cap_is_not_reported(self):
        text = (f"<<<洞察>>>\n{'一' * INSIGHT_MAX}\n\n<<<主题>>>\n## 卡\n"
                "金句：短句\n观察：x\n场景：\n- a\n- b\n张力：y\n尝试：z\n反思：q？\n"
                "依据：[八字.日主=乙]\n<<<边界>>>\n- 一条\n")
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "shape:long_insight" not in kinds
