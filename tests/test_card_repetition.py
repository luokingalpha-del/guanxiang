# -*- coding: utf-8 -*-
"""P5-27 测试：金句字数与句式复用（都用真实基线里的数字当样本）。

## 样本从哪来

2026-12-02 官方 deepseek-flash 跑的一张盘（1990-05-17 14:30 杭州 女）：
四张卡的金句 **17 / 19 / 23 / 17 字**，全部超过规格的 16 字；
洞察句 + 三张卡金句 + 一个场景都用「不是A，是B」这一个骨架，全文 **5 次**。

这两个数不是编的——它们就是"套话感"的可数部分。判据按它们写，反证也用它们。
"""
from __future__ import annotations

from engine.orchestrator.cards import (FRAME_MAX, TAKEAWAY_MAX, check_card, check_cards,
                                       frame_counts, parse_cards)
from engine.orchestrator.cards import Card


def _card(**overrides) -> Card:
    base = dict(
        title="表达",
        takeaway="先开口的人先赢一半。",
        observe="开口前你会先把句子在心里排练一遍。",
        scenes=["开会想到一个点，等组织好语言话题已经翻篇",
                "微信打了一长段，删掉，最后发了个好的"],
        tension="这样能让你少犯错，也把主动权交到对方手里。",
        attempt="今晚把想说的话写成一条草稿，不发送。",
        reflect=["你在等的是时机，还是等别人先动？"],
        anchors=["[八字.日主=乙]"],
    )
    base.update(overrides)
    return Card(**base)


def _doc(cards: list[Card], insight: str = "这事不是不能动，是你在等一个开场。"):
    return parse_cards(
        "<<<洞察>>>\n" + insight + "\n\n<<<主题>>>\n" + "\n".join(_render(c) for c in cards)
        + "\n<<<边界>>>\n- 一张盘。\n")


def _render(card: Card) -> str:
    return (f"## {card.title}\n"
            f"金句：{card.takeaway}\n"
            f"观察：{card.observe}\n"
            "场景：\n" + "".join(f"- {s}\n" for s in card.scenes)
            + f"张力：{card.tension}\n"
            f"尝试：{card.attempt}\n"
            f"反思：{card.reflect[0]}\n"
            f"依据：{card.anchors[0]}\n")


def _kinds(findings: list[dict]) -> list[str]:
    return [f["kind"] for f in findings]


class TestTakeawayLength:
    def test_sixteen_chars_is_allowed(self):
        """边界：正好 16 字不报（规格写的是 ≤16）。"""
        assert "card:takeaway_too_long" not in _kinds(
            check_card(_card(takeaway="一" * TAKEAWAY_MAX), {}))

    def test_seventeen_chars_is_reported(self):
        assert "card:takeaway_too_long" in _kinds(
            check_card(_card(takeaway="一" * (TAKEAWAY_MAX + 1)), {}))

    def test_the_reason_carries_both_numbers(self):
        """理由里必须同时给实际多少字和上限多少字，否则读者不知道该删几个字。

        P5-32 把上限从 16 改成 21（实测 p90），所以用常量 + 1 造样本，
        不再写死数字——写死就会在规格调整时变成假失败。
        """
        length = TAKEAWAY_MAX + 2
        findings = [f for f in check_card(_card(takeaway="一" * length), {})
                    if f["kind"] == "card:takeaway_too_long"]
        assert findings
        assert str(length) in findings[0]["reason"]
        assert str(TAKEAWAY_MAX) in findings[0]["reason"]

    def test_a_real_baseline_takeaway_is_caught(self):
        """真实基线里最长的那一句（23 字）：『你扛得住重活，扛不住"没人告诉你做到哪算完"』。"""
        assert "card:takeaway_too_long" in _kinds(check_card(
            _card(takeaway='你扛得住重活，扛不住"没人告诉你做到哪算完"。'), {}))


class TestFrameReuse:
    def test_two_uses_are_allowed(self):
        doc = _doc([_card(takeaway="你要的不是热闹，是对方经得起确认。"),
                    _card(title="关系", takeaway="先开口的人先赢一半。")])
        counts = frame_counts(doc)
        assert counts["不是A，是B"] == 2, counts
        assert "card:repeated_frame" not in _kinds(check_cards(doc, {}))

    def test_third_use_is_reported(self):
        doc = _doc([_card(takeaway="你要的不是热闹，是对方经得起确认。"),
                    _card(title="关系", takeaway="你存钱不是为了花，是为了夜里能睡着。"),
                    _card(title="工作", takeaway="你不是懒，是不知道做到哪算完。")])
        findings = [f for f in check_cards(doc, {}) if f["kind"] == "card:repeated_frame"]
        assert findings, _kinds(check_cards(doc, {}))
        assert f"上限 {FRAME_MAX}" in findings[0]["reason"]

    def test_it_counts_across_cards_not_within_one(self):
        """这条规则必须整份一起数：单卡内部永远只有一次，跨卡才看得出来。"""
        plain = "这事得慢慢来。"
        doc = _doc([_card(), _card(title="关系"), _card(title="工作")], insight=plain)
        single = frame_counts(parse_cards("<<<洞察>>>\n" + plain + "\n\n<<<主题>>>\n"
                                         + _render(_card())))
        assert single["不是A，是B"] == 0, single
        assert frame_counts(doc)["不是A，是B"] == 0, frame_counts(doc)


class TestPromptCarriesTheFrameRule:
    def test_theme_cards_prompt_limits_the_frame(self):
        from pathlib import Path
        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        assert "最多出现 2 次" in text
        assert "2–3 条" in text
