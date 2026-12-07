# -*- coding: utf-8 -*-
"""生成失败不该被存成"空的正常解读"（astro 排查的结论）。

背景：批量生成时若干 astro 会话只落了 `chart` 事件、正文 0 字，却仍被当成正常解读保存，
读者刷新后看到空白页也分不清原因。现在：没有正文、也没有卡片 → 会话标 `SX`，
不写 assistant 消息（报告页对缺失答复本来就有"会话中断了"的兜底）。
"""
from __future__ import annotations

from types import SimpleNamespace

from api.routes.reading import _persist
from api.schemas import ReadingIn
from engine.orchestrator import events as ev


class _Store:
    def __init__(self) -> None:
        self.saved: list = []
        self.messages: list[tuple[str, str]] = []

    def save_session(self, session) -> None:
        self.saved.append(session.state)

    def append_message(self, session_id, role, text, events=None) -> None:
        self.messages.append((role, text))


def _session() -> SimpleNamespace:
    return SimpleNamespace(id="s_test", state="S1", slots=None, charts=None,
                           domain=None, plan=None)


def _req() -> ReadingIn:
    return ReadingIn(mode="chart", focus="love", slots={"birth_date": "1991-06-12"})


def test_empty_reading_is_marked_failed_and_not_stored_as_answer():
    store = _Store()
    session = _session()
    _persist(store, session, _req(), "q", "", [ev.chart_card("astro", "x", anchors=[])], {}, {})
    assert session.state == ev.SX
    assert [role for role, _ in store.messages] == ["user"], "失败时不该写 assistant 消息"


def test_reading_with_text_is_saved_as_before():
    store = _Store()
    session = _session()
    collected = [ev.delta(ev.SEG_VERDICT, "一句结论。")]
    _persist(store, session, _req(), "q", "", collected, {}, {"astro": {"a": 1}})
    assert session.state == ev.S5
    assert [role for role, _ in store.messages] == ["user", "assistant"]
    assert store.messages[-1][1].strip() == "一句结论。"


def test_cards_only_reading_counts_as_success():
    """卡路径的正文在 `plan.cards_doc` 里，messages.text 可能只有一句洞察。"""
    store = _Store()
    session = _session()
    plan = {"cards_doc": {"cards": [{"title": "t", "observe": "o"}]}}
    _persist(store, session, _req(), "q", "", [ev.chart_card("astro", "x", anchors=[])], plan, {"astro": {}})
    assert session.state == ev.S5
    assert [role for role, _ in store.messages] == ["user", "assistant"]
