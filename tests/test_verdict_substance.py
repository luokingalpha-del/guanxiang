"""结论段的"具体性"不能只靠数字与时间窗判。

真跑测（docs/28 §4.6）里这句被判成空洞结论、整页 `degraded: true`：

    身弱伤官格，靠水木托底；眼下乙酉大运，宜先稳住节奏再谈扩张。

它没有阿拉伯数字、没有日期、也没挂锚点，但"伤官格""乙酉大运"是**本盘才成立**的
名词——换一张盘就不成立。这就是具体。所以盘面专名也算具体性证据。

反过来的边界仍然守住：纯空话（"你是一个有潜力的人"）必须继续拦。
"""

from __future__ import annotations

import pytest

from engine.orchestrator.segment_check import _has_substance, check_segment

LIVE_VERDICT = "身弱伤官格，靠水木托底；眼下乙酉大运，宜先稳住节奏再谈扩张。"


class TestSubstanceEvidence:
    def test_live_verdict_that_was_flagged_is_now_specific(self):
        assert _has_substance(LIVE_VERDICT) is True
        assert check_segment("verdict", LIVE_VERDICT, {}) == []

    @pytest.mark.parametrize("text", [
        "命宫在戌，天机天梁守命，先想后动。",          # 紫微宫名 + 星曜
        "太阳落在金牛第 9 宫，情绪靠月亮托着。",        # 占星行星
        "月干七杀贴身，压力是正面对撞。",               # 十神
        "日柱乙酉，夫妻宫坐七杀。",                     # 干支
        "2026 年宜守成，不宜扩张。",                    # 数字
        "下个月把账对一遍。",                           # 时间窗
    ])
    def test_specific_forms_pass(self, text):
        assert check_segment("verdict", text, {}) == []

    @pytest.mark.parametrize("text", [
        "你是一个有潜力的人，未来会越来越好。",
        "注意沟通，保持平衡，相信自己。",
        "顺势而为，静待花开。",
    ])
    def test_hollow_verdicts_still_flagged(self, text):
        kinds = {f["kind"] for f in check_segment("verdict", text, {})}
        assert "quality:hollow_verdict" in kinds

    def test_empty_verdict_is_not_judged(self):
        """空段不参与本判据（空是"没生成"，不是"空洞"）。"""
        assert check_segment("verdict", "   ", {}) == []

    def test_reason_is_still_explained_to_the_model(self):
        findings = check_segment("verdict", "顺势而为，静待花开。", {})
        assert "盘面专名" in findings[0]["reason"]
