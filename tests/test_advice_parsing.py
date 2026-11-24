"""建议节的解析必须跟真实写法对齐。

真模型写的是**一条建议三行**（标题 / 时间窗 / 动作 / 可观察结果），
逐行校验会把它拆成三条残缺建议，然后整份报告被判死。
这不是"模型不合格"，是解析器只认一种写法。
"""

from __future__ import annotations

from engine.reading.barnum import scan_advice

MULTILINE = """# 八字解读

## 6. 建议

1. 给表达冲动加一道缓冲
时间窗：本周三 21:00 前。
动作：把最近一次没说出口的反驳写成三行。
可观察结果：三天后回看第三行是否写成了可执行动作。

2. 把补水固定成可计数的动作
时间窗：本月第 2 周内，连续 5 天。
动作：每天记录饮水量。
可观察结果：5 天后统计做满的天数。

---

> 以上是传统命理的解读框架。
"""

ONE_LINE_OK = """# 八字解读

## 6. 建议

1. [本周内] 每天记录十分钟心情 [自检：数得出至少三天有记录]

"""

BOLD_WRAPPED = """# 八字解读

## 6. 建议

**1. 本周内每天写十分钟**
**动作：写三行日记。**
**可观察结果：记录满五天。**
"""


class TestAdviceParsing:
    def test_multiline_advice_passes(self):
        assert scan_advice(MULTILINE) == []

    def test_one_line_advice_still_passes(self):
        assert scan_advice(ONE_LINE_OK) == []

    def test_bold_wrapped_advice_is_one_item(self):
        findings = scan_advice(BOLD_WRAPPED)
        assert findings == [], f"加粗写法被拆碎了：{[f.text for f in findings]}"

    def test_missing_time_window_is_reported_once_per_item(self):
        text = """# 八字解读

## 6. 建议

1. 保持心态平和
动作：多休息。
可观察结果：感觉更好。
"""
        findings = scan_advice(text)
        assert len(findings) == 1, f"一条建议只该报一次：{[f.text for f in findings]}"
        assert "时间窗" in findings[0].reason

    def test_two_bad_items_report_twice(self):
        text = """# 八字解读

## 6. 建议

1. 保持心态平和
2. 多与人沟通
"""
        findings = scan_advice(text)
        assert len(findings) == 2
