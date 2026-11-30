"""校准回路：把「不太像 / 想深入」回写进下一次生成（docs/47）。

边界（与 docs/32 同一条线）：
- **能**：改下一次怎么写——别重复上一轮被否掉的角度；被标记"想深入"的主题写得更具体。
- **不能**：改盘面数值、改建议、把张力写轻。用户标记的是"没说到我身上"，
  不是"我不想听难听的"。一旦允许反馈软化，产品就变成"你想听什么我说什么"。

所以本文件的断言既有"能改"的一侧，也有"不能改"的一侧。
"""

from __future__ import annotations

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator.replay import RealEngines
from engine.orchestrator.llm_writer import LLMWriter, _cards_prompt
from engine.orchestrator.oneshot import ReadingRequest, reading
from engine.reading.feedback import avoid_themes, deeper_themes

SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}


def _history(*entries: dict) -> list[dict]:
    return list(entries)


def _session(cards: list[str], marks: dict[int, str]) -> dict:
    return {"session_id": "s_x",
            "plan": {"cards_doc": {"cards": [{"title": title} for title in cards]}},
            "card_feedback": {index: {"verdict": verdict}
                              for index, verdict in marks.items()}}


class TestExtraction:
    def test_off_marks_become_avoid(self):
        history = _history(_session(["表达方式", "钱与投入"], {0: "off"}))
        assert avoid_themes(history) == ["表达方式"]

    def test_think_marks_become_deeper(self):
        history = _history(_session(["表达方式", "钱与投入"], {1: "think"}))
        assert deeper_themes(history) == ["钱与投入"]

    def test_fit_marks_change_nothing(self):
        history = _history(_session(["表达方式"], {0: "fit"}))
        assert avoid_themes(history) == [] and deeper_themes(history) == []

    def test_old_sessions_without_cards_are_skipped(self):
        """三段式老会话没有 cards_doc：跳过，不猜标题。"""
        history = _history({"session_id": "old", "plan": {"suggestion_items": []},
                            "card_feedback": {0: {"verdict": "off"}}})
        assert avoid_themes(history) == []

    def test_index_out_of_range_is_ignored(self):
        history = _history(_session(["表达方式"], {5: "off"}))
        assert avoid_themes(history) == []

    def test_titles_are_unique_and_capped(self):
        history = _history(_session([f"主题{i}" for i in range(8)],
                                    {i: "off" for i in range(8)}),
                           _session([f"主题{i}" for i in range(8)],
                                    {i: "off" for i in range(8)}))
        titles = avoid_themes(history, limit=5)
        assert titles == ["主题0", "主题1", "主题2", "主题3", "主题4"]

    def test_empty_history_is_empty(self):
        assert avoid_themes([]) == [] and deeper_themes([]) == []


class TestPrompt:
    def test_no_feedback_adds_nothing(self):
        prompt = _cards_prompt(("bazi",), avoid=(), deeper=())
        assert "已知反馈" not in prompt

    def test_avoid_is_written_into_prompt(self):
        prompt = _cards_prompt(("bazi",), avoid=["表达方式"], deeper=())
        assert "不太像" in prompt and "表达方式" in prompt
        assert "宁可少写一张卡" in prompt, "允许少写卡，但不许硬凑"

    def test_deeper_is_written_into_prompt(self):
        prompt = _cards_prompt(("bazi",), deeper=["钱与投入"])
        assert "想深入" in prompt and "钱与投入" in prompt

    def test_prompt_does_not_gain_a_rewrite_permission(self):
        """反馈块不许变成"把话说轻"的许可。"""
        prompt = _cards_prompt(("bazi",), avoid=["表达方式"], deeper=["钱与投入"])
        assert "可以委婉" not in prompt and "避免负面" not in prompt


class TestRequestPlumbing:
    def test_avoid_reaches_ctx(self):
        req = ReadingRequest(mode="chart", slots=SLOTS, avoid=("表达方式",),
                             deeper=("钱与投入",))
        assert req.avoid == ("表达方式",) and req.deeper == ("钱与投入",)

    def test_default_is_empty(self):
        req = ReadingRequest(mode="chart", slots=SLOTS)
        assert req.avoid == () and req.deeper == ()


@pytest.fixture(scope="module")
def engines():
    """真排盘（不调模型）：这两条断言比的是盘面，不是文字。"""
    return RealEngines()


class TestFactsUnaffected:
    def test_calibration_does_not_change_charts(self, engines):
        """同一份生辰，带不带校准，三盘必须逐字节相同。"""
        plain = _run(engines, ReadingRequest(mode="chart", slots=SLOTS))
        tuned = _run(engines, ReadingRequest(mode="chart", slots=SLOTS,
                                            avoid=("表达方式",), deeper=("钱与投入",)))
        assert plain["charts"] == tuned["charts"]

    def test_calibration_does_not_change_card_count_contract(self, engines):
        """回放写手不看反馈，卡片数与边界条数不该因此变。"""
        plain = _run(engines, ReadingRequest(mode="chart", slots=SLOTS))
        tuned = _run(engines, ReadingRequest(mode="chart", slots=SLOTS,
                                            avoid=("表达方式",)))
        assert len(plain["cards"]) == len(tuned["cards"]) >= 3
        assert len(plain["boundary"]) == len(tuned["boundary"]) > 0


def _run(engines, request) -> dict:
    from engine.orchestrator.replay import ReplayWriter

    cards, boundary, charts, plan = [], [], {}, {}
    for event in reading(request, writer=ReplayWriter(), engines=engines):
        if event.type == ev.CARD:
            cards.append(event.data)
        elif event.type == ev.BOUNDARY:
            boundary = event.data.get("items") or []
        elif event.type == ev.CHART:
            charts[event.data["kind"]] = event.data["summary"]
        elif event.type == ev.DONE:
            plan = event.data.get("plan") or {}
    return {"cards": cards, "boundary": boundary, "charts": charts, "plan": plan}
