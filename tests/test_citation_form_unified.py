"""引用形态合一（P5-39）：`citation:` 外壳 + 知识库长形态，两本账分开记。

## 为什么这组断言必须存在

真实样本里模型给**每个**引用都套一层 `citation:`，并且知识库引用写的是
`[citation:<knowledge[].id>]`（不带 `KB.`）。旧 `ANCHOR_RE` 只认裸锚点与 `[KB.<id>]`，
于是带外壳的报告 `anchor_total = 0`、`hit_rate` 假性 100%——事实漂移检测对整份报告失效，
"用了知识条目"在出站核验里也一次都看不见（docs/68 §2）。

这里的每条断言对应一个真实后果，不是形式检查：

- 外壳不该改变判定（同一条锚点加壳前后得到同样的错误）；
- 外壳也不是护身符（壳里不是锚点就不算锚点，`[citation:胡说八道]` 一律不认）；
- 知识库引用与盘面锚点是**两种证据**，各占一个分母（混进一个分母就是两套制度合一）。
"""

from __future__ import annotations

import re

from engine.reading.prompt_builder import ANCHOR_WRITING_RULES
from engine.reading.verify import (KB_ID_PATTERN, KB_REF_RE, anchor_evidence, check_anchors,
                                   fact_check, iter_citations)
from engine.zodiac import knowledge as zodiac

CITATION_WRAPPED_RE = re.compile(r"\[citation:[^\]\n]*\]")


def _kb_ids(chart: dict) -> list[str]:
    return [item["id"] for item in chart.get("knowledge") or []]


class TestCitationWrapperIsNotAnAlibi:
    """外壳要被认出来，但壳里的东西必须仍然是真锚点。"""

    def test_wrapper_changes_nothing_about_the_verdict(self, bazi_chart):
        bare = "正文说身弱[八字.日主.强弱=身弱]。"
        wrapped = "正文说身弱[citation:八字.日主.强弱=身弱]。"
        assert check_anchors(bare, bazi_chart) == check_anchors(wrapped, bazi_chart) == []

        wrong_bare = "正文说身强[八字.日主.强弱=身强]。"
        wrong_wrapped = "正文说身强[citation:八字.日主.强弱=身强]。"
        assert [e["reason"] for e in check_anchors(wrong_wrapped, bazi_chart)] == ["value_mismatch"]
        assert ([e["reason"] for e in check_anchors(wrong_bare, bazi_chart)]
                == [e["reason"] for e in check_anchors(wrong_wrapped, bazi_chart)])

    def test_wrapped_anchors_are_counted_p0_regression(self, bazi_chart):
        """P5-39 之前的现场：整段带壳 → 锚点 0 条 → 命中率假性 100%。"""
        text = ("日柱[citation:八字.日柱.干支=乙酉]，月令[citation:八字.月令.地支=巳]，"
                "五行[citation:八字.五行.金=3.75]。")
        assert len(CITATION_WRAPPED_RE.findall(text)) == 3
        result = fact_check(text, bazi_chart, "bazi")
        assert result.anchor_total == 3, "带 citation 外壳的锚点又被漏掉了"
        assert result.anchor_ok == 3

    def test_wrapped_anchor_still_checked(self, bazi_chart):
        """外壳不能把错的锚点洗白：错值必须照旧被抓。"""
        result = fact_check("五行[citation:八字.五行.金=9.99]。", bazi_chart, "bazi")
        assert result.anchor_total == 1
        assert [e["reason"] for e in result.anchor_errors] == ["value_mismatch"]
        assert result.requires_rewrite is True

    def test_shell_that_wraps_prose_is_not_a_citation(self, bazi_chart):
        """`[citation:胡说八道]` 不是锚点、也不是知识库引用。"""
        text = "结论是[citation:胡说八道]，另见[1.2.3]与[example.com]。"
        assert iter_citations(text) == []
        result = fact_check(text, bazi_chart, "bazi")
        assert result.anchor_total == 0
        assert result.kb_total == 0
        assert result.anchor_errors == [] and result.kb_errors == []


class TestKnowledgeCitationLongForm:
    """知识库引用：一个形态（`[citation:<id>]`），旧形态仍被认，编造一律拦。"""

    def test_model_written_form_resolves(self, bazi_chart):
        hit = _kb_ids(bazi_chart)[0]
        text = f"传统读法认为压力与魄力并存[citation:{hit}]。"
        assert iter_citations(text) == [(text.index("[citation:"), f"[citation:{hit}]", "KB", hit)]
        assert check_anchors(text, bazi_chart) == []

    def test_all_three_spellings_reach_the_same_gate(self, bazi_chart):
        hit = _kb_ids(bazi_chart)[0]
        text = f"[KB.{hit}][citation:KB.{hit}][citation:{hit}]"
        rows = iter_citations(text)
        assert [row[2] for row in rows] == ["KB", "KB", "KB"]
        assert [row[3] for row in rows] == [hit, hit, hit]
        assert check_anchors(text, bazi_chart) == []

    def test_fabricated_id_is_still_caught(self, bazi_chart):
        hit = _kb_ids(bazi_chart)[0]
        for text in (f"[citation:{hit}x]", f"[citation:KB.{hit}x]"):
            errors = check_anchors(text, bazi_chart)
            assert [e["reason"] for e in errors] == ["kb_not_matched"], text

    def test_zodiac_board_uses_the_same_form(self):
        """星座（第三个 board）走的是同一条引用闸门。"""
        facts = zodiac.facts("白羊")
        assert check_anchors("先做后问，代价是返工[citation:zd.baiyang.work]。", facts) == []
        wrong = check_anchors("先做后问[citation:zd.jinniu.work]。", facts)
        assert [e["reason"] for e in wrong] == ["kb_not_matched"]

    def test_id_shape_needs_a_dotted_ascii_id(self):
        """形状门槛：没有点分的 ascii id 就不当引用（否则正文里的方括号都会被算数）。"""
        assert KB_REF_RE.search("[citation:zd.baiyang.work]")
        for text in ("[citation:胡说八道]", "[citation:见上文]", "[1.2.3]", "[example.com]"):
            assert KB_REF_RE.search(text) is None, text
        assert re.fullmatch(KB_ID_PATTERN, "zd.baiyang.work")

    def test_evidence_panel_resolves_kb_rows(self):
        """「可核对」面板过去对每条合法 KB 引用都显示失败（拿会话级字典查条目）。"""
        facts = zodiac.facts("白羊")
        rows = anchor_evidence("先做后问[citation:zd.baiyang.work]。", {"zodiac": facts})
        assert rows and rows[0]["kind"] == "kb"
        assert rows[0]["ok"] is True, rows
        assert rows[0]["actual"], "证据行要带出条目 claim，否则用户无从核对"


class TestTwoLedgersStaySeparate:
    """盘面锚点与知识库引用是两个分母。"""

    def test_kb_does_not_enter_the_anchor_denominator(self, bazi_chart):
        hit = _kb_ids(bazi_chart)[0]
        board_only = "身弱[八字.日主.强弱=身弱]。"
        with_kb = f"身弱[八字.日主.强弱=身弱]，传统读法[citation:{hit}]。"
        plain = fact_check(board_only, bazi_chart, "bazi")
        mixed = fact_check(with_kb, bazi_chart, "bazi")
        assert mixed.anchor_total == plain.anchor_total == 1
        assert mixed.hit_rate == plain.hit_rate == 1.0
        assert mixed.kb_total == 1 and mixed.kb_ok == 1
        assert plain.kb_total == 0

    def test_kb_failure_does_not_shrink_the_denominator(self, bazi_chart):
        """旧实现把 KB 从分母里扣掉却仍让它的错误落在分子上——两本账混成一笔。"""
        hit = _kb_ids(bazi_chart)[0]
        text = f"身弱[八字.日主.强弱=身弱]，传统读法[citation:{hit}x]。"
        result = fact_check(text, bazi_chart, "bazi")
        assert result.anchor_total == 1 and result.anchor_ok == 1
        assert result.hit_rate == 1.0
        assert result.kb_total == 1 and result.kb_ok == 0
        assert result.kb_hit_rate == 0.0
        # 不放宽：编造引用照样要求重写
        assert result.ok is False
        assert result.requires_rewrite is True

    def test_to_dict_exposes_both_ledgers(self, bazi_chart):
        hit = _kb_ids(bazi_chart)[0]
        data = fact_check(f"身弱[八字.日主.强弱=身弱][citation:{hit}]", bazi_chart,
                          "bazi").to_dict()
        for key in ("anchor_total", "anchor_ok", "hit_rate",
                    "kb_total", "kb_ok", "kb_hit_rate", "kb_errors"):
            assert key in data, key
        assert data["kb_total"] == 1 and data["kb_errors"] == []


class TestPromptTeachesTheFormTheVerifierReads:
    """示例与实现必须同一个形态，否则等于教模型写一个核不上的东西。"""

    @staticmethod
    def _good_examples() -> list[str]:
        return [line for line in ANCHOR_WRITING_RULES.splitlines()
                if line.strip().startswith("✅")]

    def test_knowledge_examples_are_recognised(self, bazi_chart):
        good = "\n".join(self._good_examples())
        examples = CITATION_WRAPPED_RE.findall(good)
        assert examples, "提示词里连一个知识库引用示例都没有"
        ids = set(_kb_ids(bazi_chart))
        for example in examples:
            rows = iter_citations(example)
            assert len(rows) == 1, example
            _pos, _raw, prefix, body = rows[0]
            assert prefix == "KB", example
            assert re.fullmatch(KB_ID_PATTERN, body), example
            # 示例 id 必须能在这类盘的命中条目里找到，否则示例本身在教编造
            assert body in ids, (example, sorted(ids)[:5])

    def test_only_one_form_is_taught(self):
        assert "[KB." not in ANCHOR_WRITING_RULES, (
            "提示词里还在教 `[KB.<id>]`：两个形态并存等于让模型猜哪一个是权威写法")
        assert "[citation:KB." not in ANCHOR_WRITING_RULES

    def test_the_single_form_is_stated_explicitly(self):
        assert "知识库引用**只有一个形态**" in ANCHOR_WRITING_RULES
        assert "[citation:<knowledge[].id>]" in ANCHOR_WRITING_RULES
        # 两种证据分开记账这件事必须写在模型看得到的规则里，否则它会用引用顶替锚点
        assert "两种证据" in ANCHOR_WRITING_RULES

    def test_no_knowledge_layer_means_no_citation(self):
        """实测：塔罗盘没有知识层，模型照样编 `[citation:tarot.wands.nine]`。"""
        assert "没有 `knowledge` 数组时" in ANCHOR_WRITING_RULES
        assert "一条知识库引用都不许写" in ANCHOR_WRITING_RULES
