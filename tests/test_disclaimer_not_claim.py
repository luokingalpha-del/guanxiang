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
