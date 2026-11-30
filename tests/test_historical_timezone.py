"""历史时区与夏令时：UTC 偏移必须按出生日期算。

为什么单独一组测试
------------------
中国 1986–1991 年实行夏令时（每年 4 月中旬到 9 月中旬 +09:00）。此前
`engine/orchestrator/slots.py::city_coords()` 把偏移钉死 480 分钟，受害者是
**那几个夏天出生的人**，而报告看起来完全正常——最危险的一类错误。

实测代价（`_tools/probe_tz.py`，1986-07-15 15:30 北京）：

    按 IANA（+09:00）→ 真太阳时 14:10 → 时柱 癸未
    固定 +08:00     → 真太阳时 15:10 → 时柱 甲申     ← 整柱翻转

星盘侧同样：同一出生信息，上升从「天蝎 3.16°」变成「天秤 15.00°」，差约 18°，
整盘宫位跟着错位。

金标准来自 IANA tz database（`tzdata` 2026.6）。换 tzdata 版本时若这些断言变了，
说明 IANA 改过历史规则——那是要重新核对的事，不是把断言改掉。
"""

from __future__ import annotations

from datetime import datetime

import pytest

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.common import timezone as tzlib
from engine.common.errors import ChartInputError
from engine.orchestrator.slots import city_coords

BEIJING = {"name": "北京", "latitude": 39.90, "longitude": 116.41, "tz": "Asia/Shanghai"}


def _payload(*, place=None, hour=14, minute=30, precision="L0", options=None,
             year=1986, month=7, day=15):
    birth = {"year": year, "month": month, "day": day}
    if precision in ("L0", "L1"):
        birth.update({"hour": hour, "minute": minute})
    body = {"birth": birth, "gender": "male", "time_precision": precision,
            "birthplace": dict(place or BEIJING)}
    if options:
        body["options"] = options
    return body


class TestIanaRules:
    """China Standard Time 的历史偏移（IANA tzdata 2026.6）。"""

    @pytest.mark.parametrize("date,expected,is_dst", [
        ((1986, 7, 15), 540, True),     # 夏令时期间
        ((1988, 6, 1), 540, True),
        ((1990, 1, 15), 480, False),    # 冬季，标准时
        ((1990, 5, 20), 540, True),     # 项目主用例的日期，其实在夏令时里
        ((1991, 9, 14), 540, True),     # 结束前一天
        ((1991, 9, 15), 480, False),    # 结束当天（02:00 回拨）
    ])
    def test_shanghai_offsets(self, date, expected, is_dst):
        got = tzlib.resolve_offset("Asia/Shanghai", datetime(*date, 12, 0))
        assert got["offset_minutes"] == expected
        assert got["is_dst"] is is_dst
        assert got["ambiguous"] is False and got["nonexistent"] is False

    def test_hong_kong_has_its_own_rules(self):
        """港澳台各有 IANA 区，不跟着北京时走。"""
        assert city_coords("香港")["tz"] == "Asia/Hong_Kong"
        assert city_coords("澳门")["tz"] == "Asia/Macau"
        assert city_coords("台北")["tz"] == "Asia/Taipei"
        assert city_coords("北京")["tz"] == "Asia/Shanghai"


class TestTransitionWindows:
    """夏令时切换窗口必须能被认出来，而不是静默取一个偏移。"""

    def test_skipped_hour_is_detected(self):
        """1986-05-04 02:00 钟表前拨到 03:00，02:30 在本地不存在。"""
        got = tzlib.resolve_offset("Asia/Shanghai", datetime(1986, 5, 4, 2, 30))
        assert got["nonexistent"] is True
        assert {c["offset_minutes"] for c in got["candidates"]} == {480, 540}

    def test_repeated_hour_is_detected(self):
        """1991-09-15 02:00 回拨到 01:00，01:30 出现两次。"""
        got = tzlib.resolve_offset("Asia/Shanghai", datetime(1991, 9, 15, 1, 30))
        assert got["ambiguous"] is True
        assert {c["offset_minutes"] for c in got["candidates"]} == {480, 540}

    def test_ambiguity_blocks_until_user_confirms(self):
        with pytest.raises(ChartInputError) as ei:
            build_bazi_chart(_payload(year=1991, month=9, day=15, hour=1, minute=30))
        assert ei.value.problems[0]["field"] == "options.dst_resolution"
        assert "两次" in ei.value.problems[0]["message"]

    @pytest.mark.parametrize("resolution,hours", [("dst", 9.0), ("standard", 8.0)])
    def test_confirmation_picks_the_stated_side(self, resolution, hours):
        chart = build_bazi_chart(_payload(year=1991, month=9, day=15, hour=1, minute=30,
                                          options={"dst_resolution": resolution}))
        assert chart["solar_time"]["tz_offset_hours"] == hours


class TestChartConsequences:
    """时区不是元数据：它直接改盘面。"""

    def test_astro_uses_historical_offset(self):
        chart = build_astro_chart(_payload())
        assert chart["input"]["tz_offset_minutes"] == 540
        assert chart["input"]["utc"] == "1986-07-15 05:30"
        # 同一时刻，+8 排出来的上升差了约 18°
        naive = _payload(place={**BEIJING, "tz_offset_minutes": 480})
        chart8 = build_astro_chart(naive)
        assert chart8["input"]["tz_offset_minutes"] == 480
        # 上升每小时走多少取决于纬度与所转过的星座段，实测这一段约 11.8°
        # （平均 15°/小时 只是常见量级，不写死）
        diff = abs(chart["angles"]["上升"]["lon"] - chart8["angles"]["上升"]["lon"])
        assert 8 < diff < 20, f"上升差 {diff:.2f}°，不符合 1 小时量级的预期"

    def test_bazi_true_solar_time_uses_historical_offset(self):
        chart = build_bazi_chart(_payload())
        assert chart["solar_time"]["tz_offset_hours"] == 9.0
        # 经度差 =（116.41 - 9×15）×4 = -74.36 分（+8 时是 -14.36 分）
        assert chart["solar_time"]["longitude_correction_minutes"] == pytest.approx(-74.36, abs=0.01)

    def test_hour_pillar_flips_without_the_fix(self):
        """这就是"静默出错"的实体：15:30 出生，按 +9 是未时，按 +8 变申时。"""
        correct = build_bazi_chart(_payload(hour=15, minute=30))
        naive = build_bazi_chart(_payload(hour=15, minute=30,
                                          place={**BEIJING, "tz_offset_minutes": 480}))
        assert correct["pillars"]["time"]["ganzhi"] == "癸未"
        assert naive["pillars"]["time"]["ganzhi"] == "甲申"


class TestExplicitOffsetIsRespected:
    """有人出生证明上记的是标准时：明说就按明说的算，但要把历史规则讲出来。"""

    def test_conflict_is_reported_not_overridden(self):
        chart = build_bazi_chart(_payload(place={**BEIJING, "tz_offset_minutes": 480}))
        assert chart["solar_time"]["tz_offset_hours"] == 8.0
        joined = " ".join(chart["warnings"])
        assert "+09:00" in joined and "夏令时" in joined

    def test_dst_birth_is_announced(self):
        chart = build_bazi_chart(_payload())
        assert any("夏令时" in w for w in chart["warnings"])

    def test_unknown_hour_still_resolves(self):
        """L3（不知时辰）不该炸：按当日 12:00 定偏移。"""
        chart = build_bazi_chart(_payload(precision="L3"))
        assert chart["uncertainty"]["level"] == "L3"
        assert chart["solar_time"]["tz_offset_hours"] == 9.0
