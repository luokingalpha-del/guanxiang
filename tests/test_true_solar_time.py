"""真太阳时口径的测试（八字与紫微共用同一份判定）。

四条行为必须锁死（它们直接决定时柱/命宫，进而翻掉一整类结论）：

1. 出生地经度可用 → **自动开**，并在 ruleset 里写明是程序开的（`auto`）。
2. 调用方显式指定 → 尊重调用方，标 `explicit`。
3. 没有经度 → 保持关闭，标 `off`，绝不静默按 0° 或时区中线去算。
4. **两个体系拿到同一个时刻**：紫微的命宫由时辰决定，若它按民用时、八字按真太阳时，
   同一个生日就会出现两套时辰——这是以前真实存在的不一致。

校正量还必须回显成"钟表时间 → 真太阳时"，以及跨时辰时的告警。
用户没义务知道均时差是什么，但他有权知道"你的时柱是按 14:19 算的，不是 14:30"。
"""

from __future__ import annotations

import pytest

from engine.bazi.engine import build_bazi_chart

BASE = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}
BEIJING = {"name": "北京", "latitude": 39.90, "longitude": 116.41, "tz_offset_minutes": 480}
URUMQI = {"name": "乌鲁木齐", "latitude": 43.83, "longitude": 87.62, "tz_offset_minutes": 480}


def _pillars(chart: dict) -> str:
    return " ".join((chart["pillars"][k] or {}).get("ganzhi", "") for k in ("year", "month", "day", "time"))


class TestAutoEnable:
    def test_longitude_turns_correction_on(self):
        chart = build_bazi_chart({**BASE, "birthplace": BEIJING})
        assert chart["ruleset"]["true_solar_time"] is True
        assert chart["ruleset"]["true_solar_time_source"] == "auto"
        assert chart["solar_time"]["applied"] is True

    def test_no_longitude_keeps_it_off(self):
        chart = build_bazi_chart(dict(BASE))
        assert chart["ruleset"]["true_solar_time"] is False
        assert chart["ruleset"]["true_solar_time_source"] == "off"
        assert chart["solar_time"]["applied"] is False

    def test_explicit_option_wins(self):
        chart = build_bazi_chart({**BASE, "options": {"true_solar_time": False},
                                  "birthplace": BEIJING})
        assert chart["ruleset"]["true_solar_time"] is False
        assert chart["ruleset"]["true_solar_time_source"] == "explicit"

    def test_explicit_on_without_longitude_blocks(self):
        from engine.common.errors import ChartInputError
        with pytest.raises(ChartInputError):
            build_bazi_chart({**BASE, "options": {"true_solar_time": True}})


class TestCorrectionEffect:
    def test_beijing_correction_is_about_minus_11_minutes(self):
        """1990-05-20 北京：经度差 -14.4 分 + 均时差 +3.6 分 ≈ -10.8 分。"""
        chart = build_bazi_chart({**BASE, "birthplace": BEIJING})
        total = chart["solar_time"]["total_correction_minutes"]
        assert -12.0 < total < -9.0
        assert chart["solar_time"]["corrected_datetime"].endswith("14:19:13") or \
            chart["solar_time"]["corrected_datetime"].startswith("1990-05-20 14:19")

    def test_same_hour_still_same_pillars(self):
        """校正后仍在未时，四柱不变——这是参考盘的基线，不能因为开关而漂。"""
        off = build_bazi_chart(dict(BASE))
        on = build_bazi_chart({**BASE, "birthplace": BEIJING})
        assert _pillars(off) == _pillars(on) == "庚午 辛巳 乙酉 癸未"

    def test_far_west_city_changes_hour_pillar_and_warns(self):
        """乌鲁木齐经度差近 -130 分：时柱从癸未变成壬午，必须显式告警。"""
        chart = build_bazi_chart({**BASE, "birthplace": URUMQI})
        assert _pillars(chart) == "庚午 辛巳 乙酉 壬午"
        warnings = " ".join(chart["warnings"])
        assert "时辰由未时变为午时" in warnings
        assert "时柱不同" in warnings

    def test_warning_states_both_clocks(self):
        chart = build_bazi_chart({**BASE, "birthplace": BEIJING})
        note = next(w for w in chart["warnings"] if w.startswith("真太阳时已校正"))
        assert "14:30" in note and "14:19" in note
        assert "经度差" in note and "均时差" in note


class TestEnginePayloadWiring:
    def test_real_engines_pass_birthplace_through(self):
        """前端走的就是这条链：slots → payload → 八字引擎。漏了 birthplace 就等于永远不校正。"""
        from engine.orchestrator.replay import RealEngines
        from engine.orchestrator.slots import Slots

        slots = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
                      gender="male", birthplace="北京")
        payload = RealEngines.payload(slots)
        assert payload["birthplace"]["longitude"] == 116.41
        chart = RealEngines().build("bazi", slots)
        assert chart["ruleset"]["true_solar_time"] is True

    def test_unknown_city_degrades_to_off(self):
        from engine.orchestrator.replay import RealEngines
        from engine.orchestrator.slots import Slots

        slots = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
                      gender="male", birthplace="某个没有坐标的城市")
        chart = RealEngines().build("bazi", slots)
        assert chart["ruleset"]["true_solar_time"] is False
        assert chart["ruleset"]["true_solar_time_source"] == "off"


class TestZiweiSharesTheSameMoment:
    """紫微的命宫完全由时辰决定，所以两边必须**用同一个时刻**。

    这条以前不成立：八字按 14:19 定时柱、紫微按 14:30 定命宫，
    同一个生日出现两套时辰，报告里就自相矛盾。
    """

    def test_ziwei_declares_the_same_source(self):
        from engine.ziwei.engine import build_ziwei_chart

        chart = build_ziwei_chart({**BASE, "birthplace": BEIJING})
        assert chart["ruleset"]["true_solar_time"] is True
        assert chart["ruleset"]["true_solar_time_source"] == "auto"
        assert chart["solar_time"]["applied"] is True

    def test_both_engines_agree_on_the_hour_branch(self):
        from engine.ziwei.engine import build_ziwei_chart

        for place in (BEIJING, URUMQI):
            bazi = build_bazi_chart({**BASE, "birthplace": place})
            ziwei = build_ziwei_chart({**BASE, "birthplace": place})
            assert bazi["pillars"]["time"]["zhi"] == ziwei["calendar"]["hour_branch"], place

    def test_ziwei_soul_palace_follows_the_correction(self):
        """乌鲁木齐：未时→午时，命宫从戌挪到亥；不校正时仍是戌。"""
        from engine.ziwei.engine import build_ziwei_chart

        off = build_ziwei_chart(dict(BASE))
        on = build_ziwei_chart({**BASE, "birthplace": URUMQI})
        assert off["core"]["soul_branch"] == "戌"
        assert on["core"]["soul_branch"] == "亥"
        assert "命宫不同" in " ".join(on["warnings"])

    def test_ziwei_without_longitude_stays_off(self):
        from engine.ziwei.engine import build_ziwei_chart

        chart = build_ziwei_chart(dict(BASE))
        assert chart["ruleset"]["true_solar_time"] is False
        assert chart["ruleset"]["true_solar_time_source"] == "off"
