"""实体校验的"声明 ≠ 主张"：本盘没有的东西被**列出来说明**，不算用了它。

真实故障（紫微 v1 实跑）：提示词自己列着「杂曜（天刑、天姚…）本盘未复现，一律不许提」，
模型于是回一句「本盘未复现杂曜（天刑、天姚…）」——校验器把每个星名都判成"编造星曜"。

v2 起 38 杂曜已全部排定（`engine/ziwei/extras.py`），v3 起将前/岁前十二神也排了。
本盘"没有的"只剩中州派独有的 **截空 / 劫杀** 两颗。因此下面的样本改用这两颗——
用天刑（38 杂曜之一）或龙德（岁前十二神之一）来测，现在会变成空转，测不出东西。
"""

from __future__ import annotations

import pytest

from engine.reading.verify import check_entities

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                   "tz_offset_minutes": 480},
}

DISCLAIMER = "（中州派独有的杂曜本盘不排：截空、劫杀两颗一律不谈。）"


@pytest.fixture(scope="module")
def ziwei_chart():
    from engine.ziwei.engine import build_ziwei_chart

    return build_ziwei_chart(dict(PAYLOAD))


@pytest.fixture(scope="module")
def bazi_chart():
    from engine.bazi.engine import build_bazi_chart

    return build_bazi_chart(dict(PAYLOAD))


@pytest.fixture(scope="module")
def astro_chart():
    from engine.astro.engine import build_astro_chart

    return build_astro_chart(dict(PAYLOAD))


class TestZiweiZaYao:
    def test_listing_them_as_out_of_scope_is_not_a_violation(self, ziwei_chart):
        found = check_entities(DISCLAIMER, ziwei_chart, "ziwei")
        assert found == [], f"声明被当成主张：{[f['value'] for f in found]}"

    def test_using_an_uncast_star_as_evidence_is_still_a_violation(self, ziwei_chart):
        found = check_entities("命宫有截空，说明你性子烈。", ziwei_chart, "ziwei")
        assert [f["value"] for f in found] == ["截空"]

    def test_disclaimer_does_not_cover_a_later_assertion(self, ziwei_chart):
        text = DISCLAIMER + "\n不过劫杀入命仍是硬证据。"
        found = check_entities(text, ziwei_chart, "ziwei")
        assert "劫杀" in [f["value"] for f in found]

    def test_a_computed_za_yao_is_no_longer_flagged(self, ziwei_chart):
        """38 杂曜 v2 起在盘上，提到它不再是"编造"。

        位置对不对由锚点负责（`tests/test_ziwei_extras.py` 与
        `tests/test_prompt_anchor_contract.py` 里各有一组），这里只锁
        "实体层不再一刀切拒绝"这一条，否则每份正常紫微报告都会被退回重写。
        """
        found = check_entities("命宫有天刑，说明你性子烈。", ziwei_chart, "ziwei")
        assert [f["value"] for f in found] == []


class TestBaziSide:
    def test_disclaimed_nayin_is_not_a_violation(self, bazi_chart):
        found = check_entities("本盘只用四柱纳音，山下火、大林木等未出现。", bazi_chart, "bazi")
        assert found == [], f"声明被当成主张：{[f['value'] for f in found]}"


class TestRealWorldDisclaimers:
    """真实跑测（docs/27）抓回来的原句，逐条钉住。

    这些句子有一半是**提示词要求模型写的**缺口声明。判成越界的代价不是"多一次重写"：
    `drop_unsupported` 会把整句删掉——实测 6/6 份八字的 §6 神煞整句被删，
    报告里留下"有 2 句用到了本盘没有的数据，已删除"的说明。
    所以这一组必须覆盖模型真实用过的三种写法，而不是我们想象的写法。
    """

    def test_yin_stem_yangren_absence(self, bazi_chart):
        """「阴干羊刃不出」——术语在前、否定在后。"""
        text = "- 神煞共 19 颗，阴干羊刃不出；神煞只作旁证。"
        assert check_entities(text, bazi_chart, "bazi") == []

    def test_parallel_negation_without_repeating_wu(self, bazi_chart):
        """「盘上没有 A、B、C」——并列项前面不再各写一次"无"。"""
        text = ("盘上没有天乙贵人、禄神、羊刃、驿马、华盖[citation:八字.神煞.absent]"
                "——这些一律不谈。")
        assert check_entities(text, bazi_chart, "bazi") == []

    def test_parallel_negation_with_repeated_wu(self, bazi_chart):
        text = "盘上无天乙贵人、无禄神、无羊刃、无驿马[citation:八字.神煞.absent]。"
        assert check_entities(text, bazi_chart, "bazi") == []

    def test_claim_after_a_comma_is_still_a_claim(self, bazi_chart):
        """反例：否定只覆盖它所在的分句，逗号之后的断言照拦。"""
        text = "盘上无天乙贵人，羊刃在月支，主冲劲极大。"
        assert "羊刃" in [f["value"] for f in check_entities(text, bazi_chart, "bazi")]

    def test_ziwei_zhongzhou_absence_uses_bupai(self, ziwei_chart):
        """紫微的真实回话用的是「本盘不排」，旧线索表里只有「未排」。"""
        text = ("- 中州派独有的龙德、截空、劫杀、大耗本盘不排；"
                "将前、岁前十二神只按生年支定，**不是今年的流年神煞**。")
        found = check_entities(text, ziwei_chart, "ziwei")
        assert [f["value"] for f in found] == [], f"声明被当成主张：{[f['value'] for f in found]}"

    def test_astro_absence_prefixed_by_wu(self, astro_chart):
        """占星的三条声明：「无凯龙星与小行星」「无阿拉伯点与宿命点」「无次要相位」。"""
        text = ("- **无凯龙星与小行星**（谷神、智神、灶神、婚神等）：因此不做相关判断。\n"
                "- **无阿拉伯点与宿命点**（福点、精神点等）：因此不做相关判断。\n"
                "- **无次要相位**（半六合 30°、半四分 45°、补十二分 135°）：本盘只算 0/60/90/120/180。")
        found = check_entities(text, astro_chart, "astro")
        assert [f["value"] for f in found] == [], f"声明被当成主张：{[f['value'] for f in found]}"
