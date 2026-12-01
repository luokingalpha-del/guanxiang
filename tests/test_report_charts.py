"""报告页画盘 + 解读页知识库读法。

两件的共同点：**数据早就算好了，只是没送到用户眼前**。
所以这批的测试不测"算得对不对"（那些在各自模块里），
只测"有没有真的送到"，以及"送的是不是当时那一份"。
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from api.report import build_report_sections
from api.viewmodel import view_for
from engine.bazi.engine import build_bazi_chart
from engine.orchestrator.summary import SUMMARY
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.liunian import attach_liunian

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}


def _charts():
    ziwei = attach_liunian(build_ziwei_chart(dict(PAYLOAD)), date(2026, 6, 1))
    bazi = build_bazi_chart(dict(PAYLOAD))
    return {"ziwei": ziwei, "bazi": bazi}


def _report(charts):
    return build_report_sections(
        session_id="s1", slots={}, charts=charts,
        summaries={k: SUMMARY[k](v) for k, v in charts.items()}, messages=[],
    )


class TestReportDrawsCharts:
    def test_report_carries_drawable_views(self):
        report = _report(_charts())
        views = report["appendix"]["views"]
        assert set(views) == {"ziwei", "bazi"}
        assert views["ziwei"]["cells"] and views["bazi"]["pillars"]

    def test_views_match_the_chart_viewmodel(self):
        """报告页的视图必须与 `/api/chart` 同一套，否则同一张盘两处排法不同。"""
        charts = _charts()
        views = _report(charts)["appendix"]["views"]
        for kind, chart in charts.items():
            assert views[kind] == view_for(kind, chart)

    def test_liunian_in_the_report_is_the_stored_one_not_today(self):
        """会话里存的流年是生成当时的那一份：报告不许重算。

        重算会让去年生成的报告今天打开时流年变成今年的——那不是刷新，是篡改。
        """
        charts = _charts()
        charts["ziwei"]["liunian"]["target"]["solar"] = "2026-06-01"   # 生成时刻
        views = _report(charts)["appendix"]["views"]
        assert views["ziwei"]["liunian"]["solar"] == "2026-06-01"
        assert views["ziwei"]["liunian"]["year_ganzhi"] == "丙午"

    def test_report_without_charts_has_empty_views(self):
        report = build_report_sections(session_id="s2", slots={}, charts={},
                                      summaries={}, messages=[])
        assert report["appendix"]["views"] == {}

    def test_raw_charts_are_kept_for_audit(self):
        """画盘不等于丢原始数据：JSON 附录还在，字段级可核对。"""
        report = _report(_charts())
        raw = report["appendix"]["charts"]
        assert raw["ziwei"]["palaces"] and raw["bazi"]["pillars"]

    def test_unknown_kind_is_skipped_not_guessed(self):
        report = build_report_sections(
            session_id="s3", slots={}, charts={"mystery": {"a": 1}},
            summaries={}, messages=[],
        )
        assert report["appendix"]["views"] == {}
        assert report["appendix"]["charts"] == {"mystery": {"a": 1}}


class TestCardPayloadCarriesKnowledge:
    def test_bazi_and_ziwei_payloads_carry_knowledge(self):
        """流式页面的 `[KB.id]` 锚点要靠它显示读法，否则用户看到一串机器 id。"""
        from engine.orchestrator.oneshot import _card_payload

        charts = _charts()
        for kind in ("bazi", "ziwei"):
            payload = _card_payload(kind, charts[kind])
            assert payload and payload["knowledge"], kind
            ids = [item["id"] for item in payload["knowledge"]]
            assert ids == [item["id"] for item in charts[kind]["knowledge"]]
            # 失效条件必须跟着走：只显示 claim 而丢掉 counter，就等于只讲好处
            assert all(item.get("counter") for item in payload["knowledge"])

    def test_payload_stays_small(self):
        """事件是给"画一张卡"用的：知识库只带命中的几条，不是整本规则库。"""
        from engine.orchestrator.oneshot import _card_payload

        charts = _charts()
        for kind in ("bazi", "ziwei"):
            size = len(json.dumps(_card_payload(kind, charts[kind]), ensure_ascii=False))
            assert size < 6000, f"{kind} 负载 {size} 字节，超出预算"

    def test_knowledge_items_carry_the_display_shape_not_the_evidence_shape(self):
        """卡片带的是**展示形状**：7 个字段，不带 url / revision / quote / when。

        这条是 A4 之后补的护栏：新增条目让卡片负载从 ~4 KB 涨到 7.2 KB，
        原因就是当时把 `to_dict()`（证据形状）原样塞进事件。预算没变（6 KB），
        但**形状**也得钉住——否则下一次有人"顺手把证据也带上"，预算会再涨一次。
        """
        from engine.knowledge.schema import CARD_FIELDS
        from engine.orchestrator.oneshot import _card_payload

        charts = _charts()
        for kind in ("bazi", "ziwei"):
            items = _card_payload(kind, charts[kind])["knowledge"]
            assert items
            for item in items:
                assert set(item) == set(CARD_FIELDS), (kind, sorted(item))
                assert "evidence" not in item and "when" not in item
                # 悬停要用的三样必须都在：读法、依据档、失效条件
                assert item["claim"] and item["level"] and item["counter"]
                # 出处细节留在 /api/knowledge 与 /knowledge 页，卡片不带
                assert "quote" not in json.dumps(item, ensure_ascii=False)
                assert "revision" not in json.dumps(item, ensure_ascii=False)

    def test_tarot_and_zodiac_payloads_keep_their_own_shape(self):
        from engine.orchestrator.oneshot import _card_payload

        assert "knowledge" not in (_card_payload("zodiac", {"sign": "白羊"}) or {})
        assert _card_payload("tarot", {"draw": {}}) is None
