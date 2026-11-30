"""跨次一致性度量：什么算矛盾、什么只是详略不同。

这个模块存在的理由：**"同一张盘两次说法不一样"是用户能当场发现、并会立刻摧毁信任
的错误**，而且它不需要主观评分就能自动测（用户 2026-11-26 第七点）。

最容易写错的地方是列表值。闸门对列表用子集判定（`verify._value_matches`：
`wanted <= items`），所以
    「夫妻宫辅星=火星」 与 「夫妻宫辅星=禄存,天马,火星」
**不是矛盾**，是详略不同。第一版把这种情况判成"冲突"，用它去监控会天天报警。
"""

from __future__ import annotations

from engine.reading.consistency import anchor_claims, conflicts, partial, report


class TestOnlyValuesCount:
    def test_collects_claims_with_values(self):
        claims = anchor_claims("身弱[八字.日主.强弱=身弱]，命宫在戌[紫微.命宫.地支=戌]。")
        assert claims == {"日主.强弱": {"身弱"}, "命宫.地支": {"戌"}}

    def test_anchor_without_value_is_not_a_claim(self):
        """只指路不给值的锚点没有断言可比。"""
        assert anchor_claims("看[八字.日主.强弱]这条。") == {}


class TestThreeVerdicts:
    def test_same_value_is_consistent(self):
        runs = ["身弱[八字.日主.强弱=身弱]", "日主偏弱[八字.日主.强弱=身弱]"]
        assert conflicts(runs) == {}
        assert report(runs)["verdict"] == "consistent"

    def test_word_order_is_not_information(self):
        runs = ["喜用[八字.喜用.喜=水,木]", "喜用[八字.喜用.喜=木,水]"]
        assert conflicts(runs) == {}

    def test_subset_is_detail_not_contradiction(self):
        runs = ["夫妻宫辅星[紫微.宫.夫妻.辅星=火星]",
                "夫妻宫辅星[紫微.宫.夫妻.辅星=禄存,天马,火星]"]
        assert conflicts(runs) == {}
        assert partial(runs) == {"宫.夫妻.辅星": ["火星", "禄存,天马,火星"]}
        assert report(runs)["verdict"] == "consistent"

    def test_disjoint_values_are_a_real_conflict(self):
        runs = ["日主[八字.日主.强弱=身弱]", "日主[八字.日主.强弱=身强]"]
        assert conflicts(runs) == {"日主.强弱": ["身弱", "身强"]}
        assert report(runs)["verdict"] == "conflict"


class TestReportShape:
    def test_counts_add_up(self):
        runs = ["[八字.日主.强弱=身弱]", "[八字.日主.强弱=身强]",
                "[八字.喜用.喜=水]", "[八字.喜用.喜=水,木]"]
        summary = report(runs)
        assert summary["anchor_keys"] == 2
        assert summary["conflict_keys"] == 1
        assert summary["partial_keys"] == 1
        assert summary["consistent_keys"] == 0

    def test_no_anchors_is_reported_honestly(self):
        """一次跑不出冲突时，0/0 不说明任何事。"""
        summary = report(["整体平稳。"])
        assert summary["verdict"] == "no_anchors"
        assert summary["anchor_keys"] == 0
