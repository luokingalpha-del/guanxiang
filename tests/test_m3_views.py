"""视图模型与报告导出的测试。

视图模型这层必须测，因为它写死了"哪个地支在 4×4 的哪一格"——
画错了用户未必说得出哪里不对，但整张盘就是错的。
"""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.report import build_report, build_report_sections
from api.store import Store, set_store
from api.viewmodel import (BRANCH_GRID, astro_view, bazi_view, sanfang,
                           view_for, ziwei_view)
from engine.orchestrator.slots import Slots
from engine.orchestrator.replay import RealEngines
from engine.ziwei.liunian import attach_liunian

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30,
              time_precision="L0", gender="male", birthplace="北京")


@pytest.fixture(scope="module")
def charts() -> dict:
    engines = RealEngines()
    return {kind: engines.build(kind, SLOTS) for kind in ("bazi", "ziwei", "astro")}


class TestZiweiGrid:
    def test_every_palace_lands_on_a_distinct_cell(self, charts):
        view = ziwei_view(charts["ziwei"])
        cells = [(c["row"], c["col"]) for c in view["cells"]]
        assert len(cells) == 12 and len(set(cells)) == 12

    def test_corners_match_traditional_layout(self):
        assert BRANCH_GRID["巳"] == (0, 0) and BRANCH_GRID["申"] == (0, 3)
        assert BRANCH_GRID["寅"] == (3, 0) and BRANCH_GRID["亥"] == (3, 3)

    def test_soul_palace_is_where_the_chart_says(self, charts):
        view = ziwei_view(charts["ziwei"])
        soul = [c for c in view["cells"] if c["is_soul"]]
        assert len(soul) == 1
        assert soul[0]["branch"] == charts["ziwei"]["core"]["soul_branch"] == "戌"
        assert (soul[0]["row"], soul[0]["col"]) == (2, 3)

    def test_soul_palace_stars(self, charts):
        view = ziwei_view(charts["ziwei"])
        soul = next(c for c in view["cells"] if c["is_soul"])
        assert [s["name"] for s in soul["major"]] == ["天机", "天梁"]

    def test_adjective_stars_and_twelve_gods_reach_the_view(self, charts):
        """38 杂曜与长生/博士十二神算了很久但一直没画出来——
        "用户看不见的深度等于没有深度"。这里钉住它们确实进了视图。"""
        view = ziwei_view(charts["ziwei"])
        assert any(c["adjective"] for c in view["cells"]), "十二宫一颗杂曜都没有不可能"
        assert all(c["changsheng"] and c["boshi"] for c in view["cells"])

    def test_ziwei_knowledge_reaches_the_view(self, charts):
        view = ziwei_view(charts["ziwei"])
        assert view["knowledge"]
        assert all(item["id"] and item["claim"] and item["counter"]
                   for item in view["knowledge"])

    def test_year12_reaches_the_view(self, charts):
        """将前/岁前十二神：只按生年支定，每宫各一颗，必须进视图。"""
        view = ziwei_view(charts["ziwei"])
        assert all(c["jiangqian"] and c["suiqian"] for c in view["cells"])
        assert len({c["jiangqian"] for c in view["cells"]}) == 12
        assert len({c["suiqian"] for c in view["cells"]}) == 12

    def test_flow_stars_reach_the_view(self, charts):
        """流曜只随流年干支变，界面要能逐颗查到落宫与本命宫名。"""
        view = ziwei_view(attach_liunian(charts["ziwei"], date(2026, 6, 1)))
        flow = view["liunian"]["flow_stars"]
        assert len(flow) == 11
        assert {item["name"] for item in flow} >= {"流昌", "流曲", "流禄", "流羊", "流陀", "年解"}
        assert all(item["branch"] and item["palace"] for item in flow)

    def test_liunian_is_none_until_the_chart_has_it(self, charts):
        """视图层不自己算流年：盘上没有就是 None，界面据此不画这一块。"""
        assert ziwei_view(charts["ziwei"])["liunian"] is None

        view = ziwei_view(attach_liunian(charts["ziwei"], date(2026, 6, 1)))
        liunian = view["liunian"]
        assert liunian["solar"] == "2026-06-01"
        assert liunian["year_ganzhi"] and liunian["nominal_age"]
        assert liunian["soul"]["natal_palace"]
        # 流年四化四颗都要落到具体宫位（口径差异时会进 warnings，此时 palace 为空）
        assert len(liunian["sihua"]) == 4
        for item in liunian["sihua"]:
            assert item["kind"] in ("禄", "权", "科", "忌") and item["star"]
            if not item["palace"]:
                assert liunian["warnings"]

    def test_sihua_is_attached_to_stars(self, charts):
        view = ziwei_view(charts["ziwei"])
        tagged = {s["name"]: s["mutagen"] for c in view["cells"]
                  for s in c["major"] + c["minor"] if s["mutagen"]}
        assert tagged.get("太阳") == "禄"
        assert tagged.get("天同") == "忌"

    def test_sanfang_four_palaces(self):
        assert sanfang("戌") == ["戌", "寅", "午", "辰"]

    def test_sanfang_flag_set_on_four_cells(self, charts):
        view = ziwei_view(charts["ziwei"])
        assert sum(1 for c in view["cells"] if c["sanfang"]) == 4

    def test_palace_without_stars_is_kept(self, charts):
        """空宫也要画出来（借对宫看），不然用户会以为漏了。"""
        view = ziwei_view(charts["ziwei"])
        empty = [c for c in view["cells"] if not c["major"]]
        assert empty and all(c["palace"] for c in empty)


class TestAstroView:
    def test_angles_rounded_to_two_decimals(self, charts):
        view = astro_view(charts["astro"])
        # 1986–1991 夏令时修正后，1990-05-20 14:30 的上升是处女座（见
        # tests/test_historical_timezone.py），不再是历史上的天秤 1.25°。
        assert view["angles"]["上升"]["sign"] == "处女"
        assert view["angles"]["上升"]["deg"] == pytest.approx(19.4, abs=0.2)

    def test_planets_carry_longitude_and_house(self, charts):
        view = astro_view(charts["astro"])
        sun = next(p for p in view["planets"] if p["name"] == "太阳")
        assert 58 < sun["lon"] < 60 and sun["house"] == 9
        assert all(0 <= p["lon"] < 360 for p in view["planets"])

    def test_cusps_are_twelve_and_ordered(self, charts):
        view = astro_view(charts["astro"])
        assert [c["house"] for c in view["cusps"]] == list(range(1, 13))

    def test_aspects_have_orb(self, charts):
        view = astro_view(charts["astro"])
        assert view["aspects"] and all(a["orb"] is not None for a in view["aspects"])

    def test_knowledge_reaches_the_view(self, charts):
        """星盘知识层（P5-81）：命中条目必须进视图，否则"数据在、界面看不见"。"""
        view = astro_view(charts["astro"])
        assert view["knowledge"], "样本盘应至少命中原典条目"
        for item in view["knowledge"]:
            assert item["id"].startswith("astro."), item
            assert item["claim"] and item["book"] and item["level"] == "通行说法"

    def test_view_for_attaches_judgments(self, charts):
        """`view_for()` 是解读页与报告页共用的通道：它必须把判据挂上。"""
        view = view_for("astro", charts["astro"])
        assert view["judgments"]
        assert {row["id"] for row in view["judgments"]} == {
            item["id"] for item in view["knowledge"]}


class TestBaziView:
    def test_four_pillars(self, charts):
        view = bazi_view(charts["bazi"])
        assert [p["label"] for p in view["pillars"]] == ["年柱", "月柱", "日柱", "时柱"]
        assert view["pillars"][0]["ganzhi"] == "庚午"
        assert view["missing_hour"] is False

    def test_strength_and_pattern_are_actually_filled(self, charts):
        """这两个字段曾经一直是空串：视图层读的是 `level` / `name`，引擎给的是
        `verdict` / `selected`。`.get(..., "")` 不报错，界面就静默少了两行——
        数据在、视图在、就是不显示。断言"非空"才能挡住这类键名漂移。
        """
        view = bazi_view(charts["bazi"])
        assert view["strength"] == charts["bazi"]["day_master_strength"]["verdict"] == "身弱"
        assert view["pattern"] == charts["bazi"]["pattern"]["selected"] == "伤官格"

    def test_relations_are_flattened_with_a_readable_label(self, charts):
        view = bazi_view(charts["bazi"])
        assert view["relations"], "这张盘有四柱关系，不该是空列表"
        for item in view["relations"]:
            assert item["group"] in ("天干", "地支")
            assert item["kind_label"], "界面要显示中文关系名，不能只给 he/chong 这类键"
            assert item["at"] and item["text"]

    def test_shensha_separates_hits_from_checked_but_absent(self, charts):
        view = bazi_view(charts["bazi"])
        shensha = view["shensha"]
        assert shensha["hits"] and all(h["name"] and h["basis"] for h in shensha["hits"])
        # 未命中的也要发出来：它证明"查过没中"，界面折叠显示
        assert shensha["absent"] and not set(shensha["absent"]) & {
            h["name"] for h in shensha["hits"]}

    def test_shensha_note_is_reader_facing(self, charts):
        """引擎那份 note 是给模型看的（点名 JSON 字段 `basis`），搬到界面上就是机器语法。"""
        note = bazi_view(charts["bazi"])["shensha"]["note"]
        assert note and "`" not in note and "basis" not in note

    def test_knowledge_reaches_the_view(self, charts):
        view = bazi_view(charts["bazi"])
        assert view["knowledge"], "八字这盘应至少命中一条知识库条目"
        for item in view["knowledge"]:
            assert item["id"] and item["claim"] and item["counter"] and item["level"]
            assert item["book"], "依据只到书名，但书名不能空"

    def test_pattern_caveats_reach_the_view(self):
        """定格存疑必须跟到界面（P5-73）：引擎给了 `pattern.caveats`，视图不搬就等于没判。

        用一张真有存疑的盘（戊辰 戊午 癸卯 己未：午与时未六合、癸与戊合）。
        """
        from tests.conftest import build_bazi_chart

        chart = build_bazi_chart({"birth": {"year": 1988, "month": 6, "day": 17,
                                            "hour": 14, "minute": 0},
                                  "gender": "male", "time_precision": "L0"})
        raw = chart["pattern"]["caveats"]
        view = bazi_view(chart)
        assert view["pattern_caveats"] == raw, "视图层不许改写或概括引擎的存疑原话"
        assert any("六合" in item for item in view["pattern_caveats"])

    def test_no_caveats_means_no_key(self, charts):
        """没有存疑就不加这个键：空的「定格存疑」块会让人以为没判完。"""
        chart = charts["bazi"]
        assert not (chart.get("pattern") or {}).get("caveats")
        assert "pattern_caveats" not in bazi_view(chart)

    def test_hour_missing_degrades_honestly(self, charts):
        """不知时辰时只出三柱，并显式标记——不是画一根空柱。"""
        engines = RealEngines()
        slots = Slots(birth_date="1990-05-20", hour=None, time_precision="L3",
                      gender="male", birthplace="北京")
        view = bazi_view(engines.build("bazi", slots))
        assert len(view["pillars"]) == 3 and view["missing_hour"] is True

    def test_dayun_list_is_capped(self, charts):
        assert 1 <= len(bazi_view(charts["bazi"])["dayun"]) <= 8

    def test_view_for_unknown_kind(self):
        assert view_for("nope", {}) is None


class TestReport:
    def _messages(self):
        return [
            {"role": "user", "text": "我该不该换工作"},
            {"role": "assistant", "text": "<<<结论>>>\n你今年是被推着走的。"},
            {"role": "user", "text": "那下半年呢"},
        ]

    def test_report_has_four_sections(self, charts):
        """四段固定：能量总览 / 底牌 / 破局 / 金句，外加出生信息与免责。"""
        text = build_report(session_id="s_1", slots=SLOTS.to_dict(), charts=charts,
                            summaries={"bazi": "庚午 辛巳 乙酉 癸未"},
                            messages=self._messages(),
                            suggestions=[{"when": "两周内", "do": "约主管聊",
                                          "verify": "他给了明确态度"}])
        for heading in ("## 出生信息", "## 能量总览", "## 底牌",
                        "## 破局", "## 今日金句", "不构成医疗"):
            assert heading in text
        # 总览每行都要标出处，否则"这条结论来自哪个体系"无从追溯
        assert "| 项目 | 内容 | 出处 |" in text
        assert "八字" in text.split("## 能量总览")[1].split("## 底牌")[0]

    def test_report_overview_rows_carry_source(self, charts):
        report = build_report_sections(session_id="s", slots=SLOTS.to_dict(),
                                       charts=charts, summaries={}, messages=[],
                                       suggestions=[])
        rows = report["sections"][0]["rows"]
        assert rows and all(r["from"] in {"bazi", "ziwei", "astro", "tarot"} for r in rows)
        assert {r["from"] for r in rows} == {"bazi", "ziwei", "astro"}

    def test_golden_line_always_has_basis(self, charts):
        """金句必须能指回字段；拼不出依据时宁可不给。"""
        line = build_report_sections(session_id="s", slots={}, charts=charts,
                                     summaries={}, messages=[],
                                     suggestions=[])["sections"][3]
        assert line["id"] == "line" and line["text"]
        assert line["basis"] and line["from"]
        empty = build_report_sections(session_id="s", slots={}, charts={},
                                      summaries={}, messages=[],
                                      suggestions=[])["sections"][3]
        assert empty["text"] == "" and empty["basis"] == []

    def test_report_pairs_q_and_a_only(self, charts):
        text = build_report(session_id="s", slots={}, charts={}, summaries={},
                            messages=self._messages(), suggestions=[])
        assert "**Q：我该不该换工作**" in text
        # 末尾没有回答的提问也要出现，否则用户会以为那句被吞了
        assert "**Q：那下半年呢**" in text and "（这条还没答" in text

    def test_advice_lines_are_not_repeated_in_base(self, charts):
        """截图里发现的重复：正文一段编号建议 + 「破局」段一模一样的三条。

        建议只该在一处出现。切掉的判据是「编号 + 方括号时间窗」——
        依据里偶尔也用 `1.` 起句，不能一并切掉。
        """
        messages = [
            {"role": "user", "text": "我该不该换工作", "events": []},
            {"role": "assistant",
             "text": ("乙木身弱，宜借力[八字.日主.强弱=身弱]。\n"
                      "1. [2026-11-25 至 2026-12-08] 每天记一行\n"
                      "2. [2026-12-01 至 2026-12-15] 找一个人开口求助"),
             "events": [{"type": "delta", "data": {"seg": "verdict"}}]},
        ]
        report = build_report_sections(
            session_id="s", slots={}, charts=charts, summaries={}, messages=messages,
            suggestions=[{"when": "2026-11-25 至 2026-12-08", "do": "每天记一行",
                          "verify": "数出比例"}])
        base = [s for s in report["sections"] if s["id"] == "base"][0]
        answer = [b for b in base["blocks"] if b["type"] == "qa"][0]["answer"]
        assert "每天记一行" not in answer, "建议在正文里又出现了一次"
        assert "乙木身弱" in answer, "判断句不该被连带切掉"

    def test_info_gathering_turn_is_not_listed_as_question(self):
        """喂出生信息的那一轮不是提问，报告里不该出现「Q：1990年…」。"""
        messages = [
            {"role": "user", "text": "1990年5月20日下午2点半，男，北京", "events": []},
            {"role": "assistant", "text": "想先看哪个方向？",
             "events": [{"type": "reply", "data": {"kind": "chips"}}]},
            {"role": "user", "text": "我该不该换工作", "events": []},
            {"role": "assistant", "text": "结论正文",
             "events": [{"type": "delta", "data": {"seg": "verdict"}}]},
        ]
        text = build_report(session_id="s", slots={}, charts={}, summaries={},
                            messages=messages, suggestions=[])
        assert "1990年5月20日" not in text.split("## 底牌")[1]
        assert "**Q：我该不该换工作**" in text

    def test_report_without_charts_says_so(self):
        text = build_report(session_id="s", slots={}, charts={}, summaries={},
                            messages=[], suggestions=[])
        assert "尚未排盘" in text and "还没有解读" in text


class TestEndpoints:
    @pytest.fixture()
    def client(self):
        store = Store(":memory:")
        set_store(store)
        with TestClient(create_app()) as c:
            c.store = store
            yield c
        set_store(None)

    def _session_with_charts(self, client) -> str:
        """走选择式入口起一次三盘解读，拿回它的会话 id（对话端点已删除）。"""
        resp = client.post("/api/reading", json={
            "mode": "chart", "focus": "career",
            "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                      "time_precision": "L0", "gender": "male", "birthplace": "北京"}})
        assert resp.status_code == 200
        return resp.headers["x-session-id"]

    def test_chart_endpoint_returns_view(self, client):
        resp = client.post("/api/chart", json={
            "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                      "time_precision": "L0", "gender": "male", "birthplace": "北京"},
            "kinds": ["ziwei"]})
        body = resp.json()[0]
        assert len(body["view"]["cells"]) == 12
        assert body["view"]["center"]["soul_branch"] == "戌"

    def test_report_download(self, client):
        sid = self._session_with_charts(client)
        resp = client.get(f"/api/session/{sid}/report")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/markdown")
        assert "attachment" in resp.headers["content-disposition"]
        assert "## 能量总览" in resp.text and "## 今日金句" in resp.text

    def test_report_json_includes_suggestions(self, client):
        sid = self._session_with_charts(client)
        body = client.get(f"/api/session/{sid}/report?format=json").json()
        # 三盘都要进报告；塔罗是另一个入口，不在这条链上
        charts = body["appendix"]["charts"]
        assert {"astro", "bazi", "ziwei"} <= set(charts)
        assert body["meta"]["kinds"] == sorted(charts), "列表顺序必须稳定"
        # 主题卡是新一轮的输出契约（docs/46）：报告里多一节「主题卡」，
        # 行动层由卡上的「尝试」派生，所以 markdown 里不再有单独的"一周内"建议行。
        assert {"overview", "base", "cards", "advice", "line"} == \
               {s["id"] for s in body["sections"]}
        cards = next(s for s in body["sections"] if s["id"] == "cards")
        assert cards["items"] and cards["items"][0]["attempt"]
        assert cards["boundary"], "边界声明必须进报告"
        assert "### " in body["markdown"], "主题卡没渲染进 markdown"

    def test_report_unknown_session(self, client):
        assert client.get("/api/session/nope/report").status_code == 404
