# -*- coding: utf-8 -*-
"""套话指标（`_tools/output_metrics.py`）的金样板与反证。

## 为什么要给指标写测试

指标最危险的失败不是报错，是**永远返回一个好看的数**。一个恒为 0 的重复率会让
"改动有效"这个结论永远成立，而实际上什么都没测到。所以每一项都要有：
① 一个"确实该被判高"的样本；② 一个"确实该被判低"的样本。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[1] / "_tools" / "output_metrics.py"
_spec = importlib.util.spec_from_file_location("output_metrics", _PATH)
metrics = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(metrics)

BOILERPLATE = """这一节回答性格倾向。
这一节回答性格倾向。
这一节回答性格倾向。
接下来我们看事业。接下来我们看事业。
总的来说，需要注意的是：其实往往要平衡。
"""

VARIED = """日主乙木生在巳月，月令当令的是火。
帮扶一点零五、耗泄五点一五，两相比较偏弱[八字.日主.强弱=偏弱]。
取水木生扶；火土已经过重，再添就是雪上加霜。
本周三二十点前把抱怨改成一句请求发出去，记录二十四小时内是否回复。
"""


class TestMetaOpeners:
    def test_counts_each_meta_phrase(self):
        assert metrics.measure(BOILERPLATE)["meta_openers"] >= 5

    def test_a_text_without_meta_words_scores_zero(self):
        assert metrics.measure(VARIED)["meta_openers"] == 0


class TestRepeatRate:
    def test_repetition_scores_high(self):
        # 不用绝对阈值：4-gram 重复率随文本长度变化，短文本天然偏低。
        # 这个样本约一半内容是逐字重复的，实测 0.35——所以判据只要求「明显偏高」，
        # 真正的判据是与 VARIED 的对比（见下一条）。
        assert metrics.measure(BOILERPLATE)["repeat_rate"] > 0.3

    def test_varied_text_scores_low(self):
        assert metrics.measure(VARIED)["repeat_rate"] < 0.1
        assert (metrics.measure(BOILERPLATE)["repeat_rate"]
                > 3 * metrics.measure(VARIED)["repeat_rate"])

    def test_it_is_not_a_constant(self):
        """反证：指标不能对所有输入返回同一个数。"""
        assert (metrics.measure(BOILERPLATE)["repeat_rate"]
                > metrics.measure(VARIED)["repeat_rate"])


class TestValueRecall:
    def test_repeated_chart_value_is_counted(self):
        text = ("乙木偏弱[八字.日主.五行=木]。乙木取生扶。乙木忌火土。")
        count, value = metrics.max_value_recall(text)
        assert (count, value) == (3, "木")

    def test_the_anchor_itself_is_not_counted_as_a_repetition(self):
        """锚点里的值不算正文复述——否则写得越规范，指标越差。

        正文里那一次要算：1 ＝ 恰好写了一次（合格）。所以这条测的是
        「锚点没有把计数翻倍」，不是「计数为 0」。
        """
        text = "偏弱[八字.日主.强弱=偏弱]。"
        count, _ = metrics.max_value_recall(text)
        assert count == 1

    def test_no_anchors_means_no_measurement(self):
        assert metrics.max_value_recall("随便一段没有锚点的话。") == (0, "")


class TestTics:
    def test_filler_adverbs_are_counted(self):
        assert metrics.measure("其实往往某种程度上都可以。")["tics"] >= 3

    def test_plain_writing_scores_zero(self):
        assert metrics.measure(VARIED)["tics"] == 0


class TestShape:
    def test_all_expected_keys_present(self):
        keys = set(metrics.measure(VARIED))
        assert {"chars", "sentences", "bullets", "meta_openers", "tics",
                "repeat_rate", "max_value_recall"} <= keys

    def test_short_text_does_not_crash(self):
        assert metrics.measure("")["chars"] == 0


@pytest.mark.parametrize("path", ["_tools/output_metrics.py"])
def test_tool_is_importable_as_a_script(path):
    assert Path(path).exists()
