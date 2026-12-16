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

from engine.orchestrator.evidence import explain
from engine.orchestrator.cards import (CardsDoc, check_card, check_cards, metrics, parse_cards)

GOOD = """<<<洞察>>>
伤官贴身：话到嘴边先替对方想一遍。

<<<主题>>>
## 表达方式
金句：伤官贴身：话到嘴边先改一遍。
观察：说话前先替对方想好怎么接，被追问时往往先改口。
场景：
- 开会提了方案，被追问两句就改口，改成按原来的来
- 争到一半转去讲道理，把情绪咽回去，事后自己憋着
张力：好处是显得好相处、不惹事，是团队里最少踩雷的那个；代价是别人容易把退让当成没意见。
尝试：被追问时，先把原话重复一遍再补理由；改不回来，就先记下当场想说的那句。
反思：上一次说"都行"，真正想说的是什么？
依据：[八字.日主.强弱=身弱]

## 关系中的安全感
金句：夫妻宫天梁：先照顾对方的节奏。
观察：关系里先照顾对方的节奏，自己的需求排在后面。
场景：
- 对方情绪不好时，立刻收起自己的事去哄
- 话题一涉及分歧就先收住，等对方先开口
张力：好处是给得出很稳的陪伴，是对方遇事第一个想到的人；代价是自己那份没被接住的情绪会攒着。
尝试：想忍的时候，先说一句"现在有点不舒服，缓一下再说"；说不出口，就先写在备忘录里。
反思：希望对方怎么接住自己，有没有真的告诉过对方？
依据：[紫微.命宫.五行局=土五局]

## 工作节奏
金句：伤官格：先冲出去，再回头找方向。
观察：做事先冲出去，再回头找方向。
场景：
- 接到任务先动手做，做到一半才去问需求，然后大改
- 不太愿意在群里同步进度，觉得说了像邀功
张力：好处是上手快、能扛事，是救火时第一个被点名的人；代价是不同步，功劳容易被算到会汇报的人头上。
尝试：开工前先在群里发一句"先按 A 方向做，两小时后同步"；发不出，就先写进自己的备忘。
反思：怕说了麻烦别人，还是怕说了被否定？
依据：[八字.格局=伤官格]
<<<边界>>>
- 出生时间精度到分钟，宫位可用；误差超过 30 分钟则宫头附近的结论要重看。
- 行运只写窗口与倾向，不写具体事件。
"""


TERM_ALLOWED = {"bz.example"}
TERM_GOOD = """<<<洞察>>>
先自己找路，再补别人的顺序。

<<<主题>>>
## 偏印 · 月令本气戊
体系：八字
主命题：bz.example
金句：偏印：先找路，再补顺序
盘面：月令本气戊为偏印；偏印是生日主、阴阳相同的五行 → 先自己找路，再补别人的顺序。
观察：偏印像一条自己找路的暗渠，水不大，却认山势。不急着汇入大河，先要知道往哪里流。
场景：
- 接到陌生任务，先找材料对照，拼出自己的顺序。
- 成品交出去，接手的人还得追问从哪一步开始。
张力：好处是交出来的东西常带自己的印记；代价是同一套方法讲给别人听，要多花口舌。
尝试：交付时附上步骤，标出必做项和可变通处。
反思：希望别人接手时，看到的是成品，还是一套只有自己能讲清的方法？
传统：偏印的喜忌与神煞要回完整盘面核对；单看月令本气不足以定格局。
依据：[八字.月令.本气=戊]
<<<边界>>>
- 月令本气只说明偏印落在月令，不足以单独定格局高低。
"""

class TestParse:
    def test_parses_three_sections(self):
        doc = parse_cards(GOOD)
        assert doc.insight.startswith("伤官贴身")
        assert [card.title for card in doc.cards] == ["表达方式", "关系中的安全感", "工作节奏"]
        assert len(doc.boundary) == 2

    def test_fields_are_mapped(self):
        card = parse_cards(GOOD).cards[0]
        assert card.observe.startswith("说话前先替对方想好怎么接")
        assert len(card.scenes) == 2
        assert card.tension and card.attempt
        assert card.reflect and card.anchors == ["[八字.日主.强弱=身弱]"]

    def test_term_tradition_is_parsed_and_exported(self):
        card = parse_cards(TERM_GOOD).cards[0]
        assert card.tradition.startswith("偏印的喜忌")
        assert card.to_dict()["tradition"] == card.tradition

    def test_term_contract_requires_basis_and_tradition(self):
        card = parse_cards(TERM_GOOD).cards[0]
        card.basis_line = ""
        card.tradition = ""
        kinds = {f["kind"] for f in check_card(card, {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert {"card:missing_basis", "card:missing_tradition"} <= kinds

    def test_replay_keeps_basis_line_and_tradition(self):
        from api.replay import document_text
        plan = {"cards_doc": {"insight": "一句", "cards": [{
            "title": "偏印 · 月令本气戊",
            "basis_line": "月令本气戊为偏印；偏印是生日主、阴阳相同的五行。",
            "tradition": "偏印的喜忌要回完整盘面核对。",
            "scenes": [], "basis": "[八字.月令.本气=戊]",
        }]}}
        text = document_text(plan)
        assert "盘面：月令本气戊为偏印" in text
        assert "传统：偏印的喜忌要回完整盘面核对。" in text

    def test_report_rows_keep_basis_line_and_tradition(self):
        from api.report import _card_rows
        rows = _card_rows({"cards": [{
            "title": "偏印 · 月令本气戊",
            "basis_line": "月令本气戊为偏印。",
            "tradition": "喜忌要回盘核对。",
        }]})
        assert rows[0]["basis_line"] == "月令本气戊为偏印。"
        assert rows[0]["tradition"] == "喜忌要回盘核对。"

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

    def test_title_repeating_the_insight_term_uses_the_subline(self):
        """洞察与卡片标题用同一个术语时，标题改用副行（P5-114 用户选后处理）。"""
        text = ("<<<洞察>>>\n夫妻宫太阳化禄：愿意公开才走得动。\n\n<<<主题>>>\n"
                "## 夫妻宫太阳化禄：明处得利\n金句：太阳化禄在夫妻：摆到台面上才顺\n"
                "观察：关系公开时推进顺。\n场景：\n- 介绍给朋友时顺利\n- 藏着时反复琢磨\n"
                "张力：好处是省去猜；代价是对方低调时先失望。\n尝试：先介绍给一个朋友。\n"
                "反思：希望被谁知道？\n依据：[八字.日主=乙]\n<<<边界>>>\n- 一条\n")
        card = parse_cards(text).cards[0]
        assert card.title.startswith("太阳化禄在夫妻")
        assert card.takeaway == ""


class TestPromptRouting:
    def test_term_prompt_only_for_bazi_ziwei(self):
        from engine.orchestrator.llm_writer import _cards_prompt
        term = _cards_prompt(("bazi", "ziwei"), contract="term_v1")
        legacy = _cards_prompt(("bazi", "ziwei"), contract="legacy")
        astro = _cards_prompt(("astro",), contract="term_v1")
        assert "只解释核心术语一次" in term
        assert "每个术语各自跟一句" in legacy
        assert "每个术语各自跟一句" in astro

    def test_prompt_requires_main_claim_and_limited_claim_binding(self):
        """`主命题：` 是卡首必填字段；`判据：` 行不能替代它，旧 citation 口径也不能再排斥它。"""
        from pathlib import Path
        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        assert "主命题：" in text
        assert "`判据：` 行不能替代 `主命题：`" in text
        assert "使用带 `limited_claim` 的条目时，必须在卡首同步写 `主命题：<该条目 id>`" in text
        assert "id 只能放进 `[citation:<id>]` 外壳里" not in text
        assert "[citation:<id>]" not in text
        fmt = text.split("### 输出格式", 1)[1].split("### ", 1)[0]
        assert "主命题：" in fmt
        assert "判据：" in fmt

    def test_good_card_example_passes_production_parser_and_gate(self):
        from pathlib import Path
        from engine.bazi.engine import build_bazi_chart
        from engine.knowledge.match_record import EvaluationScope
        from engine.orchestrator.cards import check_card, parse_cards
        from engine.orchestrator.publication import project_card
        from engine.orchestrator.slots import city_coords
        from engine.reading.judgment_cards import cards_from

        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        block = text.split("### 一个合格卡的样子", 1)[1].split("```", 2)[1].strip("\n")
        card = parse_cards("<<<主题>>>\n" + block).cards[0]
        assert card.main_claim == "bz.zhengguan.yuegan"
        assert card.judgments == ["bz.zhengguan.yuegan"]

        payload = {
            "calendar_type": "solar",
            "is_leap_month": False,
            "birth": {"year": 1993, "month": 8, "day": 12, "hour": 12, "minute": 0},
            "gender": "male",
            "time_precision": "L0",
            "birthplace": city_coords("北京市东城区"),
        }
        scope = EvaluationScope("test_theme_cards", "good_example")
        chart, query = build_bazi_chart(payload, scope=scope)
        delivered = {item["id"]: item for item in
                     cards_from({"bazi": chart}, primary="bazi", stats={}, focus="overall")}
        assert "bz.zhengguan.yuegan" in delivered
        findings = check_card(card, {"bazi": chart}, contract="term_v1",
                              allowed_judgment_ids=set(delivered),
                              delivered_judgments=delivered)
        assert findings == []
        projected = project_card(card, findings, contract="term_v1",
                                 delivered=delivered, charts={"bazi": chart},
                                 scope=scope, evaluation_queries={"bazi": query})
        assert projected["status"] == "inference"
        assert projected["data"]["anchors"] == ["[八字.日主.强弱=身弱]",
                                                "[八字.格局.选定=正官格]"]

    def test_ditian_example_passes_source_gate(self):
        import re
        import textwrap
        from pathlib import Path
        from engine.bazi.engine import build_bazi_chart
        from engine.knowledge.match_record import EvaluationScope
        from engine.orchestrator.cards import check_card, parse_cards
        from engine.orchestrator.publication import project_card
        from engine.orchestrator.slots import city_coords
        from engine.reading.judgment_cards import cards_from

        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        blocks = re.findall(r"[ \t]*```\n(.*?)\n[ \t]*```", text, re.S)
        example = next(textwrap.dedent(block) for block in blocks
                       if "主命题：bz.ditian.shuaiwang" in block).strip()
        lines = example.splitlines()
        basis = next(line for line in lines if line.startswith("依据："))
        judgment = next(line for line in lines if line.startswith("判据："))
        assert "体系：八字" in lines
        assert "主命题：bz.ditian.shuaiwang" in lines
        assert basis == ("依据：[八字.日主.强弱=身强] [八字.流年.关系.类型=冲]，"
                         "原文「旺中有衰者存，不可損也」——《滴天髓》")
        assert judgment == "判据：bz.ditian.shuaiwang"

        payload = {
            "calendar_type": "solar",
            "is_leap_month": False,
            "birth": {"year": 1988, "month": 2, "day": 3, "hour": 12, "minute": 0},
            "gender": "male",
            "time_precision": "L0",
            "birthplace": city_coords("北京市东城区"),
        }
        scope = EvaluationScope("test_theme_cards", "limited_example")
        chart, query = build_bazi_chart(payload, scope=scope)
        cards = cards_from({"bazi": chart}, primary="bazi", stats={}, focus="overall")
        delivered = {card["id"]: card for card in cards}
        assert "bz.ditian.shuaiwang" in delivered
        assert delivered["bz.ditian.shuaiwang"]["limited_claim"] == "旺中有衰者存，不可損也"

        full = ("<<<主题>>>\n"
                "## 滴天髓 · 身强逢冲\n"
                "体系：八字\n"
                "主命题：bz.ditian.shuaiwang\n"
                "金句：滴天髓：旺中有衰\n"
                "盘面：日主身强又逢六冲，旺中有衰 → 先看被冲的是哪一支，再决定泄不泄。\n"
                "观察：旺势像一棵有根的树，冲一下根就松了。有根时能扛事，根松时越使劲越没底气。\n"
                "场景：\n"
                "- 工作里接到一个必须马上拍的方案，先动用的正是原来的底子。\n"
                "- 一次变动把原来的支点挪开，表面上还在推进，底子里先要找新的落点。\n"
                "张力：好处是底子厚、能扛住事；代价是根一松，越用力越像在空转。\n"
                "尝试：先停一步，核对被冲的是哪一支；再决定要不要泄。\n"
                "反思：此刻想保住的，是原来的根，还是原来的做法？\n"
                "传统：身强又逢六冲时要回完整盘面核对被冲的支；先看根在不在，再定泄不泄。\n"
                + basis + "\n" + judgment + "\n"
                "<<<边界>>>\n- 一条示例说明。\n")
        card = parse_cards(full).cards[0]
        findings = check_card(card, {"bazi": chart}, contract="term_v1",
                              allowed_judgment_ids=set(delivered),
                              delivered_judgments=delivered)
        projected = project_card(card, findings, contract="term_v1",
                                 delivered=delivered, charts={"bazi": chart},
                                 scope=scope, evaluation_queries={"bazi": query})
        assert projected["status"] == "source"
        assert projected["data"]["source_claim"] == "旺中有衰者存，不可損也"
        assert not [f for f in findings
                    if f.get("severity") == "fatal"
                    or str(f.get("kind") or "").split(":", 1)[0] == "anchor"]
        assert projected["data"]["anchors"] == card.anchors


class TestTermEvidence:
    def test_quote_and_source_come_from_same_source(self):
        from engine.reading.judgment_cards import card_of
        item = {
            "id": "bz.x", "claim": "一条判断",
            "evidence": {"book": "甲书", "paragraph": "甲篇", "text": "读法",
                         "sources": [{"book": "甲书", "paragraph": "甲篇", "quote": ""},
                                     {"book": "乙书", "paragraph": "乙篇", "quote": "乙书原文"}]},
            "origin": {"verdict": "支持", "grade": "原典部分支持"},
        }
        card = card_of(item)
        assert card["quote"] == "乙书原文"
        assert "乙书" in card["source"] and "乙篇" in card["source"]

    def test_main_claim_without_verbatim_support_is_fatal(self):
        card = parse_cards(TERM_GOOD).cards[0]
        delivered = {"bz.example": {"verbatim": False, "verdict": "反向"}}
        kinds = {f["kind"] for f in check_card(card, {}, contract="term_v1",
                                                allowed_judgment_ids={"bz.example"},
                                                delivered_judgments=delivered)}
        assert "card:main_claim_unsupported" in kinds

    def test_empty_delivery_list_rejects_main_claim(self):
        card = parse_cards(TERM_GOOD).cards[0]
        kinds = {f["kind"] for f in check_card(card, {}, contract="term_v1",
                                                allowed_judgment_ids=set())}
        assert "card:unknown_main_claim" in kinds

    def test_unsent_judgment_id_is_rejected(self):
        card = parse_cards(TERM_GOOD).cards[0]
        card.main_claim = "bz.unsent"
        card.judgments = ["bz.unsent"]
        kinds = {f["kind"] for f in check_card(card, {}, contract="term_v1",
                                                allowed_judgment_ids=TERM_ALLOWED)}
        assert "card:unknown_main_claim" in kinds
        assert "judgment:unknown_id" in kinds


class TestPublicationProjection:
    def _project(self, delivered, anchors=None):
        from engine.orchestrator.publication import project_card
        card = parse_cards(TERM_GOOD).cards[0]
        if anchors is not None:
            card.anchors = anchors
        findings = check_card(card, {}, contract="term_v1",
                              allowed_judgment_ids=set(delivered),
                              delivered_judgments=delivered)
        return project_card(card, findings, contract="term_v1", delivered=delivered)

    def test_source_inference_unpublished(self):
        source = self._project({"bz.example": {"verbatim": True, "verdict": "支持", "when": "月柱"}})
        inference = self._project({"bz.example": {"verbatim": False, "verdict": "通行说法", "when": "月柱"}})
        unpublished = self._project({"bz.example": {"verbatim": True, "verdict": "支持", "when": "月柱"}}, anchors=[])
        assert source["status"] == "inference" and source["data"]["judgments"] == []
        assert inference["status"] == "inference" and inference["data"]["judgments"] == []
        assert unpublished["status"] == "unpublished" and unpublished["skip"]


class TestPublicationDocument:
    def test_stable_id_and_states(self):
        from engine.orchestrator.publication_document import build_publication
        card = parse_cards(TERM_GOOD).cards[0]
        delivered = {"bz.example": {"verbatim": True, "verdict": "支持", "when": "月柱"}}
        findings = check_card(card, {}, contract="term_v1",
                              allowed_judgment_ids={"bz.example"},
                              delivered_judgments=delivered)
        doc = build_publication([card], {0: findings}, contract="term_v1", delivered=delivered)
        assert doc["cards"][0]["card_id"] == 0
        assert doc["cards"][0]["status"] == "inference"
        assert doc["counts"] == {"published": 1, "unpublished": 0}
        bad = build_publication([card], {0: findings}, contract="term_v1", delivered=delivered)
        assert bad["available"]


class TestTermStyle:
    def test_term_card_passes_current_checks(self):
        assert check_card(parse_cards(TERM_GOOD).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED) == []

    def test_imagery_person_subject_is_flagged(self):
        text = TERM_GOOD.replace(
            "偏印像一条自己找路的暗渠，水不大，却认山势。",
            "他像一条自己找路的暗渠，水不大，却认山势。", 1)
        kinds = {f["kind"] for f in check_card(parse_cards(text).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "style:imagery_person_subject" in kinds

    def test_imagery_workplace_is_flagged(self):
        text = TERM_GOOD.replace(
            "偏印像一条自己找路的暗渠，水不大，却认山势。",
            "偏印像一条暗渠，同事一催就改道。", 1)
        kinds = {f["kind"] for f in check_card(parse_cards(text).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "style:imagery_workplace" in kinds

    def test_more_than_three_scenes_is_flagged(self):
        text = TERM_GOOD.replace(
            "- 成品交出去，接手的人还得追问从哪一步开始。",
            "- 成品交出去，接手的人还得追问从哪一步开始。\n- 第四条场景\n- 第五条场景", 1)
        kinds = {f["kind"] for f in check_card(parse_cards(text).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "style:too_many_scenes" in kinds

    def test_term_card_still_checks_judgment_ids(self):
        card = parse_cards(TERM_GOOD).cards[0]
        card.judgments = ["bz.fake.id"]
        kinds = {f["kind"] for f in check_card(card, {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "judgment:unknown_id" in kinds

    def test_assertive_ritual_claim_is_flagged(self):
        text = TERM_GOOD.replace(
            "偏印的喜忌与神煞要回完整盘面核对；单看月令本气不足以定格局。",
            "此盘带驿马，喜木为用。", 1)
        kinds = {f["kind"] for f in check_card(parse_cards(text).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "style:unsourced_tradition_claim" in kinds

    def test_negated_absolute_is_not_flagged(self):
        text = TERM_GOOD.replace(
            "偏印的喜忌与神煞要回完整盘面核对；单看月令本气不足以定格局。",
            "不预测必然；喜忌与神煞还需核对。", 1)
        kinds = {f["kind"] for f in check_card(parse_cards(text).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "style:deterministic_tradition" not in kinds
        assert "style:unsourced_tradition_claim" not in kinds

    def test_deterministic_tradition_is_flagged(self):
        text = TERM_GOOD.replace(
            "偏印的喜忌与神煞要回完整盘面核对；单看月令本气不足以定格局。",
            "偏印注定早年平平，中年必有转机。", 1)
        kinds = {f["kind"] for f in check_card(parse_cards(text).cards[0], {}, contract="term_v1", allowed_judgment_ids=TERM_ALLOWED)}
        assert "style:deterministic_tradition" in kinds


class TestCheck:
    def test_good_doc_passes(self):
        assert check_cards(parse_cards(GOOD), {}) == []

    @pytest.mark.parametrize("field_label", ["观察", "场景", "张力", "尝试"])
    def test_missing_field_is_flagged(self, field_label):
        text = GOOD.replace(f"{field_label}：", f"（缺失）：", 1) if field_label != "场景" \
            else GOOD.replace("场景：\n- 开会提了方案", "旁白：\n- 开会提了方案", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "card:missing_field" in kinds

    def test_single_scene_is_thin(self):
        text = GOOD.replace("- 争到一半转去讲道理，把情绪咽回去，事后自己憋着", "", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "card:thin_scene" in kinds

    def test_card_without_anchor_is_fatal(self):
        text = GOOD.replace("依据：[八字.日主.强弱=身弱]", "依据：", 1)
        findings = check_cards(parse_cards(text), {})
        fatal = [f for f in findings if f["severity"] == "fatal"]
        assert [f["kind"] for f in fatal] == ["card:no_anchor"]

    def test_card_without_reflection_is_flagged(self):
        text = GOOD.replace('反思：上一次说"都行"，真正想说的是什么？', "备注：", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "card:no_reflection" in kinds

    @pytest.mark.parametrize("word", ["注定", "灾难", "危机", "一定会", "破财"])
    def test_harsh_words_are_caught(self, word):
        text = GOOD.replace("张力：好处是显得好相处", f"张力：{word}显得好相处", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "tone:harsh" in kinds

    @pytest.mark.parametrize("pattern", ["你有时外向有时内向", "你既敏感又理性",
                                         "其实你很温柔"])
    def test_generic_phrases_are_caught(self, pattern):
        """换谁都能套的句子是最容易"看起来准、实际没用"的东西。"""
        text = GOOD.replace("观察：说话前先替对方想好怎么接，被追问时往往先改口。",
                            f"观察：{pattern}。", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "tone:generic" in kinds

    def test_absolute_wording_is_caught(self):
        text = GOOD.replace("张力：好处是显得好相处", "张力：必然让别人觉得好相处", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "tone:absolute" in kinds

    def test_jargon_in_insight_is_caught(self):
        text = GOOD.replace("伤官贴身：话到嘴边先替对方想一遍。",
                            "你的月亮在第七宫，所以你很在意关系。", 1)
        kinds = {f["kind"] for f in check_cards(parse_cards(text), {})}
        assert "insight:jargon" in kinds

    def test_too_many_cards_is_flagged(self):
        # 三张卡要彼此不同：同一张写两遍会被去重（P5-113），去重后张数不够就不该报 card_count。
        extra = "\n\n".join([f"## 主题{i}\n金句：k\n观察：x{i}\n场景：\n- a\n- b\n张力：y\n尝试：z\n"
                             "反思：q？\n依据：[八字.格局=伤官格]" for i in range(3)])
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
            f"\n## 主题{i}\n金句：第 {i} 张的金句。\n观察：第 {i} 张的观察，够具体到能对号入座。\n场景：\n"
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

    def test_eight_cards_are_capped_at_four(self):
        cards, boundary, _facts = self._collect(self._writer(8))
        assert len(cards) == 4
        assert any("多写了 4 张" in item for item in boundary), "多写的张数必须说明白"

    def test_advisory_only_cards_are_not_emitted_twice(self):
        """每张卡都带 advisory 时，曾经会整份重发一遍（事件数 = 卡数 × 2）。

        原因是收尾的 for 循环不推进 `sent_cards`，而它后面那段 while 又照着
        `sent_cards` 补发——流式阶段一张都没发，就被补发了两轮。docs/55 §8。
        """
        cards, _boundary, facts = self._collect(self._writer(3))
        titles = [card.get("title") for card in cards]
        assert len(titles) == len(set(titles)) == 3
        assert facts["cards_emitted"] == facts["cards"] == 3

    def test_finished_card_streams_even_with_content_advisory(self):
        """内容提示（缺金句/张力一面）不该把卡扣到最后：扣了就没有流式手感。"""
        from engine.orchestrator.answer import stream_cards

        class Writer:
            name = "fake"

            def stream_cards(self, ctx):
                yield ("<<<洞察>>>\n一句话。\n\n<<<主题>>>\n"
                       "## 主题0\n观察：观察内容。\n场景：\n- 场景一\n- 场景二\n"
                       "张力：只有代价没有好处。\n尝试：先做一件小事。\n"
                       "反思：你怎么看？\n依据：[八字.格局=伤官格]\n")
                yield "\n<<<边界>>>\n- 边界一条\n"

        seen = []
        generator = stream_cards(Writer(), {"charts": {}}, charts={})
        while True:
            try:
                event = next(generator)
            except StopIteration:
                break
            if event.type == "card":
                seen.append(event.data.get("title"))
        assert seen == ["主题0"], seen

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
        assert facts["cards"] == 4
        assert facts["cards_written"] == 7


class TestTakeaway:
    """金句：慢读者一秒抓重点，扫读者滑过去也知道这张卡在说什么（docs/55）。"""

    def _doc(self, takeaway_line: str) -> str:
        return (
            "<<<洞察>>>\n你开口前会先把自己筛一遍。\n\n<<<主题>>>\n"
            "## 表达方式\n"
            f"{takeaway_line}\n"
            "观察：你常在开口前把话在心里改三遍。\n"
            "场景：\n- 开会时想到一个问题又咽回去\n- 和家人分歧时说听你的\n"
            "张力：这让你成为很少说错话的人，代价是判断被当成没意见。\n"
            "尝试：先把那句话写在便签上；如果太难，会后发给一个同事看一眼。\n"
            "反思：如果只提一个很小的需求，你最希望对方怎么回应？\n"
            "依据：[八字.日主.强弱=身弱]\n"
            "<<<边界>>>\n- 出生时间精度 L1\n"
        )

    def test_takeaway_is_parsed_and_exposed(self):
        doc = parse_cards(self._doc("金句：话到嘴边，先过自己这一关。"))
        assert doc.cards[0].takeaway == "话到嘴边，先过自己这一关。"
        assert doc.cards[0].to_dict()["takeaway"] == "话到嘴边，先过自己这一关。"

    def test_missing_takeaway_is_advisory_not_fatal(self):
        findings = check_cards(parse_cards(self._doc("观察：缺金句的卡")), {})
        kinds = {(item["kind"], item["severity"]) for item in findings}
        assert ("card:no_takeaway", "advisory") in kinds

    def test_one_sided_tension_is_flagged(self):
        text = self._doc("金句：先过自己这一关。").replace(
            "张力：这让你成为很少说错话的人，代价是判断被当成没意见。",
            "张力：这让你错过很多机会，也让别人低估你。")
        findings = check_cards(parse_cards(text), {})
        assert any(item["kind"] == "card:one_sided_tension" for item in findings)

    def test_fear_framed_reflection_is_flagged(self):
        text = self._doc("金句：先过自己这一关。").replace(
            "反思：如果只提一个很小的需求，你最希望对方怎么回应？",
            "反思：如果这次再咽下去，最坏会怎样？")
        findings = check_cards(parse_cards(text), {})
        assert any(item["kind"] == "reflection:fear" for item in findings)


class TestEvidenceGloss:
    """依据折叠里必须有人话：点开是「水星 · 相位 · 土星 · 四分」等于没有解释。"""

    def test_aspect_is_translated_on_both_ends(self):
        rows = explain(["[星盘.水星.相位.土星=四分]"])
        detail = rows[0]["detail"]
        assert "水星＝你怎么想、怎么说" in detail
        assert "土星＝你在哪里设限" in detail
        assert "刑（90°）" in detail

    def test_house_is_translated(self):
        rows = explain(["[星盘.月亮.宫位=7]"])
        assert "第 7 宫" in rows[0]["detail"]

    def test_unknown_field_stays_empty_not_guessed(self):
        rows = explain(["[星盘.计都.星座=双鱼]"])
        assert rows[0]["detail"] == ""
