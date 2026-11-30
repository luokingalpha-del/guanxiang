"""「为什么是这样说的？」——证据面板的数据源。

设计约束（写死在测试里，防止以后被"优化"掉）
--------------------------------------------
1. 面板与闸门**同源**：都走 `verify.anchor_evidence` / `_value_matches`，不另写一套比对。
2. 面板**不参与判定**：报告是生成之后才拼的，此时闸门已经判完。所以这里的 `ok`
   只是"用户能不能自己核对"，`None` 表示核对不了（盘面缺该体系 / 结构化字段），
   不等于"错了"。
3. 列表值要和闸门一致：正文写「水,木」时闸门认为是合法的，面板不能因为它是 list
   就显示"未核实"。
"""

from __future__ import annotations

import pytest

from engine.reading.verify import anchor_evidence
from engine.astro.engine import build_astro_chart

BAZI = {
    "pillars": {
        "year": {"ganzhi": "庚午", "gan": "庚", "zhi": "午"},
        "month": {"ganzhi": "辛巳", "gan": "辛", "zhi": "巳"},
        "day": {"ganzhi": "乙酉", "gan": "乙", "zhi": "酉"},
        "time": {"ganzhi": "癸未", "gan": "癸", "zhi": "未"},
    },
    "day_master_strength": {"verdict": "身弱", "score": -4.1},
    # 键名要对上白名单：喜用.喜 → yongshen.favorable（写成 favor 会被判 path_not_found）
    "yongshen": {"favorable": ["水", "木"], "unfavorable": ["金", "土", "火"]},
}

PLACE = {"name": "北京", "latitude": 39.90, "longitude": 116.41, "tz": "Asia/Shanghai"}
ASTRO = build_astro_chart({
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0", "birthplace": PLACE,
})
CHARTS = {"bazi": BAZI, "astro": ASTRO}


def _row(text: str, kind: str) -> dict:
    return next(r for r in anchor_evidence(text, CHARTS) if r["kind"] == kind)


class TestResolvesToSomethingTheUserCanCheck:
    def test_scalar_anchor_shows_the_chart_value(self):
        row = _row("判为身弱[八字.日主.强弱=身弱]。", "bazi")
        assert row["ok"] is True
        assert row["actual"] == "身弱"
        assert row["claimed"] == "身弱"
        assert row["key"] == "日主.强弱"

    def test_list_value_matches_the_gate(self):
        """闸门认「水,木」，面板必须也认，否则用户会看到一堆"未核实"。"""
        row = _row("喜用取水、木[八字.喜用.喜=水,木]。", "bazi")
        assert row["ok"] is True
        assert row["actual"] == "水,木"

    def test_astro_angle_is_readable(self):
        row = _row("上升处女[星盘.上升.星座=处女]。", "astro")
        assert row["ok"] is True
        assert row["actual"] == "处女"


class TestDisagreementsAreSurfacedNotHidden:
    def test_wrong_value_is_flagged_with_both_sides(self):
        row = _row("判为身强[八字.日主.强弱=身强]。", "bazi")
        assert row["ok"] is False
        assert row["reason"] == "value_mismatch"
        assert row["claimed"] == "身强" and row["actual"] == "身弱"

    def test_unknown_field_is_flagged(self):
        row = _row("[八字.日主.假字段=x]", "bazi")
        assert row["ok"] is False and row["reason"] == "path_not_found"

    def test_missing_chart_is_unknown_not_wrong(self):
        """只排了八字的时候引用星盘：不能显示成"错"，那是未核实。"""
        row = anchor_evidence("[星盘.上升.星座=处女]", {"bazi": BAZI})[0]
        assert row["ok"] is None and row["reason"] == "chart_absent"


class TestNothingToShow:
    def test_text_without_anchors_yields_empty(self):
        assert anchor_evidence("判为身弱，宜守成。", CHARTS) == []

    def test_evidence_does_not_raise_on_garbage(self):
        assert anchor_evidence("[八字.", CHARTS) == []


class TestReportCarriesIt:
    def test_report_qa_block_has_evidence(self):
        from api.report import build_report_sections

        report = build_report_sections(
            session_id="s1",
            slots={"birth_date": "1990-05-20", "gender": "male"},
            charts=CHARTS,
            summaries={"bazi": "庚午 辛巳 乙酉 癸未"},
            messages=[{"role": "user", "text": "看看我"},
                      {"role": "assistant", "text": "判为身弱[八字.日主.强弱=身弱]。"}],
        )
        blocks = next(s for s in report["sections"] if s["id"] == "base")["blocks"]
        qa = next(b for b in blocks if b["type"] == "qa")
        assert qa["evidence"] and qa["evidence"][0]["actual"] == "身弱"

    def test_report_without_anchors_has_empty_evidence(self):
        from api.report import build_report_sections

        report = build_report_sections(
            session_id="s1", slots={"birth_date": "1990-05-20", "gender": "male"},
            charts=CHARTS, summaries={"bazi": "庚午"},
            messages=[{"role": "user", "text": "看看我"},
                      {"role": "assistant", "text": "整体平稳。"}])
        blocks = next(s for s in report["sections"] if s["id"] == "base")["blocks"]
        assert next(b for b in blocks if b["type"] == "qa")["evidence"] == []


class TestAstroViewPublishesPrecision:
    def test_aspects_carry_orb_and_phase(self):
        from api.viewmodel import astro_view

        aspect = astro_view(ASTRO)["aspects"][0]
        assert isinstance(aspect["orb"], float) and aspect["orb"] >= 0
        assert "applying" in aspect and isinstance(aspect["applying"], bool)
        assert aspect["separation"] is not None

    def test_orb_is_sorted_tightest_first(self):
        from api.viewmodel import astro_view

        orbs = [a["orb"] for a in astro_view(ASTRO)["aspects"]]
        assert orbs == sorted(orbs)
