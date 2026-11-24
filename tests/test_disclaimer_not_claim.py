"""实体校验的"声明 ≠ 主张"：本盘没有的东西被**列出来说明**，不算用了它。

真实故障（紫微实跑）：提示词第 6 行自己列着
「杂曜（天刑、天姚、红鸾、天喜、三台…）本盘未复现，一律不许提」，
模型于是回一句「本盘未复现杂曜（天刑、天姚…）」——
校验器把每个星名都判成"编造星曜"，整篇被降级。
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

DISCLAIMER = (
    "（本盘未复现杂曜与亮度：天刑、天姚、红鸾、天喜、三台、八座、龙池、凤阁、"
    "恩光、天贵等一律不谈。）"
)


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

    def test_using_one_as_evidence_is_still_a_violation(self, ziwei_chart):
        found = check_entities("命宫有天刑，说明你性子烈。", ziwei_chart, "ziwei")
        assert [f["value"] for f in found] == ["天刑"]

    def test_disclaimer_does_not_cover_a_later_assertion(self, ziwei_chart):
        text = DISCLAIMER + "\n不过天刑入命仍是硬证据。"
        found = check_entities(text, ziwei_chart, "ziwei")
        assert "天刑" in [f["value"] for f in found]


class TestBaziSide:
    def test_disclaimed_nayin_is_not_a_violation(self, bazi_chart):
        found = check_entities("本盘只用四柱纳音，山下火、大林木等未出现。", bazi_chart, "bazi")
        assert found == [], f"声明被当成主张：{[f['value'] for f in found]}"
