"""问题卡与"档位 → 牌阵"的唯一映射。

这是产品的**入口契约**：点哪张卡、抽几张牌，由程序定，不由前端或模型定。
所以测三件事——卡片自身合法、映射唯一、接口层照这张表执行。
"""

from __future__ import annotations

import pytest

from api.main import create_app
from engine.tarot.questions import (CARDS, DEEP_SPREADS, FOCUS_LABEL, TIER_SPREAD,
                                    all_cards, get_card, spread_for)
from engine.tarot.vendor import tarot_draw as draw
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


class TestCards:
    def test_three_cards_per_focus(self):
        """每个方向 3 张。总数由方向数推出，不再写死 15——加了第 6 个方向
        （academic）之后，硬编码的数字只会变成"忘了改就红、改了也说不清"的噪声。"""
        assert len(CARDS) == 3 * len(FOCUS_LABEL)
        for focus in FOCUS_LABEL:
            n = sum(1 for c in CARDS if c.focus == focus)
            assert n == 3, f"{focus} 应有 3 张，实际 {n}"

    def test_ids_and_texts_are_unique(self):
        assert len({c.id for c in CARDS}) == len(CARDS)
        assert len({c.text for c in CARDS}) == len(CARDS)

    def test_text_is_short_enough_for_a_card(self):
        """卡片文案要能放进一格：超过 40 字前端必然折行，视觉上就不像"卡片"了。"""
        for card in CARDS:
            assert 4 <= len(card.text) <= 40, (card.id, len(card.text))

    def test_deep_spread_is_a_real_heavy_spread(self):
        for card in CARDS:
            assert card.deep_spread in DEEP_SPREADS, card.id
            assert card.deep_spread in draw.SPREADS, card.id
            # 档位本身是 single/three，不能再当"更深一层"的答案
            assert card.deep_spread not in TIER_SPREAD.values(), card.id

    def test_every_card_has_a_hint(self):
        for card in CARDS:
            assert card.hint.strip(), card.id


class TestSpreadFor:
    def test_quick_is_always_single(self):
        for card in CARDS:
            assert spread_for("quick", card) == "single"

    def test_standard_is_always_three(self):
        for card in CARDS:
            assert spread_for("standard", card) == "three"

    def test_deep_uses_the_card_table(self):
        for card in CARDS:
            assert spread_for("deep", card) == card.deep_spread

    def test_deep_without_card_falls_back_to_diamond(self):
        """自由输入 + 更深一层：兜底五位。十位对泛问题常常过重。"""
        assert spread_for("deep", None) == "diamond"

    def test_unknown_tier_does_not_silently_pick_a_heavy_spread(self):
        assert spread_for("whatever", None) == "diamond"

    def test_lookup_is_exact(self):
        assert get_card("whole_knot").text == "事情缠成一团，从哪解"
        assert get_card("") is None and get_card(None) is None
        assert get_card("WHOLE_KNOT") is None


class TestQuestionsEndpoint:
    def test_serves_all_cards_with_labels(self, client):
        data = client.get("/api/tarot/questions").json()
        assert len(data["cards"]) == len(CARDS)
        assert data["focus_order"] == list(FOCUS_LABEL)
        assert [t["value"] for t in data["tiers"]] == ["quick", "standard", "deep"]
        first = data["cards"][0]
        assert set(first) == {"id", "text", "focus", "deep_spread", "hint"}

    def test_frontend_gets_the_same_table_as_the_engine(self, client):
        data = client.get("/api/tarot/questions").json()
        assert [c["id"] for c in data["cards"]] == [c.id for c in CARDS]


class TestReadingAcceptscards:
    def _post(self, client, **payload):
        body = {"mode": "tarot", **payload}
        return client.post("/api/reading", json=body)

    def test_card_only_no_typing_required(self, client):
        """入口的核心诉求：不写字也能抽牌。"""
        resp = self._post(client, card_id="whole_tired", focus="overall", tier="quick")
        assert resp.status_code == 200, resp.text

    def test_unknown_card_is_rejected_with_reason(self, client):
        resp = self._post(client, card_id="no_such_card", tier="quick")
        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "invalid_input"
        assert "问题卡不存在" in body["message"]

    def test_neither_card_nor_text_is_rejected(self, client):
        resp = self._post(client, tier="quick")
        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "invalid_input"
        assert "先选一张问题卡" in body["message"]

    def test_card_plus_note_keeps_both(self, client):
        resp = self._post(client, card_id="love_continue",
                          question="异地三年了", tier="standard")
        assert resp.status_code == 200
        sid = resp.headers["x-session-id"]
        msgs = client.get(f"/api/session/{sid}").json()["messages"]
        user_text = next(m["text"] for m in msgs if m["role"] == "user")
        assert "这段关系要不要继续" in user_text
        assert "异地三年了" in user_text

    def test_spread_comes_from_the_server_not_the_client(self, client):
        """客户端塞一个 spread 不该改变结果：牌阵由 tier + 卡片决定。"""
        resp = self._post(client, card_id="whole_knot", tier="quick", spread="celtic")
        assert resp.status_code == 200
        sid = resp.headers["x-session-id"]
        charts = client.get(f"/api/session/{sid}").json()["charts"]
        assert charts == ["tarot"], charts

    def test_free_text_still_works(self, client):
        resp = self._post(client, question="今年适合换工作吗", tier="standard")
        assert resp.status_code == 200


class TestReproduceStillWorks:
    def test_draw_endpoint_does_not_depend_on_cards(self, client):
        """问题卡只是入口；抽牌本身仍按 seed + spread 复现。"""
        a = client.post("/api/draw", json={"question": "要不要换工作", "spread": "three"}).json()
        b = client.get(f"/api/draw/{a['seed']}?spread=three"
                       f"&time_factor={a['time_factor']}&question=要不要换工作").json()
        assert [c["card"] for c in a["cards"]] == [c["card"] for c in b["cards"]]
