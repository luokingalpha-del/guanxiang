"""错误契约：所有对外错误只带五个键，且**能照着做**。

背景：这一层原先有三种说法——
`api/main.py` 有 `chart_input_error` / `engine_unavailable` / `internal` 三个 handler，
`answer.py` 直接拼 `code="llm_unavailable"`，
`reading.py` 再用兜底 `except Exception` 拼 `"生成中断（LookupError），可以重试"`。
同一件事三种形状，还漏了实现类名给用户看。

现在只有一个转换点：`engine/common/errors.py:describe`。
本文件守住三件事：
1. 形状恒定——`code / field / retryable / message / hint`，少一个就算 bug；
2. 语义正确——输入问题不可重试，模型/网络问题可重试；
3. 不泄漏实现——类名、堆栈、`LookupError` 这类字样不许出现在用户可见内容里。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.common.errors import (ERROR_KEYS, ChartInputError,
                                  EngineUnavailableError, describe,
                                  error_payload)

BASE_SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
              "time_precision": "L0", "gender": "male", "calendar_type": "solar"}


@pytest.fixture()
def client():
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as c:
        c.store = store
        yield c
    set_store(None)


def assert_contract(payload: dict) -> None:
    assert set(payload) == set(ERROR_KEYS), f"键不齐：{sorted(payload)}"
    assert isinstance(payload["code"], str) and payload["code"]
    assert isinstance(payload["message"], str) and payload["message"].strip()
    assert isinstance(payload["retryable"], bool)
    assert payload["field"] is None or isinstance(payload["field"], str)
    assert payload["hint"] is None or isinstance(payload["hint"], str)
    for leaked in ("Traceback", "LookupError", "ChartInputError",
                   "EngineUnavailableError", "KeyError", "Exception"):
        assert leaked not in payload["message"], f"错误信息泄漏了实现：{payload['message']}"


class TestDescribe:
    def test_all_shapes_conform(self):
        samples = [
            describe(ChartInputError([{"field": "birthplace",
                                       "message": "出生地「火星城」查不到可用坐标（经纬度）",
                                       "hint": "换一个城市名试试"}])),
            describe(ChartInputError([{"field": "gender", "message": "缺性别"}])),
            describe(EngineUnavailableError("llm", "超时", code="llm_timeout", retryable=True)),
            describe(EngineUnavailableError("astro", "缺 pyswisseph")),
            describe(TimeoutError("读超时")),
            describe(RuntimeError("内部炸了")),
            error_payload("custom", "自定义"),
        ]
        for payload in samples:
            assert_contract(payload)

    def test_place_problem_is_not_retryable(self):
        payload = describe(ChartInputError([{
            "field": "birthplace", "message": "出生地「火星城」查不到可用坐标（经纬度）",
            "hint": "换一个城市名试试"}]))
        assert payload["code"] == "place_unknown"
        assert payload["field"] == "birthplace"
        assert payload["retryable"] is False, "缺数据重试一万次也没用"
        assert "换一个城市名" in payload["hint"]

    def test_other_input_problem(self):
        payload = describe(ChartInputError([{"field": "gender", "message": "缺性别"}]))
        assert payload["code"] == "invalid_input"
        assert payload["retryable"] is False

    def test_llm_timeout_is_retryable(self):
        payload = describe(EngineUnavailableError("llm", "模型服务响应超时",
                                                  code="llm_timeout", retryable=True))
        assert payload["code"] == "llm_timeout"
        assert payload["retryable"] is True
        assert payload["hint"]

    def test_missing_dependency_is_not_retryable(self):
        payload = describe(EngineUnavailableError("astro", "缺少 pyswisseph"))
        assert payload["code"] == "engine_unavailable"
        assert payload["retryable"] is False, "缺依赖重试没用，要装东西"

    def test_unexpected_exception_hides_class_name(self):
        payload = describe(RuntimeError("SQL 语句炸了"))
        assert payload["code"] == "engine_error"
        assert "SQL" not in payload["message"], "内部细节不该给用户看"
        assert payload["retryable"] is True


class TestHttpContract:
    def test_unknown_place(self, client):
        resp = client.post("/api/reading", json={
            "mode": "chart", "slots": {**BASE_SLOTS, "birthplace": "火星城"}})
        assert resp.status_code == 422
        body = resp.json()
        assert_contract(body)
        assert body["code"] == "place_unknown"
        assert body["field"] == "birthplace"

    def test_chart_endpoint_same_shape(self, client):
        resp = client.post("/api/chart", json={
            "slots": {**BASE_SLOTS, "birthplace": "火星城"}, "kinds": ["astro"]})
        assert resp.status_code == 422
        assert_contract(resp.json())
        assert resp.json()["code"] == "place_unknown"

    def test_missing_slots(self, client):
        resp = client.post("/api/reading", json={"mode": "chart", "slots": {}})
        assert resp.status_code == 422
        assert_contract(resp.json())

    def test_not_found_also_has_code(self, client):
        resp = client.get("/api/session/nope")
        assert resp.status_code == 404
        assert_contract(resp.json())
        assert resp.json()["code"] == "not_found"

    def test_error_body_has_no_class_names(self, client):
        resp = client.post("/api/reading", json={
            "mode": "chart", "slots": {**BASE_SLOTS, "birthplace": "火星城"}})
        for leaked in ("LookupError", "Traceback", "ChartInputError"):
            assert leaked not in resp.text


class _BoomWriter:
    """让解读在流中途失败，验证 SSE 的错误也走同一份契约。"""

    name = "boom"

    def __init__(self, exc: BaseException):
        self.exc = exc

    def stream(self, ctx):
        raise self.exc
        yield  # noqa: unreachable — 让它保持生成器语义


def _parse_sse(body: str) -> list[dict]:
    events = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        etype = None
        data = None
        for line in block.split("\n"):
            if line.startswith("event: "):
                etype = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        if etype:
            events.append({"type": etype, "data": data})
    return events


class TestSseContract:
    @pytest.fixture()
    def boom(self, monkeypatch):
        from api.routes import reading as reading_route

        def install(exc):
            monkeypatch.setattr(reading_route, "make_writer", lambda: _BoomWriter(exc))

        return install

    def test_timeout_inside_stream_is_retryable(self, client, boom):
        boom(EngineUnavailableError("llm", "模型服务响应超时", code="llm_timeout",
                                    retryable=True))
        events = _parse_sse(client.post("/api/reading", json={
            "mode": "tarot", "question": "今年适合换工作吗", "spread": "three"}).text)
        errors = [e["data"] for e in events if e["type"] == "error"]
        assert errors, "流里应当有 error 事件"
        assert_contract(errors[0])
        assert errors[0]["code"] == "llm_timeout"
        assert errors[0]["retryable"] is True

    def test_unexpected_inside_stream_is_not_raw(self, client, boom):
        boom(RuntimeError("字段对不上"))
        events = _parse_sse(client.post("/api/reading", json={
            "mode": "tarot", "question": "我该换工作吗", "spread": "three"}).text)
        errors = [e["data"] for e in events if e["type"] == "error"]
        assert errors
        assert_contract(errors[0])
        assert errors[0]["code"] == "engine_error"