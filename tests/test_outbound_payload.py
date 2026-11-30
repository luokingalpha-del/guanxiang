"""出站数据最小化：发给第三方模型的东西里，不该有与解读无关的身份字段。

**限度先写在最前面**：四柱与「农历三要素 + 时支」本身就是生辰的等价写法，
懂历法就能反推。所以这里测的不是"匿名"，而是三件更窄、可核的事：

1. 出生地名字与性别不外发（盘面已含它们的全部推导结果）；
2. 分钟级的绝对时刻不外发（钟表时间 → 真太阳时的换算只在给用户看的告警里）；
3. 裁剪没有把解读必需的东西一起削掉（盘面、历法依据、校正事实都还在）。

第 3 条是重点：一个"越少越好"的实现很容易把模型变成瞎子，而这种错误
不会报错，只会在报告里变成含糊其辞。
"""

from __future__ import annotations

import pytest

from api.deps import get_engines
from engine.orchestrator.slots import Slots
from engine.reading.privacy import true_solar_time_view, warnings_view
from engine.reading.prompt_builder import build_messages, prompt_view

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京", calendar_type="solar")

# 这些串一旦出现在出站消息里，就是真的把原始输入发出去了
IDENTIFYING = ("北京", "male", "female", "14:30", "14:19", "1990-05-20", "116.41", "39.9")


@pytest.fixture(scope="module")
def engines():
    return get_engines()


def view(engines, kind: str) -> dict:
    return prompt_view(kind, engines.build(kind, SLOTS))


def body(messages) -> str:
    return "\n".join(m.content for m in messages)


class TestNothingIdentifyingLeaves:
    @pytest.mark.parametrize("kind", ["bazi", "ziwei", "astro", "tarot"])
    def test_no_birthplace_gender_or_clock_time(self, engines, kind):
        chart = (engines.build(kind, SLOTS) if kind != "tarot" else None)
        if kind == "tarot":
            from engine.tarot.engine import build_tarot_draw
            chart = build_tarot_draw({"spread": "three", "question": "要不要换工作",
                                      "seed": 7, "time_factor": "afternoon"})
        text = body(build_messages(kind, chart))
        hits = [s for s in IDENTIFYING if s in text]
        assert hits == [], f"{kind} 的出站消息里出现了 {hits}"

    def test_astro_no_longer_ships_the_input_block(self, engines):
        v = view(engines, "astro")
        assert "input" not in v
        # 盘面必须还在，否则就是把解读搞瞎了
        for key in ("angles", "houses", "planets", "aspects"):
            assert v.get(key), key

    def test_astro_keeps_uncertainty_so_precision_is_not_lost(self, engines):
        v = view(engines, "astro")
        assert v["uncertainty"]["level"] == "L0"
        assert v["uncertainty"]["level_desc"]


class TestZiweiCalendarIsTrimmedNotGutted:
    def test_gregorian_date_is_gone(self, engines):
        cal = view(engines, "ziwei")["calendar"]
        assert "solar" not in cal and "solar_for_palace" not in cal

    def test_chart_basis_is_intact(self, engines):
        cal = view(engines, "ziwei")["calendar"]
        for key in ("lunar", "year_ganzhi", "hour_branch", "hour_branch_index"):
            assert key in cal, key
        assert cal["lunar"]["year"] == 1990
        assert cal["hour_branch"] == "未"

    def test_lunar_date_is_still_identifying_and_we_say_so(self, engines):
        """这条不是缺陷，是把话说清：农历日期 + 时支 = 生辰。

        如果哪天有人把 `lunar` 也裁掉，紫微的十二宫就排不出来——
        测试在这里钉住"裁剪到此为止"。
        """
        cal = view(engines, "ziwei")["calendar"]
        assert set(cal["lunar"]) >= {"year", "month", "day"}


class TestTrueSolarTimeSwitchesToFacts:
    def test_facts_replace_the_prose_warning(self, engines):
        v = view(engines, "bazi")
        assert v["true_solar_time"]["applied"] is True
        assert v["true_solar_time"]["affected_field"] == "时柱"
        assert v["true_solar_time"]["total_correction_minutes"] < 0
        assert v["true_solar_time"]["direction"] == "提前"
        assert v["true_solar_time"]["branch_before"] == "未"

    def test_facts_carry_no_absolute_moment(self, engines):
        facts = view(engines, "bazi")["true_solar_time"]
        assert not [k for k in facts if "datetime" in k or "time" in k and k != "equation_of_time_minutes"]

    def test_ziwei_names_the_field_it_actually_moves(self, engines):
        """紫微改的是命宫不是时柱，写错了会让模型说一句它没有的概念。"""
        assert view(engines, "ziwei")["true_solar_time"]["affected_field"] == "命宫"

    def test_prose_warning_stays_in_the_chart_for_the_user(self, engines):
        """给用户看的那句仍带着两个绝对时刻——它只在本机与报告里。"""
        chart = engines.build("bazi", SLOTS)
        prose = [w for w in chart["warnings"] if w.startswith("真太阳时已校正")]
        # 夏令时（+09:00）下经度差是 -74.4 分而非 -14.4 分（engine/common/calendar.py:132）
        assert prose and "14:30" in prose[0] and "13:19" in prose[0]

    def test_only_the_solar_time_warning_is_dropped(self, engines):
        for kind in ("bazi", "ziwei"):
            chart = engines.build(kind, SLOTS)
            kept = warnings_view(chart)
            dropped = [w for w in chart["warnings"] if w not in kept]
            assert all(w.startswith("真太阳时已校正") for w in dropped), kind
            assert len(kept) == len(chart["warnings"]) - 1, kind

    def test_no_correction_means_no_field(self, engines):
        """没开真太阳时（无出生地）就不该多一个 null 字段。"""
        bare = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
                     gender="male", birthplace=None, calendar_type="solar")
        chart = engines.build("ziwei", bare)
        assert true_solar_time_view(chart) is None
        assert "true_solar_time" not in prompt_view("ziwei", chart)


class TestChartItselfIsUnchanged:
    def test_engine_still_computes_everything(self, engines):
        """裁剪只发生在出站这一层，盘本身一个字段都不少。"""
        chart = engines.build("astro", SLOTS)
        assert chart["input"]["place"] == "北京"
        assert chart["input"]["gender"] == "male"
        assert chart["input"]["local_time"] == "14:30"
