"""API 层测试：SSE 契约、持久化、排盘/抽牌端点。

用 `TestClient` 打真实 ASGI app（不启真服务器），编排用回放写手，全程不联网。
重点验的是"前端拿到的事件序列"和"刷新后能不能恢复"，而不是框架自己好不好用。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store

FULL_INFO = "1990年5月20日下午2点半，男，北京"   # 仅作报告/盘面用例的输入


@pytest.fixture()
def client():
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as c:
        c.store = store          # 方便断言落库
        yield c
    set_store(None)


def parse_sse(body: str) -> list[dict]:
    """把 text/event-stream 正文解析成 [{type,data}]。"""
    events = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        etype = None
        data = None
        for line in block.split("\n"):
            if line.startswith("event: "):
                etype = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if etype:
            events.append({"type": etype, "data": data})
    return events


def start(client) -> str:
    created = client.post("/api/session", json={}).json()
    return created["id"]



class TestBasics:
    def test_health(self, client):
        assert client.get("/api/health").json()["ok"] is True

    def test_create_and_fetch_session(self, client):
        sid = start(client)
        detail = client.get(f"/api/session/{sid}").json()
        assert detail["id"] == sid and detail["messages"] == []

    def test_unknown_session_404(self, client):
        assert client.get("/api/session/nope").status_code == 404
        assert client.delete("/api/session/nope").status_code == 404

    def test_delete_session(self, client):
        sid = start(client)
        assert client.delete(f"/api/session/{sid}").status_code == 200
        assert client.get(f"/api/session/{sid}").status_code == 404


class TestChatPathRemoved:
    """对话路径已删除（M4 决定）：入口不存在，也不再有追问事件。"""

    def test_chat_endpoint_is_gone(self, client):
        resp = client.post("/api/chat", json={"session_id": "s_x", "text": "你好"})
        assert resp.status_code == 404

    def test_no_ask_or_chips_events_anywhere(self, client):
        events = parse_sse(client.post("/api/reading", json={
            "mode": "zodiac", "zodiac_sign": "金牛"}).text)
        kinds = {(e["data"] or {}).get("kind") for e in events if e["type"] == "reply"}
        assert not (kinds & {"ask", "chips"})

class TestChartEndpoint:
    def test_builds_three_charts(self, client):
        resp = client.post("/api/chart", json={
            "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                      "time_precision": "L0", "gender": "male", "birthplace": "北京"}})
        assert resp.status_code == 200
        payload = resp.json()
        assert [c["kind"] for c in payload] == ["bazi", "ziwei", "astro"]
        assert "庚午" in payload[0]["chart"]["pillars"]["year"]["ganzhi"]
        # 1990-05-20 在中国夏令时期间（+09:00，engine/common/timezone.py），
        # 钟表 14:30 对应 UTC 05:30，上升落处女；按固定 +08:00 算才会得到天秤。
        assert payload[2]["chart"]["angles"]["上升"]["sign"] == "处女"

    def test_ziwei_view_carries_the_liunian_block(self, client):
        """流年早就在算、也一直在给模型看；视图层曾长期不发，导致"报告谈流年、盘面查不到"。"""
        resp = client.post("/api/chart", json={
            "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                      "time_precision": "L0", "gender": "male", "birthplace": "北京"},
            "kinds": ["ziwei"]})
        assert resp.status_code == 200
        liunian = resp.json()[0]["view"]["liunian"]
        assert liunian is not None
        assert len(liunian["year_ganzhi"]) == 2
        assert liunian["soul"]["branch"] and liunian["soul"]["natal_palace"]
        assert [h["kind"] for h in liunian["sihua"]] == ["禄", "权", "科", "忌"]
        assert all(h["star"] for h in liunian["sihua"])
        assert "农历正月初一" in liunian["note"]

    def test_missing_birth_info_is_422(self, client):
        resp = client.post("/api/chart", json={"slots": {"birth_date": None}})
        assert resp.status_code == 422

    def test_unknown_city_is_422_not_silent(self, client):
        resp = client.post("/api/chart", json={
            "slots": {"birth_date": "1990-05-20", "gender": "male",
                      "birthplace": "火星城"}, "kinds": ["astro"]})
        assert resp.status_code == 422
        assert "坐标" in resp.json()["message"]


class TestDrawEndpoint:
    def test_draw_shows_seed_and_time_factor(self, client):
        resp = client.post("/api/draw", json={"question": "要不要换工作", "spread": "three"})
        assert resp.status_code == 200
        body = resp.json()
        assert isinstance(body["seed"], int)
        assert body["time_factor"] in ("morning", "afternoon", "night")
        assert body["cards"]
        assert str(body["seed"]) in body["reproduce_url"]

    def test_reproduce_returns_same_cards(self, client):
        first = client.post("/api/draw", json={"question": "要不要换工作",
                                               "spread": "three", "seed": 424242,
                                               "time_factor": "night"}).json()
        again = client.get(f"/api/draw/424242?spread=three&time_factor=night"
                           f"&question=要不要换工作").json()
        assert again["cards"] == first["cards"]
        assert again["seed"] == 424242

    def test_bad_seed_rejected(self, client):
        assert client.post("/api/draw", json={"question": "x", "seed": -1}).status_code == 422
