"""行运位置层（`engine/astro/transits.py`）测试。

验证策略（不加依赖、不联网，与本命盘测试同一路数）：

1. **位置对得上后端**：绕开本模块的时区解析，用固定 UT 直接问 `backend.positions()`，
   再与 `transits()` 报的黄经比——不是"把我的算法再抄一遍来断言我自己"。
2. **相位能命中也能落空**：把本命太阳放到行运木星的**同度**（必然合相）与**差 30°**
   （必然不成相，30° 离 0/60/90/120/180 最近的也在容许度之外）两个算例都要能验证。
3. **入相/出相可判**：用桩后端给出"确定在收缩/确定在扩大/完全不动"三种位置，
   三态都必须能落到 入相 / 出相 / unknown，不许整列瞎猜。
4. **落宫逐条核对**：拿本命盘 12 个宫头自己扫区间，逐颗行星与模块报的宫位比。
5. **边界不许静默**：极圈出生地要给出结果并声明宫制回退；宫头退化的盘必须报错，
   而不是"每颗星都落第 12 宫"地返回一张假结果。
6. **口径不许被删**：`note` 里「不含事件预测」「不做次限」两条边界是字符串断言，
   删掉就红——它们是这一层的产品边界，不是文案。
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
import json

import pytest

from engine.astro import constants as K
from engine.astro import transits as T
from engine.astro.backend import get_backend
from engine.astro.engine import build_astro_chart
from engine.common import timezone as tzlib
from engine.common.errors import ChartInputError

REPO = Path(__file__).resolve().parents[1]

BEIJING = {"name": "北京", "latitude": 39.9, "longitude": 116.4, "tz_offset_minutes": 480}
HONG_KONG = {"name": "香港", "latitude": 22.3, "longitude": 114.2, "tz_offset_minutes": 480}
TROMSO = {"name": "特罗姆瑟", "latitude": 70.0, "longitude": 19.0, "tz_offset_minutes": 60}

# 一次固定时刻。用固定值而不是 date.today()：测试不能随着日历变红。
WHEN = "2026-03-01 12:00"
WHEN_UTC = datetime(2026, 3, 1, 4, 0)        # 北京时 12:00 − 480 分钟


def _payload(place: dict | None = None) -> dict:
    return {
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male",
        "time_precision": "L0",
        "birthplace": dict(place or BEIJING),
    }


@pytest.fixture(scope="module")
def natal() -> dict:
    return build_astro_chart(_payload())


def _synthetic_natal(sun_lon: float, *, cusps: list[float] | None = None) -> dict:
    """手搭一张本命盘，只填 `transits()` 真正读的字段。

    为什么要手搭：相位与落宫是对**本命盘数据**做的映射，用真盘只能验到"没崩"。
    要验"同度必成合相""差 30° 必不成相""落在哪个宫头区间就报第几宫"，
    必须能控制本命点的黄经。其余行星按固定间隔铺开，避免它们恰好落在待验点附近。
    """
    cusps = list(cusps or [float(30 * i) for i in range(12)])
    planets = []
    for i, name in enumerate(K.PLANETS):
        lon = sun_lon if name == "太阳" else (sun_lon + 23.0 * (i + 1)) % 360.0
        planets.append({"name": name, "lon": round(lon, 6), "house": None})
    nodes = [
        {"name": "北交点", "lon": round((sun_lon + 97.0) % 360.0, 6), "house": None},
        {"name": "南交点", "lon": round((sun_lon + 277.0) % 360.0, 6), "house": None},
    ]
    angles = {
        "上升": {"lon": round(cusps[0], 6)},
        "天顶": {"lon": round(cusps[9], 6)},
        "下降": {"lon": round((cusps[0] + 180.0) % 360.0, 6)},
        "天底": {"lon": round((cusps[9] + 180.0) % 360.0, 6)},
    }
    houses = [{"index": i + 1, "cusp_lon": round(c, 6)} for i, c in enumerate(cusps)]
    return {
        "planets": planets,
        "nodes": nodes,
        "angles": angles,
        "houses": houses,
        "input": {"place": "北京", "latitude": 39.9, "longitude": 116.4,
                  "tz_offset_minutes": 480, "utc": "1990-05-20 06:30"},
        "ruleset": {"house_system": "Placidus", "house_system_fallback": None},
        "warnings": [],
    }


class _StubBackend:
    """桩后端：把黄经钉死，用来验证入相/出相三态与"不重算宫头"。

    `positions` 按儒略日区分"现在"与"一天后"；`houses` 一旦被调用就报错——
    行运落宫必须用本命盘宫头，重算一次就等于换了张盘。
    """

    name = "stub"

    def __init__(self, lon_now: float, lon_later: float) -> None:
        self.lon_now = lon_now
        self.lon_later = lon_later
        self.asked_houses = False

    def julian_day(self, dt_utc: datetime) -> float:
        return 0.0

    def positions(self, jd: float, names: tuple[str, ...]) -> dict[str, dict]:
        lon = self.lon_now if jd == 0.0 else self.lon_later
        speed = 0.0 if self.lon_now == self.lon_later else (self.lon_later - self.lon_now)
        return {n: {"lon": lon % 360.0, "lat": 0.0, "dist": 1.0, "speed": speed} for n in names}

    def houses(self, jd, lat, lon, system):        # pragma: no cover - 被调用即失败
        self.asked_houses = True
        raise AssertionError("行运落宫不重算宫头，必须沿用本命盘的 12 个宫头")

    def ephemeris_in_use(self) -> str:
        return "stub"


# ---------------------------------------------------------------- 确定性

class TestDeterminism:
    def test_two_calls_are_byte_identical(self, natal):
        first = json.dumps(T.transits(natal, WHEN), ensure_ascii=False)
        second = json.dumps(T.transits(natal, WHEN), ensure_ascii=False)
        assert first == second

    def test_input_chart_is_not_mutated(self, natal):
        before = json.dumps(natal, ensure_ascii=False, sort_keys=True)
        T.transits(natal, WHEN)
        assert json.dumps(natal, ensure_ascii=False, sort_keys=True) == before

    def test_date_only_means_local_noon(self, natal):
        as_date = T.transits(natal, date(2026, 3, 1))
        as_text = T.transits(natal, "2026-03-01")
        as_noon = T.transits(natal, "2026-03-01 12:00")
        assert as_date["when"]["date_only"] is True
        assert as_date["when"]["local"] == "2026-03-01 12:00"
        for other in (as_text, as_noon):
            assert other["planets"] == as_date["planets"]


# ---------------------------------------------------------------- 位置：与后端一致

class TestPositionsMatchBackend:
    def test_longitudes_equal_direct_backend_call(self, natal):
        """固定 UT 直接问后端，绕开本模块的时区与解析逻辑。"""
        backend = get_backend()
        jd = backend.julian_day(WHEN_UTC)
        expected = backend.positions(jd, T.SLOW_PLANETS)
        result = T.transits(natal, WHEN)
        assert [p["name"] for p in result["planets"]] == list(T.SLOW_PLANETS)
        for row in result["planets"]:
            assert row["lon"] == pytest.approx(expected[row["name"]]["lon"], abs=1e-6)
            assert row["speed"] == pytest.approx(expected[row["name"]]["speed"], abs=1e-4)

    def test_lie_in_the_slow_planet_set_and_sign_matches_longitude(self, natal):
        result = T.transits(natal, WHEN)
        for row in result["planets"]:
            assert row["name"] in K.PLANETS
            assert row["sign"] == K.SIGNS[int(row["lon"] // 30) % 12]
            assert 0.0 <= row["deg_in_sign"] < 30.0
            assert row["retrograde"] is (row["speed"] < 0)

    def test_utc_conversion_is_declared_and_honest(self, natal):
        when = T.transits(natal, WHEN)["when"]
        assert when["utc"] == "2026-03-01 04:00"
        assert when["tz_offset_minutes"] == 480
        # 北京不在 IANA 映射表里，没有可解析的时区名 → 只能退回本命盘的固定偏移
        assert when["tz_source"] == "natal"


# ---------------------------------------------------------------- 时区：复用既有机制

class TestTimezoneReuse:
    def test_iana_zone_is_resolved_by_the_shared_helper(self, natal):
        hk = build_astro_chart(_payload(HONG_KONG))
        result = T.transits(hk, WHEN)
        expected = tzlib.resolve_offset("Asia/Hong_Kong", datetime(2026, 3, 1, 12, 0))
        assert result["when"]["tz_source"] == "iana"
        assert result["when"]["tz_offset_minutes"] == expected["offset_minutes"]

    def test_explicit_offset_wins(self, natal):
        when = T.transits(natal, WHEN, tz_offset_minutes=540)["when"]
        assert when["tz_source"] == "explicit"
        assert when["utc"] == "2026-03-01 03:00"

    def test_tz_aware_datetime_needs_no_place_lookup(self, natal):
        aware = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
        when = T.transits(natal, aware)["when"]
        assert when["tz_source"] == "embedded"
        assert when["utc"] == "2026-03-01 12:00"

    def test_unparsable_when_is_refused(self, natal):
        with pytest.raises(ChartInputError) as ei:
            T.transits(natal, "下周三")
        assert [p["field"] for p in ei.value.problems] == ["when"]


# ---------------------------------------------------------------- 相位：必然成 / 必然不成

class TestAspects:
    def test_same_degree_must_be_a_conjunction(self, natal):
        """把本命太阳放到行运木星**同度**：必然合相，容许度趋近 0。

        木星黄经取自后端（不取自本模块的输出），这样"必然成相"这个前提
        就不是用本模块自己造的。
        """
        backend = get_backend()
        jd = backend.julian_day(WHEN_UTC)
        jupiter = backend.positions(jd, ("木星",))["木星"]["lon"]

        result = T.transits(_synthetic_natal(jupiter), WHEN)
        hits = [a for a in result["aspects"]
                if a["transit"] == "木星" and a["natal"] == "太阳"]
        assert len(hits) == 1, f"同度必然成合相，实际命中 {hits}"
        assert hits[0]["type"] == "合相"
        assert hits[0]["orb"] == pytest.approx(0.0, abs=1e-6)
        assert hits[0]["orb_limit"] == dict((l, o) for l, _, o in K.ASPECTS)["合相"]

    def test_thirty_degrees_must_not_aspect(self, natal):
        """差 30° 必然不成相：离它最近的相位角是 0° 与 60°，余量 30° > 最大容许度 8°。"""
        backend = get_backend()
        jd = backend.julian_day(WHEN_UTC)
        jupiter = backend.positions(jd, ("木星",))["木星"]["lon"]

        result = T.transits(_synthetic_natal((jupiter + 30.0) % 360.0), WHEN)
        assert [a for a in result["aspects"]
                if a["transit"] == "木星" and a["natal"] == "太阳"] == []

    def test_every_row_is_inside_its_own_orb_and_sorted(self, natal):
        result = T.transits(natal, WHEN)
        limits = dict((label, orb) for label, _, orb in K.ASPECTS)
        for row in result["aspects"]:
            assert row["orb"] <= limits[row["type"]] == row["orb_limit"]
            assert row["orb"] == pytest.approx(abs(row["separation"] - row["exact_angle"]),
                                               abs=2e-4)
            assert row["transit"] in T.SLOW_PLANETS
            assert 0.0 <= row["separation"] <= 180.0
        orbs = [row["orb"] for row in result["aspects"]]
        assert orbs == sorted(orbs)

    def test_targets_follow_this_natal_chart_body_set(self, natal):
        """默认相位点 = 本命盘那同一套（十行星 + 北交点 + 上升/天顶）。"""
        from engine.astro.engine import _ASPECT_BODIES

        result = T.transits(natal, WHEN)
        names = [t["name"] for t in result["targets"]]
        assert names == [n for n in _ASPECT_BODIES if n in set(names)]
        assert "南交点" not in names, "南北交点恒对冲，双计会让每条相位重复"
        for row in result["aspects"]:
            assert row["natal"] in names
            assert row["natal_kind"] in ("planet", "node", "angle")

    def test_all_angles_adds_derived_axes_with_marker(self, natal):
        result = T.transits(natal, WHEN, all_angles=True)
        kinds = {t["name"]: t for t in result["targets"]}
        assert {"上升", "天顶", "下降", "天底"} <= set(kinds)
        assert kinds["下降"]["kind"] == "derived_angle"
        assert kinds["下降"]["derived_from"] == "上升"
        assert kinds["天底"]["derived_from"] == "天顶"


class TestApplyingPhase:
    """三态：确定收缩 → 入相，确定扩大 → 出相，完全不动 → unknown。"""

    def test_narrowing_orb_is_applying(self):
        # 本命太阳 0°，行运木星 5° → 4°：容许度 5 → 4
        stub = _StubBackend(lon_now=5.0, lon_later=4.0)
        result = T.transits(_synthetic_natal(0.0), WHEN, backend=stub)
        hit = [a for a in result["aspects"]
               if a["transit"] == "木星" and a["natal"] == "太阳"][0]
        assert hit["applying"] is True and hit["phase"] == "入相"
        assert stub.asked_houses is False, "落宫必须沿用本命盘宫头"

    def test_widening_orb_is_separating(self):
        stub = _StubBackend(lon_now=5.0, lon_later=6.0)
        result = T.transits(_synthetic_natal(0.0), WHEN, backend=stub)
        hit = [a for a in result["aspects"]
               if a["transit"] == "木星" and a["natal"] == "太阳"][0]
        assert hit["applying"] is False and hit["phase"] == "出相"

    def test_frozen_body_is_unknown_not_a_guess(self):
        stub = _StubBackend(lon_now=5.0, lon_later=5.0)
        result = T.transits(_synthetic_natal(0.0), WHEN, backend=stub)
        hit = [a for a in result["aspects"]
               if a["transit"] == "木星" and a["natal"] == "太阳"][0]
        assert hit["applying"] is None and hit["phase"] == "unknown"

    def test_phase_and_applying_never_disagree(self, natal):
        for row in T.transits(natal, WHEN)["aspects"]:
            if row["applying"] is None:
                assert row["phase"] == "unknown"
            else:
                assert row["phase"] == ("入相" if row["applying"] else "出相")


# ---------------------------------------------------------------- 落宫：逐条核对

class TestHousePlacement:
    def test_house_matches_natal_cusp_interval(self, natal):
        """独立扫一遍本命盘的 12 个宫头区间，逐颗核对，不复用模块的落宫函数。"""
        result = T.transits(natal, WHEN)
        cusps = [h["cusp_lon"] for h in natal["houses"]]

        def house_of(lon: float) -> int:
            for i in range(12):
                start, end = cusps[i], cusps[(i + 1) % 12]
                if start <= end:
                    if start <= lon < end:
                        return i + 1
                elif lon >= start or lon < end:
                    return i + 1
            raise AssertionError("宫头没有覆盖整条黄道")

        for row in result["planets"]:
            assert row["house"] == house_of(row["lon"]), f"{row['name']} 落宫与宫头不符"
            start = cusps[row["house"] - 1]
            end = cusps[row["house"] % 12]
            assert row["house_cusp_start"] == pytest.approx(start, abs=1e-6)
            assert row["house_cusp_end"] == pytest.approx(end, abs=1e-6)

    def test_house_cusp_range_contains_longitude(self, natal):
        for row in T.transits(natal, WHEN)["planets"]:
            start, end = row["house_cusp_start"], row["house_cusp_end"]
            if start < end:
                assert start <= row["lon"] < end
            else:
                assert row["lon"] >= start or row["lon"] < end

    def test_synthetic_cusps_are_honoured(self):
        """宫头不等距时也要按**区间**判宫：62–95° 这一段就是第 3 宫。

        用的是 Placidus 那种不均匀宫头（不是等宫 30°），防止实现偷偷假设"宫跨度都是 30°"。
        """
        cusps = [10.0, 35.0, 62.0, 95.0, 128.0, 155.0, 190.0, 215.0, 245.0, 275.0, 305.0, 335.0]
        stub = _StubBackend(lon_now=65.0, lon_later=65.5)
        result = T.transits(_synthetic_natal(0.0, cusps=cusps), WHEN, backend=stub)
        assert {row["house"] for row in result["planets"]} == {3}
        for row in result["planets"]:
            assert (row["house_cusp_start"], row["house_cusp_end"]) == (62.0, 95.0)


# ---------------------------------------------------------------- 边界：极圈 / 退化盘

class TestBoundaries:
    def test_polar_birthplace_gives_a_result_and_declares_fallback(self):
        polar = build_astro_chart(_payload(TROMSO))
        result = T.transits(polar, WHEN)
        assert len(result["planets"]) == len(T.SLOW_PLANETS)          # 不许静默空表
        assert all(1 <= row["house"] <= 12 for row in result["planets"])
        assert result["natal"]["polar_latitude"] is True
        assert result["natal"]["houses_available"] is True
        assert result["natal"]["house_system_fallback"] == "整宫制"
        assert any("极圈" in w for w in result["warnings"])
        # 整宫制宫头恒 30°：落宫区间可被独立复核
        cusps = [h["cusp_lon"] for h in polar["houses"]]
        assert {(cusps[(i + 1) % 12] - cusps[i]) % 360 for i in range(12)} == {30.0}

    def test_non_polar_birthplace_is_marked(self, natal):
        result = T.transits(natal, WHEN)
        assert result["natal"]["polar_latitude"] is False
        assert result["natal"]["house_system_fallback"] is None

    def test_degenerate_cusps_are_refused_not_silently_house12(self, natal):
        broken = json.loads(json.dumps(natal))
        for house in broken["houses"]:
            house["cusp_lon"] = 0.0
        with pytest.raises(ChartInputError) as ei:
            T.transits(broken, WHEN)
        assert "宫头退化" in str(ei.value)

    def test_missing_houses_are_refused(self, natal):
        broken = json.loads(json.dumps(natal))
        broken["houses"] = []
        with pytest.raises(ChartInputError) as ei:
            T.transits(broken, WHEN)
        assert "12 个宫头" in str(ei.value)

    def test_missing_planets_are_refused(self):
        broken = _synthetic_natal(0.0)
        broken["planets"] = []
        with pytest.raises(ChartInputError) as ei:
            T.transits(broken, WHEN)
        assert [p["field"] for p in ei.value.problems] == ["natal.planets"]


# ---------------------------------------------------------------- 口径声明

class TestCaliber:
    def test_note_states_scope_boundaries(self, natal):
        note = T.transits(natal, WHEN)["note"]
        assert "不含事件预测" in note
        assert "不做次限" in note
        assert "位置层" in note

    def test_ruleset_declares_reuse_and_gaps(self, natal):
        ruleset = T.transits(natal, WHEN)["ruleset"]
        assert ruleset["engine"] == "astro-transits"
        assert ruleset["ephemeris"] in ("moshier", "swisseph", "jpl", "stub")
        assert ruleset["orbs"] == {label: orb for label, _, orb in K.ASPECTS}
        assert tuple(ruleset["transit_bodies"]) == T.SLOW_PLANETS
        joined = "".join(ruleset["not_computed"])
        for gap in ("事件预测", "次限", "小行星", "次要相位", "恒星黄道"):
            assert gap in joined, f"边界清单少了「{gap}」"
        assert "IANA" in ruleset["time_basis"] or "时区" in ruleset["time_basis"]

    def test_slow_planets_come_from_constants(self):
        assert tuple(T.SLOW_PLANETS) == tuple(
            p for p in K.PLANETS if p in ("木星", "土星", "天王星", "海王星", "冥王星"))
        assert set(T.SLOW_PLANETS) <= set(K.PLANETS)

    def test_module_does_not_import_swisseph(self):
        source = (REPO / "engine" / "astro" / "transits.py").read_text(encoding="utf-8")
        assert "import swisseph" not in source
        assert "from swisseph" not in source
