"""建议三要素：时间窗 + 动作 + 可验证结果。

第三要素以前只认字面 `（自检：…）`。真跑测（docs/28 §4.6）里模型写：

    1. [2026-11-27 至 2026-12-11] 每天睡前用 3 分钟记下当天"答应别人的事"和
       "自己原计划的事"各几件，两周后看比例是否超过 1:1。

内容三要素齐全，只因少一个括号就被判不合格 → 建议段 warn → 整页 `degraded: true`。
2026-11-26 用户定：**放宽解析器**（而不是把括号变成硬格式）。

放宽的边界写在这组测试里：可核对的那半句必须同时有「观察动作」和「能核对的标尺」。
只有动作（"看看有没有变化"）、只有标尺（"两周内早点睡"）都仍然不算建议。
"""

from __future__ import annotations

import pytest

from engine.orchestrator.segment_check import check_segment, parse_suggestions

LIVE_SENTENCE = (
    '1. [2026-11-27 至 2026-12-11] 每天睡前用 3 分钟记下当天"答应别人的事"和'
    '"自己原计划的事"各几件，两周后看比例是否超过 1:1。'
)


class TestBothFormsAreAccepted:
    def test_explicit_marker_still_wins(self):
        items = parse_suggestions("- [本周内] 记三天账（自检：三类支出各几笔）。")
        assert len(items) == 1
        assert items[0]["source"] == "marker"
        assert items[0]["verify"] == "三类支出各几笔"

    def test_prose_verification_is_accepted(self):
        """真跑测里被误判成不合格的那一句，现在必须收。"""
        items = parse_suggestions(LIVE_SENTENCE)
        assert len(items) == 1
        assert items[0]["source"] == "prose"
        assert "比例" in items[0]["verify"]
        assert items[0]["when"].startswith("2026-11-27")

    def test_prose_form_keeps_do_and_when(self):
        items = parse_suggestions(
            "- [11 月底] 把三笔固定支出写进同一张表，月底回看是否有一笔超出预估。")
        assert len(items) == 1
        assert items[0]["when"] == "11 月底"
        assert "固定支出" in items[0]["do"]
        assert "超出预估" in items[0]["verify"]


class TestVagueAdviceStillRejected:
    @pytest.mark.parametrize("line", [
        "- [本周内] 注意观察自己的状态，多看看有没有变化。",      # 只有动作，没有标尺
        "- [两周内] 早点睡，别熬夜。",                          # 只有标尺，没有动作
        "- 注意沟通，保持平衡。",                                # 没有时间窗
        "- [本周内] 相信自己，你会越来越好。",                    # 没有可核对的东西
        "- [本周内] 记录一下。",                                 # 动作太笼统
    ])
    def test_rejected(self, line):
        assert parse_suggestions(line) == []

    def test_empty_marker_is_not_enough(self):
        """写了 `（自检：）` 却是空的，不能算三要素齐全。"""
        assert parse_suggestions("- [本周内] 记三天账（自检：）。") == []


class TestAdviceWhyLine:
    """建议条目下面那行「依据：…」：可选、要短、且不能张冠李戴。

    它只影响卡片上多一行解释，不参与三要素判定——所以缺了不算不合格，
    写长了也不判死（有单独的长度提示在深度版里）。这里钉的是**归属**：
    这一行必须紧跟在它对应的那条建议后面，不能把上一条的解释安到下一条头上。
    """

    TEXT = ("1. [2026-12-01 至 12-07] 把待办列成清单，只圈出 3 件必须本月完成"
            "（自检：被划掉的多于留下的）\n"
            "   依据：伤官配身弱，先减事再加人\n"
            "2. [12 月 7 日–12 月 20 日] 每天睡前记一行最耗神的事"
            "（自检：7 条里有没有 3 条同类型）\n")

    def test_why_is_attached_to_its_own_item(self):
        items = parse_suggestions(self.TEXT)
        assert len(items) == 2
        assert items[0]["why"] == "伤官配身弱，先减事再加人"
        assert items[1]["why"] == ""

    def test_why_line_is_not_parsed_as_another_item(self):
        """「依据：」既不能变成第二条建议，也不能让第一条建议被拆成两条。"""
        assert len(parse_suggestions(self.TEXT)) == 2

    def test_missing_why_keeps_the_item(self):
        items = parse_suggestions("- [本周内] 每天记一笔账（自检：7 天里记满 5 天）")
        assert len(items) == 1 and items[0]["why"] == ""

    def test_long_why_is_truncated_by_the_parser(self):
        """超过 40 字的"依据"不是指针而是小作文，宁可不认。"""
        text = ("1. [本周内] 每天记一笔账（自检：7 天里记满 5 天）\n"
                "   依据：" + "这句话一直在解释为什么" * 6)
        assert parse_suggestions(text)[0]["why"] == ""


class TestSegmentVerdict:
    def test_live_sentence_passes_segment_check(self):
        assert check_segment("advice", LIVE_SENTENCE, {}) == []

    def test_hollow_advice_is_still_flagged(self):
        kinds = {f["kind"] for f in check_segment("advice", "- 注意沟通，保持平衡。", {})}
        assert "quality:vague_advice" in kinds


class TestReportKeepsProseItems:
    """解析出来的条目要能进报告，且报告只挑 when/do/verify 三件。"""

    def test_advice_items_accepts_prose_source(self):
        from api.report import _advice_items

        rows = _advice_items(parse_suggestions(LIVE_SENTENCE))
        assert len(rows) == 1
        assert rows[0]["when"].startswith("2026-11-27")
        assert rows[0]["verify"]
        # `index` 是反馈要回写的原始序号（docs/32），别把它当多余字段删掉
        assert set(rows[0]) == {"index", "when", "do", "verify"}
        assert rows[0]["index"] == 0
