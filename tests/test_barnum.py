"""S8 巴纳姆空话判定：校准集（召回/误杀）+ 回归 + 流水线接入。

校准集的用途是**量化**，不是装饰：词表检测从来没有测过准确率，
所以先固定 20 条真空话 + 20 条合格句，算出召回与误杀，再决定能不能当闸门用。
"""

from __future__ import annotations

import pytest

from engine.reading.barnum import (
    Finding,
    scan_advice,
    scan_barnum,
    scan_overview,
    scan_quality,
    split_sentences,
    summarize,
)

from fakes import FakeProvider

# ---- 真空话：换一个人的盘也照样成立 --------------------------------------
BARNUM = [
    "你外表坚强，内心其实很柔软。",
    "你是一个很有潜力的人，只是有时不够自信。",
    "你对美与和谐有很强的感受力，也需要注意他人的评价。",
    "你渴望被理解，同时重视独立空间。",
    "你天生具备一种韧劲，能在变化中成长。",
    "你近期能量偏低，磁场有点乱，需要调整。",
    "顺其自然，相信直觉，机会自然会出现。",
    "你有贵人运，也重视缘分。",
    "你内心世界丰富，外表却比较平静。",
    "这份报告显示你是一个矛盾又善良的人。",
    "你很有韧性，抗压能力强[八字.日主.强弱=身弱]。",
    "你的沟通风格偏直接[紫微.宫.夫妻.主星=太阳,巨门]。",
    "你适合做需要创意的工作[星盘.行星.金星.星座=白羊]。",
    "近期运势平稳，注意保持节奏。",
    "你在人际中容易感到消耗，需要多注意边界并保持距离。",
    "你的天赋在于整合资源，贵人常在关键时刻出现。",
    "你有很强的共情能力，也很敏感。",
    "你的性格兼具理性与感性，有时会显得固执。",
    "你追求稳定，也渴望突破。",
    "你的运势在上升，保持耐心就会有机会。",
]

# ---- 合格句：有锚点且锚点值被真正用到，或含具体数据 ----------------------
GOOD = [
    "日主乙木身弱[八字.日主.强弱=身弱]，月令巳中丙火为伤官，输出端活跃而承载偏紧。",
    "命宫在戌，主星天机与天梁[紫微.命宫.地支=戌][紫微.宫.命宫.主星=天机,天梁]，思路偏向先推演再动手。",
    "上升天秤[星盘.上升.星座=天秤]，太阳金牛落第 9 宫[星盘.行星.太阳.星座=金牛][星盘.行星.太阳.宫位=9]。",
    "土五颗[占星.平衡.元素.土=5]、水四颗[占星.平衡.元素.水=4]。",
    "第 4 宫宫头在摩羯[占星.宫.4.宫头星座=摩羯]，宫内聚集土星、天王星、海王星。",
    "月亮双鱼[占星.行星.月亮.星座=双鱼]在第 6 宫[占星.行星.月亮.宫位=6]，情绪需要在日常秩序里安放。",
    "紫微在亥，天府在巳。",
    "本盘未复现：杂曜、亮度、流月流日盘。",
    "建议本周三 20:00 前，把请求缩到不超过 20 字发给对方，然后记录对方是否在 48 小时内答复。",
    "流年丙午、虚岁 37 行田宅大限[紫微.流年.干支=丙午][紫微.流年.虚岁=37][紫微.流年.大限.宫位=田宅]。",
    "太阳与月亮成六分相，容许度 0.99 度，处于出相位。",
    "土星在摩羯为庙[占星.行星.土星.尊贵=庙]，结构需求清晰。",
    "月亮对分上升，容许度约 1.3 度。",
    "第 10 宫宫头在巨蟹[星盘.宫.10.宫头星座=巨蟹]，宫主星为月亮[星盘.宫.10.宫主星=月亮]。",
    "喜用为水、木[八字.喜用.喜=水,木]，忌金、土。",
    "大运顺行[八字.大运.方向=顺行]，起运 1995-12-10。",
    "命主禄存、身主火星。",
    "第 7 宫宫头白羊[星盘.宫.7.宫头星座=白羊]，金星在白羊为落[占星.行星.金星.尊贵=落]。",
    "五行局为土五局，命宫在丙戌。",
    "本段为规则推演，无原文引用。",
]


class TestCalibration:
    def test_recall_on_real_barnum(self):
        flagged = [s for s in BARNUM if scan_barnum(s)]
        recall = len(flagged) / len(BARNUM)
        missed = [s for s in BARNUM if not scan_barnum(s)]
        assert recall == 1.0, f"漏判 {len(missed)} 条：{missed}"

    def test_no_false_positive_on_good(self):
        flagged = [(s, scan_barnum(s)) for s in GOOD if scan_barnum(s)]
        assert not flagged, f"误杀 {len(flagged)} 条：{flagged}"

    def test_calibration_numbers_documented(self):
        """校准结果写死在测试里，改了词表就必须重新面对这两个数。"""
        assert len(BARNUM) == 20 and len(GOOD) == 20


class TestAnchorEcho:
    def test_value_must_be_used_in_text(self):
        findings = scan_barnum("你很有韧性，抗压能力强[八字.日主.强弱=身弱]。")
        assert any(f.kind == "anchor_not_used" for f in findings)

    def test_value_echoed_passes(self):
        assert scan_barnum("日主身弱[八字.日主.强弱=身弱]，承载偏紧。") == []

    def test_chinese_numerals_count_as_echo(self):
        assert scan_barnum("土五颗[占星.平衡.元素.土=5]。") == []

    def test_decimal_value_fuzzy_echo(self):
        assert scan_barnum("太阳约 28.99 度[星盘.行星.太阳.度数=28.9925]。") == []

    def test_anchor_only_line_not_judged(self):
        assert scan_barnum("[星盘.上升.星座=天秤]") == []

    def test_list_value_echo(self):
        assert scan_barnum("命宫主星为天机与天梁[紫微.宫.命宫.主星=天机,天梁]。") == []


class TestRealFindingsFromLiveRun:
    """这 4 条是从真实模型输出里抓出来的形态，锁成回归用例。"""

    def test_decorative_anchor_on_house_focus(self):
        bad = "第 4 宫聚集土星、天王星、海王星[占星.宫.4.宫头星座=摩羯]，是议题最重的一宫。"
        assert scan_barnum(bad)

    def test_decorative_anchor_on_retrograde(self):
        bad = "土星、天王星、海王星、冥王星均逆行[占星.行星.土星.宫位=4]。"
        assert scan_barnum(bad)

    def test_explicit_anchor_beats_decoration(self):
        good = "第 4 宫宫头在摩羯[占星.宫.4.宫头星座=摩羯]，宫内聚集土星。"
        assert scan_barnum(good) == []

    def test_fusion_row_with_wrong_alias_is_not_barnum_but_anchor_error(self):
        """别名写错是锚点问题，不是空话问题——两类错误要分开报，不能混。"""
        text = "八字需帮扶[八字.喜用=水,木]。"
        assert all(f.kind != "anchor_not_used" for f in scan_barnum(text))


class TestAdviceAndOverview:
    def test_advice_without_observable_rejected(self):
        text = "## 4. 统一行动建议\n1. 本周内把简历改成三个方向。\n"
        assert any(f.kind == "vague_advice" for f in scan_advice(text))

    def test_advice_without_time_window_rejected(self):
        text = "## 4. 统一行动建议\n1. 记录沟通反应并统计回应次数。\n"
        assert any(f.kind == "vague_advice" for f in scan_advice(text))

    def test_complete_advice_passes(self):
        text = ("## 4. 统一行动建议\n"
                "1. 本周三 20:00 前，发出那条不超过 20 字的请求，然后记录对方是否在 48 小时内回复。\n")
        assert scan_advice(text) == []

    def test_overview_counts_prose_not_anchors(self):
        text = ("## 0. 总览\n上升天秤[星盘.上升.星座=天秤]，太阳金牛第 9 宫"
                "[星盘.行星.太阳.星座=金牛][星盘.行星.太阳.宫位=9]。\n")
        assert scan_overview(text, 100) == []

    def test_overview_too_long(self):
        text = "## 0. 总览\n" + "事实" * 80 + "\n"
        assert any(f.kind == "overview_too_long" for f in scan_overview(text, 100))


class TestSentenceSplit:
    def test_skips_headings_and_rules(self):
        text = "# 标题\n---\n> 提示\n正文一句八个字以上。\n"
        assert split_sentences(text) == ["正文一句八个字以上。"]

    def test_keeps_table_rows(self):
        text = "| 性格底色 | 身弱[八字.日主.强弱=身弱] |\n"
        assert len(split_sentences(text)) == 1


class TestPipelineGate:
    def test_barnum_report_is_rewritten_then_accepted(self, bazi_chart, clean_report):
        dirty = clean_report.replace(
            "## 0. 总览",
            "## 0. 总览\n你外表坚强内心柔软，很有潜力，也重视缘分。\n", 1)
        from engine.reading.pipeline import build_reading

        outcome = build_reading("bazi", bazi_chart, FakeProvider([dirty, clean_report]))
        assert outcome.degraded is False
        assert outcome.rewrites == 1
        assert "内心柔软" not in outcome.text

    def test_persistent_barnum_degrades(self, bazi_chart, clean_report):
        dirty = clean_report.replace(
            "## 0. 总览",
            "## 0. 总览\n你外表坚强内心柔软，很有潜力，也重视缘分。\n", 1)
        from engine.reading.pipeline import build_reading

        outcome = build_reading("bazi", bazi_chart, FakeProvider([dirty, dirty]))
        assert outcome.degraded is True
        assert outcome.facts.get("quality")
        assert "内心柔软" not in outcome.text

    def test_clean_report_has_no_quality_findings(self, clean_report, bazi_chart):
        assert scan_quality(clean_report, kind="bazi", overview_limit=100) == []

    def test_summarize_shape(self):
        s = summarize("你外表坚强内心柔软，很有潜力。")
        assert s["findings"] >= 1
        assert set(s["by_kind"]) == {"anchor_not_used", "generic_claim", "vague_advice"}
