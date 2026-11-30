"""卦象板块的解读链路：事件顺序、卡片契约、锚点、卡数上限。

守的是规范里最容易在接线时丢掉的几条：
- 起卦声明卡必须先于解读（用户要先知道"我按什么算的"）；
- 卡数 2–3 张，多写的按上限截断并在边界说明（一卦一事，凑数即跑题）；
- 每张卡的依据必须能在卦的 `anchors` 里核到；
- 没有所问之事时不许起卦（否则必然滑向通用运势）；
- 危机文本优先于起卦。
"""

from __future__ import annotations

import pytest

from engine.gua import record as gua_record
from engine.orchestrator import events as ev
from engine.orchestrator.cards import card_range, check_cards, parse_cards
from engine.orchestrator.oneshot import ReadingRequest, reading
from engine.reading.verify import check_anchors

GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}


class FakeWriter:
    """只吐一份固定文本的写手：不测模型，测编排。"""

    name = "fake"

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def stream_cards(self, ctx: dict):
        self.calls += 1
        yield self.text


def _card(title: str, anchor: str) -> str:
    return f"""## {title}
观察：你在这件事上先把最坏的结果想好了，才敢开口。
场景：
- 收到那条消息后，你先写了三行，又全删了
- 你跟自己说"再等等看"，其实是在等一个不用负责的理由
张力：这样能让你少犯错；但也把主动权交到了对方手里。
尝试：今晚把想说的那句话写成一条草稿，不发送，只看看它到底有多难开口。
反思：你在等的是时机，还是等别人先动？
依据：{anchor}
"""


GOOD_TWO = ("<<<洞察>>>\n这事不是不能动，是你在等一个不会让你难堪的开场。\n\n<<<主题>>>\n"
            + _card("要不要开口", "[卦.本卦=地地坤]")
            + "\n" + _card("等的代价", "[卦.动爻=六五]")
            + "<<<边界>>>\n- 这张卦只回答你问的这件事，不构成对时间线的预测。\n"
              "- 起卦时间与地点来自你的输入，真太阳时已校正。\n")

MANY_FIVE = ("<<<洞察>>>\n你在等一个不会让你难堪的开场。\n\n<<<主题>>>\n"
             + "".join(_card(f"主题{i}", "[卦.本卦=地地坤]") + "\n" for i in range(5))
             + "<<<边界>>>\n- 一卦一事。\n")


def _run(text: str, *, question: str = "这份工作要不要接", gua: dict | None = None):
    request = ReadingRequest(mode="gua", question=question, gua=gua or dict(GUA))
    return list(reading(request, writer=FakeWriter(text), engines=None))


class TestPipeline:
    def test_event_order(self):
        events = _run(GOOD_TWO)
        kinds = [event.type for event in events]
        assert ev.STATE in kinds
        assert kinds.index(ev.CHART) < kinds.index(ev.SUBJECT) < kinds.index(ev.DONE)
        assert ev.CARD in kinds and ev.BOUNDARY in kinds

    def test_subject_is_a_casting_declaration_not_a_birth_chart(self):
        events = _run(GOOD_TWO)
        subject = next(e for e in events if e.type == ev.SUBJECT)
        assert subject.data["system"] == "gua"
        assert subject.data["method"] == "数字卦"
        assert "梅花" in subject.data["reading"]
        assert subject.data["raw"]["numbers"] == [8, 8, 1]
        # 出生信息卡的字段不该出现在这里（两套字段混用会互相冒充）
        assert "birth_date" not in subject.data

    def test_chart_card_carries_the_hexagram(self):
        events = _run(GOOD_TWO)
        card = next(e for e in events if e.type == ev.CHART)
        assert card.data["kind"] == "gua"
        assert card.data["payload"]["primary_text"] == "地地坤"
        assert card.data["payload"]["moving_labels"] == ["六五"]
        assert card.data["payload"]["leaning"]

    def test_two_cards_are_within_the_gua_contract(self):
        events = _run(GOOD_TWO)
        cards = [e for e in events if e.type == ev.CARD]
        assert len(cards) == 2
        done = next(e for e in events if e.type == ev.DONE)
        assert done.data["plan"]["cards"]["cards"] == 2
        assert not any("多写了" in str(e.data) for e in events if e.type == ev.BOUNDARY)

    def test_five_cards_are_cut_at_three(self):
        events = _run(MANY_FIVE)
        cards = [e for e in events if e.type == ev.CARD]
        assert len(cards) == 3
        boundary = " ".join(str(e.data) for e in events if e.type == ev.BOUNDARY)
        assert "多写了 2 张" in boundary
        assert "只展示前 3 张" in boundary

    def test_card_range_switches_by_system(self):
        assert card_range({"gua": {}}) == (2, 3)
        assert card_range({"bazi": {}}) == (3, 5)

    def test_insight_must_not_use_gua_jargon(self):
        """一句话洞察里出现"本卦/动爻"就算违反"无术语"（这是规范的第二条）。"""
        text = ("<<<洞察>>>\n本卦显示你要等一等。\n\n<<<主题>>>\n"
                + _card("要不要开口", "[卦.本卦=地地坤]") + "\n<<<边界>>>\n- 一卦一事。\n")
        doc = parse_cards(text)
        charts = {"gua": gua_record.build(gua_record.GuaRequest(**GUA)).to_dict()}
        findings = check_cards(doc, charts)
        assert any(item["kind"] == "insight:jargon" for item in findings)


class TestAnchors:
    def test_gua_anchors_resolve_against_the_record(self):
        record = gua_record.build(gua_record.GuaRequest(**GUA)).to_dict()
        text = "本卦是地地坤[卦.本卦=地地坤]，动爻在六五[卦.动爻=六五]，倾向是顺势[卦.倾向=顺势]"
        assert check_anchors(text, {"gua": record}) == []

    def test_wrong_value_is_caught(self):
        record = gua_record.build(gua_record.GuaRequest(**GUA)).to_dict()
        errors = check_anchors("本卦是乾为天[卦.本卦=乾为天]", {"gua": record})
        assert errors
        assert any(item.get("reason") == "value_mismatch" for item in errors), errors

    def test_static_hexagram_writes_wu_biangua(self):
        """六爻皆静的摇卦：`[卦.变卦=无变卦]` 必须核得到，不能因为 cast 里是 None 被判编造。"""
        record = gua_record.build(gua_record.GuaRequest(
            method="摇卦", when="2026-11-30 15:22", place="北京",
            throws=[7, 8, 7, 8, 7, 8])).to_dict()
        assert record["cast"]["changed"] is None
        assert check_anchors("没有变卦[卦.变卦=无变卦]", {"gua": record}) == []


class TestGuards:
    def test_crisis_question_stops_before_casting(self):
        events = _run(GOOD_TWO, question="我不想活了")
        kinds = [event.type for event in events]
        assert ev.SUBJECT not in kinds
        assert ev.CARD not in kinds
        done = next(e for e in events if e.type == ev.DONE)
        assert done.data["plan"]["halted"] == "crisis"

    def test_missing_casting_input_raises(self):
        with pytest.raises(ValueError):
            _run(GOOD_TWO, gua={"method": "摇卦", "when": "2026-11-30 15:22",
                                "place": "北京"})
