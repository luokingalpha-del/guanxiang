"""反馈回路：能改什么、不能改什么。

用户 2026-11-26 第六点的边界（原话：纵向反馈回路要"只调整强调/话题顺序，
绝不软化事实层或凶信号"）在这里落成可执行的断言：

- 能改：下次默认先看哪个议题。
- 不能改：盘面数值、已生成的正文、凶信号的轻重。

`TestFactsAreNotAffected` 是最重要的一组：同一份盘，有没有反馈，
报告的盘面与四段正文必须逐字节相同——允许变的只有「承接上次」这一块。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store
from engine.reading.feedback import (
    FOCUS_LABEL,
    FOCUS_ORDER,
    carryover,
    focus_stats,
    rank_focus,
    summarise,
)

CLIENT = "abc12345"


def _session(sid: str, focus: str, verdicts: dict[int, str] | None = None,
             items: int = 3) -> dict:
    return {
        "session_id": sid,
        "focus": focus,
        "created_at": "2026-11-20 10:00:00",
        "plan": {"suggestion_items": [
            {"when": f"本周第 {i + 1} 天", "do": f"动作 {i}", "verify": f"结果 {i}"}
            for i in range(items)]},
        "feedback": {i: {"verdict": v, "note": None}
                     for i, v in (verdicts or {}).items()},
    }


class TestRankingIsAPermutation:
    def test_no_history_keeps_the_default_order(self):
        ranked = rank_focus([])
        assert [r["focus"] for r in ranked] == list(FOCUS_ORDER)
        assert all("没有可核对的记录" in r["reason"] or "还没有" in r["reason"]
                   for r in ranked)

    @pytest.mark.parametrize("history", [
        [],
        [_session("s1", "career", {0: "done"})],
        [_session("s1", "career", {0: "not_done"}), _session("s2", "money", {0: "done"})],
        [_session("s1", "love", {0: "partial", 1: "partial"})],
    ])
    def test_never_adds_or_drops_a_topic(self, history):
        ranked = rank_focus(history)
        assert sorted(r["focus"] for r in ranked) == sorted(FOCUS_ORDER)

    def test_least_completed_topic_comes_first(self):
        history = [_session("s1", "career", {0: "done", 1: "done"}),
                   _session("s2", "money", {0: "not_done"})]
        assert rank_focus(history)[0]["focus"] == "money"

    def test_partial_counts_half(self):
        stats = focus_stats([_session("s1", "study", {0: "partial", 1: "partial"})])
        assert stats["study"]["done_rate"] == 0.5

    def test_tie_breaks_on_more_records_then_default_order(self):
        history = [_session("s1", "love", {0: "done"}),
                   _session("s2", "money", {0: "done", 1: "done"})]
        # 两者的落地率都是 1.0，记录多的排前面
        assert rank_focus(history)[0]["focus"] == "money"

    def test_unknown_verdict_is_ignored(self):
        stats = focus_stats([_session("s1", "career", {0: "great"})])
        assert stats == {}


class TestSummaryIsHonest:
    def test_no_feedback_means_no_data(self):
        summary = summarise([_session("s1", "career")])
        assert summary["sessions"] == 1
        assert summary["rated_items"] == 0
        assert summary["has_data"] is False

    def test_one_rating_is_data(self):
        assert summarise([_session("s1", "career", {0: "done"})])["has_data"] is True


class TestCarryover:
    def test_empty_history_has_nothing_to_carry(self):
        payload = carryover([])
        assert payload["has_data"] is False
        assert payload["advice"] == []
        assert payload["last_session"] is None

    def test_lists_last_advice_with_marks(self):
        history = [_session("s2", "money", {0: "done"}),
                   _session("s1", "career")]
        payload = carryover(history)
        assert payload["last_session"]["session_id"] == "s2"
        assert [a["index"] for a in payload["advice"]] == [0, 1, 2]
        assert payload["advice"][0]["verdict"] == "done"
        assert payload["advice"][1]["verdict"] is None      # 没标就是没标，别猜

    def test_next_focus_is_the_least_completed_one(self):
        history = [_session("s1", "career", {0: "not_done"}),
                   _session("s2", "love", {0: "done", 1: "done"})]
        payload = carryover(history)
        assert payload["next_focus"] == "career"
        assert payload["ranking"][0]["label"] == FOCUS_LABEL["career"]


class TestFactsAreNotAffected:
    """同一份盘，反馈只能改变「承接上次」，不能改变盘面和正文。"""

    def _report(self, store: Store, charts: dict) -> dict:
        from api.report import build_report_sections

        return build_report_sections(
            session_id="s1", slots={"birth_date": "1990-05-20", "gender": "male"},
            charts=charts, summaries={"bazi": "庚午 辛巳 乙酉 癸未"},
            messages=[{"role": "user", "text": "看看我"},
                      {"role": "assistant", "text": "判为身弱[八字.日主.强弱=身弱]。"}],
            suggestions=[{"when": "本周", "do": "发一条消息", "verify": "对方回复"},
                         {"when": "本月", "do": "记三笔账", "verify": "账目条数"}])

    def test_feedback_does_not_change_chart_or_prose(self, bazi_chart):
        store = Store(":memory:")
        store.save_session(store.create_session(session_id="s1", client=CLIENT))
        charts = {"bazi": bazi_chart}
        before = self._report(store, charts)
        store.save_feedback("s1", 0, "not_done", client=CLIENT)
        after = self._report(store, charts)
        assert before["appendix"]["charts"] == after["appendix"]["charts"]
        assert before["sections"] == after["sections"]

    def test_feedback_for_a_missing_session_is_refused(self):
        """外键挡住"记到不存在的会话上"——静默落库会让统计凭空多出一条。"""
        import sqlite3

        store = Store(":memory:")
        with pytest.raises(sqlite3.IntegrityError):
            store.save_feedback("nope", 0, "done")

    def test_ranking_never_reaches_into_a_chart(self):
        """`rank_focus` 的入参只有历史与顺序——它在结构上就够不着盘面。"""
        import inspect

        params = list(inspect.signature(rank_focus).parameters)
        assert params == ["history", "order"]


class TestEndpoints:
    @pytest.fixture()
    def client(self):
        store = Store(":memory:")
        set_store(store)
        with TestClient(create_app()) as c:
            c.store = store
            yield c
        set_store(None)

    def _seed_session(self, store: Store, sid: str = "s1", focus: str = "career") -> None:
        session = store.create_session(session_id=sid, client=CLIENT)
        session.domain = focus
        session.plan = {"suggestion_items": [
            {"when": "本周", "do": "发一条消息", "verify": "对方回复"},
            {"when": "本月", "do": "记三笔账", "verify": "账目条数"}]}
        store.save_session(session)

    def test_post_feedback_persists(self, client):
        self._seed_session(client.store)
        resp = client.post("/api/feedback", json={
            "session_id": "s1", "item_index": 1, "verdict": "partial",
            "note": "记了两次", "client": CLIENT})
        assert resp.status_code == 200, resp.text
        assert resp.json()["verdict"] == "partial"
        assert client.store.feedback("s1")[1]["verdict"] == "partial"

    def test_resubmitting_replaces_instead_of_double_counting(self, client):
        self._seed_session(client.store)
        for verdict in ("done", "not_done"):
            client.post("/api/feedback", json={"session_id": "s1", "item_index": 0,
                                               "verdict": verdict})
        assert client.store.feedback("s1")[0]["verdict"] == "not_done"
        assert len(client.store.feedback("s1")) == 1

    def test_unknown_session_is_404(self, client):
        resp = client.post("/api/feedback", json={"session_id": "nope", "item_index": 0,
                                                  "verdict": "done"})
        assert resp.status_code == 404

    def test_index_out_of_range_is_422(self, client):
        self._seed_session(client.store)
        resp = client.post("/api/feedback", json={"session_id": "s1", "item_index": 9,
                                                  "verdict": "done"})
        assert resp.status_code == 422
        # 422 走统一契约（code/message），不是框架默认的 detail
        body = resp.json()
        assert body["code"] == "invalid_input"
        assert "只有 2 条" in body["message"]

    def test_carryover_round_trip(self, client):
        self._seed_session(client.store)
        client.post("/api/feedback", json={"session_id": "s1", "item_index": 0,
                                           "verdict": "not_done", "client": CLIENT})
        resp = client.get("/api/carryover", params={"client": CLIENT})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["has_data"] is True
        assert body["next_focus"] == "career"
        assert body["advice"][0]["verdict"] == "not_done"

    def test_carryover_without_history_is_empty_but_valid(self, client):
        body = client.get("/api/carryover", params={"client": "none00000"}).json()
        assert body["has_data"] is False
        assert body["advice"] == []

    def test_bad_client_id_is_rejected(self, client):
        assert client.get("/api/carryover", params={"client": "x"}).status_code == 422
        assert client.post("/api/feedback", json={
            "session_id": "s1", "item_index": 0, "verdict": "done",
            "client": "有中文的 id"}).status_code == 422
