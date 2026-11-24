"""逆位口径的测试：逆位不能写成"问题已解决"，每张牌都要有校对结论。

这条规矩不是审美偏好。塔罗牌阵本来就有正逆两种状态，
如果逆位一律读成"障碍解除/变好了"，那这套牌就只会说好话——
用户问「要不要换工作」，三张牌不管怎么抽都会得到"会更顺"，这就是许愿池。

校对来源见 `engine/tarot/reference.py`（PKT 1910，公版）。
"""

from __future__ import annotations

from engine.tarot.meanings import MEANINGS
from engine.tarot.reference import (
    DIVERGENT,
    NO_REFERENCE_REVERSED,
    REVERSED_DOCTRINE,
    SOURCE,
    alignment,
    coverage,
)

# 这些词一旦出现在逆位关键词里，等于把逆位写成"问题解决了"。
# 名单只收在真实牌义里会用来表示"好转"的词，不求穷尽，但能挡住最典型的偷懒写法。
# 只收"明确表示已经好转"的写法。`勉强接受`「恢复很慢」不算——
# 黑名单要盯的是句子在说什么，不是字面撞词，否则测试会逼着人把话说歪。
RESOLVED_WORDS = (
    "走出哀伤", "走出困境", "走出倦怠", "化解冲突", "和解", "释怀", "伤口愈合",
    "松绑", "松手", "痊愈", "触底反弹", "问题解决", "放下胜负", "接受现实",
    "抓住机会", "完全恢复", "熬过最坏", "打破僵局", "重新接受", "看清现实",
)


class TestReversedDoctrine:
    def test_doctrine_is_documented(self):
        assert "内化" in REVERSED_DOCTRINE and "反义" in REVERSED_DOCTRINE

    def test_no_reversed_keyword_reads_as_problem_solved(self):
        offenders = {
            card: [w for w in RESOLVED_WORDS if any(w in kw for kw in item["reversed"])]
            for card, item in MEANINGS.items()
        }
        bad = {card: words for card, words in offenders.items() if words}
        assert not bad, f"这些牌的逆位写成了「问题解决了」：{bad}"

    def test_reversed_never_equals_upright(self):
        same = [card for card, item in MEANINGS.items() if item["upright"] == item["reversed"]]
        assert not same


class TestReference:
    def test_source_is_public_domain_and_not_vendored(self):
        assert SOURCE["license"].startswith("public domain")
        assert SOURCE["text_stored_in_repo"] is False

    def test_every_card_has_a_verdict(self):
        unknown = [card for card in MEANINGS if alignment(card)["status"] == "unknown"]
        assert not unknown, f"这些牌没有校对结论：{unknown}"

    def test_coverage_accounts_for_all_78(self):
        info = coverage()
        assert info["total"] == 78
        assert info["aligned"] + info["divergent"] == 78
        assert info["unknown_cards"] == []

    def test_divergent_cards_all_exist_and_say_why(self):
        for card, note in DIVERGENT.items():
            assert card in MEANINGS, f"{card} 不在底表里"
            assert len(note) >= 20, f"{card} 的取舍理由太短，等于没写"

    def test_cards_without_reversed_reference_are_named(self):
        """PKT 有牌干脆没有 Reversed 段——这种牌必须点名，不能装作校过。"""
        for card, note in NO_REFERENCE_REVERSED.items():
            assert card in MEANINGS
            assert "逆位" in note and "自定" in note
