# -*- coding: utf-8 -*-
"""方向块按体系分源（docs/78 H3）。

## 这一组钉的是什么

`llm_writer.build_messages` 以前对四个入口**无条件**注入 `focus.FOCUS_BRIEF`，
而那份词表是按命盘写的。三个后果都在 `docs/78a/78b/78c` 里实测过，这里各钉一条：

1. **卦**：`prompts/gua_cards.md:9-11` 明令不许出现紫微宫位/十神，注入的却是"官禄宫/
   夫妻宫"——实测洞察真写出了"官禄宫：互卦蹇在前…"。所以断言：卦的提示词里
   `官禄宫/夫妻宫/第七宫/财帛宫/天顶` 命中 **0**。
2. **星座**：`chat_system.md:44` 不许提宫位/相位/上升，注入的却是"夫妻宫/第七宫"，
   整段成死文本。同上断言。
3. **塔罗**：牌面没有宫位，命盘词表对它是无效文本。

## 为什么还要钉 `mode="pro"`

`ctx["mode"]` 在本仓有两个含义：`oneshot._description` 写的是 `"pro"`（档位偏好，
交给 `pick_tier`），`followup._context` 写的是 `"chat"`；真正的入口在 `ctx["kind"]`。
如果 `_mode_of` 只认 `mode`，产线上四张表**一张都取不到**，生辰的方向块会静默消失
（比修之前更糟）。所以这里专门用 `mode="pro" + kind="gua"` 钉住归一化那一层。
"""

from __future__ import annotations

from engine.orchestrator.llm_writer import LLMWriter, _mode_of, build_messages
from engine.reading import focus
from tests.fakes import FakeProvider

DIRECTIONS = ("overall", "career", "love", "money", "academic", "study")
LABELS = ("【本方向只看】", "【本方向不看】", "【洞察只用】", "【一句话】")
MARKER = "## 本方向（只按这一段取角度）"

# 命盘独有的词：它们只许出现在 chart 的表里。`日主/十神/大运/宫位` 不在此列——
# `gua_cards.md:9-11` 与 `chat_system.md:44` 自己就写着这几个词（禁词表要说得清禁什么），
# 方向块再点一次不算"引入别体系的词"；而**具体宫位名**在契约里本来一个都没有，
# 一出现就是方向块带进来的，那正是 docs/78 批评的东西。
CHART_ONLY = ("官禄宫", "夫妻宫", "财帛宫", "迁移宫", "第七宫", "天顶", "禄存", "金星")


def _ctx(kind: str, *, focus_key: str = "career", mode: str = "pro") -> dict:
    """一份能过 `build_payload` 的最小 ctx（盘面只放该体系的一两个键）。"""
    charts = {
        "bazi": {"pillars": {}},
        "gua": {"cast": {"primary": {"number": 39}}},
        "zodiac": {"sign": "狮子"},
        "tarot": {"draw": {"spread": "three", "cards": []}},
    }
    return {"kind": kind, "mode": mode, "charts": {kind: charts[kind]},
            "user_text": "看我的事业", "focus": focus_key, "deep": False}


def _injected(system: str) -> str:
    """系统提示词里**由方向块注入的那一段**（`build_messages` 追加在末尾）。"""
    assert MARKER in system, "这次没有注入方向块"
    return system.split(MARKER, 1)[1]


class TestFourTables:
    def test_every_mode_has_all_six_directions(self):
        assert set(focus.FOCUS_BRIEF_BY_MODE) == {"chart", "gua", "zodiac", "tarot"}
        for mode, table in focus.FOCUS_BRIEF_BY_MODE.items():
            assert set(table) == set(DIRECTIONS), mode
            for direction, block in table.items():
                assert block.strip(), f"{mode}/{direction} 是空块"
                for label in LABELS:
                    assert label in block, f"{mode}/{direction} 缺 {label}"

    def test_chart_table_keeps_the_original_four_lines(self):
        """chart 是 P5-111 的原文，这一轮只换存放位置（`FOCUS_BRIEF` → BY_MODE["chart"]）。"""
        career = focus.FOCUS_BRIEF_BY_MODE["chart"]["career"]
        assert career.startswith("【本方向只看】格局、正官、七杀、财星、大运；官禄宫、迁移宫；天顶、土星。")
        assert focus.FOCUS_BRIEF_BY_MODE["chart"]["love"].startswith(
            "【本方向只看】夫妻宫、正官、财星、太阳、太阴、日支；第七宫、金星、月亮。")

    def test_non_chart_tables_carry_no_chart_words(self):
        """卦/星座/塔罗的方向块里，命盘独有的词一个都不许出现（docs/78 H3 的验收）。"""
        for mode in ("gua", "zodiac", "tarot"):
            joined = "\n".join(focus.FOCUS_BRIEF_BY_MODE[mode].values())
            for word in CHART_ONLY:
                assert word not in joined, f"{mode} 的方向块里出现了命盘词：{word}"

    def test_non_chart_tables_speak_their_own_domain(self):
        gua = "\n".join(focus.FOCUS_BRIEF_BY_MODE["gua"].values())
        assert "本卦" in gua and "互卦" in gua and "变卦" in gua and "动爻" in gua
        assert "体用" in gua and "用生体" in gua and "体生用" in gua
        zodiac = "\n".join(focus.FOCUS_BRIEF_BY_MODE["zodiac"].values())
        assert "太阳星座" in zodiac and "元素" in zodiac and "模式" in zodiac and "守护星" in zodiac
        tarot = "\n".join(focus.FOCUS_BRIEF_BY_MODE["tarot"].values())
        assert "阿卡纳" in tarot and "正位" in tarot and "逆位" in tarot and "牌阵位置" in tarot

    def test_directions_are_not_interchangeable(self):
        """六个方向不能只换一句口号：事业与感情那两块必须真的不同（docs/78c 的批评）。"""
        for mode in focus.FOCUS_BRIEF_BY_MODE:
            table = focus.FOCUS_BRIEF_BY_MODE[mode]
            assert table["career"] != table["love"], mode
            # 「一句话」那行是方向的定义，六个方向两两不同
            tails = set()
            for direction in DIRECTIONS:
                tail = table[direction].split("【一句话】")[-1]
                tails.add(tail)
            assert len(tails) == len(DIRECTIONS), mode

    def test_brief_for_returns_nothing_without_a_mode(self):
        """宁缺勿错：交不出体系就不给方向，绝不回落成命盘那一份。"""
        assert focus.brief_for("career") == ""
        assert focus.brief_for("career", None) == ""
        assert focus.brief_for("career", "numerology") == ""
        assert focus.brief_for("career", "gua") == focus.FOCUS_BRIEF_BY_MODE["gua"]["career"]
        assert focus.brief_for("nope", "gua") == ""


class TestBuildMessagesInjectsTheMatchingTable:
    def test_each_mode_gets_its_own_block(self):
        for kind, mode in (("bazi", "chart"), ("gua", "gua"),
                           ("zodiac", "zodiac"), ("tarot", "tarot")):
            system = build_messages(_ctx(kind))[0].content
            expect = focus.FOCUS_BRIEF_BY_MODE[mode]["career"]
            assert MARKER in system, kind
            assert expect in system, f"{kind} 没取到 {mode} 的方向块"
            # 只注入这一份：别的体系那块不能顺手带进来
            for other, table in focus.FOCUS_BRIEF_BY_MODE.items():
                if other == mode:
                    continue
                assert table["career"] not in system, f"{kind} 里混进了 {other} 的方向块"

    def test_the_h3_symptoms_are_gone(self):
        """三个入口各自的方向块里，命盘词逐条断言（docs/78 H3 的最小复现）。

        只扫**注入的那一段**，不扫整份系统提示：基座提示词里还有命盘例子
        （`prompt_builder.ANCHOR_WRITING_RULES` 的锚点正反例，含「夫妻宫」），
        那是另一处、另一轮的事，不在方向块的授权范围内（见模块 docstring 的未闭合项）。
        """
        for kind, direction in (("gua", "career"), ("tarot", "career"),
                                ("zodiac", "love")):
            block = _injected(build_messages(_ctx(kind, focus_key=direction))[0].content)
            for word in CHART_ONLY:
                assert word not in block, f"{kind} 的方向块里出现了 {word}"

    def test_production_mode_values_fall_back_to_kind(self):
        """`oneshot` 写 `mode="pro"`、`followup` 写 `mode="chat"`：必须仍能取到 体系→表。"""
        assert _mode_of({"mode": "pro", "kind": "gua"}) == "gua"
        assert _mode_of({"mode": "chat", "kind": "bazi"}) == "chart"
        assert _mode_of({"mode": "pro", "kind": "synastry"}) == "chart"
        # 什么都没有：空串，调用方据此不注入
        assert _mode_of({}) == ""
        # `charts` 是最后一层回落（追问/离线脚本的 ctx 形状不统一）
        assert _mode_of({"charts": {"zodiac": {}}}) == "zodiac"

    def test_no_injection_when_the_system_is_unknown(self):
        system = build_messages({"charts": {}, "user_text": "看我的事业",
                                 "focus": "career"})[0].content
        assert "## 本方向" not in system
        assert "官禄宫" not in system


class TestInsightUsesTheSameSource:
    """洞察是读者第一眼看到的那句：它的方向块与格式必须跟入口一致（docs/78b P0-2）。"""

    def test_gua_insight_gets_no_chart_words(self):
        writer = LLMWriter(FakeProvider(["本卦坎，卡住的地方得先动一下。"]))
        writer.insight(_ctx("gua"), ["互卦蹇：过程里先退一步"])
        system = writer.provider.calls[-1]["messages"][0][1]
        assert "官禄宫" not in system and "夫妻宫" not in system
        assert "本卦" in system  # 梅花的方向块确实进去了
        assert "不许出现任何卦象术语" in system  # 与 gua_cards.md 同一条口径
        assert "两盘" not in system  # 卦只有一卦

    def test_chart_insight_keeps_the_chart_format(self):
        writer = LLMWriter(FakeProvider(["官禄宫：位置由规则定。"]))
        writer.insight(_ctx("bazi"), ["格局：正官当令"])
        system = writer.provider.calls[-1]["messages"][0][1]
        assert "格式：术语：断语" in system
        assert "两盘" in system
        assert focus.FOCUS_BRIEF_BY_MODE["chart"]["career"] in system

    def test_direction_block_is_injected_once(self):
        """以前 insight 自己拼一份、build_messages 又拼一份，同一段块出现两次。"""
        writer = LLMWriter(FakeProvider(["官禄宫：位置由规则定。"]))
        writer.insight(_ctx("bazi"), [])
        system = writer.provider.calls[-1]["messages"][0][1]
        assert system.count("## 本方向") == 1


class TestOffFocusIsWired:
    """`focus.off_focus_terms` 以前全仓只有定义（docs/78 H3 最后一条）。"""

    def test_finding_shape_is_a_finding(self):
        hit = focus.off_focus_finding("夫妻宫：明处得利", "career")
        assert hit is not None
        assert hit["kind"] == focus.FOCUS_OFF_KIND
        assert hit["severity"] == "advisory"  # 只提示，不改写、不降级
        assert hit["terms"] == ["夫妻宫"]
        assert "夫妻宫" in hit["reason"]

    def test_in_focus_text_and_unknown_direction_are_silent(self):
        assert focus.off_focus_finding("官禄宫：在规则里拿到位置", "career") is None
        assert focus.off_focus_finding("夫妻宫：明处得利", "overall") is not None
        assert focus.off_focus_finding("夫妻宫：明处得利", "没这个方向") is None

    def test_insight_records_the_advisory_for_chart_only(self):
        """命盘：越界进写手指标；卦：不跑（`FOCUS_TERMS` 只有命盘一份词表）。"""
        chart = LLMWriter(FakeProvider(["夫妻宫：明处得利。"]))
        chart.insight(_ctx("bazi"), [])
        assert chart.last_meta["focus"]["off_terms"] == ["夫妻宫"]

        gua = LLMWriter(FakeProvider(["互卦蹇：过程里先退一步。"]))
        gua.insight(_ctx("gua"), [])
        assert "focus" not in gua.last_meta

    def test_advisory_never_changes_the_text(self):
        """判据只记账：洞察句原样返回（P5-38：重写会把有内容的段落压薄）。"""
        text = "夫妻宫：明处得利，暗处要防。"
        writer = LLMWriter(FakeProvider([text]))
        assert writer.insight(_ctx("bazi"), []) == text

    def test_card_level_off_focus_is_flagged_per_card(self):
        """逐卡判据（P1-11）：标题术语越界时，能指出是哪一张卡。"""
        from engine.orchestrator.cards import Card, check_card

        card = Card(title="夫妻宫太阳化禄：明处得利", observe="x")
        assert "focus:off_terms" in {f["kind"] for f in check_card(card, {}, focus="career")}

        ok = Card(title="官禄宫空宫：路是被推出来的", observe="x")
        assert "focus:off_terms" not in {f["kind"] for f in check_card(ok, {}, focus="career")}

    def test_doc_level_finding_reaches_the_form_segment(self):
        """读者可见出口（P1-3 收尾）：卡片标题越界 → `SEG_FORM` 黄条里能看到。"""
        from engine.orchestrator.answer import _focus_form_finding
        from engine.orchestrator.cards import CardsDoc, Card

        doc = CardsDoc()
        doc.cards = [Card(title="夫妻宫太阳化禄：明处得利", observe="x")]
        hit = _focus_form_finding(doc, "career")
        assert hit and hit["kind"] == "focus:off_terms" and hit["seg"] == "form"
        assert "夫妻宫" in hit["terms"]

        ok = CardsDoc()
        ok.cards = [Card(title="官禄宫空宫：路是被推出来的", observe="x")]
        assert _focus_form_finding(ok, "career") is None
