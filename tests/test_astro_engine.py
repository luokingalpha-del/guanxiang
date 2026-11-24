"""西方本命盘引擎测试。

验证策略（不联网、不加依赖）：
1. **几何独立校验**：上升点必须真的在地平线上（赤道坐标 + 时角算出地平高度 ≈ 0），
   且上升点沿黄道前进方向必须升高；天顶的赤经必须等于中天赤经。
   这条不依赖 pyswisseph 的内部公式，只依赖标准球面三角换算。
2. **天文定标**：二分二至、朔望、水星逆行区间——这些是公开可查的客观事实。
3. **结构不变量**：12 宫、宫头单调、宫一=上升、宫十=天顶、行星计数与落座落宫一致性。
4. **架构不变量**：除 `backend.py` 外任何文件都不得 import swisseph。
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from engine.astro import constants as K
from engine.astro.backend import BackendCalculationError, get_backend
from engine.astro.engine import build_astro_chart
from engine.common.errors import ChartInputError

REPO = Path(__file__).resolve().parents[1]

BEIJING = {
    "name": "北京",
    "latitude": 39.9,
    "longitude": 116.4,
    "tz_offset_minutes": 480,
}


def _payload(**over) -> dict:
    base = {
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male",
        "time_precision": "L0",
        "birthplace": dict(BEIJING),
    }
    base.update(over)
    return base


def _utc_chart(year: int, month: int, day: int, hour: int, minute: int = 0) -> dict:
    """以 UTC 直接给时刻的盘（tz=0、经纬度 0）。

    行星黄经是地心量，与观测地无关；这样写能把「时区换算」这个变量从天文定标里摘掉。
    """
    return build_astro_chart({
        "birth": {"year": year, "month": month, "day": day, "hour": hour, "minute": minute},
        "gender": "male",
        "time_precision": "L0",
        "birthplace": {"name": "UTC0", "latitude": 0.0, "longitude": 0.0,
                       "tz_offset_minutes": 0},
    })


# ---------------------------------------------------------------- 独立天文换算

def _gmst_deg(jd: float) -> float:
    """格林尼治平恒星时（度）。标准多项式，与后端无关。"""
    d = jd - 2451545.0
    t = d / 36525.0
    theta = (280.46061837 + 360.98564736629 * d
             + 0.000387933 * t * t - t * t * t / 38710000.0)
    return theta % 360.0


def _mean_obliquity_deg(jd: float) -> float:
    t = (jd - 2451545.0) / 36525.0
    return (23.439291111 - 0.0130041667 * t - 1.638889e-7 * t * t
            + 5.036111e-7 * t * t * t)


def _ecliptic_to_equatorial(lon: float, eps_deg: float) -> tuple[float, float]:
    eps = math.radians(eps_deg)
    lam = math.radians(lon)
    ra = math.degrees(math.atan2(math.sin(lam) * math.cos(eps), math.cos(lam))) % 360.0
    dec = math.degrees(math.asin(math.sin(lam) * math.sin(eps)))
    return ra, dec


def _altitude(lon: float, jd: float, lat: float, west_lon: float) -> float:
    """黄道上某点的地平高度（度）。"""
    eps = _mean_obliquity_deg(jd)
    ra, dec = _ecliptic_to_equatorial(lon, eps)
    lst = (_gmst_deg(jd) - west_lon) % 360.0        # 西经为正的输入约定
    hour_angle = math.radians((lst - ra) % 360.0)
    phi = math.radians(lat)
    delta = math.radians(dec)
    sin_h = (math.sin(phi) * math.sin(delta)
             + math.cos(phi) * math.cos(delta) * math.cos(hour_angle))
    return math.degrees(math.asin(max(-1.0, min(1.0, sin_h))))


class TestGeometryIndependence:
    """上升/天顶必须满足几何定义，而不只是"和库对上了"。"""

    @pytest.fixture()
    def chart(self):
        return build_astro_chart(_payload())

    def test_ascendant_is_on_horizon(self, chart):
        jd = chart["self_check"]["julian_day"]
        asc = chart["angles"]["上升"]["lon"]
        alt = _altitude(asc, jd, BEIJING["latitude"], -BEIJING["longitude"])
        assert abs(alt) < 0.02, f"上升点不在水平线上：高度 {alt:.4f}°"

    def test_ascendant_is_rising_not_setting(self, chart):
        """上升点必须随**时间**推进而升高。

        注意：不能沿黄经方向判断——天体东升西落走的是时间轴，不是黄经轴
        （宫位在黄经上不单调，宫 12 的起点黄经反而小于宫 1）。
        """
        jd = chart["self_check"]["julian_day"]
        asc = chart["angles"]["上升"]["lon"]
        now = _altitude(asc, jd, BEIJING["latitude"], -BEIJING["longitude"])
        later = _altitude(asc, jd + 1.0 / 1440.0, BEIJING["latitude"], -BEIJING["longitude"])
        assert later > now, f"上升点应在升高：现在 {now:.4f}°，一分钟后 {later:.4f}°"

    def test_descendant_is_setting(self, chart):
        jd = chart["self_check"]["julian_day"]
        dsc = chart["angles"]["下降"]["lon"]
        now = _altitude(dsc, jd, BEIJING["latitude"], -BEIJING["longitude"])
        later = _altitude(dsc, jd + 1.0 / 1440.0, BEIJING["latitude"], -BEIJING["longitude"])
        assert later < now, f"下降点应在降低：现在 {now:.4f}°，一分钟后 {later:.4f}°"

    def test_mc_right_ascension_equals_ramc(self, chart):
        jd = chart["self_check"]["julian_day"]
        eps = _mean_obliquity_deg(jd)
        ra, _ = _ecliptic_to_equatorial(chart["angles"]["天顶"]["lon"], eps)
        ramc = (_gmst_deg(jd) - (-BEIJING["longitude"])) % 360.0
        diff = abs((ra - ramc + 180) % 360 - 180)
        assert diff < 0.02, f"天顶赤经与中天赤经不符：差 {diff:.4f}°"

    def test_mc_is_upper_meridian(self, chart):
        jd = chart["self_check"]["julian_day"]
        mc = chart["angles"]["天顶"]["lon"]
        alt = _altitude(mc, jd, BEIJING["latitude"], -BEIJING["longitude"])
        assert alt > 0, "天顶应在地平线之上"


class TestAstronomicalAnchors:
    """公开可查的天文事实定标（全部以 UTC 给出，避免时区换算混进来）。"""

    @pytest.mark.parametrize("prev,sign_prev,later,sign_later", [
        ((2024, 3, 19), "双鱼", (2024, 3, 21), "白羊"),      # 春分 2024-03-20 03:06 UTC
        ((2024, 6, 19), "双子", (2024, 6, 21), "巨蟹"),      # 夏至 2024-06-20 20:51 UTC
        ((2024, 9, 21), "处女", (2024, 9, 23), "天秤"),      # 秋分 2024-09-22 12:44 UTC
        ((2024, 12, 20), "射手", (2024, 12, 22), "摩羯"),    # 冬至 2024-12-21 09:21 UTC
    ])
    def test_solar_ingress_sign_before_after(self, prev, sign_prev, later, sign_later):
        sun_before = next(p for p in _utc_chart(*prev, 12)["planets"] if p["name"] == "太阳")
        sun_after = next(p for p in _utc_chart(*later, 12)["planets"] if p["name"] == "太阳")
        assert (sun_before["sign"], sun_after["sign"]) == (sign_prev, sign_later)

    def test_autumn_equinox_boundary_within_two_hours(self):
        """2024 秋分 12:44 UTC：12:00 应仍是处女末度，14:00 应为天秤初度。"""
        before = next(p for p in _utc_chart(2024, 9, 22, 12)["planets"] if p["name"] == "太阳")
        after = next(p for p in _utc_chart(2024, 9, 22, 14)["planets"] if p["name"] == "太阳")
        assert before["sign"] == "处女" and before["deg_in_sign"] > 29.9
        assert after["sign"] == "天秤" and after["deg_in_sign"] < 0.5

    @pytest.mark.parametrize("y,mo,d,h,mi", [
        (2024, 1, 11, 12, 0),     # 新月 2024-01-11 11:57 UTC
        (2024, 4, 8, 18, 30),     # 新月 2024-04-08 18:21 UTC（日全食）
    ])
    def test_new_moon_sun_moon_conjunction(self, y, mo, d, h, mi):
        chart = _utc_chart(y, mo, d, h, mi)
        sun = next(p for p in chart["planets"] if p["name"] == "太阳")
        moon = next(p for p in chart["planets"] if p["name"] == "月亮")
        sep = abs((sun["lon"] - moon["lon"] + 180) % 360 - 180)
        assert sep < 1.0, f"新月时刻日月黄经差应 < 1°，实测 {sep:.3f}°"

    def test_august_2024_new_moon_found_by_scan(self):
        """不硬填时间戳（我记不准就宁可让程序找）：扫描 8 月，朔必须落在 8 月 4 日附近。

        朔望月约 29.53 天，2024 年 1 月朔在 11 日，依次推得 8 月朔应在 4~5 日。
        """
        backend = get_backend()
        best = (999.0, None)
        for day in range(1, 30):
            for hour in range(0, 24, 3):
                jd = backend.julian_day(datetime(2024, 8, day, hour))
                pos = backend.positions(jd, ("太阳", "月亮"))
                sep = abs((pos["太阳"]["lon"] - pos["月亮"]["lon"] + 180) % 360 - 180)
                if sep < best[0]:
                    best = (sep, (day, hour))
        assert best[0] < 0.5, f"8 月未找到朔：最小黄经差 {best[0]:.3f}°"
        assert best[1][0] in (4, 5), f"2024 年 8 月朔日应在 4~5 日，实测 {best[1]}"

    @pytest.mark.parametrize("y,mo,d,h,mi", [
        (2024, 4, 24, 0, 0),      # 满月 2024-04-23 23:49 UTC
        (2024, 9, 18, 2, 40),     # 满月 2024-09-18 02:34 UTC
    ])
    def test_full_moon_sun_moon_opposition(self, y, mo, d, h, mi):
        chart = _utc_chart(y, mo, d, h, mi)
        sun = next(p for p in chart["planets"] if p["name"] == "太阳")
        moon = next(p for p in chart["planets"] if p["name"] == "月亮")
        sep = abs((sun["lon"] - moon["lon"] + 180) % 360 - 180)
        assert abs(sep - 180) < 1.0, f"满月时刻日月应接近对冲，实测差 {sep:.3f}°"

    @pytest.mark.parametrize("date,expected", [
        ((2024, 4, 10), True),    # 2024 水星第一轮逆行（4/1–4/25）中段
        ((2024, 8, 15), True),    # 第二轮（8/5–8/28）
        ((2024, 5, 10), False),
        ((2024, 9, 5), False),
    ])
    def test_mercury_retrograde_periods(self, date, expected):
        chart = _utc_chart(*date, 12)
        mercury = next(p for p in chart["planets"] if p["name"] == "水星")
        assert mercury["retrograde"] is expected


class TestStructure:
    @pytest.fixture()
    def chart(self):
        return build_astro_chart(_payload())

    def test_cusps_are_monotonic_and_complete(self, chart):
        cusps = [h["cusp_lon"] for h in chart["houses"]]
        assert len(cusps) == 12
        steps = [(cusps[(i + 1) % 12] - cusps[i]) % 360 for i in range(12)]
        assert all(0 < s < 180 for s in steps), "宫头必须沿黄道单调推进且跨度合理"
        assert abs(sum(steps) - 360) < 1e-6

    def test_cusp1_is_ascendant_and_cusp10_is_mc(self, chart):
        assert chart["self_check"]["cusp1_equals_asc"] is True
        assert chart["self_check"]["cusp10_equals_mc"] is True
        assert abs(chart["houses"][0]["cusp_lon"] - chart["angles"]["上升"]["lon"]) < 1e-6

    def test_ten_planets_plus_two_nodes(self, chart):
        assert [p["name"] for p in chart["planets"]] == list(K.PLANETS)
        assert {n["name"] for n in chart["nodes"]} == set(K.NODES)

    def test_nodes_are_opposite(self, chart):
        north = next(n for n in chart["nodes"] if n["name"] == "北交点")
        south = next(n for n in chart["nodes"] if n["name"] == "南交点")
        assert abs((north["lon"] - south["lon"]) % 360 - 180) < 1e-6

    def test_planet_signs_match_longitude(self, chart):
        for p in chart["planets"]:
            assert p["sign"] == K.SIGNS[int(p["lon"] // 30)]
            assert 0 <= p["deg_in_sign"] < 30
            assert abs(p["deg_in_sign"] - p["lon"] % 30) < 1e-3

    def test_planet_house_matches_cusps(self, chart):
        cusps = [h["cusp_lon"] for h in chart["houses"]]
        for p in chart["planets"]:
            start = cusps[p["house"] - 1]
            end = cusps[p["house"] % 12]
            if start < end:
                assert start <= p["lon"] < end, f"{p['name']} 落宫与宫头不符"
            else:
                assert p["lon"] >= start or p["lon"] < end

    def test_houses_contain_their_planets(self, chart):
        for h in chart["houses"]:
            for name in h["planets"]:
                p = next(x for x in chart["planets"] if x["name"] == name)
                assert p["house"] == h["index"]

    def test_balance_sums_to_ten(self, chart):
        b = chart["balance"]
        assert sum(b["elements"].values()) == 10
        assert sum(b["modalities"].values()) == 10
        assert sum(b["hemispheres"].values()) == 20      # 两组半球分别计数
        assert sum(b["quadrants"].values()) == 10

    def test_house_ruler_matches_cusp_sign(self, chart):
        """宫主星必须由宫头星座决定。早期版本按宫位序号查表，12 宫里错了 11 个。"""
        for h in chart["houses"]:
            assert h["ruler"] == K.RULER_TRADITIONAL[h["sign"]], (
                f"第 {h['index']} 宫宫头在{h['sign']}，宫主星应为 "
                f"{K.RULER_TRADITIONAL[h['sign']]}，实际 {h['ruler']}"
            )

    def test_modern_ruler_declared(self, chart):
        for h in chart["houses"]:
            assert h["modern_ruler"]
            if h["sign"] in K.RULER_MODERN:
                assert h["modern_ruler"] == K.RULER_MODERN[h["sign"]][0]
            else:
                assert h["modern_ruler"] == h["ruler"]

    def test_placidus_is_not_equal_house(self, chart):
        cusps = [h["cusp_lon"] for h in chart["houses"]]
        steps = {(cusps[(i + 1) % 12] - cusps[i]) % 360 for i in range(12)}
        assert len(steps) > 1, "Placidus 的宫跨度不应全部相等，否则说明退回了等宫制"


class TestAspects:
    @pytest.fixture()
    def chart(self):
        return build_astro_chart(_payload())

    def test_all_aspects_within_orb_and_valid_angle(self, chart):
        for a in chart["aspects"]:
            limit = dict((label, orb) for label, _, orb in K.ASPECTS)[a["type"]]
            assert a["orb"] <= limit
            assert a["a"] != a["b"]

    def test_aspect_sorted_by_orb(self, chart):
        orbs = [a["orb"] for a in chart["aspects"]]
        assert orbs == sorted(orbs)

    def test_no_double_counted_node_aspects(self, chart):
        names = {a["a"] for a in chart["aspects"]} | {a["b"] for a in chart["aspects"]}
        assert "南交点" not in names, "南北交点恒对冲，双计会导致每条相位重复"

    def test_no_angle_to_angle_aspect(self, chart):
        for a in chart["aspects"]:
            assert not (a["a"] in ("上升", "天顶") and a["b"] in ("上升", "天顶"))

    def test_applying_flag_is_boolean(self, chart):
        for a in chart["aspects"]:
            assert isinstance(a["applying"], bool)


class TestDignity:
    def test_saturn_in_capricorn_is_domicile(self):
        chart = build_astro_chart(_payload())
        saturn = next(p for p in chart["planets"] if p["name"] == "土星")
        assert saturn["sign"] == "摩羯" and saturn["dignity"] == "庙"

    def test_venus_in_aries_is_detriment(self):
        chart = build_astro_chart(_payload())
        venus = next(p for p in chart["planets"] if p["name"] == "金星")
        assert venus["sign"] == "白羊" and venus["dignity"] == "落"

    def test_outer_planets_have_no_dignity(self):
        assert not (set(K.DOMICILE) | set(K.EXALTATION)) & {"天王星", "海王星", "冥王星"}

    def test_detriment_and_fall_are_opposites(self):
        for planet, signs in K.DETRIMENT.items():
            for sign in signs:
                idx = K.SIGNS.index(sign)
                assert K.SIGNS[(idx + 6) % 12] in K.DOMICILE[planet]


class TestRefusals:
    def test_l3_refused(self):
        with pytest.raises(ChartInputError) as ei:
            build_astro_chart(_payload(time_precision="L3",
                                       birth={"year": 1990, "month": 5, "day": 20}))
        assert "上升点" in str(ei.value)

    def test_l2_refused(self):
        with pytest.raises(ChartInputError):
            build_astro_chart(_payload(time_precision="L2", hour_branch_hint=["卯", "辰"],
                                       birth={"year": 1990, "month": 5, "day": 20}))

    def test_missing_birthplace_reports_all_problems(self):
        with pytest.raises(ChartInputError) as ei:
            build_astro_chart(_payload(birthplace={}))
        fields = {p["field"] for p in ei.value.problems}
        assert fields == {"birthplace.latitude", "birthplace.longitude",
                          "birthplace.tz_offset_minutes"}

    def test_missing_timezone_only(self):
        with pytest.raises(ChartInputError) as ei:
            build_astro_chart(_payload(birthplace={"latitude": 39.9, "longitude": 116.4}))
        assert [p["field"] for p in ei.value.problems] == ["birthplace.tz_offset_minutes"]

    def test_unknown_house_system(self):
        with pytest.raises(ChartInputError) as ei:
            build_astro_chart(_payload(options={"house_system": "koch"}))
        assert "宫制" in str(ei.value)


class TestPolarFallback:
    def test_placidus_falls_back_beyond_polar_circle(self):
        chart = build_astro_chart(_payload(
            birthplace={"name": "特罗姆瑟", "latitude": 70.0, "longitude": 19.0,
                        "tz_offset_minutes": 60}))
        assert chart["ruleset"]["house_system"] == "整宫制"
        assert chart["ruleset"]["house_system_fallback"] == "整宫制"
        assert any("极圈" in w for w in chart["warnings"])
        cusps = [h["cusp_lon"] for h in chart["houses"]]
        steps = {(cusps[(i + 1) % 12] - cusps[i]) % 360 for i in range(12)}
        assert steps == {30.0}, "整宫制的宫跨度应恒为 30°"

    def test_whole_sign_requested_directly(self):
        chart = build_astro_chart(_payload(options={"house_system": "whole_sign"}))
        assert chart["ruleset"]["house_system"] == "整宫制"
        assert chart["ruleset"]["house_system_fallback"] is None


class TestCaliberDeclarations:
    def test_ruleset_declares_ephemeris_and_time_basis(self):
        chart = build_astro_chart(_payload())
        rs = chart["ruleset"]
        assert rs["ephemeris"] in ("moshier", "swisseph", "jpl")
        assert "真太阳时" in rs["time_basis"]
        assert rs["zodiac"].startswith("tropical")
        assert rs["nodes"].startswith("True Node")
        assert rs["out_of_scope"]

    def test_out_of_scope_covers_chiron_and_minor_aspects(self):
        joined = "".join(K.OUT_OF_SCOPE)
        assert "凯龙" in joined
        assert "次要相位" in joined
        assert "推运" in joined

    def test_utc_conversion_is_declared_in_input(self):
        chart = build_astro_chart(_payload())
        assert chart["input"]["utc"] == "1990-05-20 06:30"
        assert chart["input"]["tz_offset_minutes"] == 480

    def test_timezone_changes_angles_not_signs_of_slow_planets(self):
        a = build_astro_chart(_payload())
        b = build_astro_chart(_payload(birthplace={**BEIJING, "tz_offset_minutes": 540}))
        assert a["angles"]["上升"]["lon"] != b["angles"]["上升"]["lon"]
        sun_a = next(p for p in a["planets"] if p["name"] == "太阳")
        sun_b = next(p for p in b["planets"] if p["name"] == "太阳")
        assert sun_a["sign"] == sun_b["sign"]


class TestArchitecture:
    def test_only_backend_imports_swisseph(self):
        pattern = re.compile(r"(?m)^\s*(?:import\s+swisseph|from\s+swisseph)")
        offenders = []
        for path in (REPO / "engine").rglob("*.py"):
            if path.name == "backend.py" and path.parent.name == "astro":
                continue
            if pattern.search(path.read_text(encoding="utf-8")):
                offenders.append(str(path.relative_to(REPO)))
        assert offenders == [], f"这些文件绕过了 AstroBackend 隔离层：{offenders}"

    def test_backend_is_swappable_via_protocol(self):
        class StubBackend:
            name = "stub"

            def __init__(self):
                self.real = get_backend()

            def julian_day(self, dt_utc):
                return self.real.julian_day(dt_utc)

            def positions(self, jd, names):
                return self.real.positions(jd, names)

            def houses(self, jd, lat, lon, system):
                return self.real.houses(jd, lat, lon, system)

            def ephemeris_in_use(self):
                return "stub"

        chart = build_astro_chart(_payload(), backend=StubBackend())
        assert chart["ruleset"]["backend"] == "stub"
        assert chart["ruleset"]["ephemeris"] == "stub"
        assert len(chart["planets"]) == 10

    def test_unknown_backend_rejected(self):
        from engine.common.errors import EngineUnavailableError
        with pytest.raises(EngineUnavailableError):
            get_backend("moira")

    def test_backend_error_is_distinct_from_input_error(self):
        backend = get_backend()
        with pytest.raises(BackendCalculationError):
            backend.houses(2451545.0, 89.999, 0.0, "placidus")
