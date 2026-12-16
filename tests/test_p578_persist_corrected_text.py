# -*- coding: utf-8 -*-
"""docs/78 H1：落库正文＝读者实际看到的终稿（`corrected` 覆盖 `delta`）。

缺口原话（docs/78 §2 H1）：`api/routes/reading.py` 只把 `delta` 拼进 `messages`，
重写后的 `corrected` 事件没进库——直播页看到终稿，**刷新后的报告页是重写前的旧稿**
（星座与塔罗都实测到）。

本文件钉四件事：

1. **折叠规则**：同一段先 `delta` 后 `corrected`，落库只留 `corrected`（旧文字一个字都不剩）；
2. **反证**：只有 `delta` 时逐字不变，且段序按 `ev.SEGMENTS`（与 `stream_answer` 的 `joined` 同序）；
3. **接口链路**：走真 `/api/reading`，落库正文与报告页（`json` / `md`）都是终稿；
4. **真写手链路**：带 `rewrite` 的假写手跑真 `stream_answer`，验证「结论被暂扣到依据段收齐后
   才判」造成的**段序交错**（`corrected(verdict)` 排在 `reason` 的 delta 之后）不会把同段文本串掉
   ——这正是"按 seg 维护"而不是"按到达顺序拼一个字符串"的理由。
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.routes.reading as reading_route
from api.main import create_app
from api.routes.reading import _final_text
from api.store import Store, set_store
from engine.orchestrator import events as ev

OLD_VERDICT = "旧稿：今年事业是被推着走的，先撑住再说。"
FIXED_VERDICT = "终稿：2026 年下半年先稳节奏，再谈扩张。"
REASON = "盘面：官禄宫无主星，所以节奏不由自己定。"
ADVICE = "1. [本周内] 每天睡前记一行今天完成的事（自检：周末能数出至少 4 行）"
SUGGEST_ITEM = {"when": "本周内", "do": "每天睡前记一行今天完成的事",
                "verify": "周末能数出至少 4 行"}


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


def assistant_text(session_id: str) -> str:
    from api.store import get_store

    return next(message["text"] for message in get_store().messages(session_id)
                if message["role"] == "assistant")


def base_answer(payload: dict) -> str:
    """报告载荷里「底牌」那一节的问答正文（报告页真正渲染的那一份）。"""
    section = next(item for item in payload["sections"] if item["id"] == "base")
    return "\n".join(block["answer"] for block in section["blocks"]
                     if block.get("type") == "qa")


# ---------------------------------------------------------------- ① 折叠规则

class TestTheFoldRule:
    def test_corrected_replaces_every_earlier_delta_of_the_same_segment(self):
        """同一段先流了两块 delta，再收到 corrected：库里只能是 corrected 那一份。

        这就是 H1 的病灶：旧实现把两个 delta 都拼进 `messages.text`，
        `corrected` 只在 SSE 里出现一次，报告页永远拿不到它。
        """
        events = [
            ev.delta(ev.SEG_VERDICT, "旧稿：今年事业"),
            ev.delta(ev.SEG_VERDICT, "是被推着走的，先撑住再说。"),
            ev.delta(ev.SEG_REASON, REASON),
            ev.corrected(ev.SEG_VERDICT, FIXED_VERDICT, why="锚点校验失败：value_mismatch"),
        ]
        text = _final_text(events)
        assert text == f"{FIXED_VERDICT}\n{REASON}"
        assert "旧稿" not in text, "重写前的文字还在库里"
        assert "撑住" not in text

    def test_corrected_for_the_reason_segment_leaves_the_verdict_alone(self):
        events = [
            ev.delta(ev.SEG_VERDICT, "结论：先稳后动。"),
            ev.delta(ev.SEG_REASON, "依据旧稿。"),
            ev.corrected(ev.SEG_REASON, "依据终稿。", why="引文没对上"),
        ]
        assert _final_text(events) == "结论：先稳后动。\n依据终稿。"

    def test_a_corrected_without_any_delta_still_lands(self):
        """`ReadingView` 对没有 delta 的段也会把 corrected 插进去；折叠要同形。"""
        events = [ev.corrected(ev.SEG_ADVICE, ADVICE, why="建议不合格式")]
        assert _final_text(events) == ADVICE


# ---------------------------------------------------------------- ② 反证

class TestDeltasOnly:
    def test_text_is_untouched_when_no_rewrite_happened(self):
        events = [ev.delta(ev.SEG_VERDICT, OLD_VERDICT),
                  ev.delta(ev.SEG_REASON, REASON),
                  ev.delta(ev.SEG_ADVICE, ADVICE)]
        assert _final_text(events) == f"{OLD_VERDICT}\n{REASON}\n{ADVICE}"

    def test_segment_order_is_the_contract_order_not_the_arrival_order(self):
        """与 `stream_answer` 的 `joined` 同序（`ev.SEGMENTS`）：报告正文必须与自检量的那份同源。"""
        events = [ev.delta(ev.SEG_ADVICE, "建议。"),
                  ev.delta(ev.SEG_VERDICT, "结论。"),
                  ev.delta(ev.SEG_REASON, "依据。")]
        assert _final_text(events) == "结论。\n依据。\n建议。"

    def test_non_text_events_do_not_leak_into_the_body(self):
        events = [ev.delta(ev.SEG_VERDICT, "结论。"),
                  ev.segment(ev.SEG_VERDICT, status="ok"),
                  ev.reply("这是提示，不是正文。"),
                  ev.suggest([SUGGEST_ITEM])]
        assert _final_text(events) == "结论。"


# ---------------------------------------------------------------- fixture

@pytest.fixture()
def client():
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as test_client:
        yield test_client
    set_store(None)


def _scripted(events: list[ev.Event]):
    """把一段固定事件序列冒充成 `oneshot.reading`（接口链路测的是落库，不是生成）。"""
    def run(request, *, writer=None, engines=None, today=None, charts_out=None, scope=None):
        if charts_out is not None:
            charts_out.update({})
        yield from events
    return run


def _delta_then_corrected() -> list[ev.Event]:
    return [
        ev.state(ev.S4),
        ev.delta(ev.SEG_VERDICT, "旧稿：今年事业"),
        ev.delta(ev.SEG_VERDICT, "是被推着走的，先撑住再说。"),
        # 依据段的 delta 先到（结论段被暂扣到依据段收齐后才判，见 answer.stream_answer）
        ev.delta(ev.SEG_REASON, REASON),
        ev.delta(ev.SEG_ADVICE, ADVICE),
        ev.corrected(ev.SEG_VERDICT, FIXED_VERDICT, why="锚点校验失败：value_mismatch"),
        ev.segment(ev.SEG_VERDICT, status="ok"),
        ev.suggest([SUGGEST_ITEM]),
        ev.done("r_test", plan={"mode": "zodiac", "focus": "career", "tier": "standard",
                                "charts": [], "suggestion_items": [SUGGEST_ITEM]}),
    ]


def _post_zodiac(client, monkeypatch, events: list[ev.Event]):
    monkeypatch.setattr(reading_route, "reading", _scripted(events))
    resp = client.post("/api/reading", json={"mode": "zodiac", "zodiac_sign": "狮子",
                                             "focus": "career"})
    assert resp.status_code == 200, resp.text
    return resp


# ---------------------------------------------------------------- ③ 接口链路

class TestTheReadingEndpointPersistsTheFinalText:
    def test_delta_then_corrected_lands_as_the_corrected_text(self, client, monkeypatch):
        resp = _post_zodiac(client, monkeypatch, _delta_then_corrected())
        session_id = resp.headers["x-session-id"]
        # 直播页看到的那一帧确实在流里
        assert any(event["type"] == ev.CORRECTED
                   and event["data"]["text"] == FIXED_VERDICT
                   for event in parse_sse(resp.text))
        stored = assistant_text(session_id)
        assert stored == f"{FIXED_VERDICT}\n{REASON}\n{ADVICE}"
        assert "旧稿" not in stored, "落库的还是重写前那一版（docs/78 H1）"

    def test_the_report_page_shows_the_same_final_text(self, client, monkeypatch):
        """H1 的验收判据：刷新后的报告页与直播页是同一份终稿。"""
        resp = _post_zodiac(client, monkeypatch, _delta_then_corrected())
        session_id = resp.headers["x-session-id"]

        payload = client.get(f"/api/session/{session_id}/report?format=json").json()
        answer = base_answer(payload)
        assert FIXED_VERDICT in answer
        assert REASON in answer
        assert "旧稿" not in answer

        markdown = client.get(f"/api/session/{session_id}/report").text
        assert FIXED_VERDICT in markdown
        assert "旧稿" not in markdown

    def test_deltas_only_are_persisted_unchanged(self, client, monkeypatch):
        """反证：没有发生重写时，落库正文与改写前逐字相同（这条修复不该动它）。"""
        events = [
            ev.state(ev.S4),
            ev.delta(ev.SEG_VERDICT, OLD_VERDICT),
            ev.delta(ev.SEG_REASON, REASON),
            ev.delta(ev.SEG_ADVICE, ADVICE),
            ev.suggest([SUGGEST_ITEM]),
            ev.done("r_test", plan={"mode": "zodiac", "focus": "career",
                                    "tier": "standard", "charts": [],
                                    "suggestion_items": [SUGGEST_ITEM]}),
        ]
        resp = _post_zodiac(client, monkeypatch, events)
        session_id = resp.headers["x-session-id"]
        assert not [event for event in parse_sse(resp.text)
                    if event["type"] == ev.CORRECTED]
        assert assistant_text(session_id) == f"{OLD_VERDICT}\n{REASON}\n{ADVICE}"
        assert OLD_VERDICT in base_answer(
            client.get(f"/api/session/{session_id}/report?format=json").json())


# ---------------------------------------------------------------- ④ 真写手链路

class _RewritingWriter:
    """真 `stream_answer` 的写手：结论段带一条会判死的锚点，`rewrite` 交终稿。

    只为把「先 delta 后 corrected」在**真编排器**里跑出来：
    `_close_segment` 在结论段发现 `anchor:value_mismatch`（fatal）→ 调 `rewrite` →
    发 `ev.corrected(verdict, fixed)` 并把 `buffers[verdict]` 换成终稿。
    """

    name = "scripted"

    def __init__(self) -> None:
        self.rewrites: list[str] = []

    def stream(self, ctx):
        yield "verdict", "旧稿：今年事业主线是被推着走[星座.太阳.星座=天秤]。"
        yield "reason", ("星象：太阳落在狮子座、元素为火，所以这一季把 3 件事减到 1 件。"
                         "9 月 20 日之前先做那一件，做完再谈第二件。")
        yield "advice", ADVICE

    def rewrite(self, seg, text, findings, ctx):
        self.rewrites.append(seg)
        return "终稿：2026 年下半年先把一件事做深，再谈扩张。"


class TestTheRealPipeline:
    def test_the_corrected_segment_survives_the_interleaved_order(self, client, monkeypatch):
        """结论段的 corrected 排在依据段 delta 之后——按到达顺序拼字符串会串段。"""
        writer = _RewritingWriter()
        monkeypatch.setattr(reading_route, "make_writer", lambda: writer)
        resp = client.post("/api/reading", json={"mode": "zodiac", "zodiac_sign": "狮子",
                                                 "focus": "career"})
        assert resp.status_code == 200, resp.text
        assert writer.rewrites == [ev.SEG_VERDICT], writer.rewrites

        events = parse_sse(resp.text)
        corrected = [event for event in events if event["type"] == ev.CORRECTED]
        assert [event["data"]["seg"] for event in corrected] == [ev.SEG_VERDICT]
        fixed = corrected[0]["data"]["text"]

        # 依据段的重写前后文本（写手给的那份，没被结论段的 corrected 牵连）
        reason = ("星象：太阳落在狮子座、元素为火，所以这一季把 3 件事减到 1 件。"
                  "9 月 20 日之前先做那一件，做完再谈第二件。")
        stored = assistant_text(resp.headers["x-session-id"])
        assert stored.startswith(fixed)
        assert stored == f"{fixed}\n{reason}\n{ADVICE}"
        assert "天秤" not in stored, "旧结论里的错锚点还在库里"
        assert "旧稿" not in stored
