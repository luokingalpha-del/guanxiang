# -*- coding: utf-8 -*-
"""`scene_seed`（表现种子）的约束（docs/74 P1-4）。

钉四件事：
1. 每条种子的键都必须是**真规则 id**——写错一个，那条种子永远不会被用到；
2. 种子不写心理、不出现"你"（它会被写手直接改写进卡片）；
3. 长度 ≤40 字，不能写成小作文；
4. `card_of` 只在有种子时带 `scene_seed` 字段，没有的条目保持原样。
"""
from __future__ import annotations

from engine.knowledge import rules_for
from engine.knowledge.scene_seeds import SCENE_SEED, scene_seed_for
from engine.reading.judgment_cards import card_of


def _all_ids() -> set[str]:
    ids: set[str] = set()
    for kind in ("ziwei", "bazi", "astro"):
        ids.update(getattr(rule, "id", "") for rule in rules_for(kind))
    return ids


def test_every_seed_points_at_a_real_rule():
    known = _all_ids()
    unknown = sorted(rule_id for rule_id in SCENE_SEED if rule_id not in known)
    assert unknown == [], f"这些键不是真规则 id：{unknown}"


def test_seeds_are_observable_and_subjectless():
    offenders = [rule_id for rule_id, text in SCENE_SEED.items()
                 if "你" in text or any(word in text for word in ("心里", "嘴上", "暗自"))]
    assert offenders == [], offenders


def test_seeds_are_short():
    too_long = {rule_id: len(text) for rule_id, text in SCENE_SEED.items() if len(text) > 40}
    assert too_long == {}, too_long


def test_card_carries_the_seed_only_when_there_is_one():
    item = {
        "id": "zw.qisha.ming",
        "claim": "七杀守命：遇到压力先绷紧，事情过去才松。",
        "evidence": {"text": "七杀守命的人对压力反应快。"},
    }
    card = card_of(item)
    assert card and card["scene_seed"] == SCENE_SEED["zw.qisha.ming"]

    plain = {"id": "zw.ziwei.ming", "claim": "紫微守命：要一个说法。",
             "evidence": {"text": "紫微守命重体面。"}}
    assert "scene_seed" not in card_of(plain)


def test_unknown_id_is_silent():
    assert scene_seed_for("nope") == ""
    assert scene_seed_for("") == ""


def test_writer_payload_receives_the_seed():
    """写手拿到的判据卡里要真带 `scene_seed`，否则这张表等于没接。"""
    from engine.orchestrator.llm_writer import build_payload

    charts = {"bazi": {"knowledge": [{
        "id": "bz.qisha.yuegan",
        "claim": "月干七杀：外压驱动。",
        "topic": "性格",
        "evidence": {"text": "七杀在月干的人对压力敏感。"},
    }]}}
    payload = build_payload({"charts": charts, "slots": {}, "kind": "bazi"})
    sent = payload["judgment_cards"][0]
    assert sent["scene_seed"] == SCENE_SEED["bz.qisha.yuegan"]
