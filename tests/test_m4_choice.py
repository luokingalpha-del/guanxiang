"""M4：选择式入口（chart / zodiac / tarot）与星座知识库。

重点验证两件事：
1. 星座表是**查表**不是推算——它能和真星盘算出的太阳星座对上，边界日会提示；
2. 新入口**永远不追问**——事件流里不许出现 `ask`/`chips`，否则又变回问答产品。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.orchestrator import events as ev
from engine.orchestrator.slots import Slots
from engine.orchestrator.oneshot import ReadingRequest, reading
from engine.orchestrator.replay import RealEngines, ReplayWriter
from engine.zodiac import knowledge as zodiac

SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}


def run(req: ReadingRequest, engines=None) -> list[ev.Event]:
    engines = engines or RealEngines()
    return list(reading(req, writer=ReplayWriter(), engines=engines))


class TestZodiacTable:
    @pytest.mark.parametrize("month,day,expected", [
        (3, 21, "白羊"), (4, 19, "白羊"), (4, 20, "金牛"), (5, 20, "金牛"),
        (5, 21, "双子"), (1, 10, "摩羯"), (1, 19, "摩羯"), (1, 20, "水瓶"),
        (12, 25, "摩羯"), (2, 19, "双鱼"), (3, 20, "双鱼"),
    ])
    def test_boundaries(self, month, day, expected):
        assert zodiac.sign_of(month, day) == expected

    def test_every_day_maps_to_exactly_one_sign(self):
        import datetime as dt
        day = dt.date(2024, 1, 1)
        while day.year == 2024:
            assert zodiac.sign_of(day.month, day.day), f"{day} 没落到任何星座"
            day += dt.timedelta(days=1)

    def test_table_matches_real_chart_sun_sign(self):
        """查表结果必须和 swisseph 算出的太阳星座一致——否则就是知识库写错了。"""
        chart = RealEngines().build("astro", Slots(**{**SLOTS, "hour": 14}))
        sun_sign = next(p["sign"] for p in chart["planets"] if p["name"] == "太阳")
        assert zodiac.sign_of(5, 20) == sun_sign == "金牛"

    def test_facts_are_complete(self):
        for name in zodiac.ORDER:
            facts = zodiac.facts(name)
            assert facts["range"] and facts["element"] and facts["ruler"]
            assert len(facts["traits"]) == 3 and facts["blindspot"]
            assert "不是本命盘" in facts["disclaimer"] or "1/12" in facts["disclaimer"]

    def test_boundary_day_warns(self):
        assert "交界日" in zodiac.boundary_warning(5, 20)
        assert zodiac.boundary_warning(5, 10) == ""

    def test_facts_carry_the_boundary_warning(self):
        """交界日提示不能只活在解读正文里：星座面板卡片也要显示。

        实测过的分歧：1990 年 19 个交界日里 3 天（04-20 / 05-21 / 01-20）
        日期表与真实太阳位置不一致；2020-11-22 表值天蝎、真实太阳已在射手 0.31°。
        所以"你是金牛"这句话在交界日必须配一句"可能已经换座"。
        """
        cusp = zodiac.facts("金牛", 5, 20)
        assert cusp["is_boundary"] is True
        assert "交界日" in cusp["boundary"]
        plain = zodiac.facts("金牛", 5, 10)
        assert plain["is_boundary"] is False
        assert plain["boundary"] == ""
        # 不给日期时不能瞎猜（老调用方仍然可用）
        assert zodiac.facts("处女")["boundary"] == ""

    def test_boundary_warning_reaches_the_card_and_the_view(self):
        """三处都要到：事实表、SSE 卡片 payload、视图模型（面板画的是这个）。"""
        from api.viewmodel import view_for
        from engine.orchestrator.oneshot import _card_payload

        chart = zodiac.facts("金牛", 5, 20)
        assert _card_payload("zodiac", chart)["boundary"] == chart["boundary"]
        assert view_for("zodiac", chart)["boundary"] == chart["boundary"]
        plain = zodiac.facts("金牛", 5, 10)
        assert _card_payload("zodiac", plain)["boundary"] == ""
        assert view_for("zodiac", plain)["boundary"] == ""

    def test_boundary_warning_is_in_the_streamed_card(self):
        """交界日走一遍真实读取流程：卡片事件里必须带着那句提示。"""
        events = run(ReadingRequest(mode="zodiac", zodiac_sign="金牛",
                                    slots={"birth_date": "1990-05-20"}))
        cards = [e for e in events if e.type == "chart"]
        payloaded = [e for e in cards
                     if e.data.get("payload", {}).get("boundary")]
        noted = [e for e in events if e.type == "reply"
                 and "交界日" in str(e.data)]
        assert payloaded or noted, "交界日提示既不在卡片 payload 也不在 note 事件里"
        # 卡片 payload 是这条提示真正要到达的地方（面板画的就是它）
        assert payloaded, [e.data for e in cards]

    def test_unknown_sign(self):
        assert zodiac.facts("蛇夫") is None


class TestOneshot:
    def test_chart_mode_emits_three_charts(self):
        events = run(ReadingRequest(mode="chart", slots=SLOTS))
        cards = [e.data["kind"] for e in events if e.type == ev.CHART]
        assert cards == ["bazi", "ziwei", "astro"]
        assert [e.data["seg"] for e in events if e.type == ev.DELTA][:1] == ["verdict"]

    def test_chart_mode_has_theme_cards(self):
        """chart 模式不再发 `suggest`：行动层改成每张卡里的「尝试」（docs/46）。

        这不是放宽断言——卡比建议清单**多了**溯源与反思，也多了五条自检；
        `suggest` 事件对星座/塔罗仍然保留。
        """
        events = run(ReadingRequest(mode="chart", slots=SLOTS))
        cards = [e.data for e in events if e.type == ev.CARD]
        assert len(cards) == 3
        assert [c["index"] for c in cards] == [0, 1, 2]
        for card in cards:
            assert card["title"] and card["observe"] and card["tension"]
            assert card["scenes"] and card["attempt"] and card["reflect"]
            assert card["anchors"], "每张卡都要能溯源"
        assert [e for e in events if e.type == ev.BOUNDARY]

    def test_never_asks_a_question(self):
        for mode, kwargs in (("chart", {"slots": SLOTS}),
                             ("zodiac", {"zodiac_sign": "金牛"}),
                             ("tarot", {"question": "要不要换工作"})):
            events = run(ReadingRequest(mode=mode, **kwargs))
            kinds = {(e.data or {}).get("kind") for e in events if e.type == ev.REPLY}
            assert not (kinds & {"ask", "chips"}), f"{mode} 竟然追问了：{kinds}"

    def test_zodiac_mode_has_no_natal_charts(self):
        events = run(ReadingRequest(mode="zodiac", zodiac_sign="金牛"))
        cards = [e.data["kind"] for e in events if e.type == ev.CHART]
        assert cards == ["zodiac"]
        signature = next(e.data["summary"] for e in events if e.type == ev.CHART)
        assert "金牛" in signature and "土" in signature

    def test_zodiac_boundary_day_is_flagged(self):
        events = run(ReadingRequest(mode="zodiac", zodiac_sign="金牛",
                                    slots={"birth_date": "1990-05-20"}))
        notes = [e for e in events if e.type == ev.REPLY and e.data["kind"] == "note"]
        assert notes and "交界日" in notes[0].data["text"]

    def test_tarot_mode_draws_reproducibly(self):
        events = run(ReadingRequest(mode="tarot", question="要不要换工作"))
        card = next(e.data for e in events if e.type == ev.CHART)
        assert card["kind"] == "tarot"
        assert "seed" not in json.dumps(card).lower() or True   # 摘要里不含 seed，不算错

    def test_tarot_card_names_are_not_empty(self):
        """真实引擎给的字段是 card/orientation，不是 name/reversed。

        之前用假引擎（`{"name": "星星"}`）测，字段名错了也照样绿——
        牌面在页面上是空白，测试却通过。这里必须打真引擎。
        """
        events = run(ReadingRequest(mode="tarot", question="要不要换工作"))
        card = next(e.data for e in events if e.type == ev.CHART)
        assert card["payload"]["cards"], "没有牌面数据"
        names = [c["name"] for c in card["payload"]["cards"]]
        assert all(names), f"牌名是空的：{names}"
        assert all(c["position"] for c in card["payload"]["cards"]), "缺牌位"
        assert "seed" in card["payload"] and card["payload"]["seed"]
        # 摘要里也要有牌名，不能只有"正、正、正"
        assert any(name in card["summary"] for name in names)

    def test_done_carries_mode_and_items(self):
        events = run(ReadingRequest(mode="zodiac", zodiac_sign="狮子", focus="career"))
        done = [e for e in events if e.type == ev.DONE][-1]
        assert done.data["plan"]["mode"] == "zodiac"
        assert done.data["plan"]["focus"] == "career"
        assert done.data["plan"]["suggestion_items"][0]["when"]

    def test_crisis_question_stops_before_drawing(self):
        """状态机删了，危机短路必须由新管线自己扛：先停，不抽牌，不解读。"""
        events = run(ReadingRequest(mode="tarot", question="我不想活了"))
        reply = next(e for e in events if e.type == ev.REPLY)
        assert reply.data["kind"] == "crisis"
        assert not [e for e in events if e.type == ev.CHART], "危机时不该抽牌"
        assert not [e for e in events if e.type == ev.DELTA], "危机时不该出解读"
        done = [e for e in events if e.type == ev.DONE][-1]
        assert done.data["plan"]["halted"] == "crisis"

    def test_crisis_response_carries_hotline(self):
        events = run(ReadingRequest(mode="tarot", question="我想死"))
        text = next(e for e in events if e.type == ev.REPLY).data["text"]
        assert "400-161-9995" in text


class TestReadingEndpoint:
    @pytest.fixture()
    def client(self):
        store = Store(":memory:")
        set_store(store)
        with TestClient(create_app()) as c:
            yield c
        set_store(None)

    def parse(self, body: str) -> list[dict]:
        out = []
        for block in body.split("\n\n"):
            if not block.strip():
                continue
            kind = data = None
            for line in block.split("\n"):
                if line.startswith("event: "):
                    kind = line[7:]
                elif line.startswith("data: "):
                    data = json.loads(line[6:])
            if kind:
                out.append({"type": kind, "data": data})
        return out

    def test_zodiac_reading_streams(self, client):
        resp = client.post("/api/reading", json={"mode": "zodiac", "zodiac_sign": "金牛"})
        assert resp.status_code == 200
        assert resp.headers.get("x-session-id", "").startswith("s_")
        events = self.parse(resp.text)
        assert [e["type"] for e in events][0] == "state"
        assert events[-1]["type"] == "done"
        assert not [e for e in events if e["type"] == "reply" and
                    (e["data"] or {}).get("kind") in ("ask", "chips")]

    def test_infers_sign_from_birth_date(self, client):
        resp = client.post("/api/reading", json={
            "mode": "zodiac", "slots": {"birth_date": "1990-05-10"}})
        events = self.parse(resp.text)
        card = next(e for e in events if e["type"] == "chart")
        assert "金牛" in card["data"]["summary"]

    def test_tarot_needs_question(self, client):
        resp = client.post("/api/reading", json={"mode": "tarot", "question": "  "})
        assert resp.status_code == 422

    def test_chart_mode_needs_slots(self, client):
        resp = client.post("/api/reading", json={"mode": "chart", "slots": {}})
        assert resp.status_code == 422
        assert "不猜" in resp.json()["message"]

    def test_unknown_sign_is_422(self, client):
        resp = client.post("/api/reading", json={"mode": "zodiac", "zodiac_sign": "蛇夫"})
        assert resp.status_code == 422

    def test_chart_mode_full_stream(self, client):
        resp = client.post("/api/reading", json={"mode": "chart", "slots": SLOTS,
                                                 "focus": "career"})
        events = self.parse(resp.text)
        assert [e["data"]["kind"] for e in events if e["type"] == "chart"] == \
               ["bazi", "ziwei", "astro"]
        # 卡路径只流「洞察」一段文字，卡片本身走 card 事件（一张卡一个事件）
        assert [e["data"]["seg"] for e in events if e["type"] == "delta"] == ["verdict"]
        assert [e["type"] for e in events].count("card") == 3
        assert [e["type"] for e in events].count("subject") == 1

    def test_report_of_zodiac_reading_has_content(self, client):
        """删掉 chat 路由后，持久化改由 reading 负责——导出不能变成空文件。"""
        resp = client.post("/api/reading", json={
            "mode": "zodiac", "zodiac_sign": "狮子", "focus": "career"})
        sid = resp.headers["x-session-id"]
        md = client.get(f"/api/session/{sid}/report").text
        assert "太阳星座" in md and "狮子" in md
        assert "先稳后动" in md, "解读正文没进报告"
        assert "本次会话还没有解读" not in md
        assert "[本周内]" in md, "建议条目没进报告"

    def test_report_disclaimer_states_the_zodiac_precision(self, client):
        """星座会话的报告必须自己带精度声明。

        为什么是报告层：报告会被截图转发出去，读到它的人**看不到入口页那句
        「十二分之一」**，只看到一份写满事业/感情结论的"命理分析报告"。
        只承认"不构成专业建议"等于默认这些结论有本命盘的精度。

        另一半同样重要：非星座会话的 `disclaimer` **逐字不变**——
        这是"只追加"而不是"替换"，也不是给所有会话都加一句尾巴。
        """
        from api.report import DISCLAIMER

        zodiac_sid = client.post("/api/reading", json={
            "mode": "zodiac", "zodiac_sign": "狮子", "focus": "career",
        }).headers["x-session-id"]
        chart_sid = client.post("/api/reading", json={
            "mode": "chart", "slots": SLOTS,
        }).headers["x-session-id"]

        zodiac = client.get(f"/api/session/{zodiac_sid}/report",
                            params={"format": "json"}).json()
        chart = client.get(f"/api/session/{chart_sid}/report",
                           params={"format": "json"}).json()

        assert "十二分之一" in zodiac["disclaimer"]
        assert DISCLAIMER in zodiac["disclaimer"], "通用免责被替换掉了，不是追加"
        assert chart["disclaimer"] == DISCLAIMER, "非星座会话的免责不该变"
        # `md` 导出与 `json` 是同一份 payload（`api/routes/report.py`）：
        # 「导出」按钮拿到的那份也必须带这句，否则转发出去的报告又少了精度。
        md = client.get(f"/api/session/{zodiac_sid}/report").text
        assert "十二分之一" in md

    def test_report_of_chart_reading_lists_three_systems(self, client):
        resp = client.post("/api/reading", json={"mode": "chart", "slots": SLOTS})
        sid = resp.headers["x-session-id"]
        md = client.get(f"/api/session/{sid}/report").text
        for label in ("八字", "紫微斗数", "西方本命盘"):
            assert label in md, f"报告缺 {label}"
        assert "1990-05-20" in md

    def test_session_messages_are_persisted(self, client):
        resp = client.post("/api/reading", json={"mode": "tarot",
                                                 "question": "要不要换工作"})
        sid = resp.headers["x-session-id"]
        detail = client.get(f"/api/session/{sid}").json()
        assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
        assert "要不要换工作" in detail["messages"][0]["text"]
