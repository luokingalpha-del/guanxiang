"""出生地查不到时，错误必须是**可行动**的，而不是伪装成"可以重试"。

背景（实测）：`engine/orchestrator/replay.py` 原先抛裸 `LookupError`，
`api/routes/reading.py` 的兜底把它包成

    event: error  {"code":"reading_failed","message":"生成中断（LookupError），可以重试","retryable":true}

于是用户看到"可以重试"，但重试一万次也不会成功——缺的是坐标数据，不是运气。
这个文件守住三件事：

1. 未知出生地在**开流之前**就被拦下（HTTP 422），不进 SSE；
2. 文案里说清"缺坐标"以及"怎么办"；
3. `LookupError` 这个实现细节不出现在任何用户可见响应里。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store


@pytest.fixture()
def client():
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as c:
        c.store = store
        yield c
    set_store(None)


BASE_SLOTS = {
    "birth_date": "1990-05-20", "hour": 14, "minute": 30,
    "time_precision": "L0", "gender": "male", "calendar_type": "solar",
}


class TestUnknownPlaceOnReading:
    def test_unknown_place_is_422_before_stream(self, client):
        resp = client.post("/api/reading", json={
            "mode": "chart",
            "slots": {**BASE_SLOTS, "birthplace": "火星城"},
        })
        assert resp.status_code == 422
        detail = resp.json()["message"]
        assert "火星城" in detail          # 说清是哪个地名不行
        assert "坐标" in detail            # 说清缺什么
        assert "经纬度" in detail          # 用户语言
        assert "重试" not in detail        # 不许再骗人重试

    def test_error_never_leaks_class_names(self, client):
        resp = client.post("/api/reading", json={
            "mode": "chart",
            "slots": {**BASE_SLOTS, "birthplace": "火星城"},
        })
        body = resp.text
        for leaked in ("LookupError", "Traceback", "ChartInputError"):
            assert leaked not in body

    def test_missing_place_says_why(self, client):
        resp = client.post("/api/reading", json={
            "mode": "chart", "slots": {**BASE_SLOTS, "birthplace": ""}})
        assert resp.status_code == 422
        assert "出生地" in resp.json()["message"]

    def test_no_session_created_for_bad_place(self, client):
        created: list[str] = []
        original = client.store.create_session

        def spy(*args, **kwargs):
            created.append("x")
            return original(*args, **kwargs)

        client.store.create_session = spy
        client.post("/api/reading", json={
            "mode": "chart", "slots": {**BASE_SLOTS, "birthplace": "火星城"}})
        # 校验发生在落库之前：无效输入不该在库里留下空会话
        assert created == []


class TestOtherModesUnaffected:
    def test_tarot_needs_no_place(self, client):
        resp = client.post("/api/reading", json={
            "mode": "tarot", "question": "今年适合换工作吗", "spread": "three"})
        assert resp.status_code == 200

    def test_zodiac_needs_no_place(self, client):
        resp = client.post("/api/reading", json={
            "mode": "zodiac", "zodiac_sign": "金牛"})
        assert resp.status_code == 200


class TestChartEndpointContract:
    def test_chart_endpoint_also_actionable(self, client):
        resp = client.post("/api/chart", json={
            "slots": {**BASE_SLOTS, "birthplace": "火星城"}, "kinds": ["astro"]})
        assert resp.status_code == 422
        body = resp.json()
        # 3.2 之后「说什么」和「怎么办」分成 message / hint 两个字段
        assert "坐标" in body["message"]
        assert "换一个城市名" in body["hint"]
        assert body["field"] == "birthplace"
        assert "LookupError" not in resp.text