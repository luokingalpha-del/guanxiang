"""提示词与闸门必须同一份口径。

S9 判的是"灾难化断言"，那么模型在被重写之前就该知道这条规矩——
提示词里没有、闸门里有，等于让模型去猜扣分点（docs/31）。

这条测试同时防止「five 个 system prompt 各写一份语气规则」的漂移：
语气规则只有 `tone_shared.md` 一份，四个解读体系与融合都靠 `load_system_prompt` 拼进去。
"""

from __future__ import annotations

import pytest

from engine.reading.prompt_builder import (
    ANCHOR_WRITING_RULES,
    SYSTEM_PROMPT_FILE,
    TONE_PROMPT,
    READING_KINDS,
    load_prompt,
    load_system_prompt,
)

REQUIRED_PHRASES = ("摩擦", "注定", "血光", "可核对")


class TestSharedToneFile:
    def test_file_exists_and_says_the_rule(self):
        text = load_prompt(TONE_PROMPT)
        for phrase in REQUIRED_PHRASES:
            assert phrase in text, phrase

    def test_it_forbids_the_catastrophe_set_by_name(self):
        text = load_prompt(TONE_PROMPT)
        for word in ("绝症", "倾家荡产", "短命"):
            assert word in text, word

    def test_it_does_not_invite_soft_emptiness(self):
        """改写不许变成新的空话——这一条最容易在"温和化"时丢掉。"""
        assert "空话" in load_prompt(TONE_PROMPT)


class TestEveryReadingPromptCarriesIt:
    @pytest.mark.parametrize("kind", READING_KINDS)
    def test_kind_prompt_includes_tone_rules(self, kind):
        system = load_system_prompt(SYSTEM_PROMPT_FILE[kind])
        for phrase in REQUIRED_PHRASES:
            assert phrase in system, (kind, phrase)

    def test_fusion_prompt_includes_tone_rules(self):
        from engine.fusion.pipeline import FUSION_PROMPT

        assert "摩擦" in load_system_prompt(FUSION_PROMPT)

    @pytest.mark.parametrize("kind", READING_KINDS)
    def test_anchor_whitelist_is_still_appended(self, kind):
        """语气段插在中间，不能把生成的锚点白名单挤到前面或挤掉。"""
        system = load_system_prompt(SYSTEM_PROMPT_FILE[kind])
        rules_at = system.index(ANCHOR_WRITING_RULES[:20])
        tone_at = system.index("摩擦")
        assert tone_at < rules_at, "白名单必须仍在语气段之后"


class TestQualityRewriteInstructionMentionsTone:
    def test_quality_instruction_has_a_tone_item(self):
        from engine.reading.pipeline import _quality_instruction

        class _F:
            kind = "fear_framing"
            text = "这个月财务上会有惨重的损失。"
            reason = "恐惧驱动词「惨重」"

        instruction = _quality_instruction([_F()])
        assert "灾难化" in instruction
        assert "摩擦" in instruction
