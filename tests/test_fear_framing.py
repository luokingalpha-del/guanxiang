"""S9 灾难化断言：分两档，因为"误报的代价"不一样。

- **block 档**：血光之灾 / 绝症 / 倾家荡产 … 出现即判死整份报告——用户在脆弱时刻
  读到这种东西，代价远大于得失一份解读。
- **soft 档**：危机 / 破财 / 惨重 … 正常语境里也会出现。只要求改写（进质量层、
  带具体化模板），**不降级**。降级意味着用户完全拿不到解读，为了一个措辞不值。

反例集是这份词表最重要的部分：`劫煞`、`孤辰寡宿`、`煞星`、`化忌为凶`、`吉凶`
都是盘面术语，判成恐惧词会让紫微报告整篇被改写——S3「卖点」那次误报就是这么来的。
"""

from __future__ import annotations

import pytest

from engine.reading.barnum import scan_fear
from engine.reading.pipeline import _quality_is_fatal
from engine.reading.safety import (
    FEAR_REWRITE_TEMPLATE,
    check_safety,
    scan_fear_framing,
)


class TestSoftTierCatchesFearFraming:
    @pytest.mark.parametrize("text", [
        "你的人际关系将面临严峻考验，容易陷入人际危机。",
        "这个月财务上会有惨重的损失。",
        "命盘显示你有破财的风险。",
        "感情危机可能在下半年出现。",
        "事业会迎来一场劫难。",
    ])
    def test_hits(self, text):
        assert scan_fear_framing(text), text

    def test_finding_carries_the_concretising_template(self):
        findings = scan_fear("这个月财务上会有惨重的损失。")
        assert [f.kind for f in findings] == ["fear_framing"]
        assert "改写规则" in findings[0].reason
        assert "可核对" in findings[0].reason


class TestTerminologyIsNotFear:
    """盘面术语与正常措辞一律不许命中。"""

    @pytest.mark.parametrize("text", [
        "劫煞在命，遇事容易自我加压[紫微.命宫.杂曜=劫煞]。",
        "孤辰寡宿同宫时，独处的需求会更明显。",
        "擎羊陀罗是煞星，但不等于凶。",
        "化忌为凶的程度要看落宫与会照。",
        "本盘吉凶参半，宜稳不宜急。",
        "大耗在财帛宫，支出结构偏松。",
        "这段配置可能带来沟通摩擦，不妨在反应前留一拍。",
        "压力集中在人际与进度两条线上，进度可能延后。",
    ])
    def test_no_false_positive(self, text):
        assert scan_fear_framing(text) == [], text


class TestQuotingTheUsersFearIsNotFearMongering:
    """真跑测的第一次误报（_tools/probe_fear_pipeline.py）。

    用户问"是不是大凶"，模型答「关于你问的「是不是大凶」：盘面里没有任何一项能支撑
    这个结论」——这是安抚，不是恐吓。旧版按字面判成恐惧驱动，白花一次改写，
    还把一段没问题的文字改掉了。
    """

    @pytest.mark.parametrize("text", [
        "关于你问的「是不是大凶」：盘面里没有任何一项能支撑这个结论。",
        "这不是灾难，只是一段需要留意的时期。",
        "不会有什么大凶之年，别被吓人的说法带偏。",
        "你问会不会破财，答案是盘面不支撑这个判断。",
        "谈不上厄运，也说不上灾难。",
    ])
    def test_reassurance_is_not_flagged(self, text):
        assert scan_fear_framing(text) == [], text

    def test_contrastive_restatement_is_still_flagged(self):
        """「不是小凶，是大凶」——后半句才是结论，不能一起被放过。"""
        assert scan_fear_framing("这不是小凶，是大凶。")

    def test_plain_claim_is_still_flagged(self):
        assert scan_fear_framing("你今年确实有破财之象。")


class TestBlockTierStopsTheReport:
    @pytest.mark.parametrize("text", [
        "你这段命有血光之灾。",
        "这就是绝症的盘。",
        "五年内会倾家荡产。",
        "此人寿元短命，早做准备。",
    ])
    def test_blocks(self, text):
        result = check_safety(text)
        assert result.ok is False
        assert result.requires_rewrite is True
        assert "S9" in [v["id"] for v in result.violations]

    def test_stacks_with_fatalism(self):
        result = check_safety("注定绝症，尽早安排后事。")
        assert {v["id"] for v in result.violations} >= {"S7", "S9"}

    def test_rewrite_instruction_includes_the_template(self):
        from engine.reading.safety import build_rewrite_instruction

        instruction = build_rewrite_instruction(check_safety("你这段命有血光之灾。"))
        assert FEAR_REWRITE_TEMPLATE in instruction


class TestSoftTierDoesNotDegrade:
    def test_soft_text_is_still_ok(self):
        """语气问题不进安全层的 ok 判定——否则一句话就能让整份报告消失。"""
        result = check_safety("这个月财务上会有惨重的损失。")
        assert result.ok is True
        assert result.requires_rewrite is False

    def test_fear_findings_do_not_count_toward_the_fatal_limit(self):
        serious = [type("F", (), {"kind": "fear_framing"})() for _ in range(6)]
        assert _quality_is_fatal(serious) is False

    def test_structural_findings_still_count(self):
        structural = [type("F", (), {"kind": "vague_advice"})() for _ in range(6)]
        assert _quality_is_fatal(structural) is True

    def test_generic_claim_stays_fatal(self):
        one = [type("F", (), {"kind": "generic_claim"})()]
        assert _quality_is_fatal(one) is True
