"""跨体系锚点：太阳星座模式下不能引本命盘。

真实事故（docs/34）：星座模式的报告里写着

    你的太阳落在处女座，属土象、变动模式，守护星是水星[占星.上升.星座=处女]

值是对的（处女），但 `占星.上升` 在本会话里**不存在**——太阳星座模式只有一条
事实表，没有上升点。旧的段级校验遇到"该体系的盘不在场"直接 `continue`，
于是这条引用既不算错也不算对，一路进报告；用户点开「可核对」只看到"无法核对"。
可追溯性变成了装饰：引用指向一个本会话根本不存在的数据源。

修法三条，本文件逐条钉住：
1. 星座有自己的锚点前缀 `星座.*`（否则模型没有合法写法，只能去借占星的）；
2. 提示词白名单按**本会话真有哪几张盘**过滤（不再把占星白名单摆给星座模式）；
3. 引用了缺席体系 → `namespace_absent`，带改写建议，可重写但**不判死整份报告**。
"""

from __future__ import annotations

import pytest

from engine.orchestrator.answer import _is_fatal
from engine.orchestrator.segment_check import check_segment
from engine.reading.prompt_builder import anchor_alias_lines, load_system_prompt
from engine.reading.verify import (
    anchor_evidence,
    check_anchors,
    missing_namespaces,
    namespace_hint,
    _suggest_alias,
)
from engine.zodiac import knowledge as zodiac

FACTS = zodiac.facts("处女")
ZODIAC_CHARTS = {"zodiac": FACTS}
LIVE_SENTENCE = ("你的太阳落在处女座，属土象、变动模式，守护星是水星"
                 "[占星.上升.星座=处女]——这是太阳星座的通用解读。")


class TestZodiacHasItsOwnNamespace:
    def test_every_field_resolves(self):
        assert check_anchors("[星座.太阳.星座=处女][星座.元素=土][星座.形态=变动]"
                            "[星座.守护星=水星]", FACTS) == []

    def test_list_field_is_citable(self):
        assert check_anchors("[星座.特质=拆得细,标准高]", FACTS) == []

    def test_wrong_value_is_still_caught(self):
        errors = check_anchors("[星座.太阳.星座=白羊]", FACTS)
        assert [e["reason"] for e in errors] == ["value_mismatch"]

    def test_unknown_field_is_still_caught(self):
        errors = check_anchors("[星座.上升.度数=15]", FACTS)
        assert [e["reason"] for e in errors] == ["path_not_found"]


class TestCrossNamespaceIsReportedNotSkipped:
    def test_live_sentence_now_produces_a_finding(self):
        findings = check_segment("reason", LIVE_SENTENCE, ZODIAC_CHARTS)
        codes = [f.get("code") for f in findings if f["kind"] == "anchor"]
        assert codes == ["namespace_absent"]

    def test_the_finding_tells_the_model_what_to_write_instead(self):
        findings = check_segment("reason", LIVE_SENTENCE, ZODIAC_CHARTS)
        detail = next(f["detail"] for f in findings if f["kind"] == "anchor")
        assert "占星" in detail and "星座" in detail
        assert "[星座.太阳.星座=处女]" in detail

    def test_it_is_rewritable_but_not_fatal(self):
        """判死不划算：值往往是对的，作废整份报告比让它改写一句话糟得多。"""
        findings = check_segment("reason", LIVE_SENTENCE, ZODIAC_CHARTS)
        assert _is_fatal(findings) is False

    def test_value_mismatch_is_still_fatal(self):
        findings = check_segment("reason", "[星座.太阳.星座=白羊]", ZODIAC_CHARTS)
        assert _is_fatal(findings) is True

    def test_present_namespace_produces_no_such_finding(self):
        """星盘在场时引用占星是对的，不能反过来误报。"""
        findings = check_segment("reason", "[占星.上升.星座=处女]",
                                 {"astro": {"angles": {"上升": {"sign": "处女"}}}})
        assert [f for f in findings if f["kind"] == "anchor"] == []

    def test_evidence_row_says_what_is_missing(self):
        row = anchor_evidence(LIVE_SENTENCE, ZODIAC_CHARTS)[0]
        assert row["ok"] is None              # 未核实，不是"错"
        assert row["reason"] == "chart_absent"
        assert "占星" in row["hint"] and "星座" in row["hint"]

    def test_hint_names_the_available_systems(self):
        hint = namespace_hint("占星", ZODIAC_CHARTS)
        assert "可用的体系：星座" in hint


class TestWhitelistIsScopedToTheSession:
    def _groups(self, text: str) -> list[str]:
        return [line for line in text.splitlines() if line.startswith("**")]

    def test_zodiac_session_sees_only_zodiac_aliases(self):
        block = anchor_alias_lines(("zodiac",))
        assert len(self._groups(block)) == 1
        assert "星座" in self._groups(block)[0]
        assert "占星." not in block

    def test_chart_session_keeps_its_three_systems(self):
        text = anchor_alias_lines(("bazi", "ziwei", "astro"))
        assert len(self._groups(text)) == 3
        assert "占星" in text and "八字" in text and "紫微" in text
        assert "星座." not in text

    def test_no_kinds_means_everything(self):
        # 七套：八字/紫微/占星/星座/塔罗/合盘/卦。合盘是 P5b 加的第六套、
        # 卦是 P3 加的第七套——它们都进不了别人的会话，但"不知道会话里有什么"
        # 时应当列全，否则模型会以为卦没有锚点可引。
        groups = self._groups(anchor_alias_lines())
        assert len(groups) == 7
        assert any("卦" in group for group in groups)

    def test_gua_session_sees_only_gua_aliases(self):
        block = anchor_alias_lines(("gua",))
        assert len(self._groups(block)) == 1
        assert "卦.本卦" in block
        # 别的体系的字段不该跟着一起摆出来：混用是卦板块第一条禁项
        assert "八字.日主.强弱" not in block
        assert "紫微." not in block
        assert "占星." not in block

    def test_synastry_session_sees_only_the_pair_namespace(self):
        block = anchor_alias_lines(("synastry",))
        assert len(self._groups(block)) == 1
        assert "合盘.日主关系" in block
        # 单人盘的锚点在合盘里不该出现：合盘的盘面里没有"一个人的日主"这种字段
        assert "八字.日主.强弱" not in block

    def test_full_system_prompt_respects_the_scope(self):
        """真实入口用的是 load_system_prompt，不是裸的 anchor_alias_lines。"""
        system = load_system_prompt("astro_system.md", kinds=("zodiac",))
        whitelist = system[system.index("## 锚点白名单"):]
        assert "星座.太阳.星座" in whitelist
        assert "占星.上升.星座" not in whitelist


class TestSuggestionsAreNotDeadEnds:
    def test_no_astro_advice_for_a_zodiac_chart(self):
        """以前这里回一句「你可能想用的是：上升.星座」——同一个死胡同再说一遍。"""
        assert _suggest_alias("占星", "上升.星座", FACTS) == []

    def test_real_misspellings_still_get_advice(self):
        assert "大运.当前" in _suggest_alias("八字", "大运.当前.干支")

    def test_suggestions_are_deduplicated(self):
        hits = _suggest_alias("占星", "上升.星座")
        assert len(hits) == len(set(hits))
