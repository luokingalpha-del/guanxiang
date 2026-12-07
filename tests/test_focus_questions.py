# -*- coding: utf-8 -*-
"""方向问题判据（方案 R 第二、三步，P5-128 修订）。

钉四件事：
- `focus:no_question`：标题对不上任何一条必答问题（通用卡）——**按 `keys` 匹配，
  不按问题原句**：写手可以改写措辞，判据不能奖励"逐字抄问题"的模板标题；
- `cross_repeat`：同一个主语出现在 ≥2 个方向（断语不同也算）；
- 白名单由问题字段派生：O3/S4 要求「大运」，就不能再判「大运」越界；
- 卡片事件与落库文档都带 `question`（id + 原文），读者侧与审计可复算。
"""
from __future__ import annotations

from engine.orchestrator.cards import Card, CardsDoc, check_card
from engine.reading.directions import cross_repeat, match_question, question_for
from engine.reading.focus import off_focus_terms


def test_question_matching_finds_the_right_id():
    assert match_question("位置从哪来：伤官格的手艺与规矩对撞", "career") == "C1"
    assert match_question("谁在打分：官禄空宫", "career") == "C2"


def test_unrelated_title_matches_nothing():
    assert match_question("夫妻宫太阳化禄：明处确认", "career") is None
    assert match_question("", "career") is None


def test_card_with_generic_title_is_flagged():
    card = Card(title="你是一个有分寸的人", observe="x")
    kinds = {f["kind"] for f in check_card(card, {}, focus="career")}
    assert "focus:no_question" in kinds


def test_card_answering_a_question_is_not_flagged():
    card = Card(title="位置从哪来：官禄空宫，靠机会推", observe="x")
    kinds = {f["kind"] for f in check_card(card, {}, focus="career")}
    assert "focus:no_question" not in kinds


# 六方向实跑（P5-128，同一张盘 1990-05-20 14:30 北京男）的 24 条真实标题。
# 它们此前 9 条被判"对不上问题"，全是因为拿问题原句去比（"先框架还是先细节" vs
# "先搭框架再填细节"）。这是回归样本：改写措辞的卡必须算答对了。
REAL_TITLES = {
    "overall": ["伤官格坐命天机：先改做法，再排队", "身弱官杀重：外压能启动，也能压住",
                "乙酉大运：同柱重逢，旧题重做", "命宫天机天梁：方案先于行动"],
    "career": ["位置从哪来：官禄空宫，位置靠人推", "谁在打分：正官透年，评价来自具体的人",
               "顶牛与卡住：伤官格，见官则撞", "下一步补什么：身弱官杀重，先补底气"],
    "love": ["怎么靠近：先观察再动", "怎么确认：要公开而非默契",
             "冲突从哪来：话到不了对方那里", "长期靠什么维系：明处得利也要明处耗"],
    "money": ["钱从哪进：正财按月，偏财看天", "怎么留住：田宅见魁，先分后花",
              "什么情况下漏：财帛天同化忌，为舒服买单", "该不该投、该不该借：身弱财旺，先看承重"],
    "academic": ["印星为根：先搭框架再填细节", "食伤坐时：说出来才算学会",
                 "文昌落仆役：一个人坐不住，靠同伴推进", "文昌配印：评估前先做一遍真题"],
    "study": ["伤官格：靠做完一件事长本事", "迁移宫地空：参照物一撤就松",
              "身弱耗泄多：先想够不够格，迟迟不开工", "乙酉大运：换场前先钉一个小落点"],
}


def test_paraphrased_real_titles_all_match_a_question():
    for focus, titles in REAL_TITLES.items():
        for title in titles:
            assert match_question(title, focus), f"{focus}：{title}"


def test_generic_titles_match_no_direction():
    for focus in REAL_TITLES:
        for title in ("你是一个有分寸的人", "稳扎稳打", "注意健康"):
            assert match_question(title, focus) is None, f"{focus}：{title}"


def test_question_for_returns_the_question_not_just_a_boolean():
    hit = question_for("位置从哪来：官禄空宫", "career")
    assert hit and hit["id"] == "C1" and hit["question"].startswith("位置从哪来")
    assert question_for("你是一个有分寸的人", "career") is None


def test_cross_repeat_detects_the_same_claim_in_two_directions():
    hits = cross_repeat({
        "career": ["伤官格：先改方案，再谈执行"],
        "love": ["伤官格：先改方案，再谈执行"],
        "money": ["正财在月令：收入走固定入口"],
    })
    assert len(hits) == 1
    head, tail, focuses = hits[0]
    assert head == "伤官格" and "先改方案" in tail
    assert set(focuses) == {"career", "love"}


def test_cross_repeat_counts_same_subject_with_different_claims():
    """实测 overall 与 study 各有一张「乙酉大运」，断语不同但读者看到的是同一件事。"""
    hits = cross_repeat({"overall": ["乙酉大运：同柱重逢，旧题重做"],
                         "study": ["乙酉大运：换场前先钉一个小落点"]})
    assert [head for head, _, _ in hits] == ["乙酉大运"]


def test_whitelist_follows_the_question_fields():
    """O3 要「大运 + 流年」，S4 也要——白名单里没有就会误判真实卡（P5-128）。"""
    assert off_focus_terms("乙酉大运：同柱重逢", "overall") == []
    assert off_focus_terms("乙酉大运：换场前先钉", "study") == []
    assert off_focus_terms("夫妻宫：明处得利", "overall") == ["夫妻宫"]


def test_card_event_carries_the_question():
    from engine.orchestrator.answer import _card_event

    hit = _card_event(Card(title="位置从哪来：官禄空宫", observe="x"), 0, {}, check_card, "career")
    assert hit.data["question"]["id"] == "C1"

    miss = _card_event(Card(title="你是一个有分寸的人", observe="x"), 0, {}, check_card, "career")
    assert "question" not in miss.data


def test_persisted_cards_doc_carries_the_question():
    from engine.orchestrator.answer import _with_questions

    doc = CardsDoc(cards=[Card(title="位置从哪来：官禄空宫", observe="x"),
                          Card(title="你是一个有分寸的人", observe="x")])
    payload = _with_questions(doc, "career")
    assert payload["cards"][0]["question"]["id"] == "C1"
    assert "question" not in payload["cards"][1]


def test_question_gap_is_summarized_into_one_finding():
    from engine.orchestrator.answer import _question_gap_finding

    ok = CardsDoc(cards=[Card(title="位置从哪来：官禄空宫", observe="x")])
    assert _question_gap_finding(ok, "career") is None

    mixed = CardsDoc(cards=[Card(title="位置从哪来：官禄空宫", observe="x"),
                            Card(title="你是一个有分寸的人", observe="x")])
    gap = _question_gap_finding(mixed, "career")
    assert gap and gap["kind"] == "focus:no_question"
    assert gap["severity"] == "advisory" and "1 张" in gap["reason"]
    assert _question_gap_finding(mixed, None) is None
