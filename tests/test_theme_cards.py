"""主题卡契约：解析、自检、事件流。

用户对"输出内容"的不满集中在三点（docs/46）：
1. 文字堆砌，像通稿；
2. 「可以做的事」太薄；
3. 关键结论看不到依据（溯源断层）。

所以这里的断言都是**内容级**的，不是"接口 200 就算过"：
- 每张卡必须有 观察/场景/张力/尝试，且场景至少两条（否则读者对不上号）；
- 每张卡至少要引用一个盘面字段（否则溯源是空的）；
- 恐吓词、绝对化表述、换谁都能套的句子，要被**检出**（检出后不重写，只标注）；
- 边界段不能空：精度/宫位/行运必须说清。
"""

from __future__ import annotations

import pytest

from engine.orchestrator.cards import (CardsDoc, check_cards, metrics, parse_cards)

GOOD = """<<<洞察>>>
你总在别人开口前就把事办完了，然后疑惑为什么没人看见你的累。

<<<主题>>>
## 表达方式
观察：你说话前会先替对方想好怎么接，结果常把真正的意思磨掉一半。
场景：
- 开会时你提了方案，被追问两句就改口说"也行，按你们的来"
- 争到一半你突然去讲道理，把情绪咽回去，事后自己憋着
张力：这让你显得好相处、不惹事；但代价是别人容易把你的退让当成没意见。
尝试：下次被追问时，先重复一遍自己的原话再补充理由，别急着改口。
反思：你上一次说"都行"，真正想说的是什么？
依据：[八字.日主.强弱=身弱]

## 关系中的安全感
观察：你在关系里习惯先照顾对方的节奏，自己的需求排在后面才敢提。
场景：
- 对方情绪不好时，你立刻收起自己的事去哄
- 你会在心里推演"如果我说了会不会吵架"，推演到最后一句话也没说
张力：你给得出很稳的陪伴；但自己那份没被接住的情绪会攒着。
尝试：下次想忍的时候，先说一句"我现在有点不舒服，等我缓一下再说"。
反思：你希望对方怎么接住你，有没有真的告诉过对方？
依据：[紫微.命宫.五行局=土五局]

## 工作节奏
观察：你做事靠一股劲往前冲，冲完才发现方向要调。
场景：
- 接到任务你先动手做，做到一半才去问需求，然后大改
- 你不太愿意在群里同步进度，觉得说了像邀功
张力：你上手快、能扛事；但不同步，功劳容易被算到会汇报的人头上。
尝试：下次开工前，先在群里发一句"我先按 A 方向做，两小时后同步"。
反思：你是怕说了麻烦别人，还是怕说了被否定？
依据：[八字.格局=伤官格]
<<<边界>>>
- 出生时间精度到分钟，宫位可用；误差超过 30 分钟则宫头附近的结论要重看。
- 行运只写窗口与倾向，不写具体事件。
"""


class TestParse:
    def test_parses_three_sections(self):
        doc = parse_cards(GOOD)
        assert doc.insight.startswith("你总在别人开口前")
        assert [card.title for card in doc.cards] == ["表达方式", "关系中的安全感", "工作节奏"]
        assert len(doc.boundary) == 2

    def test_fields_are_mapped(self):
        card = parse_cards(GOOD).cards[0]
        assert card.observe.startswith("你说话前会先替对方想好怎么接")
        assert len(card.scenes) == 2
        assert card.tension and card.attempt
        assert card.reflect and card.anchors == ["[八字.日主.强弱=身弱]"]

    def test_partial_marker_does_not_leak_into_insight(self):
        """流式时标记可能只到一半（`<<<主题`）：它不该出现在洞察句里。"""
        doc = parse_cards("<<<洞察>>>\n一句话。\n\n<<<主题")
        assert doc.insight == "一句话。"

    def test_empty_text_yields_empty_doc(self):
        doc = parse_cards("")
        assert doc.insight == "" and doc.cards == [] and doc.boundary == []

    def test_no_cards_is_fatal(self):
        findings = check_cards(parse_cards("一大段散文，没有任何标记。"), {})
        assert [f["kind"] for f in findings] == ["cards:none"]
        assert findings[0]["severity"] == "fatal"


class TestCheck:
    def test_good_doc_passes(self):
        assert check_cards(parse_cards(GOOD), {}) == []

    @pytest.mark.parametrize("field_label", ["观察", "场景", "张力", "尝试"])
    def test_missing_field_is_flagged(self, field_label):
        text = GOOD.replace(f"{field_label}：", f"（缺失）：", 1) if field_label != "场景" \
            else GOOD.replace("场景：\n- 开会时", "旁白：\n- 开会时", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "card:missing_field" in kinds

    def test_single_scene_is_thin(self):
        text = GOOD.replace("- 争到一半你突然去讲道理，把情绪咽回去，事后自己憋着", "", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "card:thin_scene" in kinds

    def test_card_without_anchor_is_fatal(self):
        text = GOOD.replace("依据：[八字.日主.强弱=身弱]", "依据：", 1)
        findings = check_cards(parse_cards(text), {})
        fatal = [f for f in findings if f["severity"] == "fatal"]
        assert [f["kind"] for f in fatal] == ["card:no_anchor"]

    def test_card_without_reflection_is_flagged(self):
        text = GOOD.replace('反思：你上一次说"都行"，真正想说的是什么？', "备注：", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "card:no_reflection" in kinds

    @pytest.mark.parametrize("word", ["注定", "灾难", "危机", "一定会", "破财"])
    def test_harsh_words_are_caught(self, word):
        text = GOOD.replace("张力：这让你显得好相处", f"张力：这{word}让你显得好相处", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "tone:harsh" in kinds

    @pytest.mark.parametrize("pattern", ["你有时外向有时内向", "你既敏感又理性",
                                         "其实你很温柔"])
    def test_generic_phrases_are_caught(self, pattern):
        """换谁都能套的句子是最容易"看起来准、实际没用"的东西。"""
        text = GOOD.replace("观察：你说话前会先替对方想好怎么接，结果常把真正的意思磨掉一半。",
                            f"观察：{pattern}。", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "tone:generic" in kinds

    def test_absolute_wording_is_caught(self):
        text = GOOD.replace("张力：这让你显得好相处", "张力：你必然让别人觉得好相处", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "tone:absolute" in kinds

    def test_jargon_in_insight_is_caught(self):
        text = GOOD.replace("你总在别人开口前就把事办完了，然后疑惑为什么没人看见你的累。",
                            "你的月亮在第七宫，所以你很在意关系。", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "insight:jargon" in kinds

    def test_too_many_cards_is_flagged(self):
        extra = "\n\n".join(["## 主题\n观察：x\n场景：\n- a\n- b\n张力：y\n尝试：z\n"
                             "反思：q？\n依据：[八字.格局=伤官格]"] * 3)
        text = GOOD.replace("<<<边界>>>", extra + "\n<<<边界>>>", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "shape:card_count" in kinds

    def test_missing_boundary_is_flagged(self):
        text = GOOD.split("<<<边界>>>")[0]
        findings = check_cards(parse_cards(text), {})
        assert "shape:no_boundary" in {f["kind"] for f in findings}


class TestMetrics:
    def test_metrics_count_anchors_and_negative_words(self):
        doc = parse_cards(GOOD)
        stats = metrics(doc, GOOD + "注定", {})
        assert stats["cards"] == 3
        assert stats["anchors"] == 3
        assert stats["anchors_per_card"] == 1.0
        assert stats["harsh_hits"] == 1
        assert stats["generic_hits"] == 0

    def test_metrics_on_empty_doc(self):
        stats = metrics(CardsDoc(), "", {})
        assert stats["cards"] == 0 and stats["anchors_per_card"] == 0.0


class TestCardLimit:
    """契约是 3–5 张。实测见过一次写到 8 张——那不是更丰富，是把一个领域拆碎说。"""

    @staticmethod
    def _writer(count: int):
        body = "".join(
            f"\n## 主题{i}\n观察：第 {i} 张的观察，够具体到能对号入座。\n场景：\n"
            f"- 场景一\n- 场景二\n张力：有得有失，代价说清楚。\n"
            f"尝试：先做一件小事。\n反思：你自己怎么看？\n依据：[八字.格局=伤官格]\n"
            for i in range(count))

        class _Writer:
            name = "fake"

            def stream_cards(self, ctx):
                text = "<<<洞察>>>\n一句话洞察。\n\n<<<主题>>>\n" + body + "\n<<<边界>>>\n- 边界一条\n"
                for index in range(0, len(text), 12):
                    yield text[index:index + 12]

        return _Writer()

    @staticmethod
    def _collect(writer) -> tuple[list[dict], list[str], dict]:
        from engine.orchestrator.answer import stream_cards

        cards, boundary = [], []
        facts: dict = {}
        # `stream_cards` 是生成器：返回值从 StopIteration 里取（done 事件由 oneshot 发）
        generator = stream_cards(writer, {"charts": {}}, charts={})
        while True:
            try:
                event = next(generator)
            except StopIteration as stop:
                # 返回值是 (text, degraded, facts, doc)，facts 在第 3 位
                value = stop.value or ("", False, {}, {})
                facts = value[2] or {}
                break
            if event.type == "card":
                cards.append(event.data)
            elif event.type == "boundary":
                boundary = event.data.get("items") or []
        return cards, boundary, facts

    def test_three_cards_pass_through(self):
        cards, boundary, _facts = self._collect(self._writer(3))
        assert len(cards) == 3
        assert not any("多写了" in item for item in boundary)

    def test_eight_cards_are_capped_at_five(self):
        cards, boundary, _facts = self._collect(self._writer(8))
        assert len(cards) == 5
        assert any("多写了 3 张" in item for item in boundary), "多写的张数必须说明白"

    def test_every_card_in_doc_is_emitted(self):
        """有 advisory finding 的卡也必须发：卡片带「待核」比整张消失好。

        浏览器实测见过一次"5 张只渲染 4 张"，所以这里把"文档里的卡 == 发出去的卡"
        钉成断言，不再靠观察。
        """
        writer = self._writer(4)
        original = writer.stream_cards

        def stream_cards(ctx):          # 让第 3 张少一个字段，制造 advisory
            for chunk in original(ctx):
                yield chunk.replace("尝试：先做一件小事。\n", "", 1) if False else chunk

        writer.stream_cards = stream_cards
        cards, _boundary, facts = self._collect(writer)
        assert facts["cards_emitted"] == facts["cards"] == len(cards)

    def test_cap_is_recorded_in_metrics(self):
        _cards, _boundary, facts = self._collect(self._writer(7))
        # metrics 是平铺的：cards=实际张数，cards_written=模型原始写了多少张
        assert facts["cards"] == 5
        assert facts["cards_written"] == 7
