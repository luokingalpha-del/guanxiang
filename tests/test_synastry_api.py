"""`POST /api/synastry` 的接口契约。

这一组测的是**路由层**该负责的事：入参校验指到字段、缺项 422、
不需要模型密钥也能出结果（合盘第一步是纯计算）。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

A = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
     "time_precision": "L0", "birthplace": "北京", "calendar_type": "solar"}
B = {"birth_date": "1992-11-03", "hour": 9, "minute": 10, "gender": "female",
     "time_precision": "L0", "birthplace": "上海", "calendar_type": "solar"}


@pytest.fixture()
def client():
    with TestClient(create_app()) as c:
        yield c


class TestHappyPath:
    def test_returns_all_three_systems(self, client):
        resp = client.post("/api/synastry", json={"a": A, "b": B})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        result = body["result"]
        assert result["systems_computed"] == ["astro", "bazi", "ziwei"]
        assert result["score"] is None
        assert body["chart_source"] == "engine"

    def test_labels_are_used(self, client):
        body = client.post("/api/synastry",
                           json={"a": A, "b": B, "labels": ["他", "她"]}).json()
        assert body["result"]["parties"]["a"]["label"] == "他"
        assert body["result"]["parties"]["b"]["label"] == "她"

    def test_kinds_subset(self, client):
        body = client.post("/api/synastry",
                           json={"a": A, "b": B, "kinds": ["bazi"]}).json()
        assert body["result"]["systems_computed"] == ["bazi"]

    def test_two_calls_are_byte_identical(self, client):
        first = client.post("/api/synastry", json={"a": A, "b": B}).json()
        second = client.post("/api/synastry", json={"a": A, "b": B}).json()
        assert first == second

    def test_works_without_any_model_key(self, client, monkeypatch):
        """合盘不调模型：没密钥也必须出结果（这是"计算与解读分离"的验收点）。"""
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        monkeypatch.setenv("LLM_DISABLED", "1")
        assert client.post("/api/synastry", json={"a": A, "b": B}).status_code == 200


class TestValidation:
    def test_missing_birth_date_points_at_the_party(self, client):
        bad = {k: v for k, v in A.items() if k != "birth_date"}
        resp = client.post("/api/synastry", json={"a": bad, "b": B})
        assert resp.status_code == 422
        assert "甲方" in resp.text and "出生日期" in resp.text

    def test_missing_gender_is_rejected(self, client):
        bad = {k: v for k, v in B.items() if k != "gender"}
        resp = client.post("/api/synastry", json={"a": A, "b": bad})
        assert resp.status_code == 422
        assert "乙方" in resp.text and "性别" in resp.text

    def test_non_object_party_is_rejected(self, client):
        assert client.post("/api/synastry", json={"a": "1990-05-20", "b": B}).status_code == 422

    def test_three_labels_are_rejected(self, client):
        resp = client.post("/api/synastry",
                           json={"a": A, "b": B, "labels": ["一", "二", "三"]})
        assert resp.status_code == 422

    def test_missing_system_degrades_instead_of_failing(self, client):
        """没有出生地 → 星盘缺席，但请求成功，并写明缺什么。"""
        no_place = {k: v for k, v in A.items() if k != "birthplace"}
        resp = client.post("/api/synastry", json={"a": no_place, "b": B})
        assert resp.status_code == 200, resp.text
        result = resp.json()["result"]
        assert result["systems_computed"] == ["bazi", "ziwei"]
        assert result["unavailable"][0]["system"] == "astro"
