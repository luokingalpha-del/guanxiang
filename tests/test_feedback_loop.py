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


def _cards_doc(*titles: str) -> dict:
    return {"cards": [{"title": title, "observe": "观察", "tension": "张力",
                       "attempt": "尝试", "reflect": ["反思"]}
                      for title in titles]}


def _record(card_id=0, *, status="inference", title="已发表卡") -> dict:
    return {"card_id": card_id, "status": status, "title": title,
            "payload": {"title": title, "observe": "观察"}}


def _publication(*, contract="term_v1", cards=None, unpublished=None) -> dict:
    cards = cards or []
    unpublished = unpublished or []
    return {"schema_version": 1, "contract": contract,
            "cards": cards, "unpublished": unpublished,
            "counts": {"published": len(cards), "unpublished": len(unpublished)},
            "available": bool(cards), "insight": "", "boundary": []}


def _save_plan(store: Store, sid: str, plan: dict, *, client: str = CLIENT,
               card_feedback=()) -> None:
    session = store.create_session(session_id=sid, client=client)
    session.domain = "career"
    session.plan = plan
    store.save_session(session)
    for index, verdict in card_feedback:
        store.save_feedback(sid, index, verdict, client=client, target="card")


def _capture_recent_titles(client, monkeypatch, client_id: str) -> dict:
    import api.routes.reading as reading_route
    from engine.orchestrator import events as ev

    captured = []

    def fake_reading(request, **_kwargs):
        captured.append(request)
        yield ev.done(message_id="test", plan={})

    monkeypatch.setattr(reading_route, "reading", fake_reading)
    resp = client.post("/api/reading", json={
        "mode": "chart", "focus": "career", "client": client_id,
        "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                  "time_precision": "L0", "gender": "male", "birthplace": "北京"}})
    assert resp.status_code == 200, resp.text
    assert captured
    return captured[-1].recent_titles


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

    def test_card_feedback_rejects_unpublished_id(self, client):
        session = client.store.create_session(session_id="s1", client=CLIENT)
        session.plan = {"contract": "term_v1", "publication": {
            "schema_version": 1,
            "cards": [{"card_id": 0, "status": "inference", "title": "已发表",
                       "payload": {"title": "已发表", "observe": "观察"}}],
            "unpublished": [{"card_id": 1, "reason_code": "no_valid_anchor"}]}}
        client.store.save_session(session)
        rejected = client.post("/api/feedback", json={
            "session_id": "s1", "item_index": 1, "target": "card",
            "verdict": "off", "client": CLIENT})
        assert rejected.status_code == 422, rejected.text
        accepted = client.post("/api/feedback", json={
            "session_id": "s1", "item_index": 0, "target": "card",
            "verdict": "fit", "client": CLIENT})
        assert accepted.status_code == 200, accepted.text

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

    def test_term_v1_invalid_publication_blocks_feedback_carryover_and_titles(
            self, client, monkeypatch):
        sentinel = "TERM_V1_SENTINEL_TITLE"
        pub_sentinel = "TERM_V1_PUB_SENTINEL_TITLE"
        bad_version = _publication(cards=[_record(0, title=pub_sentinel)])
        bad_version["schema_version"] = 999
        cases = (("omit", "omit", None),
                 ("none", "set", None),
                 ("empty", "set", {}),
                 ("bad_version", "set", bad_version))
        for index, (label, mode, publication) in enumerate(cases):
            client_id = f"termv1case{index:02d}"
            sid = f"tv{index}"
            plan = {"contract": "term_v1", "cards_doc": _cards_doc(sentinel)}
            if mode == "set":
                plan["publication"] = publication
            _save_plan(client.store, sid, plan, client=client_id,
                       card_feedback=[(0, "off")])
            resp = client.post("/api/feedback", json={
                "session_id": sid, "item_index": 0, "target": "card",
                "verdict": "off", "client": client_id})
            assert resp.status_code == 422, (label, resp.text)
            carry = client.get("/api/carryover", params={"client": client_id})
            assert carry.status_code == 200, (label, carry.text)
            body = carry.json()
            assert body["last_cards"] == [], (label, body)
            assert sentinel not in carry.text and pub_sentinel not in carry.text
            recent = _capture_recent_titles(client, monkeypatch, client_id)
            titles = [title for values in recent.values() for title in values]
            assert sentinel not in titles and pub_sentinel not in titles, (label, titles)

    def test_legacy_fallback_cards_doc_allows_feedback_and_titles(self, client, monkeypatch):
        client_id = "legacyfallback01"
        sid = "lgfallback"
        title = "LEGACY_FALLBACK_TITLE"
        plan = {"contract": "", "cards_doc": _cards_doc(title)}
        _save_plan(client.store, sid, plan, client=client_id)
        accepted = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 0, "target": "card",
            "verdict": "off", "client": client_id})
        assert accepted.status_code == 200, accepted.text
        rejected = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 1, "target": "card",
            "verdict": "off", "client": client_id})
        assert rejected.status_code == 422, rejected.text
        carry = client.get("/api/carryover", params={"client": client_id}).json()
        assert [card["title"] for card in carry["last_cards"]] == [title]
        assert title in carry["avoid_themes"]
        recent = _capture_recent_titles(client, monkeypatch, client_id)
        assert title in [value for values in recent.values() for value in values]

    def test_legacy_invalid_publication_blocks_fallback(self, client, monkeypatch):
        sentinel = "LEGACY_INVALID_SENTINEL_TITLE"
        pub_sentinel = "LEGACY_INVALID_PUB_TITLE"
        cases = (({},), ({"schema_version": 999,
                          "cards": [_record(0, title=pub_sentinel)]},))
        for index, (publication,) in enumerate(cases):
            client_id = f"legacyinvalid{index:02d}"
            sid = f"lgi{index}"
            plan = {"contract": "", "publication": publication,
                    "cards_doc": _cards_doc(sentinel)}
            _save_plan(client.store, sid, plan, client=client_id,
                       card_feedback=[(0, "off")])
            resp = client.post("/api/feedback", json={
                "session_id": sid, "item_index": 0, "target": "card",
                "verdict": "off", "client": client_id})
            assert resp.status_code == 422, (publication, resp.text)
            carry = client.get("/api/carryover", params={"client": client_id})
            assert carry.status_code == 200
            body = carry.json()
            assert body["last_cards"] == []
            assert sentinel not in carry.text and pub_sentinel not in carry.text
            recent = _capture_recent_titles(client, monkeypatch, client_id)
            titles = [title for values in recent.values() for title in values]
            assert sentinel not in titles and pub_sentinel not in titles

    def test_frozen_legacy_publication_card_authority(self, client, monkeypatch):
        client_id = "legacyfrozen01"
        sid = "lgfrozen"
        published_title = "LEGACY_PUBLISHED_TITLE"
        hidden_title = "LEGACY_UNPUBLISHED_TITLE"
        publication = _publication(
            contract="", cards=[_record(0, status="legacy", title=published_title)],
            unpublished=[{"card_id": 1, "title": hidden_title}])
        plan = {"contract": "", "publication": publication,
                "cards_doc": _cards_doc(hidden_title)}
        _save_plan(client.store, sid, plan, client=client_id)
        accepted = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 0, "target": "card",
            "verdict": "off", "client": client_id})
        assert accepted.status_code == 200, accepted.text
        rejected = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 1, "target": "card",
            "verdict": "off", "client": client_id})
        assert rejected.status_code == 422, rejected.text
        carry = client.get("/api/carryover", params={"client": client_id})
        assert carry.status_code == 200
        body = carry.json()
        assert [card["title"] for card in body["last_cards"]] == [published_title]
        assert hidden_title not in carry.text
        recent = _capture_recent_titles(client, monkeypatch, client_id)
        titles = [title for values in recent.values() for title in values]
        assert published_title in titles and hidden_title not in titles

    def test_term_v1_publication_card_authority_and_bad_card_ids(
            self, client, monkeypatch):
        client_id = "moderngate01"
        sid = "moderngate"
        published_title = "MODERN_PUBLISHED_TITLE"
        hidden_title = "MODERN_UNPUBLISHED_TITLE"
        publication = _publication(
            contract="term_v1", cards=[_record(0, title=published_title)],
            unpublished=[{"card_id": 1, "title": hidden_title}])
        plan = {"contract": "term_v1", "publication": publication,
                "cards_doc": _cards_doc(hidden_title)}
        _save_plan(client.store, sid, plan, client=client_id)
        accepted = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 0, "target": "card",
            "verdict": "off", "client": client_id})
        assert accepted.status_code == 200, accepted.text
        rejected = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 1, "target": "card",
            "verdict": "off", "client": client_id})
        assert rejected.status_code == 422, rejected.text
        carry = client.get("/api/carryover", params={"client": client_id})
        body = carry.json()
        assert [card["title"] for card in body["last_cards"]] == [published_title]
        assert hidden_title not in carry.text
        recent = _capture_recent_titles(client, monkeypatch, client_id)
        titles = [title for values in recent.values() for title in values]
        assert published_title in titles and hidden_title not in titles
        for index, record in enumerate((
                {"status": "inference", "title": "MODERN_BAD_CARD_ID",
                 "payload": {"observe": "观察"}},
                _record(True, title="MODERN_BAD_CARD_ID"))):
            bad_client = f"badidcase{index:02d}"
            bad_sid = f"badid{index}"
            bad_plan = {"contract": "term_v1",
                        "publication": _publication(cards=[record])}
            _save_plan(client.store, bad_sid, bad_plan, client=bad_client,
                       card_feedback=[(0, "off")])
            bad_resp = client.post("/api/feedback", json={
                "session_id": bad_sid, "item_index": 0, "target": "card",
                "verdict": "off", "client": bad_client})
            assert bad_resp.status_code == 422, bad_resp.text
            bad_carry = client.get("/api/carryover", params={"client": bad_client})
            assert bad_carry.status_code == 200
            bad_body = bad_carry.json()
            assert bad_body["last_cards"] == []
            assert "MODERN_BAD_CARD_ID" not in bad_carry.text
            bad_recent = _capture_recent_titles(client, monkeypatch, bad_client)
            bad_titles = [title for values in bad_recent.values()
                          for title in values]
            assert "MODERN_BAD_CARD_ID" not in bad_titles

    def test_matrix_invalid_card_ids_rejected_everywhere(self, client, monkeypatch):
        from api.publication_replay import publication_text
        case_records = []
        missing = _record(0, title="INVALID_ID_TITLE")
        missing.pop("card_id")
        case_records.append(("missing", missing))
        case_records.append(("bool", _record(True, title="INVALID_ID_TITLE")))
        case_records.append(("negative", _record(-1, title="INVALID_ID_TITLE")))
        for index, (label, record) in enumerate(case_records):
            client_id = f"badidmatrix{index:02d}"
            sid = f"badidmatrix{index}"
            cards_sentinel = f"CARDS_DOC_SENTINEL_{index}"
            plan = {"contract": "term_v1",
                    "publication": _publication(cards=[record]),
                    "cards_doc": _cards_doc(cards_sentinel)}
            _save_plan(client.store, sid, plan, client=client_id,
                       card_feedback=[(0, "off")])
            report = client.get(f"/api/session/{sid}/report",
                                params={"format": "json"})
            assert report.status_code == 200, (label, report.text)
            body = report.json()
            assert "cards" not in {section["id"] for section in body["sections"]}
            for text in (report.text, body.get("markdown") or ""):
                assert "INVALID_ID_TITLE" not in text
                assert cards_sentinel not in text
            md = client.get(f"/api/session/{sid}/report", params={"format": "md"})
            assert md.status_code == 200
            assert "INVALID_ID_TITLE" not in md.text and cards_sentinel not in md.text
            feedback = client.post("/api/feedback", json={
                "session_id": sid, "item_index": 0, "target": "card",
                "verdict": "off", "client": client_id})
            assert feedback.status_code == 422, (label, feedback.text)
            carry = client.get("/api/carryover", params={"client": client_id})
            assert carry.status_code == 200
            carry_body = carry.json()
            assert carry_body["last_cards"] == []
            assert carry_body["avoid_themes"] == []
            assert carry_body["deeper_themes"] == []
            assert "INVALID_ID_TITLE" not in carry.text
            assert cards_sentinel not in carry.text
            recent = _capture_recent_titles(client, monkeypatch, client_id)
            titles = [title for values in recent.values() for title in values]
            assert "INVALID_ID_TITLE" not in titles
            assert cards_sentinel not in titles
            published = publication_text(plan)
            assert "INVALID_ID_TITLE" not in published
            assert cards_sentinel not in published

    def test_matrix_duplicate_card_ids_rejected_everywhere(self, client, monkeypatch):
        from api.publication_replay import publication_text
        client_id = "duplicatecard01"
        sid = "duplicatecard"
        plan = {"contract": "term_v1", "publication": _publication(cards=[
            _record(2, title="DUP_TITLE_A"), _record(2, title="DUP_TITLE_B")]),
            "cards_doc": _cards_doc("DUP_CARDS_SENTINEL")}
        _save_plan(client.store, sid, plan, client=client_id,
                   card_feedback=[(2, "off")])
        report = client.get(f"/api/session/{sid}/report", params={"format": "json"})
        assert report.status_code == 200
        body = report.json()
        assert "cards" not in {section["id"] for section in body["sections"]}
        for text in (report.text, body.get("markdown") or ""):
            assert "DUP_TITLE_A" not in text and "DUP_TITLE_B" not in text
            assert "DUP_CARDS_SENTINEL" not in text
        md = client.get(f"/api/session/{sid}/report", params={"format": "md"})
        assert md.status_code == 200
        assert "DUP_TITLE_A" not in md.text and "DUP_TITLE_B" not in md.text
        feedback = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 2, "target": "card",
            "verdict": "off", "client": client_id})
        assert feedback.status_code == 422
        carry = client.get("/api/carryover", params={"client": client_id})
        assert carry.status_code == 200
        carry_body = carry.json()
        assert carry_body["last_cards"] == []
        assert carry_body["avoid_themes"] == []
        assert carry_body["deeper_themes"] == []
        assert "DUP_TITLE_A" not in carry.text and "DUP_TITLE_B" not in carry.text
        recent = _capture_recent_titles(client, monkeypatch, client_id)
        titles = [title for values in recent.values() for title in values]
        assert "DUP_TITLE_A" not in titles and "DUP_TITLE_B" not in titles
        published = publication_text(plan)
        assert "DUP_TITLE_A" not in published and "DUP_TITLE_B" not in published

    def test_matrix_legacy_unpublished_card_skipped_everywhere(self, client, monkeypatch):
        client_id = "legacyunpub01"
        sid = "legacyunpub"
        hidden_title = "LEGACY_UNPUBLISHED_SENTINEL"
        visible_title = "LEGACY_VISIBLE_CARD"
        cards_doc = {
            "cards": [
                {"title": hidden_title, "publication_status": "unpublished",
                 "observe": "哨兵观察", "tension": "张力", "attempt": "尝试",
                 "reflect": [], "scenes": []},
                {"title": visible_title, "publication_status": "legacy",
                 "observe": "正常观察", "tension": "张力", "attempt": "尝试",
                 "reflect": ["反思"], "scenes": ["场景"],
                 "anchors": ["[八字.日支=子]"]},
            ]}
        plan = {"contract": "", "cards_doc": cards_doc}
        _save_plan(client.store, sid, plan, client=client_id,
                   card_feedback=[(0, "off")])
        report = client.get(f"/api/session/{sid}/report", params={"format": "json"})
        assert report.status_code == 200
        body = report.json()
        cards = next(section for section in body["sections"]
                     if section["id"] == "cards")
        assert [item["index"] for item in cards["items"]] == [1]
        assert cards["items"][0]["title"] == visible_title
        assert hidden_title not in report.text
        assert hidden_title not in (body.get("markdown") or "")
        md = client.get(f"/api/session/{sid}/report", params={"format": "md"})
        assert md.status_code == 200
        assert visible_title in md.text and hidden_title not in md.text
        rejected_hidden = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 0, "target": "card",
            "verdict": "off", "client": client_id})
        assert rejected_hidden.status_code == 422, rejected_hidden.text
        accepted = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 1, "target": "card",
            "verdict": "off", "client": client_id})
        assert accepted.status_code == 200, accepted.text
        out_of_range = client.post("/api/feedback", json={
            "session_id": sid, "item_index": 9, "target": "card",
            "verdict": "off", "client": client_id})
        assert out_of_range.status_code == 422
        assert "只有 2 张" in out_of_range.text
        carry = client.get("/api/carryover", params={"client": client_id})
        assert carry.status_code == 200
        carry_body = carry.json()
        assert [card["index"] for card in carry_body["last_cards"]] == [1]
        assert carry_body["last_cards"][0]["title"] == visible_title
        assert hidden_title not in carry.text
        recent = _capture_recent_titles(client, monkeypatch, client_id)
        titles = [title for values in recent.values() for title in values]
        assert visible_title in titles and hidden_title not in titles

class TestPublicationTextSingleSource:
    def test_old_mixed_hides_unpublished_and_plan(self):
        from api.publication_replay import publication_text
        import copy

        sentinel = "REPLAY_UNPUBLISHED_SENTINEL"
        cards_doc = _cards_doc(sentinel, "REPLAY_NORMAL_CARD")
        cards_doc["cards"][0]["publication_status"] = "unpublished"
        cards_doc["cards"][1]["publication_status"] = "legacy"
        cards_doc["plan"] = [{"title": sentinel, "scenes": 1}]
        cards_doc["plan_direction"] = sentinel
        plan = {"contract": "", "cards_doc": cards_doc}
        before = copy.deepcopy(plan)
        out = publication_text(plan)
        assert "REPLAY_NORMAL_CARD" in out
        assert sentinel not in out
        assert "<<<计划>>>" not in out
        assert plan == before

    def test_old_all_unpublished_returns_empty(self):
        from api.publication_replay import publication_text

        sentinel = "REPLAY_ALL_UNPUBLISHED_SENTINEL"
        cards_doc = _cards_doc(sentinel)
        cards_doc["cards"][0]["publication_status"] = "unpublished"
        plan = {"contract": "", "cards_doc": cards_doc}
        out = publication_text(plan)
        assert out == "本次没有可发表的解读记录。\n"
        assert sentinel not in out

    def test_old_inference_cards_are_sanitized(self):
        from api.publication_replay import publication_text
        import copy

        sentinels = ("REPLAY_BASIS_SENTINEL", "REPLAY_JUDGMENT_SENTINEL",
                     "REPLAY_NOTE_SENTINEL")
        inference = {
            "title": "REPLAY_INFERENCE_CARD", "publication_status": "inference",
            "basis": sentinels[0], "judgments": [sentinels[1]],
            "judgment_note": sentinels[2], "observe": "观察",
            "scenes": [], "tension": "", "attempt": "", "reflect": [],
        }
        unsupported = {
            "title": "REPLAY_UNSUPPORTED_CARD", "publication_status": "legacy",
            "unsupported": True, "basis": sentinels[0],
            "judgments": [sentinels[1]], "judgment_note": sentinels[2],
            "observe": "观察", "scenes": [], "tension": "",
            "attempt": "", "reflect": [],
        }
        plan = {"contract": "", "cards_doc": {"cards": [inference, unsupported]}}
        before = copy.deepcopy(plan)
        out = publication_text(plan)
        assert "REPLAY_INFERENCE_CARD" in out
        assert "REPLAY_UNSUPPORTED_CARD" in out
        for sentinel in sentinels:
            assert sentinel not in out
        assert plan == before

    def test_nonempty_invalid_publication_never_falls_back_to_cards_doc(self):
        from api.publication_replay import publication_text
        import copy

        for contract in ("", "legacy"):
            record = _record(0, status="legacy", title="REPLAY_FROZEN_BAD_TITLE")
            record.pop("card_id")
            publication = _publication(contract=contract, cards=[record])
            plan = {"contract": contract, "publication": publication,
                    "cards_doc": _cards_doc("REPLAY_RAW_SENTINEL")}
            before = copy.deepcopy(plan)
            out = publication_text(plan)
            assert "本次没有可发表" in out
            assert "REPLAY_FROZEN_BAD_TITLE" not in out
            assert "REPLAY_RAW_SENTINEL" not in out
            assert plan == before

    def test_outer_contract_absent_inner_term_v1_invalid_never_falls_back(self):
        from api.publication_replay import publication_text
        import copy

        publication = {"schema_version": 999, "contract": "term_v1", "cards": []}
        plan = {"publication": publication,
                "cards_doc": _cards_doc("REPLAY_INNER_TERM_SENTINEL")}
        before = copy.deepcopy(plan)
        out = publication_text(plan)
        assert "本次没有可发表" in out
        assert "REPLAY_INNER_TERM_SENTINEL" not in out
        assert plan == before

    def test_frozen_legacy_publication_preferred_over_cards_doc(self):
        from api.publication_replay import publication_text

        publication = _publication(
            contract="",
            cards=[_record(0, status="legacy", title="REPLAY_FROZEN_LEGACY_TITLE")])
        plan = {"contract": "", "publication": publication,
                "cards_doc": _cards_doc("REPLAY_RAW_DOC_SENTINEL")}
        out = publication_text(plan)
        assert "REPLAY_FROZEN_LEGACY_TITLE" in out
        assert "REPLAY_RAW_DOC_SENTINEL" not in out

    def test_source_unsupported_on_record_or_payload_hides_basis(self):
        from api.publication_replay import publication_text

        normal = _record(0, status="source", title="REPLAY_SOURCE_NORMAL")
        normal["payload"]["basis"] = "REPLAY_NORMAL_BASIS"
        on_record = _record(1, status="source",
                            title="REPLAY_SOURCE_UNSUPPORTED_RECORD")
        on_record["unsupported"] = True
        on_record["payload"]["basis"] = "REPLAY_RECORD_BASIS_SENTINEL"
        on_payload = _record(2, status="source",
                             title="REPLAY_SOURCE_UNSUPPORTED_PAYLOAD")
        on_payload["payload"]["unsupported"] = True
        on_payload["payload"]["basis"] = "REPLAY_PAYLOAD_BASIS_SENTINEL"
        plan = {"contract": "term_v1",
                "publication": _publication(contract="term_v1",
                                            cards=[normal, on_record, on_payload])}
        out = publication_text(plan)
        assert "依据：REPLAY_NORMAL_BASIS" in out
        assert out.count("盘面推读 · 无原典支持") == 2
        assert out.count("依据：") == 1
        assert "REPLAY_RECORD_BASIS_SENTINEL" not in out
        assert "REPLAY_PAYLOAD_BASIS_SENTINEL" not in out
