"""三盘一瞥（`engine/orchestrator/glance.py`）的字段契约。

界面上「三盘对照卡」与「时间条」的全部数字都来自这里。所以这里钉的不是"算法"，
而是**取字段的口径**：卡片上的「命宫戌」必须与紫微盘 `core.soul_branch` 一致，
「大运乙酉」必须与 `dayun.current` 一致。一旦引擎改了字段名而这里没跟上，
卡片会静默少一行——所以每条都要有断言，不能只断言"没抛异常"。
"""

from __future__ import annotations

import pytest

from engine.orchestrator.glance import facts
from engine.orchestrator.replay import RealEngines
from engine.orchestrator.slots import Slots
from engine.ziwei.liunian import attach_liunian


@pytest.fixture()
def slots():
    return Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
                 gender="male", birthplace="北京")


@pytest.fixture()
def engines():
    """用生产适配器取盘：与 `/api/chart` 同一条路径，避免测试里的盘和线上不是一回事。"""
    return RealEngines()


@pytest.fixture()
def bazi(engines, slots):
    return engines.build("bazi", slots)


@pytest.fixture()
def ziwei(engines, slots):
    return attach_liunian(engines.build("ziwei", slots))


def as_map(items: list[dict]) -> dict[str, str]:
    return {item["k"]: item["v"] for item in items}


class TestBaziFacts:
    def test_reads_the_same_values_as_the_chart(self, bazi):
        got = as_map(facts("bazi", bazi))
        assert got["日主"] == "乙木"
        assert got["强弱"].startswith(bazi["day_master_strength"]["verdict"])
        assert got["格局"] == bazi["pattern"]["selected"]
        assert got["喜用"].startswith(" ".join(bazi["yongshen"]["favorable"]))

    def test_current_dayun_matches_the_engine(self, bazi):
        current = bazi["dayun"]["current"]
        assert as_map(facts("bazi", bazi))["大运"] == (
            f"{current['ganzhi']} · {current['start_year']}–{current['end_year']}")

    def test_no_fabricated_rows_when_fields_are_absent(self):
        """取不到就少一行，不写占位符——卡片上的一排「—」比少一行更让人疑惑。"""
        assert facts("bazi", {}) == []


class TestZiweiFacts:
    def test_soul_palace_stars_come_from_the_palaces(self, ziwei):
        core = ziwei["core"]
        soul = next(p for p in ziwei["palaces"] if p["branch"] == core["soul_branch"])
        names = [star["name"] for star in soul["major_stars"] if star.get("name")]
        got = as_map(facts("ziwei", ziwei))
        assert got["命宫"].startswith(core["soul_branch"])
        for name in names:
            assert name in got["命宫"]
        assert got["五行局"] == core["five_elements"]

    def test_liunian_and_daxian_are_present_once_attached(self, ziwei):
        got = as_map(facts("ziwei", ziwei))
        assert ziwei["liunian"]["target"]["year_ganzhi"] in got["流年"]
        assert got["大限"].startswith(ziwei["liunian"]["age"]["daxian"]["palace_name"][:0]
                                      or f"{ziwei['liunian']['age']['daxian']['heavenly_stem']}"
                                         f"{ziwei['liunian']['age']['daxian']['branch']}")

    def test_before_attach_there_is_no_liunian_row(self, ziwei):
        """流年行只在补过 liunian 之后才有——卡片不能凭空显示一个前一年。"""
        stripped = {k: v for k, v in ziwei.items() if k != "liunian"}
        assert "流年" not in as_map(facts("ziwei", stripped))


class TestAstroFacts:
    def test_angles_and_planets_match_the_chart(self, engines, slots):
        chart = engines.build("astro", slots)
        got = as_map(facts("astro", chart))
        assert got["上升"].startswith(chart["angles"]["上升"]["sign"])
        sun = next(p for p in chart["planets"] if p["name"] == "太阳")
        assert got["太阳"].startswith(sun["sign"])
        assert f"{sun['house']} 宫" in got["太阳"]

    def test_tightest_aspect_is_the_smallest_orb(self, engines, slots):
        chart = engines.build("astro", slots)
        tight = min(chart["aspects"], key=lambda a: abs(a["orb"]))
        got = as_map(facts("astro", chart))
        assert f"{tight['a']} {tight['type']} {tight['b']}" in got["最紧相位"]


class TestCardPayload:
    """卡片 payload 是前端画「三盘一瞥」的唯一数据源，所以要连形状一起钉住。"""

    def test_bazi_payload_carries_pillars_and_elements(self, engines, slots):
        from engine.orchestrator.oneshot import _card_payload

        chart = engines.build("bazi", slots)
        payload = _card_payload("bazi", chart) or {}
        assert [p["label"] for p in payload["pillars"]] == ["年柱", "月柱", "日柱", "时柱"]
        assert payload["pillars"][2]["gan"] == chart["pillars"]["day"]["gan"]
        assert payload["elements"] == chart["wuxing_balance"]["percent"]
        assert payload["facts"]

    def test_ziwei_payload_carries_sihua(self, ziwei):
        from engine.orchestrator.oneshot import _card_payload

        payload = _card_payload("ziwei", ziwei) or {}
        assert {item["kind"] for item in payload["sihua"]} == {"禄", "权", "科", "忌"}
        assert all(item["star"] for item in payload["sihua"])

    def test_astro_payload_carries_element_balance(self, engines, slots):
        from engine.orchestrator.oneshot import _card_payload

        chart = engines.build("astro", slots)
        payload = _card_payload("astro", chart) or {}
        assert payload["elements"] == chart["balance"]["elements"]

    def test_tarot_payload_is_unchanged(self):
        """塔罗没有一瞥：不可以给它塞一个空的 facts 让卡片画出空列。"""
        from engine.orchestrator.oneshot import _card_payload

        payload = _card_payload("tarot", {"draw": {"spread": "three"}})
        assert payload is None


class TestUnknownKinds:
    def test_tarot_and_zodiac_have_no_glance(self):
        assert facts("tarot", {"draw": {}}) == []
        assert facts("zodiac", {"sign": "金牛"}) == []
