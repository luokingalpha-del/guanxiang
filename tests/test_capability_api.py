"""能力地图端点：前端这一页的内容必须与代码里的账本逐字一致。

这条测试真正防的是"营销页"：如果有人在前端另写一份能力清单，
或后端把 `out_of_scope` 的格子过滤掉再返回，覆盖率就会虚高。
所以断言的重点是**完整性**（一个不漏）与**不自洽要暴露**（problems 不许被吞）。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine import capability as cap


@pytest.fixture()
def client():
    return TestClient(create_app())


class TestCapabilityEndpoint:
    def test_returns_every_capability(self, client):
        payload = client.get("/api/capability").json()
        returned = [item["id"] for group in payload["groups"] for item in group["items"]]
        assert sorted(returned) == sorted(item.id for item in cap.CAPABILITIES)

    def test_out_of_scope_items_are_not_filtered_out(self, client):
        """不做的那几格必须原样返回：这页的价值就在"主动说不会"。"""
        payload = client.get("/api/capability").json()
        states = {item["state"] for group in payload["groups"] for item in group["items"]}
        assert "out_of_scope" in states
        reasons = [item["reason"] for group in payload["groups"] for item in group["items"]
                   if item["state"] == "out_of_scope"]
        assert all(reason.strip() for reason in reasons)

    def test_problems_are_surfaced_not_swallowed(self, client):
        payload = client.get("/api/capability").json()
        assert payload["problems"] == []
        assert "problems" in payload, "账本不自洽时要能让前端看见，不能只写日志"

    def test_state_labels_are_chinese(self, client):
        payload = client.get("/api/capability").json()
        labels = {item["value"]: item["label"] for item in payload["states"]}
        assert set(labels) == set(cap.STATES)
        assert all(any("\u4e00" <= char <= "\u9fff" for char in label)
                   for label in labels.values())

    def test_counts_match_items(self, client):
        payload = client.get("/api/capability").json()
        for group in payload["groups"]:
            counted = sum(len([item for item in group["items"] if item["state"] == state])
                          for state in cap.STATES)
            assert counted == len(group["items"])
            assert sum(payload["counts"][group["system"]].values()) == len(group["items"])

    def test_system_labels_are_declared(self, client):
        """每个体系都要有中文标签，否则前端会露出英文 id。"""
        payload = client.get("/api/capability").json()
        for group in payload["groups"]:
            assert group["label"] != group["system"], group["system"]
