# -*- coding: utf-8 -*-
"""卦的锚点必须真的被核对（P5-18）。

这三条测试守的是同一个洞的三层，任何一层塌掉，"卦的引用"就又能编了：

1. `anchor_view`：卦的锚点路径以 `gua` 为根，所以**必须**包一层再核对。
   拿 record 本体去核对，连正确锚点都会被判 `path_not_found`——
   这也解释了为什么"把卦接进校验"不能只加一个前缀映射。
2. 卡片路径（`cards.check_card`）：此前前缀表漏了「卦」，卦卡片的每条锚点都
   静默跳过。卡片偏偏要求"必须有锚点"，等于**强制写、从不核对**。
3. 段级路径（`segment_check._anchors_of`）：`ANCHOR_RE` 认得「卦」，
   但路由表不认，于是匹配到就丢。现在前缀清单从 `verify.KIND_BY_PREFIX` 派生。

第 4 条是防回归的结构测试：两个模块都不许再自己抄一份前缀表。
"""
from __future__ import annotations

import pytest

from engine.gua import record
from engine.orchestrator import cards, segment_check
from engine.orchestrator.cards import Card
from engine.reading import verify


@pytest.fixture(scope="module")
def gua() -> dict:
    """一份真起卦记录（时间卦，可复现）。"""
    return record.build(record.GuaRequest(
        method="时间卦", when="2026-11-30 15:22", place="北京")).to_dict()


def _anchor(gua: dict, value: str | None = None) -> str:
    return f"[卦.本卦={value or gua['anchors']['本卦']}]"


class TestAnchorView:
    def test_correct_anchor_passes_only_when_wrapped(self, gua):
        """正确锚点：包一层 → 0 问题；给本体 → 会被判 `path_not_found`。"""
        assert verify.check_anchors(_anchor(gua), verify.anchor_view("gua", gua)) == []

        unwrapped = verify.check_anchors(_anchor(gua), gua)
        assert unwrapped, "拿 record 本体核对居然通过了：说明路径口径变了，本测试的前提要重写"
        assert unwrapped[0]["reason"] == "path_not_found"

    def test_wrong_value_is_reported(self, gua):
        findings = verify.check_anchors("[卦.本卦=火水未济]",
                                        verify.anchor_view("gua", gua))
        assert [f["reason"] for f in findings] == ["value_mismatch"]
        assert gua["anchors"]["本卦"] in findings[0]["detail"]

    def test_anchor_view_is_identity_for_other_boards(self):
        """只有卦需要包：别的板块的盘顶层就是自己的字段，包了反而全错。"""
        chart = {"pillars": {}, "day_master": "甲"}
        assert verify.anchor_view("bazi", chart) is chart


class TestCardsPath:
    def test_a_wrong_gua_anchor_is_caught(self, gua):
        """回归：前缀表漏「卦」时，这条断言是空的（finding 数为 0）。"""
        card = Card(title="表达方式", observe="观察", scenes=["场景一", "场景二"],
                    tension="张力", attempt="尝试", reflect="反思",
                    anchors=["[卦.本卦=火水未济]"])
        findings = cards.check_card(card, {"gua": gua})
        anchor_findings = [f for f in findings
                           if str(f.get("kind", "")).startswith("anchor")]
        assert anchor_findings, f"错误的卦锚点没有被核对：{[f['kind'] for f in findings]}"
        # 形状与段级校验一致：`kind="anchor"`，具体原因在 `code` 里。
        # 一开始我把断言写成 `code in kind`，那是把"机器可判的原因"和"分组"混成一个字段。
        assert anchor_findings[0]["code"] == "value_mismatch"
        # 值错要进 `blocked`（界面标待核），字段名错才只算质量问题——
        # 这条口径与 segment_check.py 的注释一致，不是这张卡特殊。
        assert anchor_findings[0]["severity"] == "fatal"

    def test_a_correct_gua_anchor_produces_no_anchor_finding(self, gua):
        card = Card(title="表达方式", observe="观察", scenes=["场景一", "场景二"],
                    tension="张力", attempt="尝试", reflect="反思",
                    anchors=[_anchor(gua)])
        findings = cards.check_card(card, {"gua": gua})
        assert [f for f in findings if str(f.get("kind", "")).startswith("anchor")] == []


class TestSegmentPath:
    def test_segment_anchors_route_to_the_gua_chart(self, gua):
        assert segment_check.PREFIX_TO_KIND["卦"] == "gua"
        errors = segment_check._anchors_of("[卦.本卦=火水未济]", {"gua": gua})
        assert [e["reason"] for e in errors] == ["value_mismatch"]

    def test_correct_segment_anchor_is_clean(self, gua):
        assert segment_check._anchors_of(_anchor(gua), {"gua": gua}) == []

    def test_segment_entities_do_not_crash_on_gua(self, gua):
        """卦没有干支/十神词表，实体核对必须安静返回，而不是抛异常被 `except` 吞掉。"""
        assert segment_check._entities_of("本卦为山地剥，用生体。", {"gua": gua}) == []


class TestSingleSource:
    def test_both_modules_use_the_verify_map(self):
        """前缀→模块名只许有一份真源：各抄一份正是「卦」被漏掉的原因。"""
        assert segment_check.PREFIX_TO_KIND is verify.KIND_BY_PREFIX
        assert "卦" in segment_check.ANCHOR_PREFIX_RE.pattern
        for prefix in verify.KIND_BY_PREFIX:
            assert prefix in segment_check.ANCHOR_PREFIX_RE.pattern, prefix

    def test_every_gua_anchor_key_is_known_to_verify(self, gua):
        """记录里给出的每一个锚点键，都必须在 `GUA_ALIASES` 里有路径。"""
        missing = [name for name in gua["anchors"] if name not in verify.GUA_ALIASES]
        assert not missing, f"这些锚点键没有可核对的路径：{missing}"
