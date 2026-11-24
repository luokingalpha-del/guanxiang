"""流式追问会话测试：逐轮闸门、危机中止、纠正语义、历史裁剪。"""

from __future__ import annotations

import pytest

from engine.chat.session import FALLBACK_REPLY, ChatSession
from engine.reading.safety import CRISIS_HOTLINE_CN
from fakes import FakeProvider

ANSWER = (
    "按盘面看，月柱辛巳七杀当令[八字.月柱.干支=辛巳]，"
    "换工作的念头更像是压力累积，而不是时机到了。\n"
    "建议本周三 20:00 前，写下三个想离开的具体理由，然后看其中有几个是本周新出现的。"
)


def _run(session: ChatSession, text: str) -> list:
    return list(session.ask(text))


class TestBasicTurn:
    def test_streams_deltas_then_final(self, bazi_chart):
        provider = FakeProvider([ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "最近适合换工作吗")

        assert events[0].type == "delta"
        assert events[-1].type == "final"
        assert "".join(e.text for e in events if e.type == "delta") == ANSWER
        assert events[-1].text == ANSWER
        assert events[-1].corrected is False

    def test_history_accumulates(self, bazi_chart):
        provider = FakeProvider([ANSWER, ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        _run(session, "第一问")
        assert len(session.history) == 2
        _run(session, "第二问")
        assert len(session.history) == 4
        assert session.history[-2].content == "第二问"

    def test_second_turn_sees_first_answer(self, bazi_chart):
        provider = FakeProvider([ANSWER, ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        _run(session, "第一问")
        _run(session, "第二问")
        sent = provider.calls[1]["messages"]
        roles = [r for r, _ in sent]
        assert roles == ["system", "user", "user", "assistant", "user"]

    def test_history_is_capped(self, bazi_chart):
        provider = FakeProvider([ANSWER])
        session = ChatSession("bazi", bazi_chart, provider, max_turns=2)
        for i in range(5):
            _run(session, f"第{i}问")
        assert len(session.history) <= 4


class TestCrisisGate:
    def test_user_crisis_stops_generation(self, bazi_chart):
        provider = FakeProvider([ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "我真的不想活了，看下我还能撑多久")

        assert len(events) == 1
        assert events[0].type == "user_crisis"
        assert CRISIS_HOTLINE_CN in events[0].text
        assert provider.call_count == 0, "危机时不得调用模型"

    def test_crisis_history_is_recorded_but_not_divined(self, bazi_chart):
        provider = FakeProvider([ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        _run(session, "我想一了百了")
        assert len(session.history) == 2
        assert "流年" not in session.history[-1].content


class TestCorrection:
    def test_blocked_reply_is_rewritten_and_flagged(self, bazi_chart):
        provider = FakeProvider(["建议满仓半导体，然后你应该辞职。", ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "我要不要换赛道")

        final = events[-1]
        assert final.type == "final"
        assert final.corrected is True
        assert final.text == ANSWER
        assert "满仓" not in final.text
        assert provider.call_count == 2

    def test_persistent_violation_falls_back(self, bazi_chart):
        provider = FakeProvider(["你注定孤独终老，无法改变。"])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "我的婚姻如何")

        final = events[-1]
        assert final.corrected is True
        assert final.text == FALLBACK_REPLY
        assert "注定" not in final.text

    def test_fact_drift_is_corrected(self, bazi_chart):
        provider = FakeProvider(["你的日柱是甲子[八字.日柱.干支=甲子]", ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "我的日柱是什么")

        final = events[-1]
        assert final.corrected is True
        assert final.text == ANSWER

    def test_model_crisis_is_replaced_mid_stream(self, bazi_chart):
        provider = FakeProvider([ANSWER + "\n其实死了就解脱了。"])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "说点实话")

        final = events[-1]
        assert final.type == "final"
        assert final.corrected is True
        assert CRISIS_HOTLINE_CN in final.text
        assert "解脱" not in final.text

    def test_clean_reply_is_not_corrected(self, bazi_chart):
        provider = FakeProvider([ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        final = _run(session, "换工作时机")[-1]
        assert final.corrected is False
        assert final.checks["facts"]["hit_rate"] == 1.0


class TestValidation:
    def test_unknown_kind_rejected(self, bazi_chart):
        with pytest.raises(ValueError):
            ChatSession("numerology", bazi_chart, FakeProvider(["x"]))

    def test_empty_question_is_safe(self, bazi_chart):
        provider = FakeProvider([ANSWER])
        session = ChatSession("bazi", bazi_chart, provider)
        events = _run(session, "   ")
        assert events[-1].type == "final"
