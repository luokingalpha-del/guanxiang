# -*- coding: utf-8 -*-
"""卡片路径的整篇形态检查（P5-25 补接线）+ 卡片骨架同形判据。

## 这一批定了什么

真实用户走的是卡片路径（`mode=chart`），而整篇级形态检查此前只接在三段路径
（`stream_answer`）上——实测一次真实解读的事件流里一条 `segment` 事件都没有。
现在 `stream_cards` 在卡片发完之后，用**卡片自己的文本**跑同一套形态判据，
只出 advisory：不改内容、不触发重写、不降级。

骨架同形是新判据（`engine/reading/card_form.py`），口径**不是**"都等于 3"，
而是"每张卡的场景条数完全相同"。实测 4 张真实盘（官方 deepseek-flash）：

| 盘 | 卡片数 | 各卡场景条数 |
|---|---|---|
| 1 | 4 | 3, 3, 3, 3 |
| 2 | 3 | 2, 2, 2 |
| 3 | 3 | 3, 3, 3 |
| 4 | 6 | 2, 2, 2, 2, 2, 2 |

"完全相同"4/4 成立，共同值有时 2 有时 3——把 3 写进判据会漏掉一半样本。
下面 `test_two_scenes_on_every_card_is_reported` 钉的就是这条。

## 不测什么

不调真实模型、不读环境变量、不联网：端到端用的是只吐固定文本的假写手。
"""
from __future__ import annotations

import ast
import io
import pathlib

from engine.orchestrator import answer as answer_mod
from engine.orchestrator import events as ev
from engine.orchestrator.answer import ADVISORY_KINDS
from engine.orchestrator.cards import Card, parse_cards
from engine.orchestrator.segment_check import check_segment
from engine.reading import card_form

KIND = "form:identical_card_shape"


# ------------------------------------------------------------------ 造样本

def _card(title: str, scenes: list[str], *, takeaway: str = "话到嘴边先改三遍",
          observe: str = "你常在开口前把话在心里改三遍。",
          tension: str = "这让你成为很少说错话的人，代价是判断被当成没意见。",
          attempt: str = "先把那句话写在便签上，不发送，放一晚再看。",
          reflect: list[str] | None = None,
          anchor: str = "[八字.格局=伤官格]") -> Card:
    """一张卡：字段齐全、锚点一条（判据只看结构，不看内容质量）。"""
    return Card(title=title, takeaway=takeaway, observe=observe,
                scenes=list(scenes), tension=tension, attempt=attempt,
                reflect=list(reflect or ["如果只提一个很小的需求，你最希望对方怎么回应？"]),
                anchors=[anchor])


def _scenes(count: int, tag: str = "场景") -> list[str]:
    return [f"{tag}第 {index + 1} 条" for index in range(count)]


def _card_block(card: Card) -> str:
    """`Card` → 模型会吐的那种卡文本（走 `parse_cards` 用）。"""
    lines = [f"## {card.title}", f"金句：{card.takeaway}", f"观察：{card.observe}", "场景："]
    lines += [f"- {scene}" for scene in card.scenes]
    lines += [f"张力：{card.tension}", f"尝试：{card.attempt}"]
    lines += [f"反思：{question}" for question in card.reflect]
    lines += [f"依据：{card.anchors[0]}"]
    return "\n".join(lines) + "\n"


def _doc_text(cards: list[Card], *, insight: bool = True, boundary: bool = True) -> str:
    """整份卡文本：`<<<洞察>>>` / `<<<主题>>>` / `<<<边界>>>` 三段标记齐全。"""
    text = "<<<主题>>>\n" + "\n".join(_card_block(card) for card in cards) + "\n"
    if insight:
        text = "<<<洞察>>>\n你开口前会先把自己筛一遍。\n\n" + text
    if boundary:
        text += "<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n"
    return text


class _ChunkWriter:
    """只吐固定文本的假写手（不测模型，测编排）。"""

    name = "fake"

    def __init__(self, text: str, size: int = 12) -> None:
        self.text = text
        self.size = size

    def stream_cards(self, ctx: dict):
        for index in range(0, len(self.text), self.size):
            yield self.text[index:index + self.size]


def _diagnostics(text: str) -> dict:
    ctx = {"charts": {}}
    generator = answer_mod.stream_cards(_ChunkWriter(text), ctx, charts={})
    while True:
        try:
            next(generator)
        except StopIteration:
            break
    return ctx.get("card_diagnostics") or {}


def test_diagnostics_classifies_empty_and_format(  ):
    assert _diagnostics("")["empty_reason"] == "writer_empty"
    bad = _diagnostics("模型只写了一段没有主题标记的正文。")
    assert bad["empty_reason"] == "format_invalid"
    assert bad["output_chars"] > 0


class _BoomWriter:
    name = "boom"
    last_meta: dict = {}

    def stream_cards(self, ctx):
        from engine.common.errors import EngineUnavailableError
        raise EngineUnavailableError("llm", "注入：写卡阶段不可用")
        yield  # pragma: no cover


def test_early_diagnostics_records_stage_and_error():
    ctx = {"charts": {}}
    generator = answer_mod.stream_cards(_BoomWriter(), ctx, charts={})
    while True:
        try:
            next(generator)
        except StopIteration:
            break
    diag = ctx.get("card_diagnostics") or {}
    assert diag.get("stage") == "cards"
    assert diag.get("empty_reason") == "engine_unavailable"
    assert diag.get("error_code")


class TestCardDiagnostics:
    def test_valid_text_has_candidate_and_parsed_counts(self):
        text = _doc_text([_card("伤官格", _scenes(2))])
        diag = _diagnostics(text)
        assert diag["cards_written_candidates"] >= 1
        assert diag["cards_parsed"] >= 1
        assert diag["schema_version"] == 1


def _events(text: str) -> list:
    """跑一遍 `stream_cards`，把事件全收下来（返回值不关心）。"""
    generator = answer_mod.stream_cards(_ChunkWriter(text), {"charts": {}}, charts={})
    out = []
    while True:
        try:
            out.append(next(generator))
        except StopIteration:
            break
    return out


def _form_events(events: list) -> list:
    return [event for event in events if event.data.get("seg") == ev.SEG_FORM]


def _detail_kinds(event) -> set[str]:
    return {item.get("kind") for item in (event.data.get("detail") or [])}


# ------------------------------------------------------------ 判据：条数本身

class TestSceneCounts:
    def test_counts_follow_the_cards(self):
        doc = parse_cards(_doc_text([_card("甲", _scenes(3)), _card("乙", _scenes(2))]))
        assert card_form.scene_counts(doc.cards) == [3, 2]

    def test_blank_scenes_do_not_count(self):
        """模型偶尔写成「场景：」后面留白——白条不是场景，不能参与同形比较。"""
        card = _card("甲", ["看得见的一条", "  "])
        assert card_form.scene_counts([card]) == [1]


# -------------------------------------------------- 判据：骨架同形「该报」

class TestIdenticalCardShapeReports:
    def test_three_scenes_on_every_card_is_reported(self):
        """实测盘 1/3 的形状：4 张卡、每张 3 个场景。"""
        cards = [_card(f"主题{index}", _scenes(3)) for index in range(4)]
        findings = card_form.findings(cards)
        assert len(findings) == 1, findings
        finding = findings[0]
        assert finding["kind"] == KIND
        assert finding["code"] == "identical_card_shape"
        assert finding["severity"] == "advisory"
        # 理由要让人看懂该改什么，不能只说"你错了"
        assert "场景" in finding["reason"]
        assert "一样" in finding["reason"]
        assert finding["detail"] and "3 / 3 / 3 / 3" in finding["detail"]

    def test_two_scenes_on_every_card_is_reported(self):
        """实测盘 2/4 的形状：共同值是 2 也要报。

        这就是"判同形、不判等于 3"的那条口径：写死 3 会把这半样本全漏掉。
        """
        cards = [_card(f"主题{index}", _scenes(2)) for index in range(3)]
        findings = card_form.findings(cards)
        assert [finding["kind"] for finding in findings] == [KIND]
        assert "都是 2 条" in findings[0]["reason"], findings[0]["reason"]

    def test_six_cards_are_all_compared(self):
        """实测盘 4 写了 6 张卡（展示时截到 5 张）——比较的是文档里的全部卡。"""
        cards = [_card(f"主题{index}", _scenes(2)) for index in range(6)]
        assert card_form.identical_card_shape(cards) is True

    def test_dicts_from_to_dict_are_accepted(self):
        """`card_form` 只靠鸭子类型（`scenes`），不 import orchestrator.cards。"""
        cards = [card.to_dict() for card in [_card("甲", _scenes(3)), _card("乙", _scenes(3))]]
        assert [finding["kind"] for finding in card_form.findings(cards)] == [KIND]


# ------------------------------------------------ 判据：骨架同形「不该报」

class TestIdenticalCardShapeQuiet:
    def test_different_counts_are_not_reported(self):
        """条数不同正是希望看到的样子：每张卡按自己的主题长出长度。"""
        cards = [_card("甲", _scenes(3)), _card("乙", _scenes(2)), _card("丙", _scenes(4))]
        assert card_form.findings(cards) == []

    def test_a_single_card_is_not_reported(self):
        """一张卡谈不上"每张都一样"。"""
        assert card_form.findings([_card("甲", _scenes(3))]) == []
        assert card_form.findings([]) == []

    def test_cards_without_any_scene_are_not_reported(self):
        """0 个场景＝缺字段（`card:missing_field` 已判 fatal），不是"填空感"。

        在这里报出来，理由（"读者会看出这是填空"）与事实不符：
        读者看到的是"这张卡没写完"。
        """
        cards = [_card("甲", []), _card("乙", [])]
        assert card_form.findings(cards) == []

    def test_two_blank_scenes_counts_as_no_scene(self):
        cards = [_card("甲", [" ", ""]), _card("乙", [" ", ""])]
        assert card_form.findings(cards) == []


# ------------------------------------------------- 复用的整篇形态判据（form）

class TestFormCheckOnCardText:
    def _body(self, cards: list[Card]) -> str:
        return answer_mod._card_body(parse_cards(_doc_text(cards)))

    def test_a_written_document_gets_no_form_findings(self):
        """一张写好的 4 卡文档，走卡片路径的出口不该有任何形态提示。

        场景条数取自不同值（3/2/3/2）：同形本身是要报的（identical_card_shape），
        这里要验的是除了骨架判据之外没有别的话说，所以不能让它们同形。
        """
        # 场景条数不同 **且** 字段集合不同：两个同形判据都不该说话。
        # 字段也要变——只变条数不变字段，P5-30 的 `identical_card_fields` 会报。
        doc = parse_cards(_doc_text([
            _card("主题0", _scenes(3)),
            _card("主题1", _scenes(2), takeaway=""),
            _card("主题2", _scenes(3), reflect=[]),
            _card("主题3", _scenes(2), tension=""),
        ]))
        assert answer_mod._card_form_findings(doc, {}) == []

    def test_identical_field_sets_are_reported(self):
        """字段集合完全相同 → `form:identical_card_fields`（比场景条数更全的一层）。"""
        doc = parse_cards(_doc_text([_card("甲", _scenes(3)), _card("乙", _scenes(2))]))
        kinds = {finding["kind"] for finding in answer_mod._card_form_findings(doc, {})}
        assert "form:identical_card_fields" in kinds
        assert "form:identical_card_shape" not in kinds, "条数不同，不该报条数同形"

    def test_the_exemption_is_doing_the_work_not_a_fake_heading(self):
        """豁免必须真的在干活：同一条正文，未经豁免的 `check_segment` 会报节数问题。

        这条是防"喂甜"的：如果哪天有人为了让它闭嘴，在 `_card_body` 里拼上
        「## 总览」「## 口径」这类假小节，下面第一个断言就会红——因为那时
        未过滤的 `check_segment` 也不再报 `too_few_sections` 了。
        """
        # 2 张卡（卦的形状）：报告的 4 节门槛在这里**真的**够不到，豁免才有意义。
        doc = parse_cards(_doc_text([_card("甲", _scenes(3)),
                                     _card("乙", _scenes(2), takeaway="")]))
        body = answer_mod._card_body(doc)
        # 卡片正文只有 4 个 `## ` 节，但都是卡名——报告门槛那条在这里真的会报
        raw = check_segment(ev.SEG_FORM, body, {})
        assert any(finding["code"] in card_form.SECTION_CODES for finding in raw), (
            "未过滤的 check_segment 没报节数问题：说明正文被拼出了假小节")
        # 而豁免之后，这条路径上一条都不剩
        assert [f for f in raw if card_form.keep(f)] == []
        # 正文里不许出现读者看不到的节标题
        headings = [line for line in body.splitlines() if line.startswith("## ")]
        assert all(not heading.startswith(("## 总览", "## 口径", "## 洞察", "## 边界"))
                   for heading in headings), headings

    def test_two_card_document_is_exempt_from_the_report_threshold(self):
        """卦：一卦一事、2–3 张卡。它够不到报告的 4 节门槛，靠**豁免**而不是靠凑节。"""
        doc = parse_cards(_doc_text([_card("要不要开口", _scenes(3)),
                                     _card("等的代价", _scenes(2), tension="")]))
        body = answer_mod._card_body(doc)
        sections = [line for line in body.splitlines() if line.startswith("## ")]
        assert len(sections) == 2, sections
        assert answer_mod._card_form_findings(doc, {}) == []

    def test_other_form_codes_still_apply_to_cards(self):
        """豁免只针对那两条节结构判据；别的形态判据在卡片上一律照常生效。

        这条防止"豁免"被扩大成"卡片路径什么也不查"。
        """
        doc = parse_cards(_doc_text([_card("主题", _scenes(3))]))
        doc.cards[0].takeaway = "金句里夹了个🔆符号"
        codes = {finding["code"] for finding in answer_mod._card_form_findings(doc, {})}
        assert "emoji_in_body" in codes, codes

    def test_a_wall_of_card_text_is_routed_to_form(self):
        """形态判据确实被 `SEG_FORM` 路由到：没有分节的文本报 `form:` 开头的那批。"""
        findings = check_segment(ev.SEG_FORM, "一坨字，既没有节也没有分点。" * 20, {})
        kinds = {finding["kind"] for finding in findings}
        assert "form:too_few_sections" in kinds, kinds
        assert all(finding["kind"].startswith("form:") for finding in findings)
        assert all(finding["severity"] == "advisory" for finding in findings)


# ------------------------------------------------------- 事件契约 / 白名单

class TestAdvisoryDeclared:
    def test_new_kind_is_declared_advisory(self):
        """漏在 `ADVISORY_KINDS` 之外，界面会把它当硬伤 → 触发整份重写。"""
        assert KIND in ADVISORY_KINDS
        finding = card_form.findings([_card("甲", _scenes(3)), _card("乙", _scenes(3))])[0]
        assert answer_mod._is_advisory(finding) is True
        assert answer_mod._is_fatal([finding]) is False, "骨架同形是排版判断，不该判死"

    def test_segment_event_carries_the_shape_finding(self):
        finding = card_form.findings([_card("甲", _scenes(3)), _card("乙", _scenes(3))])[0]
        event = ev.segment(ev.SEG_FORM, status="warn", why=finding["reason"], detail=[finding])
        assert event.type == ev.SEGMENT
        assert event.data["seg"] == ev.SEG_FORM and event.data["status"] == "warn"
        assert event.data["detail"][0]["kind"] == KIND

    def test_reading_layer_module_does_not_depend_on_orchestrator(self):
        """`card_form` 属于 reading 层：反向依赖会把整条事件栈带进报告页/知识台账。"""
        source = io.open(pathlib.Path(card_form.__file__), encoding="utf-8").read()
        imported: list[str] = []
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        assert not [name for name in imported if name.startswith("engine.orchestrator")], imported


# ---------------------------------------------------------------- 端到端

class TestPipelineEmitsIt:
    def test_stream_cards_yields_a_form_segment(self):
        """端到端最小复现：4 张卡的场景条数完全相同 → 事件流里出现 `seg=form`。"""
        text = _doc_text([_card(f"主题{index}", _scenes(3)) for index in range(4)])
        forms = _form_events(_events(text))
        assert forms, "卡片路径没有发出任何形态事件（这正是要修的那处断线）"
        form = forms[0]
        assert form.data["status"] == "warn"
        assert form.data["why"], "黄条要有人能看懂的理由"
        assert KIND in _detail_kinds(form), _detail_kinds(form)

    def test_the_form_segment_arrives_after_every_card(self):
        """形态检查是整篇属性：必须在所有卡都发完之后才算。"""
        text = _doc_text([_card(f"主题{index}", _scenes(3)) for index in range(4)])
        events = _events(text)
        last_card = max(index for index, event in enumerate(events) if event.type == ev.CARD)
        form_index = next(index for index, event in enumerate(events)
                          if event.data.get("seg") == ev.SEG_FORM)
        assert form_index > last_card, [event.type for event in events]

    def test_varied_scene_counts_do_not_flag_the_skeleton(self):
        """条数不同的输出不该被这条判据盯上（别的形态判据仍可能报，所以只看 kind）。"""
        text = _doc_text([_card("甲", _scenes(3)), _card("乙", _scenes(2)),
                          _card("丙", _scenes(4))])
        for form in _form_events(_events(text)):
            assert KIND not in _detail_kinds(form), form.data["detail"]

    def test_degraded_output_does_not_get_a_form_segment(self):
        """解析不出卡时已经有 `SEG_REASON` 的 warn：空文本再跑形态检查只会报"0 个节"。"""
        events = _events("这次模型没按格式输出，只有一段散文。")
        assert ev.SEGMENT in [event.type for event in events]
        assert _form_events(events) == [], [event.data for event in _form_events(events)]
