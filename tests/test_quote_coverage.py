# -*- coding: utf-8 -*-
"""P5-66 引文账进自检块：`quote:coverage` 整份一条。

为什么单独一个文件：这四个计数（没引 / 掐半句 / 贴太多 / 凑数）此前只活在 `done.plan` 里，
view 没有字段、前端没有位置（`docs/69` §2 的断点）。这批把它们收成**整份一条**，
与 `quality:internal_language` 同一个形态：一份一条、advisory、绝不触发重写。

本文件钉四件事：
1. 四个数全为 0 时**不出**（0 是常态，给常态也发一条就是常亮一盏灯）；
2. 有数时措辞按"读者能懂"的写法组织，且**不出现内部字段名**；
3. `reason` 与 `detail` 同文——少一个键就会在整篇级出口炸 `KeyError`（实测 25 条红）；
4. 真的能进 `_doc_level_findings`（接线，不只是函数本身对）。
"""
from __future__ import annotations

from engine.orchestrator.cards import Card, QUOTE_COVERAGE_KIND, parse_cards, quote_coverage_finding


def _card(title: str) -> Card:
    return Card(
        title=title,
        takeaway=f"{title}的取舍在节奏上。",
        observe=f"{title}这件事上，你开口前会先把自己筛一遍。",
        scenes=[f"{title}的第一个场面", f"{title}的第二个场面"],
        tension=f"{title}能让你少犯错，代价是主动权交到对方手里。",
        attempt=f"今晚为{title}写一条草稿，不发送。",
        reflect=[f"{title}：你在等的时机，还是等别人先动？"],
        anchors=["[八字.日主=乙]"],
    )


def _block(card: Card) -> str:
    lines = [f"## {card.title}", f"金句：{card.takeaway}", f"观察：{card.observe}", "场景："]
    lines += [f"- {scene}" for scene in card.scenes]
    lines += [f"张力：{card.tension}", f"尝试：{card.attempt}"]
    lines += [f"反思：{question}" for question in card.reflect]
    lines += [f"依据：{card.anchors[0]}"]
    return "\n".join(lines) + "\n"


def _doc_text(count: int = 3) -> str:
    text = "<<<洞察>>>\n这事不是不能动，是你在等一个开场。\n\n<<<主题>>>\n"
    text += "\n".join(_block(_card(f"主题{index + 1}")) for index in range(count))
    text += "<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n"
    return text


class TestTheFinding:
    def test_all_zero_means_no_finding(self) -> None:
        """0 是常态：四个数都 0 时不许发一条"一切正常"。"""
        assert quote_coverage_finding({"cards": 6, "quote_misses": 0,
                                       "quote_truncations": 0, "quote_overweight": 0,
                                       "quote_padding": 0}) is None

    def test_missing_facts_are_treated_as_zero(self) -> None:
        assert quote_coverage_finding({}) is None
        assert quote_coverage_finding(None) is None

    def test_misses_are_worded_for_readers(self) -> None:
        finding = quote_coverage_finding({"cards": 6, "quote_misses": 2})
        assert finding is not None
        assert finding["kind"] == QUOTE_COVERAGE_KIND
        assert finding["severity"] == "advisory"
        detail = finding["detail"]
        assert "6 张卡里有 2 张" in detail
        assert "弃权语" in detail

    def test_all_four_counts_combine(self) -> None:
        finding = quote_coverage_finding({
            "cards": 5, "quote_misses": 1, "quote_truncations": 2,
            "quote_overweight": 1, "quote_padding": 3,
        })
        assert finding is not None
        detail = finding["detail"]
        assert "1 张既没引到原文" in detail
        assert "2 处引用只抄了半句" in detail
        assert "1 张卡的正文里贴了过多原文" in detail
        assert "3 处引的是只有吉凶的短句" in detail

    def test_internal_field_names_never_leak(self) -> None:
        """读者看到的是"几张卡没引到原文"，不是 `quote_misses`（P5-54 立的规矩）。"""
        finding = quote_coverage_finding({
            "cards": 3, "quote_misses": 1, "quote_truncations": 1,
            "quote_overweight": 1, "quote_padding": 1,
        })
        assert finding is not None
        for word in ("quote_misses", "quote_truncations", "quote_overweight", "quote_padding"):
            assert word not in finding["detail"]

    def test_reason_equals_detail(self) -> None:
        """整篇级出口读 `reason`、自检块读 `detail`；少一个键就是 KeyError。"""
        finding = quote_coverage_finding({"cards": 2, "quote_misses": 1})
        assert finding is not None
        assert finding["reason"] == finding["detail"]


class TestWiring:
    def test_it_reaches_doc_level_findings(self) -> None:
        from engine.orchestrator.answer import _doc_level_findings

        doc = parse_cards(_doc_text())
        findings = _doc_level_findings(doc, {}, "", {"cards": 3, "quote_misses": 2})
        kinds = [finding.get("kind") for finding in findings]
        assert QUOTE_COVERAGE_KIND in kinds

    def test_it_stays_out_when_there_is_nothing_to_report(self) -> None:
        from engine.orchestrator.answer import _doc_level_findings

        doc = parse_cards(_doc_text())
        findings = _doc_level_findings(doc, {}, "", {"cards": 3, "quote_misses": 0})
        kinds = [finding.get("kind") for finding in findings]
        assert QUOTE_COVERAGE_KIND not in kinds

    def test_calling_without_facts_is_still_safe(self) -> None:
        """老调用点（不传 facts）不许炸——`facts` 是可选参数。"""
        from engine.orchestrator.answer import _doc_level_findings

        doc = parse_cards(_doc_text())
        findings = _doc_level_findings(doc, {}, "")
        assert isinstance(findings, list)
