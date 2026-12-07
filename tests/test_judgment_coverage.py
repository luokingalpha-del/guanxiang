# -*- coding: utf-8 -*-
"""P5-75「几张卡没挂原典判据」整份一条：`judgment:coverage`。

为什么要有它：`judgment:none` 一直只进 `card.style`，而那个桶**没有界面位**——
读者看到的是"这张卡本来就没有出处入口"，而不是"它缺一处出处"。这跟 P5-66 的
`quote:coverage` 是同一类缺口：数一直有，读者一个字看不到。

本文件钉五件事：
1. 0 张缺失时**不出**（全挂上是常态，给常态发一条就是常亮一盏灯）；
2. 有缺失时按"几张卡里有几张"写，且不出现内部字段名/kind；
3. `reason` 与 `detail` 同文（整篇级出口读 reason、自检块读 detail）；
4. `metrics()` 真的把这个数算出来（接线，不只是函数本身对）；
5. 真的能进 `_doc_level_findings`。
"""
from __future__ import annotations

from engine.orchestrator.cards import (JUDGMENT_COVERAGE_KIND, Card, judgment_coverage_finding,
                                        metrics, parse_cards)

KNOWLEDGE_CHART = {
    "bazi": {"knowledge": [{
        "id": "bz.tiande",
        "claim": "天德在盘：遇到麻烦时容易出现化解口。",
        "counter": "原书未收这一条。",
        "strength": "主证",
        "evidence": {"book": "三命通會", "paragraph": "卷三·论天月德",
                     "text": "天德者，五行福德之神也。",
                     "sources": [{"book": "三命通會", "paragraph": "卷三·论天月德",
                                  "quote": "天德者，五行福德之神也。"}]},
    }]},
}


def _card(title: str, *, judgment: bool) -> Card:
    return Card(
        title=title,
        takeaway=f"{title}的取舍在节奏上。",
        observe=f"{title}这件事上，你开口前会先把自己筛一遍。",
        scenes=[f"{title}的第一个场面", f"{title}的第二个场面"],
        tension=f"{title}能让你少犯错，代价是主动权交到对方手里。",
        attempt=f"今晚为{title}写一条草稿，不发送。",
        reflect=[f"{title}：你在等的时机，还是等别人先动？"],
        anchors=["[八字.日主=乙]"],
        judgments=["bz.tiande"] if judgment else [],
    )


def _doc_text(missing: int, total: int = 3) -> str:
    blocks = []
    for index in range(total):
        card = _card(f"主题{index + 1}", judgment=index >= missing)
        lines = [f"## {card.title}", f"金句：{card.takeaway}", f"观察：{card.observe}", "场景："]
        lines += [f"- {scene}" for scene in card.scenes]
        lines += [f"张力：{card.tension}", f"尝试：{card.attempt}"]
        lines += [f"反思：{question}" for question in card.reflect]
        if card.judgments:
            lines += [f"判据：{'、'.join(card.judgments)}"]
        lines += [f"依据：{card.anchors[0]}"]
        blocks.append("\n".join(lines))
    text = "<<<洞察>>>\n这事不是不能动，是你在等一个开场。\n\n<<<主题>>>\n"
    text += "\n".join(blocks)
    text += "\n<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n"
    return text


class TestTheFinding:
    def test_zero_missing_means_no_finding(self) -> None:
        assert judgment_coverage_finding({"cards": 3, "judgments_missing": 0}) is None

    def test_missing_facts_are_treated_as_zero(self) -> None:
        assert judgment_coverage_finding({}) is None
        assert judgment_coverage_finding(None) is None

    def test_worded_for_readers(self) -> None:
        finding = judgment_coverage_finding({"cards": 3, "judgments_missing": 1})
        assert finding is not None
        assert finding["kind"] == JUDGMENT_COVERAGE_KIND
        assert finding["severity"] == "advisory"
        detail = finding["detail"]
        assert "3 张卡里有 1 张" in detail
        assert "凭什么这么判" in detail
        # 内部字段名一个都不许露（P5-54）
        assert "judgment:none" not in detail and "judgments_missing" not in detail

    def test_reason_equals_detail(self) -> None:
        finding = judgment_coverage_finding({"cards": 2, "judgments_missing": 2})
        assert finding is not None
        assert finding["reason"] == finding["detail"]

    def test_works_without_a_card_count(self) -> None:
        finding = judgment_coverage_finding({"judgments_missing": 2})
        assert finding is not None
        assert "2 张只有盘面依据" in finding["detail"]


class TestMetricsCarryTheCount:
    def test_metrics_counts_missing_judgments(self) -> None:
        doc = parse_cards(_doc_text(missing=1, total=3))
        facts = metrics(doc, "", KNOWLEDGE_CHART)
        assert facts["judgments_missing"] == 1, facts
        assert facts["cards"] == 3

    def test_metrics_is_zero_when_every_card_has_one(self) -> None:
        doc = parse_cards(_doc_text(missing=0, total=3))
        assert metrics(doc, "", KNOWLEDGE_CHART)["judgments_missing"] == 0

    def test_without_knowledge_in_the_session_nothing_is_reported(self) -> None:
        """会话里本来就没有判据（占星盘）时，没挂不算问题——与 `check_card` 的边界同源。"""
        doc = parse_cards(_doc_text(missing=3, total=3))
        assert metrics(doc, "", {})["judgments_missing"] == 0


class TestWiring:
    def test_it_reaches_doc_level_findings(self) -> None:
        from engine.orchestrator.answer import _doc_level_findings

        doc = parse_cards(_doc_text(missing=1, total=3))
        findings = _doc_level_findings(doc, KNOWLEDGE_CHART, "",
                                       {"cards": 3, "judgments_missing": 1})
        assert JUDGMENT_COVERAGE_KIND in [f.get("kind") for f in findings]

    def test_it_stays_out_when_nothing_is_missing(self) -> None:
        from engine.orchestrator.answer import _doc_level_findings

        doc = parse_cards(_doc_text(missing=0, total=3))
        findings = _doc_level_findings(doc, KNOWLEDGE_CHART, "",
                                       {"cards": 3, "judgments_missing": 0})
        assert JUDGMENT_COVERAGE_KIND not in [f.get("kind") for f in findings]
