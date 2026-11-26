"""融合报告的输出预算与截断处理。

真实跑测（docs/27）暴露的缺陷：融合报告沿用 provider 默认 `max_tokens=2048`，
而它要写 §0–§6 七节、含一张四列交叉表。2048 必然在交叉洞察表里被切断，
之后链路把它判成**结构缺节** → 降级 → 用户只看到事实层，
且说明里写的是"未通过安全/锚点/白名单/实体校验"——**真正的原因（长度）一个字都没提**。

这一组测试钉三件事：
1. 融合必须有独立于 provider 默认的输出预算；
2. `finish_reason=length` 时不许当成"写完了"，必须带截断专属指令重写；
3. 仍然失败时，降级说明要写明"被长度上限截断"，而不是含糊地归因校验。
"""

from __future__ import annotations

from engine.fusion.pipeline import FUSION_MAX_TOKENS, build_fusion_report
from fakes import FakeProvider


class TestFusionBudget:
    def test_fusion_asks_for_more_than_provider_default(self, fusion_bundle):
        """默认预算必须高于 provider 的 2048，否则七节报告写不完。"""
        provider = FakeProvider(["x"])
        build_fusion_report(fusion_bundle, provider)
        assert provider.calls[0]["max_tokens"] == FUSION_MAX_TOKENS
        assert FUSION_MAX_TOKENS > 2048

    def test_budget_is_overridable(self, fusion_bundle):
        provider = FakeProvider(["x"])
        build_fusion_report(fusion_bundle, provider, max_tokens=1234)
        assert provider.calls[0]["max_tokens"] == 1234


class TestTruncationIsAnExplanationNotAVerdict:
    """截断是"为什么没通过"的解释，不是独立的失败判据。

    顺序必须是：先看校验，再看 finish_reason。
    """

    def test_truncated_but_fully_valid_output_is_delivered(self, fusion_bundle,
                                                           clean_fusion_report):
        """§0–§6 齐、锚点全中、表格完整，只是最后撞了 token 上限——必须照收。

        反例的代价是真实的：实测有一份完全合格的融合报告因为 finish_reason=length
        被丢掉，用户拿到纯事实层。少一个收尾 token 不值得丢掉整份报告。
        """
        provider = FakeProvider([clean_fusion_report], finish_reasons=["length"])
        outcome = build_fusion_report(fusion_bundle, provider)
        assert provider.call_count == 1, "校验全过就不该再花一次调用"
        assert outcome.degraded is False
        # 交付的是模型写的那份（`assemble_report` 会插入程序回填的事实块，所以不比全文相等）
        assert "## 6. 口径与依据" in outcome.text
        assert "已改为**只展示事实层**" not in outcome.text
        # 但要在体检结果里留痕，别假装什么都没发生
        assert outcome.checks["finish_reason"] == "length"
        assert outcome.attempts[0]["finish_reason"] == "length"

    def test_truncated_and_incomplete_is_rewritten_with_compression_advice(
            self, fusion_bundle, clean_fusion_report):
        """被截断且结构不全：重写，并且指令要点明截断 + 给出可执行的压缩要求。"""
        cut = clean_fusion_report.split("## 4.")[0]      # 砍掉 §4 之后
        provider = FakeProvider([cut], finish_reasons=["length"])
        build_fusion_report(fusion_bundle, provider)
        assert provider.call_count == 2
        followup = provider.calls[1]["messages"][-1][1]
        assert "截断" in followup
        assert str(FUSION_MAX_TOKENS) in followup
        assert "最多 4 行" in followup

    def test_persistent_truncation_degrades_and_says_why(self, fusion_bundle,
                                                        clean_fusion_report):
        """两版都被截断且都不全：降级，说明必须点明长度原因，不许说成校验不过。"""
        cut = clean_fusion_report.split("## 4.")[0]
        provider = FakeProvider([cut], finish_reasons=["length", "length"])
        outcome = build_fusion_report(fusion_bundle, provider)
        assert outcome.degraded is True
        assert "截断" in outcome.text
        assert "安全/锚点/白名单/实体校验" not in outcome.text
        assert outcome.attempts[-1]["finish_reason"] == "length"

    def test_normal_failure_still_blames_validation(self, fusion_bundle):
        """没有截断时说明仍旧归因校验——两种原因不能混成一句。"""
        provider = FakeProvider(["## 0. 总览\n你注定孤独终老。"])
        outcome = build_fusion_report(fusion_bundle, provider)
        assert outcome.degraded is True
        assert "校验" in outcome.text
        assert "截断" not in outcome.text
