"""紫微流年接入解读路径（P2-5.3）。

缺口：流年引擎 `engine/ziwei/liunian.py` 早就能算，但只有融合层
`ChartBundle.prepare()` 调用过。「三盘合参」走的是 `oneshot._charts_of`，
于是用户在解读里根本看不到流年——**报告里有、解读里没有**。

本文件守住四件事：
1. 解读路径确实补上了流年，且摘要里说得出是哪一年；
2. 幂等（重复补不会覆盖已有流年）；
3. 换年边界按农历正月初一，与八字的立春不同——这是两家体系差异，不是 bug；
4. 别的入口（塔罗/星座）不被牵连。
"""

from __future__ import annotations

import datetime as dt

import pytest

from api.deps import get_engines
from engine.orchestrator.oneshot import ReadingRequest, reading
from engine.orchestrator.slots import Slots
from engine.orchestrator.summary import SUMMARY
from engine.ziwei.liunian import attach_liunian, build_ziwei_liunian

SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
         "gender": "male", "birthplace": "北京", "calendar_type": "solar"}


@pytest.fixture(scope="module")
def ziwei() -> dict:
    return get_engines().build("ziwei", Slots(**SLOTS))


def _run(mode: str, today: dt.date, **extra) -> tuple[dict, list]:
    charts: dict = {}
    req = ReadingRequest(mode=mode, slots=SLOTS, focus="overall", **extra)
    events = list(reading(req, writer=get_engines() and _writer(), engines=get_engines(),
                          today=today, charts_out=charts))
    return charts, events


def _writer():
    from api.deps import make_writer

    return make_writer()


class TestAttach:
    def test_attach_adds_liunian(self, ziwei):
        chart = attach_liunian(ziwei, dt.date(2026, 7, 1))
        assert chart["liunian"]["target"]["year_ganzhi"] == "丙午"
        assert chart["liunian"]["tai_sui"]["branch"] == "午"

    def test_attach_is_idempotent(self, ziwei):
        once = attach_liunian(ziwei, dt.date(2026, 7, 1))
        twice = attach_liunian(once, dt.date(2025, 7, 1))
        assert twice["liunian"]["target"]["year_ganzhi"] == "丙午", "已有流年不该被覆盖"

    def test_attach_leaves_natal_chart_intact(self, ziwei):
        chart = attach_liunian(ziwei, dt.date(2026, 7, 1))
        for key in ("palaces", "core", "sihua", "calendar"):
            assert chart[key] == ziwei[key], f"{key} 不该被流年改写"


class TestYearBoundary:
    """紫微流年按农历正月初一换年（2026 年春节是 2 月 17 日）。"""

    @pytest.mark.parametrize("day,expected", [
        ("2026-02-16", "乙巳"),       # 除夕，还是上一年
        ("2026-02-17", "丙午"),       # 正月初一
        ("2026-07-01", "丙午"),
        ("2025-07-01", "乙巳"),
    ])
    def test_new_year_starts_at_lunar_new_year(self, ziwei, day, expected):
        got = build_ziwei_liunian(ziwei, dt.date.fromisoformat(day))
        assert got["target"]["year_ganzhi"] == expected

    def test_lunar_new_year_differs_from_lichun(self, ziwei):
        """立春（约 2 月 4 日）之后、春节之前：八字已换年，紫微还没换。

        这不是 bug，是两套历法的固有差异；报告里必须说清，否则用户会以为算错了。
        """
        before = build_ziwei_liunian(ziwei, dt.date(2026, 2, 10))
        after = build_ziwei_liunian(ziwei, dt.date(2026, 2, 20))
        assert before["target"]["year_ganzhi"] == "乙巳"
        assert after["target"]["year_ganzhi"] == "丙午"
        note = after["ruleset"]["year_boundary_note"]
        assert after["ruleset"]["year_boundary"] == "lunar_new_year"
        assert "立春" in note and "正月初一" in note, "差异说明必须随盘返回"


class TestReadingPath:
    def test_chart_mode_carries_liunian(self):
        charts, events = _run("chart", dt.date(2026, 7, 1))
        assert charts["ziwei"].get("liunian"), "解读路径必须补流年"
        assert charts["ziwei"]["liunian"]["target"]["year_ganzhi"] == "丙午"

    def test_summary_mentions_year(self):
        charts, events = _run("chart", dt.date(2026, 7, 1))
        summary = next(e.data["summary"] for e in events
                       if e.type == "chart" and e.data["kind"] == "ziwei")
        assert "流年丙午" in summary
        assert summary == SUMMARY["ziwei"](charts["ziwei"])

    def test_year_follows_injected_today(self):
        """`today` 决定流年年份——测试能冻结年份，生产才用真实日期。"""
        charts, _ = _run("chart", dt.date(2025, 7, 1))
        assert charts["ziwei"]["liunian"]["target"]["year_ganzhi"] == "乙巳"

    def test_bazi_liunian_untouched(self):
        charts, _ = _run("chart", dt.date(2026, 7, 1))
        assert charts["bazi"]["liunian"]["ganzhi"] == "丙午", "八字流年本来就按立春算"

    def test_tarot_has_no_liunian(self):
        charts, _ = _run("tarot", dt.date(2026, 7, 1), question="要不要换工作")
        assert "ziwei" not in charts
        assert "liunian" not in charts.get("tarot", {})

    def test_zodiac_has_no_liunian(self):
        charts, _ = _run("zodiac", dt.date(2026, 7, 1), zodiac_sign="金牛")
        assert "ziwei" not in charts


class TestPromptRendering:
    def test_liunian_block_is_rendered_for_llm(self):
        """解读提示词里要出现流年盘，否则补了也白补。"""
        from engine.reading.pipeline import _render_liunian

        charts, _ = _run("chart", dt.date(2026, 7, 1))
        lines = "\n".join(_render_liunian(charts["ziwei"]["liunian"]))
        assert "流年" in lines
        assert "丙午" in lines
        assert "流年命宫" in lines