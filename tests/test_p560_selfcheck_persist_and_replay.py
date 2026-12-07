# -*- coding: utf-8 -*-
"""P5-60：整篇级自检**落库**，报告页与解读页读同一份；会话 JSON 可离线重放判据。

两个已核实的缺口（同一类：会话没落库）：

1. 报告页拿不到整篇级自检。`api/report.py::build_report_sections` 的载荷里
   只有 `meta/birth/sections/appendix/capabilities/disclaimer`；`seg=form`
   随 SSE 发完即弃，会话里没有留存，报告页只能留一条注释。
2. 离线无法重放判据。`chart` 事件的 `payload` 是**展示摘要**（`card_view` 七字段），
   没有 `evidence.text`，于是重放时 `judgment_cards.card_of` 全返回 None，
   每条判据都被重算成 `judgment:unknown_id`（P5-56 实测 c1/c2 各 3 条）。

本文件钉住三件事：

- `seg=form` 那条事件**进了会话**（assistant 消息的 `events`），报告载荷里的
  `self_check` 与它**逐字段相等**——不是"都有 status/detail"这种键名相等；
- `chart` 事件落库时补的 `evidence` 足以让判据 id 全部解析出来；
- 用**落库后的会话 JSON**（charts + plan.cards_doc + messages）离线重跑，
  逐卡 findings 与在线事件**逐条相等**（条数与 reason 文本）。

老会话（没有 `self_check`、chart payload 没有 evidence）必须能照常出报告：
`self_check is None`，不报错、也不画空自检块（前端那条由 P5-59 的
`SelfCheckFold` 自己 `return null`）。
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.replay import replay_events
from api.report import build_report_sections, self_check_of
from api.store import Store, get_store, set_store
from engine.orchestrator import events as ev
from engine.orchestrator.session import Session
from engine.reading import judgment_cards

SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
         "birthplace": "北京", "time_precision": "L0"}


# ---------------------------------------------------------------- 工具

def parse_sse(body: str) -> list[dict]:
    out: list[dict] = []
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


def form_of(events: list[dict]) -> dict:
    return next(event["data"] for event in events
                if event["type"] == ev.SEGMENT
                and (event["data"] or {}).get("seg") == ev.SEG_FORM)


def card_findings(events: list) -> list[tuple]:
    """逐卡 findings 的白盒形状：(index, 桶, kind, reason)。事件可以是 dict 也可以是 Event。

    两份事件流的比较必须落到这四个字段上：只比 kind 会漏掉"同一条判据换了说法"，
    只比条数会漏掉"两条并成一条"——而 reason 是给读者的原话，它变了就是内容变了。

    **按 index 只留最后一条卡事件**：流式阶段会先发一版"字段还没写完"的卡
    （判据行/依据行在后面才到），收尾再用最终文档重发一次；页面按 index 覆盖，
    读者看到的只有最终版。拿全部事件做比较会把"中间态"算成真 finding
    （P5-60 实测：真样本中间态有 2 条 `judgment:none`，最终版一条都没有）。
    `tests/test_p556_outlets.py::_card_findings` 是同一条口径。
    """
    latest: dict = {}
    for event in events:
        if isinstance(event, dict):
            etype, data = event.get("type"), event.get("data") or {}
        else:
            etype, data = event.type, event.data if isinstance(event.data, dict) else {}
        if etype == ev.CARD:
            latest[data.get("index")] = data
    rows: list[tuple] = []
    for index in sorted(latest, key=lambda value: (value is None, value)):
        data = latest[index]
        for bucket in ("quality", "style"):
            for finding in data.get(bucket) or []:
                rows.append((index, bucket, finding.get("kind"), finding.get("reason")))
        for reason in data.get("blocked") or []:
            rows.append((index, "blocked", "<reason>", reason))
    return rows


# ---------------------------------------------------------------- fixture

@pytest.fixture()
def client():
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as test_client:
        yield test_client
    set_store(None)


@pytest.fixture()
def reading(client):
    """真跑一次 `mode=chart` 的解读（回放写手），返回 (会话 id, SSE 事件)。"""
    resp = client.post("/api/reading", json={"mode": "chart", "focus": "career",
                                             "slots": SLOTS})
    assert resp.status_code == 200, resp.text
    return resp.headers["x-session-id"], parse_sse(resp.text)


def session_of(session_id: str):
    return get_store().load_session(session_id)


def messages_of(session_id: str) -> list[dict]:
    return get_store().messages(session_id)


# ---------------------------------------------------------------- ① 落库

class TestTheFormEventIsStoredInTheSession:
    def test_it_reaches_the_assistant_message(self, reading):
        sid, events = reading
        form = form_of(events)
        assert form["detail"], "这条样本必须真的带 findings，否则下面测的是空块"
        stored = [event for message in messages_of(sid)
                  for event in (message.get("events") or [])
                  if event.get("type") == ev.SEGMENT]
        assert len(stored) == 1, [event.get("data") for event in stored]
        assert stored[0]["data"] == form, "落库的那条不是流上发的那条"

    def test_the_reason_text_is_not_rewritten_on_the_way_in(self, reading):
        sid, events = reading
        form = form_of(events)
        stored = next(event for message in messages_of(sid)
                      for event in (message.get("events") or [])
                      if event.get("type") == ev.SEGMENT)["data"]
        assert [row["reason"] for row in stored["detail"]] == \
               [row["reason"] for row in form["detail"]]
        assert [row.get("detail") for row in stored["detail"]] == \
               [row.get("detail") for row in form["detail"]]


# ---------------------------------------------------------------- ② 报告页同形

class TestTheReportCarriesTheSameSelfCheck:
    def test_every_field_is_equal_not_just_the_key_names(self, reading, client):
        sid, events = reading
        form = form_of(events)
        report = client.get(f"/api/session/{sid}/report?format=json").json()
        # 逐字段：status / why / detail / seg 全等；加字段、改字段都过不去。
        assert report["self_check"] == form
        assert set(report["self_check"]) == set(form)
        assert len(report["self_check"]["detail"]) == len(form["detail"])

    def test_the_report_markdown_does_not_smuggle_the_check_in(self, reading, client):
        """自检是维护者口径（原话里可能带字段名），只上折叠块，不进可下载正文。"""
        sid, _events = reading
        md = client.get(f"/api/session/{sid}/report").text
        assert "本篇自检" not in md


# ---------------------------------------------------------------- ③ 老会话

class TestOlderSessions:
    def test_no_form_event_means_no_self_check_and_no_error(self, client, bazi_chart):
        store = get_store()
        session = store.create_session("s_p560_old")
        session.charts = {"bazi": bazi_chart}
        store.save_session(session)
        store.append_message(session.id, "assistant", "旧会话的正文",
                             events=[{"type": "chart",
                                      "data": {"kind": "bazi", "payload": {"knowledge": []}}}])
        resp = client.get("/api/session/s_p560_old/report?format=json")
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert payload["self_check"] is None
        assert payload["appendix"]["views"], "老会话的盘面视图也要照常出"

    def test_the_helper_tolerates_missing_and_broken_events(self):
        assert self_check_of([]) is None
        assert self_check_of([{"role": "assistant", "events": None}]) is None
        assert self_check_of([{"events": [{"type": "segment", "data": None}]}]) is None
        assert self_check_of([{"events": ["not-a-dict"]}]) is None

    def test_a_missing_field_does_not_turn_into_a_fake_check(self):
        """没有 form 事件时不许退化成 `degraded` 那条提示——那是另一件事。"""
        report = build_report_sections(
            session_id="s_x", slots={}, charts={}, summaries={}, messages=[])
        assert report["self_check"] is None


# ---------------------------------------------------------------- ④ 判据可重放

class TestTheStoredChartEventsCanResolveJudgments:
    def test_knowledge_items_carry_evidence_text(self, reading):
        sid, _events = reading
        charts = session_of(sid).charts
        for message in messages_of(sid):
            for event in message.get("events") or []:
                if event.get("type") != ev.CHART:
                    continue
                kind = event["data"].get("kind")
                payload = event["data"].get("payload") or {}
                by_id = {item.get("id"): item for item in charts[kind].get("knowledge") or []}
                for item in payload.get("knowledge") or []:
                    evidence = item.get("evidence")
                    assert isinstance(evidence, dict), (kind, item.get("id"))
                    source = by_id[item["id"]]["evidence"]
                    # 落库形状 = `text/book/paragraph` + 裁过的 `sources`（只要判据卡读的三键）。
                    # `sources[].quote` 必须跟着落库，否则重放时判据卡拿不到逐字原文，
                    # 整块「原典判据」会静默变空（见 `api/routes/reading.EVIDENCE_SOURCE_FIELDS`）。
                    expected = {key: source[key] for key in ("text", "book", "paragraph")}
                    expected["sources"] = [
                        {key: src[key] for key in ("book", "paragraph", "quote") if key in src}
                        for src in source.get("sources") or []]
                    assert evidence == expected
                    # 引文一字不改：落库的必须是引擎那一份原文
                    assert evidence["text"] == source["text"]
                    assert evidence["text"].strip()

    def test_the_judgment_index_is_the_same_from_events_and_from_the_session(self, reading):
        sid, _events = reading
        charts = session_of(sid).charts
        from_events = {event["data"].get("kind"): (event["data"].get("payload") or {})
                       for message in messages_of(sid)
                       for event in (message.get("events") or [])
                       if event.get("type") == ev.CHART}
        assert from_events, "没找到落库的 chart 事件"
        assert set(judgment_cards.index_of(from_events)) == \
               set(judgment_cards.index_of(charts))

    def test_ziwei_sihua_survives_as_a_lossless_list(self, reading):
        """事件里 `sihua` 是展示用的 list（四化各一行）；解码回 dict 与引擎逐键相等。

        这条是"不重复存一份 dict"的依据：列表里 kind/star 都在，解码无损。
        """
        sid, _events = reading
        charts = session_of(sid).charts
        payload = next(event["data"].get("payload") or {}
                       for message in messages_of(sid)
                       for event in (message.get("events") or [])
                       if event.get("type") == ev.CHART
                       and event["data"].get("kind") == "ziwei")
        decoded = {row["kind"]: row["star"] for row in payload.get("sihua") or []}
        assert decoded == charts["ziwei"]["sihua"]


# ---------------------------------------------------------------- ⑤ 离线重放

class TestOfflineReplayFromTheStoredSession:
    def test_card_findings_are_identical_after_a_store_round_trip(self, reading):
        sid, events = reading
        session = session_of(sid)
        online = card_findings(events)
        offline = card_findings(replay_events(session))
        assert online, "在线没有任何逐卡 finding，重放比较会变成空对空"
        assert offline == online, {
            "only_online": [row for row in online if row not in offline],
            "only_offline": [row for row in offline if row not in online],
        }

    def test_the_same_holds_when_the_json_goes_through_disk(self, reading, tmp_path):
        """会话 JSON 过一遍文件（store 里存的就是 JSON 文本）：编码/转义不能坏。"""
        sid, events = reading
        session = session_of(sid)
        payload = {"charts": session.charts, "plan": session.plan,
                   "messages": messages_of(sid)}
        path = tmp_path / "session.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        restored = json.loads(path.read_text(encoding="utf-8"))
        offline = card_findings(replay_events(Session(
            id=sid, charts=restored["charts"], plan=restored["plan"])))
        assert offline == card_findings(events)

    def test_anchor_judgment_quote_families_are_all_covered(self, reading):
        """重放比较必须真的覆盖 anchor/judgment/quote 三族，否则相等是空的。"""
        _sid, events = reading
        kinds = {row[2] for row in card_findings(events)}
        families = {prefix for prefix in ("anchor", "judgment:", "quote:")
                    if any(str(kind).startswith(prefix) for kind in kinds)}
        assert families == {"anchor", "judgment:", "quote:"}, kinds

    def test_the_three_families_have_the_same_count_and_reasons(self, reading):
        sid, events = reading
        online = card_findings(events)
        offline = card_findings(replay_events(session_of(sid)))

        def family(rows: list[tuple]) -> dict[str, list[tuple]]:
            out: dict[str, list[tuple]] = {}
            for index, bucket, kind, reason in rows:
                for prefix in ("anchor", "judgment:", "quote:"):
                    if str(kind).startswith(prefix):
                        out.setdefault(prefix, []).append((index, bucket, kind, reason))
            return out

        online_family = family(online)
        offline_family = family(offline)
        assert set(online_family) == set(offline_family) == {"anchor", "judgment:", "quote:"}
        for key in online_family:
            assert len(online_family[key]) == len(offline_family[key]), key
            assert offline_family[key] == online_family[key], key

    def test_a_session_without_cards_says_so_instead_of_passing_quietly(self, bazi_chart):
        """三段式会话没有 `cards_doc`：重放必须报"不覆盖"，不能返回空 findings 冒充通过。"""
        session = Session(id="s_p560_three", charts={"bazi": bazi_chart}, plan={})
        with pytest.raises(ValueError):
            replay_events(session)
