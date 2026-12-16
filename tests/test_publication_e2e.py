# -*- coding: utf-8 -*-
"""发表的确定性跨端样例：source / inference / unpublished → 报告 / 回显。"""
from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import create_app
from api.publication_replay import publication_text
from api.report import build_report_sections, render_markdown
from api.store import Store, set_store
from engine.orchestrator.answer import _card_event
from engine.orchestrator.cards import check_card
from engine.orchestrator.cards import Card
from engine.orchestrator.publication_document import build_publication
from engine.reading.feedback import carryover
from engine.orchestrator.replay import RealEngines


def _card(*, title="伤官格", anchors=None, main_claim="bz.example",
          basis="") -> Card:
    return Card(
        title=title,
        takeaway="伤官：先找改法",
        observe="遇事先想能不能换个做法。",
        scenes=["接手一件旧活，先问能不能换个流程。"],
        tension="改得快，代价是别人还没跟上。",
        attempt="先改一小步，再看结果。",
        reflect=["如果只改一处，你先改哪里？"],
        tradition="伤官见官，须有印制。",
        basis_line="伤官（表达）在月令，所以先改法。",
        anchors=list(anchors if anchors is not None else ["[八字.格局=伤官格]"]),
        main_claim=main_claim, basis=basis,
        script="八字",
    )


def _pub(status: str, *, anchors=None):
    card = _card(anchors=anchors)
    delivered = {"bz.example": {"verbatim": status == "source",
                               "verdict": "支持" if status == "source" else "反向",
                               "when": "月令"}}
    findings = []
    if anchors == []:
        findings = [{"kind": "card:no_anchor", "severity": "fatal", "reason": "没有锚点"}]
    return build_publication([card], {0: findings}, contract="term_v1",
                             delivered=delivered, charts={}, insight="一句话", boundary=[])


def test_three_states_and_reason_codes():
    assert _pub("source")["cards"][0]["status"] == "inference"
    inference = _pub("inference")
    assert inference["cards"][0]["status"] == "inference"
    assert inference["cards"][0]["published_judgments"] == []
    unpublished = _pub("source", anchors=[])
    assert unpublished["available"] is False
    assert unpublished["unpublished"][0]["reason_code"] == "no_valid_anchor"


def test_report_card_projection_fails_closed_for_inference():
    claim = "旺中有衰者存，不可損也"
    records = [
        {"card_id": 0, "status": "source", "title": "源", "main_claim": "bz.x",
         "unsupported": False, "published_anchors": ["[八字.日支=子]"],
         "published_judgments": ["bz.x"],
         "payload": {"title": "源", "source_claim": claim, "basis": "依据"}},
        {"card_id": 1, "status": "inference", "title": "推", "main_claim": "bz.x",
         "unsupported": True, "published_anchors": ["[八字.日支=子]"],
         "published_judgments": [],
         "payload": {"title": "推", "source_claim": claim,
                     "basis": "不应泄露", "judgments": ["bz.x"]}},
    ]
    report = build_report_sections(
        session_id="s", slots={}, charts={}, summaries={}, messages=[],
        publication={"cards": records})
    rows = next(section for section in report["sections"]
                if section["id"] == "cards")["items"]
    assert rows[0]["source_claim"] == claim
    assert rows[0]["judgments"] == ["bz.x"]
    assert "source_claim" not in rows[1]
    assert rows[1]["basis"] == ""
    assert rows[1]["judgments"] == []


def _real_source_publication(*, scope=None, basis="原文「旺中有衰者存，不可損也」",
                              query_override=None):
    from engine.bazi.engine import build_bazi_chart
    from engine.knowledge import rules_for
    from engine.knowledge.match_record import EvaluationScope
    real_scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026}, real_scope)
    rule = next(r for r in rules_for("bazi") if r.id == "bz.ditian.shuaiwang")
    card = _card(title="滴天髓", anchors=["[八字.日支=子]"],
                 main_claim=rule.id, basis=basis)
    publication = build_publication(
        [card], {0: []}, contract="term_v1",
        delivered={rule.id: rule.citation.to_dict()},
        charts={"bazi": chart}, scope=scope or real_scope,
        evaluation_queries={"bazi": query_override or batch})
    return publication, rule, batch


class _CardWriter:
    name = "stub"

    def __init__(self, field="limited_claim", judgment_note=None):
        self.field = field
        self.judgment_note = judgment_note

    def stream_cards(self, ctx):
        from engine.orchestrator.llm_writer import build_payload
        payload = build_payload(ctx)
        item = next(card for card in payload.get("judgment_cards", [])
                    if card.get("id") == "bz.ditian.shuaiwang")
        source_text = item.get(self.field) or ""
        note = (f"判据：{self.judgment_note}\n"
                if self.judgment_note is not None else "")
        yield (
            "<<<洞察>>>\n一句洞察。\n\n<<<主题>>>\n"
            "## 滴天髓\n主命题：bz.ditian.shuaiwang\n"
            "金句：滴天髓：先辨再泄\n"
            "盘面：日主旺衰为身强。\n"
            "观察：先看根基，再决定泄不泄。\n"
            "场景：\n- 换工作前先看手里的依据。\n"
            "张力：改得快，代价是别人没跟上。\n"
            "尝试：先改一小步。\n反思：你最想保住哪一点？\n"
            "传统：旺中有衰。\n"
            + note +
            f"依据：[八字.日支=子] 原文「{source_text}」\n"
        )


class _LegacyCardWriter:
    name = "stub"

    def stream_cards(self, ctx):
        from engine.orchestrator.llm_writer import build_payload
        payload = build_payload(ctx)
        ident = next((str(card.get("id")) for card in payload.get("judgment_cards") or []
                      if str(card.get("id") or "").startswith("bz.")), "")

        def card(title):
            return (
                f"## {title}\n"
                f"主命题：{ident}\n"
                "金句：先看条件再等一下\n"
                "观察：遇到新情况会先确认条件。\n"
                "场景：\n- 换工作前先核对依据。\n- 做决定前先问清楚。\n"
                "张力：稳一点，代价是慢一点。\n"
                "尝试：先改一小步。\n反思：最想保住哪一点？\n"
                "传统：传统说法。\n"
                f"判据：{ident}\n"
                "依据：[八字.日支=子]\n"
            )

        yield ("<<<洞察>>>\n一句洞察。\n\n<<<主题>>>\n"
               + card("表达方式") + "\n" + card("关系里的安全感"))


def test_p4_http_reading_end_to_end_source_and_single_eval(monkeypatch):
    from api.routes import reading as reading_route
    import engine.bazi.engine as bazi_engine
    calls = {"build": 0, "match": 0}
    original_build = bazi_engine.build_bazi_chart
    original_match = bazi_engine.knowledge.match_with_batch
    def build(payload, scope=None):
        calls["build"] += 1
        return original_build(payload, scope=scope)
    def match(*args, **kwargs):
        calls["match"] += 1
        return original_match(*args, **kwargs)
    monkeypatch.setattr(bazi_engine, "build_bazi_chart", build)
    monkeypatch.setattr(bazi_engine.knowledge, "match_with_batch", match)
    store = Store(":memory:")
    set_store(store)
    monkeypatch.setattr(reading_route, "get_engines", lambda: RealEngines())
    monkeypatch.setattr(reading_route, "make_writer", lambda: _CardWriter())
    try:
        with TestClient(create_app()) as client:
            with client.stream("POST", "/api/reading", json={
                "mode": "chart", "focus": "overall", "tier": "standard",
                "systems": ["bazi"],
                "slots": {"birth_date": "1988-02-03", "hour": 12, "minute": 0,
                          "time_precision": "L0", "gender": "male",
                          "birthplace": "北京", "calendar_type": "solar",
                          "is_leap_month": False}}) as response:
                assert response.status_code == 200, response.text
                session_id = response.headers["x-session-id"]
                body = response.read().decode("utf-8")
            assert "event: done" in body
            assert "event: card" in body
            assert '"publication_status":"source"' in body
            assert '"source_claim":"旺中有衰者存，不可損也"' in body
            assert calls == {"build": 1, "match": 1}
            report = client.get(f"/api/session/{session_id}/report",
                                params={"format": "json"}).json()
            cards = next(item for item in report["sections"] if item["id"] == "cards")
            item = cards["items"][0]
            assert item["publication_status"] == "source", item
            assert item["unsupported"] is False
            assert item["main_claim"] == "bz.ditian.shuaiwang"
            assert item["source_claim"] == "旺中有衰者存，不可損也"
            assert "原文「旺中有衰者存，不可損也」" in item["basis"]
            md = client.get(f"/api/session/{session_id}/report", params={"format": "md"})
            assert md.status_code == 200
            assert "依据：" in md.text
            assert "原典支持" in md.text
            assert "旺中有衰者存，不可損也" in md.text
            assert "盘面推读 · 无原典支持" not in md.text
            published = publication_text(store.load_session(session_id).plan)
            assert "依据：" in published
            assert "盘面推读 · 无原典支持" not in published
    finally:
        set_store(None)


def test_p4_http_full_quote_instead_of_limited_claim_is_inference(monkeypatch):
    from api.routes import reading as reading_route
    store = Store(":memory:")
    set_store(store)
    monkeypatch.setattr(reading_route, "get_engines", lambda: RealEngines())
    monkeypatch.setattr(reading_route, "make_writer", lambda: _CardWriter(field="quote"))
    try:
        with TestClient(create_app()) as client:
            with client.stream("POST", "/api/reading", json={
                "mode": "chart", "focus": "overall", "tier": "standard",
                "systems": ["bazi"],
                "slots": {"birth_date": "1988-02-03", "hour": 12, "minute": 0,
                          "time_precision": "L0", "gender": "male",
                          "birthplace": "北京", "calendar_type": "solar",
                          "is_leap_month": False}}) as response:
                assert response.status_code == 200, response.text
                session_id = response.headers["x-session-id"]
                body = response.read().decode("utf-8")
            assert '"publication_status":"inference"' in body
            assert '"source_claim"' not in body
            report = client.get(f"/api/session/{session_id}/report",
                                params={"format": "json"}).json()
            cards = next(item for item in report["sections"] if item["id"] == "cards")
            item = cards["items"][0]
            assert item["publication_status"] == "inference"
            assert item["judgments"] == []
            assert item["basis"] == ""
            assert "source_claim" not in item
            md = client.get(f"/api/session/{session_id}/report", params={"format": "md"})
            assert "盘面推读 · 无原典支持" in md.text
            assert "**原典支持**：" not in md.text
            published = publication_text(store.load_session(session_id).plan)
            assert "盘面推读 · 无原典支持" in published
    finally:
        set_store(None)


def test_p4_http_inference_report_hides_judgment_note(monkeypatch):
    from api.routes import reading as reading_route
    import json
    store = Store(":memory:")
    set_store(store)
    monkeypatch.setattr(reading_route, "get_engines", lambda: RealEngines())
    monkeypatch.setattr(
        reading_route, "make_writer",
        lambda: _CardWriter(field="quote",
                            judgment_note="无（REPORT_JUDGMENT_NOTE_SENTINEL）"))
    try:
        with TestClient(create_app()) as client:
            with client.stream("POST", "/api/reading", json={
                "mode": "chart", "focus": "overall", "tier": "standard",
                "systems": ["bazi"],
                "slots": {"birth_date": "1988-02-03", "hour": 12, "minute": 0,
                          "time_precision": "L0", "gender": "male",
                          "birthplace": "北京", "calendar_type": "solar",
                          "is_leap_month": False}}) as response:
                assert response.status_code == 200, response.text
                session_id = response.headers["x-session-id"]
                response.read()
            report = client.get(f"/api/session/{session_id}/report",
                                params={"format": "json"}).json()
            cards = next(item for item in report["sections"] if item["id"] == "cards")
            record = cards["items"][0]
            assert record["publication_status"] == "inference"
            assert record["judgment_note"] == ""
            md = client.get(f"/api/session/{session_id}/report", params={"format": "md"})
            assert md.status_code == 200
            for text in (report.get("markdown") or "", md.text):
                assert "判据：" not in text
                assert "REPORT_JUDGMENT_NOTE_SENTINEL" not in text
            assert "REPORT_JUDGMENT_NOTE_SENTINEL" not in json.dumps(report)
    finally:
        set_store(None)


def test_p4_http_legacy_report_preserves_frozen_judgments(monkeypatch):
    from api.routes import reading as reading_route
    store = Store(":memory:")
    set_store(store)
    monkeypatch.setattr(reading_route, "get_engines", lambda: RealEngines())
    monkeypatch.setattr(reading_route, "make_writer", lambda: _LegacyCardWriter())
    try:
        with TestClient(create_app()) as client:
            with client.stream("POST", "/api/reading", json={
                "mode": "chart", "focus": "overall", "tier": "standard",
                "systems": ["bazi", "astro"],
                "slots": {"birth_date": "1988-02-03", "hour": 12, "minute": 0,
                          "time_precision": "L0", "gender": "male",
                          "birthplace": "北京", "calendar_type": "solar",
                          "is_leap_month": False}}) as response:
                assert response.status_code == 200, response.text
                session_id = response.headers["x-session-id"]
                response.read()
            plan = store.load_session(session_id).plan
            assert plan["contract"] == "legacy"
            published = plan["publication"]["cards"][0]["published_judgments"]
            assert published
            assert plan["cards_doc"]["cards"][0]["published_judgments"] == []
            report = client.get(f"/api/session/{session_id}/report",
                                params={"format": "json"}).json()
            cards = next(item for item in report["sections"] if item["id"] == "cards")
            assert cards["items"][0]["judgments"] == published
    finally:
        set_store(None)


def test_cards_from_reviewed_personality_priority():
    from engine.bazi.engine import build_bazi_chart
    from engine.knowledge.match_record import EvaluationScope
    from engine.reading.judgment_cards import cards_from
    chart, _ = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026},
        EvaluationScope("s1", "b1"))
    cards = cards_from({"bazi": chart}, focus="overall")
    assert "bz.ditian.shuaiwang" in [card.get("id") for card in cards]
    assert sum(card.get("topic") == "性格" for card in cards) == 1


def test_real_scope_matches_source():
    from engine.bazi.engine import build_bazi_chart
    from engine.knowledge import rules_for
    from engine.knowledge.match_record import EvaluationScope
    scope = EvaluationScope("s1", "b1")
    chart, batch = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
        "gender": "male", "time_precision": "L0", "query_year": 2026}, scope)
    rule = next(r for r in rules_for("bazi") if r.id == "bz.ditian.shuaiwang")
    card = _card(title="滴天髓", anchors=["[八字.日支=子]"],
                 main_claim=rule.id, basis="原文「旺中有衰者存，不可損也」")
    publication = build_publication([card], {0: []}, contract="term_v1",
                                    delivered={rule.id: rule.citation.to_dict()},
                                    charts={"bazi": chart}, scope=scope,
                                    evaluation_queries={"bazi": batch})
    assert publication["cards"][0]["status"] == "source"
    assert publication["cards"][0]["payload"]["source_claim"] == "旺中有衰者存，不可損也"


def test_p4_cross_scope_batch_and_basis_fail_closed():
    from engine.knowledge.match_record import EvaluationScope
    publication, rule, batch = _real_source_publication()
    assert publication["cards"][0]["status"] == "source"
    assert publication["cards"][0]["payload"]["source_claim"] == "旺中有衰者存，不可損也"
    for scope in (EvaluationScope("s2", "b1"), EvaluationScope("s1", "b2")):
        pub, _, _ = _real_source_publication(scope=scope)
        card = pub["cards"][0]
        assert card["status"] == "inference"
        assert card["payload"]["judgments"] == []
        assert "source_claim" not in card["payload"]
    claim = "旺中有衰者存，不可損也"
    for basis in ("", "原文「" + claim + "加一句」",
                  "原文「" + claim + "」原文「另一句」",
                  f"原文「{claim}」 原文「」",
                  f"原文「{claim}』",
                  f"原文『{claim}』"):
        pub, _, _ = _real_source_publication(basis=basis)
        card = pub["cards"][0]
        assert card["status"] == "inference"
        assert card["payload"]["judgments"] == []
        assert card["payload"]["basis"] == ""
        assert "source_claim" not in card["payload"]
    class FakeQuery:
        def qualify(self, *args, **kwargs):
            return True
    pub, _, _ = _real_source_publication(query_override=FakeQuery())
    assert pub["cards"][0]["status"] == "inference"


def test_weak_support_is_inference_not_source():
    card = _card()
    delivered = {"bz.example": {"verbatim": True, "verdict": "弱支持",
                               "when": "不相关的条件"}}
    publication = build_publication([card], {0: []}, contract="term_v1",
                                    delivered=delivered, charts={})
    assert publication["cards"][0]["status"] == "inference"


def test_bad_anchor_types_are_unpublished():
    card = _card(anchors=["[伪造.unmapped_field=1]"])
    findings = [{"kind": "anchor", "code": "namespace_absent",
                 "severity": "advisory", "anchor": "[伪造.unmapped_field=1]",
                 "reason": "体系不在场"}]
    publication = build_publication([card], {0: findings}, contract="term_v1",
                                    delivered={"bz.example": {"verbatim": True,
                                                              "verdict": "支持", "when": "月令"}},
                                    charts={})
    assert publication["available"] is False
    assert publication["unpublished"][0]["reason_code"] == "no_valid_anchor"
    assert "namespace_absent" in publication["unpublished"][0]["invalid_anchor_codes"]


def test_sse_inference_payload_has_no_judgments_or_original_basis():
    card = _card()
    delivered = {"bz.example": {"verbatim": True, "verdict": "反向",
                               "when": "月令"}}
    allowed = {"bz.example"}
    event = _card_event(card, 0, {}, check_card, None, contract="term_v1",
                        allowed_judgment_ids=allowed,
                        delivered_judgments=delivered)
    assert event is not None
    assert event.data["unsupported"] is True
    assert event.data["judgments"] == []
    assert event.data["basis"] == ""


def test_report_marks_inference_and_hides_unpublished():
    publication = _pub("inference")
    sections = build_report_sections(
        session_id="s1", slots={}, charts={}, summaries={}, messages=[],
        publication=publication)
    cards = next(item for item in sections["sections"] if item["id"] == "cards")
    assert cards["items"][0]["publication_status"] == "inference"
    assert cards["items"][0]["unsupported"] is True
    md = render_markdown(sections)
    assert "盘面推读 · 无原典支持" in md


def test_all_unpublished_has_no_cards_section():
    publication = _pub("source", anchors=[])
    sections = build_report_sections(
        session_id="s1", slots={}, charts={}, summaries={}, messages=[],
        publication=publication)
    assert not any(item["id"] == "cards" for item in sections["sections"])
    assert "伤官格" not in render_markdown(sections)


CHARTS = {"bazi": {"pillars": {"day": {"ganzhi": "乙酉", "zhi": "酉",
                                              "hide_gan": ["辛"]}}}}


def _real_pub(anchor: str):
    card = _card(anchors=[anchor])
    delivered = {"bz.example": {"verbatim": True, "verdict": "支持", "when": "月令"}}
    from engine.orchestrator.cards import check_card
    findings = check_card(card, CHARTS, contract="term_v1",
                          allowed_judgment_ids={"bz.example"},
                          delivered_judgments=delivered)
    return build_publication([card], {0: findings}, contract="term_v1",
                             delivered=delivered, charts=CHARTS)


def test_real_chart_anchor_validation():
    assert _real_pub("[八字.日支=酉]")["cards"][0]["status"] == "inference"
    unknown = _real_pub("[伪造.日月=酉]")
    assert unknown["available"] is False
    assert unknown["unpublished"][0]["reason_code"] == "no_valid_anchor"
    bad_path = _real_pub("[八字.日支.寿元=八十]")
    assert bad_path["available"] is False
    mismatch = _real_pub("[八字.日支=申]")
    assert mismatch["available"] is False
    assert mismatch["unpublished"][0]["reason_code"] == "contradictory_anchor"


def test_contradictory_anchor_is_unpublished():
    card = _card()
    findings = [{"kind": "anchor", "code": "value_mismatch", "severity": "fatal",
                 "anchor": "[八字.格局=伤官格]", "reason": "值与盘面矛盾"}]
    publication = build_publication([card], {0: findings}, contract="term_v1",
                                    delivered={"bz.example": {"verbatim": True,
                                                              "verdict": "支持", "when": "月令"}},
                                    charts={})
    assert publication["available"] is False
    assert publication["unpublished"][0]["reason_code"] == "contradictory_anchor"


def test_report_api_json_and_markdown_use_publication():
    store = Store(":memory:")
    set_store(store)
    try:
        session = store.create_session(session_id="s1")
        session.plan = {"publication": _pub("inference"), "suggestion_items": []}
        store.save_session(session)
        with TestClient(create_app()) as client:
            body = client.get("/api/session/s1/report", params={"format": "json"}).json()
            cards = next(item for item in body["sections"] if item["id"] == "cards")
            assert cards["items"][0]["publication_status"] == "inference"
            assert cards["items"][0]["unsupported"] is True
            md = client.get("/api/session/s1/report", params={"format": "md"})
            assert md.status_code == 200
            assert "attachment" in md.headers.get("content-disposition", "")
            assert "盘面推读 · 无原典支持" in md.text
    finally:
        set_store(None)


def _dirty_inference_cards_doc() -> dict:
    return {"cards": [{
        "title": "推读卡", "observe": "观察", "tension": "张力", "attempt": "尝试",
        "tradition": "传统", "basis": "RAW_BASIS_SENTINEL",
        "judgments": ["RAW_JUDGMENT_SENTINEL"], "published_judgments": [],
        "source_claim": "RAW_CLAIM_SENTINEL", "publication_status": "inference",
        "judgment_note": "RAW_NOTE_SENTINEL",
        "unsupported": True, "scenes": ["场景"], "reflect": ["反思"],
        "anchors": ["[八字.日支=子]"],
    }]}


def _assert_report_has_no_cards(client, session_id="s1"):
    import json
    body = client.get(f"/api/session/{session_id}/report",
                      params={"format": "json"}).json()
    assert "cards" not in {section["id"] for section in body["sections"]}
    for text in (json.dumps(body, ensure_ascii=False), body.get("markdown") or ""):
        for sentinel in ("RAW_BASIS_SENTINEL", "RAW_JUDGMENT_SENTINEL",
                         "RAW_CLAIM_SENTINEL", "RAW_NOTE_SENTINEL"):
            assert sentinel not in text
    md = client.get(f"/api/session/{session_id}/report", params={"format": "md"})
    assert md.status_code == 200
    for sentinel in ("RAW_BASIS_SENTINEL", "RAW_JUDGMENT_SENTINEL",
                     "RAW_CLAIM_SENTINEL", "RAW_NOTE_SENTINEL"):
        assert sentinel not in md.text
    return body, md


def test_term_v1_report_missing_or_invalid_publication_fails_closed(monkeypatch):
    cases = (("omitted", "omit", None),
             ("none", "set", None),
             ("empty", "set", {}),
             ("invalid", "set", {"schema_version": 999, "cards": []}))
    for _name, mode, publication in cases:
        store = Store(":memory:")
        set_store(store)
        try:
            session = store.create_session(session_id="s1")
            plan = {"contract": "term_v1", "cards_doc": _dirty_inference_cards_doc()}
            if mode == "set":
                plan["publication"] = publication
            session.plan = plan
            store.save_session(session)
            with TestClient(create_app()) as client:
                _assert_report_has_no_cards(client)
        finally:
            set_store(None)


def test_legacy_report_non_null_invalid_publication_closes_fallback(monkeypatch):
    for publication in ({}, {"schema_version": 999, "cards": []}):
        store = Store(":memory:")
        set_store(store)
        try:
            session = store.create_session(session_id="s1")
            session.plan = {"contract": "", "publication": publication,
                            "cards_doc": _dirty_inference_cards_doc()}
            store.save_session(session)
            with TestClient(create_app()) as client:
                _assert_report_has_no_cards(client)
        finally:
            set_store(None)


def test_legacy_report_fallback_sanitizes_inference():
    body = build_report_sections(
        session_id="s1", slots={}, charts={}, summaries={}, messages=[],
        cards=_dirty_inference_cards_doc(), publication=None, contract="")
    card = next(section for section in body["sections"]
                if section["id"] == "cards")["items"][0]
    assert card["basis"] == ""
    assert card["judgments"] == []
    assert card["judgment_note"] == ""
    assert "source_claim" not in card
    md = render_markdown(body)
    for sentinel in ("RAW_BASIS_SENTINEL", "RAW_JUDGMENT_SENTINEL",
                     "RAW_CLAIM_SENTINEL", "RAW_NOTE_SENTINEL",
                     "判据：", "**原典支持**"):
        assert sentinel not in md


def _valid_source_publication() -> dict:
    payload = {
        "title": "源卡", "takeaway": "金句", "basis_line": "盘面",
        "script": "八字", "tradition": "传统", "observe": "观察",
        "scenes": ["场景"], "tension": "张力", "attempt": "尝试",
        "reflect": ["反思"], "anchors": ["[八字.日支=子]"],
        "judgments": ["bz.x"], "judgment_note": "", "basis": "依据",
        "publication_status": "source",
        "source_claim": "旺中有衰者存，不可損也",
    }
    return {
        "schema_version": 1, "contract": "term_v1",
        "cards": [{
            "card_id": 0, "status": "source", "publication_status": "source",
            "title": "源卡", "main_claim": "bz.x", "unsupported": False,
            "published_anchors": ["[八字.日支=子]"],
            "published_judgments": ["bz.x"], "payload": payload,
        }],
        "unpublished": [], "counts": {"published": 1, "unpublished": 0},
        "available": True, "insight": "", "boundary": [],
    }


def test_report_rejects_malformed_publication_evidence_without_500(monkeypatch):
    bad_anchors = _valid_source_publication()
    bad_anchors["cards"][0]["published_anchors"] = [1]
    bad_note = _valid_source_publication()
    bad_note["cards"][0]["payload"]["judgment_note"] = 123
    for publication in (bad_anchors, bad_note):
        body = build_report_sections(
            session_id="s1", slots={}, charts={}, summaries={}, messages=[],
            cards=_dirty_inference_cards_doc(), publication=publication,
            contract="term_v1")
        assert "cards" not in {section["id"] for section in body["sections"]}
        for sentinel in ("RAW_BASIS_SENTINEL", "RAW_JUDGMENT_SENTINEL",
                         "RAW_CLAIM_SENTINEL", "RAW_NOTE_SENTINEL"):
            assert sentinel not in render_markdown(body)
        store = Store(":memory:")
        set_store(store)
        try:
            session = store.create_session(session_id="s1")
            session.plan = {"contract": "term_v1", "publication": publication,
                            "cards_doc": _dirty_inference_cards_doc()}
            store.save_session(session)
            with TestClient(create_app()) as client:
                _assert_report_has_no_cards(client)
        finally:
            set_store(None)


def test_report_frozen_source_with_unsupported_hides_source_claim(monkeypatch):
    import json
    claim = "旺中有衰者存，不可損也"
    for contract in ("term_v1", "legacy"):
        publication = _valid_source_publication()
        publication["contract"] = contract
        record = publication["cards"][0]
        record["unsupported"] = True
        record["payload"]["source_claim"] = "UNSUPPORTED_SOURCE_CLAIM_SENTINEL"
        store = Store(":memory:")
        set_store(store)
        try:
            session = store.create_session(session_id="s1")
            session.plan = {"contract": contract, "publication": publication,
                            "cards_doc": _dirty_inference_cards_doc()}
            store.save_session(session)
            with TestClient(create_app()) as client:
                body = client.get("/api/session/s1/report",
                                  params={"format": "json"}).json()
                cards = next(item for item in body["sections"]
                             if item["id"] == "cards")
                row = cards["items"][0]
                assert "source_claim" not in row
                assert row["basis"] == ""
                assert row["judgments"] == []
                assert row["judgment_note"] == ""
                assert "UNSUPPORTED_SOURCE_CLAIM_SENTINEL" not in json.dumps(
                    body, ensure_ascii=False)
                md = client.get("/api/session/s1/report", params={"format": "md"})
                assert md.status_code == 200
                assert "UNSUPPORTED_SOURCE_CLAIM_SENTINEL" not in md.text
        finally:
            set_store(None)
    publication = _valid_source_publication()
    record = publication["cards"][0]
    assert record["unsupported"] is False
    assert record["payload"]["source_claim"] == claim
    store = Store(":memory:")
    set_store(store)
    try:
        session = store.create_session(session_id="s1")
        session.plan = {"contract": "term_v1", "publication": publication}
        store.save_session(session)
        with TestClient(create_app()) as client:
            body = client.get("/api/session/s1/report",
                              params={"format": "json"}).json()
            cards = next(item for item in body["sections"] if item["id"] == "cards")
            assert cards["items"][0]["source_claim"] == claim
            md = client.get("/api/session/s1/report", params={"format": "md"})
            assert md.status_code == 200
            assert f"**原典支持**：「{claim}」" in md.text
    finally:
        set_store(None)


def test_publication_text_only_renders_published_cards():
    inference = publication_text({"publication": _pub("inference")})
    assert "伤官格" in inference
    assert "盘面推读 · 无原典支持" in inference
    assert "未发表" not in inference
    assert "张力：" in inference and "尝试：" in inference and "反思：" in inference
    unpublished = publication_text({"publication": _pub("source", anchors=[])})
    assert "伤官格" not in unpublished


def test_term_missing_publication_does_not_leak_raw_cards():
    raw = {"contract": "term_v1", "publication": None,
           "cards_doc": {"cards": [{"title": "RAW_SENTINEL", "observe": "RAW_BODY"}]}}
    out = publication_text(raw)
    assert "RAW_SENTINEL" not in out and "RAW_BODY" not in out
    assert "没有可发表" in out
    legacy = {"contract": "", "cards_doc": {"cards": [{"title": "LEGACY_SENTINEL"}]}}
    assert "LEGACY_SENTINEL" in publication_text(legacy)
    mixed = {"contract": "term_v1", "publication": _pub("inference"),
             "cards_doc": {"cards": [{"title": "RAW_SENTINEL"}]}}
    assert "RAW_SENTINEL" not in publication_text(mixed)


def test_invalid_modern_publication_fails_closed():
    raw = {"cards_doc": {"cards": [{"title": "RAW_SENTINEL"}]}}
    cases = [
        "truthy-string",
        {"schema_version": 999, "cards": []},
        {"schema_version": 1, "cards": ["not-a-record"]},
        {"schema_version": 1, "cards": [{"status": "unpublished",
                                           "title": "RAW_SENTINEL", "payload": {}}]},
    ]
    for publication in cases:
        plan = {**raw, "contract": "term_v1", "publication": publication}
        out = publication_text(plan)
        assert "RAW_SENTINEL" not in out
        assert "没有可发表" in out


def test_validator_matches_renderer_types():
    raw = "RAW_SENTINEL"
    cases = [
        {"schema_version": 1, "cards": [{"status": "source", "title": raw}]},
        {"schema_version": 1, "cards": [{"status": "source", "payload": {"title": raw, "scenes": 1}}]},
        {"schema_version": 1, "cards": [{"status": "source", "payload": {"title": 123}}]},
        {"schema_version": True, "cards": []},
        {"schema_version": 1, "cards": [{"status": "source", "title": None,
                                            "payload": {"title": 123}}]},
        {"schema_version": 1, "insight": 123, "cards": []},
        {"schema_version": 1, "boundary": 123, "cards": []},
        {"schema_version": 1, "boundary": "BAD_BOUNDARY", "cards": []},
    ]
    for publication in cases:
        out = publication_text({"contract": "term_v1", "publication": publication,
                                "cards_doc": {"cards": [{"title": raw}]}})
        assert raw not in out
        assert "没有可发表" in out


def test_carryover_only_returns_published_cards():
    publication = _pub("source")
    session = {"session_id": "s1", "focus": "overall", "plan": {"publication": publication},
               "card_feedback": {0: {"verdict": "off"}}, "feedback": {}}
    payload = carryover([session])
    assert [item["index"] for item in payload["last_cards"]] == [0]
    assert payload["avoid_themes"] == ["伤官格"]
