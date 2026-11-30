"""追问端点（`POST /api/followup`）的三条契约。

这个端点的价值在于**不是新一轮解读**：同一张盘、同一个问题、2–4 句答案。
所以测试要钉住：
1. 会话不存在 → 404（不能凭空建一个会话再答）；
2. 答的是这盘，不是"一张随便的盘"——注入假 provider，检查发给模型的 payload
   里带着会话的出生信息；
3. 回答为空 / 引擎不可用 → 502 / 503，**不能**返回空字符串当答案。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine.common.errors import EngineUnavailableError
from engine.orchestrator.llm_writer import LLMWriter
from tests.fakes import FakeProvider

BIRTH = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}


@pytest.fixture()
def client(monkeypatch):
    """建一个会话（走 /api/session + 直接写 slots），并注入假 provider。"""
    provider = FakeProvider(["今年 7 月中到 9 月中火土最旺，先把长期的事启动起来。"])
    monkeypatch.setattr("api.routes.followup.make_writer", lambda: LLMWriter(provider))

    with TestClient(create_app()) as client:
        created = client.post("/api/session", json={}).json()
        session_id = created["id"]
        # 会话的 slots 由解读落库写入；这里直接调 store，避免为一个测试跑整轮解读
        from api.store import get_store

        store = get_store()
        session = store.load_session(session_id)
        from engine.orchestrator.slots import Slots

        session.slots = Slots(**BIRTH)
        session.domain = "career"
        store.save_session(session)
        yield client, session_id, provider


class TestFollowupContract:
    def test_unknown_session_is_404(self):
        with TestClient(create_app()) as client:
            resp = client.post("/api/followup",
                               json={"session_id": "no-such-session", "question": "今年哪几个月最要紧"})
            assert resp.status_code == 404

    def test_answer_is_returned_with_the_question(self, client):
        http, session_id, _ = client
        resp = http.post("/api/followup",
                         json={"session_id": session_id, "question": "今年哪几个月最要紧"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["question"] == "今年哪几个月最要紧"
        assert body["answer"].startswith("今年 7 月中")
        assert body["anchor_errors"] == []

    def test_model_sees_the_session_chart_not_a_blank_one(self, client):
        """追问必须复用会话的出生信息：发过去的 payload 里要有 乙酉 这样的真值。"""
        http, session_id, provider = client
        http.post("/api/followup",
                  json={"session_id": session_id, "question": "事业往哪走"})
        sent = "\n".join(content for _role, content in provider.calls[-1]["messages"])
        assert "1990-05-20" in sent
        assert "乙酉" in sent

    def test_answer_uses_the_followup_contract_not_the_three_segments(self, client):
        """追问不写「结论/依据/建议」：带上三段契约会让它写满一整篇。"""
        http, session_id, provider = client
        http.post("/api/followup", json={"session_id": session_id, "question": "钱上防什么"})
        system = provider.calls[-1]["messages"][0][1]
        assert "2–4 句" in system
        assert "## 输出格式" not in system

    def test_empty_answer_is_not_shipped(self, client, monkeypatch):
        http, session_id, _ = client
        monkeypatch.setattr("api.routes.followup.make_writer",
                            lambda: LLMWriter(FakeProvider(["   "])))
        resp = http.post("/api/followup",
                         json={"session_id": session_id, "question": "身体要防什么"})
        assert resp.status_code == 502

    def test_unavailable_engine_is_503_not_a_fake_answer(self, client, monkeypatch):
        http, session_id, _ = client

        class Broken(LLMWriter):
            def answer(self, ctx):
                raise EngineUnavailableError("llm", "没有密钥",
                                             code="llm_unavailable", retryable=True)

        monkeypatch.setattr("api.routes.followup.make_writer", lambda: Broken(FakeProvider(["x"])))
        resp = http.post("/api/followup",
                         json={"session_id": session_id, "question": "身体要防什么"})
        assert resp.status_code == 503

    def test_question_must_be_short(self, client):
        http, session_id, _ = client
        resp = http.post("/api/followup",
                         json={"session_id": session_id, "question": "短"})
        assert resp.status_code == 422
        long = "太长" * 80
        assert http.post("/api/followup",
                         json={"session_id": session_id, "question": long}).status_code == 422


class TestAnchorReporting:
    def test_wrong_anchor_is_reported_but_answer_kept(self, client, monkeypatch):
        """锚点对不上时标出来，但不改写回答——用户要的是"你刚才说的那句"。"""
        http, session_id, _ = client
        monkeypatch.setattr("api.routes.followup.make_writer", lambda: LLMWriter(FakeProvider([
            "今年火旺[八字.日主.强弱=身强]，所以先减事。"])))
        body = http.post("/api/followup",
                         json={"session_id": session_id, "question": "今年怎么安排"}).json()
        assert body["answer"].startswith("今年火旺")
        assert body["anchor_errors"] == ["[八字.日主.强弱=身强]"]
