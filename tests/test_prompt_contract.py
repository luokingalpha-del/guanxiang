"""Prompt 契约测试：防止提示词被悄悄改坏。

Prompt 是产品核心资产之一，它一旦丢掉安全边界或锚点白名单，下游所有校验都形同虚设。
"""

from __future__ import annotations

import json

import pytest

from engine.common.errors import EngineUnavailableError
from engine.llm.base import Message
from engine.reading.prompt_builder import (
    build_chat_messages,
    build_messages,
    load_prompt,
    prompt_view,
)


@pytest.fixture(scope="module")
def bazi_prompt_text():
    return load_prompt("bazi_system.md")


@pytest.fixture(scope="module")
def tarot_prompt_text():
    return load_prompt("tarot_system.md")


class TestBaziPrompt:
    @pytest.fixture()
    def text(self, bazi_prompt_text):
        return bazi_prompt_text

    def test_has_hard_constraints(self, text):
        assert "不能做的事" in text
        assert "不排盘" in text
        assert "不改写任何干支" in text

    def test_has_anchor_whitelist(self, text):
        for alias in ("八字.日主.强弱", "八字.格局.选定", "八字.喜用.喜", "八字.流年.干支"):
            assert alias in text

    def test_has_barnum_blacklist(self, text):
        for word in ("注定", "注意沟通", "顺其自然", "磁场"):
            assert word in text

    def test_has_advice_specificity_rule(self, text):
        assert "时间窗" in text and "可观察结果" in text
        assert "反例" in text and "正例" in text

    def test_has_output_template_sections(self, text):
        for section in ("## 0. 总览", "## 1. 四柱盘面", "## 6. 四柱关系与神煞",
                        "## 7. 三条具体建议", "## 8. 待补充信息与不可用结论",
                        "## 9. 口径与依据"):
            assert section in text

    def test_shensha_is_declared_as_corroboration_only(self, text):
        """神煞进盘之后最容易出的错：把它当主证据。

        这条不是文风要求——`shensha` 的每条口诀都只是"标记在不在"，
        撑不起"事业一般"这种结论。契约层写死，免得以后被改回去。
        """
        assert "神煞是旁证，不能当主证" in text
        assert "shensha.absent" in text

    def test_requires_dispute_labeling(self, text):
        assert "disputed" in text
        assert "流派分歧" in text

    def test_has_scope_translation_for_health_money_relationship(self, text):
        for kw in ("健康", "财务", "婚姻"):
            assert kw in text


class TestTarotPrompt:
    @pytest.fixture()
    def text(self, tarot_prompt_text):
        return tarot_prompt_text

    def test_forbids_picking_cards(self, text):
        assert "不能选牌" in text
        assert "seed" in text

    def test_mandates_adjacency_analysis(self, text):
        for label in ("因果", "对话", "递进", "转折"):
            assert label in text
        assert "相邻牌" in text

    def test_forbids_self_counting(self, text):
        assert "不能自己数牌" in text

    def test_has_four_lenses(self, text):
        for lens in ("镜子", "窗户", "门", "锚"):
            assert lens in text

    def test_has_output_template(self, text):
        for section in ("## 2. 牌阵", "## 4. 牌间关系", "## 5. 综合解读"):
            assert section in text


class TestChatAppend:
    def test_has_followup_rules(self):
        text = load_prompt("chat_append.md")
        assert "追问" in text
        assert "400-161-9995" in text
        assert "时间窗" in text


class TestMessageAssembly:
    def test_bazi_messages_shape(self, bazi_chart):
        msgs = build_messages("bazi", bazi_chart)
        assert [m.role for m in msgs] == ["system", "user"]
        assert isinstance(msgs[0], Message)

    def test_user_message_embeds_json(self, bazi_chart):
        msgs = build_messages("bazi", bazi_chart)
        body = msgs[1].content
        start = body.index("```json") + len("```json")
        end = body.index("```", start)
        payload = json.loads(body[start:end])
        assert payload["pillars"]["day"]["ganzhi"] == bazi_chart["pillars"]["day"]["ganzhi"]
        assert "ruleset" in payload

    def test_pii_is_stripped(self, bazi_chart):
        """模型不需要、也不应该看到用户原始输入（可能含姓名/备注）。"""
        msgs = build_messages("bazi", bazi_chart)
        assert "normalized_input" not in msgs[1].content
        assert "original_input" not in msgs[1].content

    def test_dayun_is_trimmed(self, bazi_chart):
        view = prompt_view("bazi", bazi_chart)
        assert len(view["dayun"]["list"]) <= 5

    def test_tarot_messages_include_draw_and_analysis(self, tarot_chart):
        msgs = build_messages("tarot", tarot_chart)
        assert "宝剑" in msgs[1].content or "cards" in msgs[1].content
        assert "major_verdict" in msgs[1].content

    def test_missing_chart_is_rejected(self):
        with pytest.raises(EngineUnavailableError):
            build_messages("bazi", {})

    def test_unknown_kind_is_rejected(self, bazi_chart):
        with pytest.raises(EngineUnavailableError):
            build_messages("numerology", bazi_chart)

    def test_custom_instruction_overrides(self, bazi_chart):
        msgs = build_messages("bazi", bazi_chart, instruction="只输出第 6 节。")
        assert msgs[1].content.rstrip().endswith("只输出第 6 节。")


class TestChatAssembly:
    def test_history_is_preserved_in_order(self, bazi_chart):
        history = [Message("user", "第一问"), Message("assistant", "第一答")]
        msgs = build_chat_messages("bazi", bazi_chart, history, "第二问")
        assert [m.role for m in msgs] == ["system", "user", "user", "assistant", "user"]
        assert msgs[-1].content == "第二问"
        assert msgs[0].content.count("追问") >= 1

    def test_chat_without_chart_is_rejected(self):
        with pytest.raises(EngineUnavailableError):
            build_chat_messages("bazi", {}, [], "问题")


class TestFewShotRules:
    """锚点写法与正反例是共用真源，四个体系 + 融合都必须拿到。"""

    @pytest.mark.parametrize("name", ["bazi_system.md", "ziwei_system.md",
                                      "astro_system.md", "tarot_system.md",
                                      "fusion_system.md"])
    def test_all_system_prompts_get_shared_rules(self, name):
        from engine.reading.prompt_builder import load_system_prompt
        text = load_system_prompt(name)
        assert "锚点写法" in text
        assert "四类错误的对照" in text

    def test_few_shot_has_wrong_and_right_contrast(self):
        from engine.reading.prompt_builder import ANCHOR_WRITING_RULES
        assert ANCHOR_WRITING_RULES.count("✘") >= 5
        assert ANCHOR_WRITING_RULES.count("✅") >= 5

    def test_few_shot_covers_the_four_real_failure_modes(self):
        from engine.reading.prompt_builder import ANCHOR_WRITING_RULES
        for kw in ("别名简写", "结构化字段", "自行心算", "提到盘面没有的对象", "三段式"):
            assert kw in ANCHOR_WRITING_RULES, kw

    def test_declarative_instructions_still_forbid_self_calculation(self):
        from engine.reading.prompt_builder import ANCHOR_WRITING_RULES
        assert "不要对盘面数字做任何再计算" in ANCHOR_WRITING_RULES
