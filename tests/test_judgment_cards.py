# -*- coding: utf-8 -*-
"""P5-34 原典判据层：判据卡怎么裁、卡片怎么挂、编造 id 怎么判。

## 这一批要解决的问题（Fact）

引擎早就算出了 `knowledge`（八字 10 条，含原典原文、出处、反方、适用条件、同向性），
但 `llm_writer.BAZI_KEYS` 把它整段挡在写手外面，`prompts/` 里「原典」出现 0 次。
写手只拿到"偏财格/身弱/喜金水"这类结论碎片，写"事"只能靠一般社会经验——
这就是套话与通用标题的根因。

所以测试要钉三件事：
1. **材料够不够**：裁出来的判据卡必须带原文与出处（没有原文的不许放行）；
2. **不能编**：卡片写了一个不存在的判据 id 必须报出来；
3. **不误报**：会话里根本没有判据时（占星 0 条、调用方没传盘），不许说"你没挂判据"。
"""
from __future__ import annotations

from pathlib import Path

from engine.orchestrator.cards import Card, check_card, parse_cards
from engine.orchestrator.llm_writer import build_payload
from engine.reading import judgment_cards as jc

KNOWLEDGE = [
    {"id": "bz.tiande", "claim": "天德在盘：遇到麻烦时容易出现化解口。",
     "strength": "旁证", "topic": "关系",
     "evidence": {"text": "天德：十二位宫，回凶作善", "book": "三命通會（维基文库电子本）",
                  "paragraph": "卷三·论天月德", "verified": False},
     "counter": "德星不抵结构性的冲克。", "when": [["神煞", "天德贵人"]],
     "origin": {"verdict": "支持", "grade": "原典直引"}},
    {"id": "bz.zhengyin.yuegan", "claim": "学习与吸收是主要路径。",
     "evidence": {"text": "正印在月干主受荫与吸纳", "book": "三命通會", "paragraph": "卷六·论印绶"},
     "counter": "印重而食伤弱时只进不出。", "when": [["十神干", "month", "正印"]],
     "origin": {"verdict": "弱支持", "grade": "原典部分支持"}},
    {"id": "bz.noquote", "claim": "没有原文的条目不该出现在判据卡里。",
     "evidence": {"text": "", "book": "三命通會"}, "origin": {"verdict": "支持"}},
]

CHARTS = {"bazi": {"knowledge": KNOWLEDGE}}


def _card(**overrides) -> Card:
    base = dict(title="表达方式", takeaway="话到嘴边先改三遍",
                observe="你开口前会把句子在心里改三遍。",
                scenes=["开会时想到一个问题又咽回去", "和家人分歧时说听你的"],
                tension="这让你很少说错话，代价是判断被当成没意见。",
                attempt="先把那句话写在便签上，不发送。",
                reflect=["如果只提一个很小的需求，你希望对方怎么回应？"],
                anchors=["[八字.日主=乙]"])
    base.update(overrides)
    return Card(**base)


class TestCardOf:
    def test_card_keeps_the_quote_verbatim(self):
        card = jc.card_of(KNOWLEDGE[0])
        assert card["quote"] == "天德：十二位宫，回凶作善", "引文一字不改"

    def test_source_joins_book_and_paragraph(self):
        card = jc.card_of(KNOWLEDGE[0])
        assert card["source"] == "三命通會（维基文库电子本）·卷三·论天月德"

    def test_item_without_quote_is_dropped(self):
        assert jc.card_of(KNOWLEDGE[2]) is None, "没有原文就不是可核的依据"

    def test_when_is_humanized(self):
        card = jc.card_of(KNOWLEDGE[1])
        assert card["when"] == "十神干·月柱·正印", card["when"]
        assert "month" not in card["when"]

    def test_verdict_and_grade_are_kept(self):
        card = jc.card_of(KNOWLEDGE[0])
        assert card["verdict"] == "支持" and card["grade"] == "原典直引"


class TestSelection:
    def test_cards_from_skips_items_without_quotes(self):
        cards = jc.cards_from(CHARTS)
        assert [card["id"] for card in cards] == ["bz.tiande", "bz.zhengyin.yuegan"]

    def test_limit_is_per_system(self):
        charts = {"bazi": {"knowledge": KNOWLEDGE}, "ziwei": {"knowledge": KNOWLEDGE}}
        assert len(jc.cards_from(charts, limit=1)) == 2

    def test_index_is_not_capped(self):
        assert len(jc.index_of(CHARTS)) == 2

    def test_resolve_marks_unknown_ids(self):
        got = jc.resolve(["bz.tiande", "bz.fake"], CHARTS)
        assert got[0]["source"] and got[0]["verdict"] == "支持"
        assert got[1]["verdict"] == "unknown" and got[1]["quote"] == ""

    def test_empty_charts_are_safe(self):
        assert jc.cards_from(None) == [] and jc.index_of({}) == {}


class TestParseAndCheck:
    def test_judgment_line_is_parsed(self):
        text = ("<<<洞察>>>\n一句话。\n\n<<<主题>>>\n## 甲\n金句：短句\n观察：x\n场景：\n- a\n- b\n"
                "张力：y\n尝试：z\n反思：q？\n依据：[八字.日主=乙]\n"
                "判据：bz.tiande、bz.zhengyin.yuegan\n<<<边界>>>\n- 一条\n")
        doc = parse_cards(text)
        assert doc.cards[0].judgments == ["bz.tiande", "bz.zhengyin.yuegan"]

    def test_chinese_words_are_not_mistaken_for_ids(self):
        text = ("<<<主题>>>\n## 甲\n观察：x\n场景：\n- a\n依据：[八字.日主=乙]\n"
                "判据：三命通會、紫微斗数\n<<<边界>>>\n- 一条\n")
        assert parse_cards(text).cards[0].judgments == []

    def test_known_id_passes(self):
        kinds = {f["kind"] for f in check_card(_card(judgments=["bz.tiande"]), CHARTS)}
        assert "judgment:unknown_id" not in kinds
        assert "judgment:none" not in kinds

    def test_invented_id_is_reported(self):
        findings = [f for f in check_card(_card(judgments=["bz.fake"]), CHARTS)
                    if f["kind"] == "judgment:unknown_id"]
        assert findings and "bz.fake" in findings[0]["reason"]

    def test_missing_judgment_is_reported_when_we_offered_some(self):
        kinds = {f["kind"] for f in check_card(_card(), CHARTS)}
        assert "judgment:none" in kinds

    def test_missing_judgment_is_silent_when_we_offered_none(self):
        """占星盘 0 条判据、或调用方没传盘：要求「判据：」等于逐条误报。"""
        assert [f for f in check_card(_card(), {"astro": {}})
                if f["kind"].startswith("judgment:")] == []
        assert [f for f in check_card(_card(), {})
                if f["kind"].startswith("judgment:")] == []

    def test_judgment_findings_are_advisory_not_fatal(self):
        findings = [f for f in check_card(_card(judgments=["bz.fake"]), CHARTS)
                    if f["kind"].startswith("judgment:")]
        assert findings and all(f["severity"] == "advisory" for f in findings)


class TestPayloadAndPrompt:
    def test_payload_carries_judgment_cards(self):
        payload = build_payload({"charts": CHARTS, "kind": "bazi"})
        assert [card["id"] for card in payload["judgment_cards"]] == ["bz.tiande",
                                                                     "bz.zhengyin.yuegan"]

    def test_payload_has_no_key_without_judgments(self):
        payload = build_payload({"charts": {"astro": {}}, "kind": "astro"})
        assert "judgment_cards" not in payload

    def test_prompt_states_the_three_rules(self):
        text = (Path(__file__).resolve().parents[1]
                / "engine" / "orchestrator" / "prompts" / "theme_cards.md").read_text(encoding="utf-8")
        assert "判据：" in text, "提示词必须教模型写判据行"
        assert "整句照抄" in text, "引文纪律必须在提示词里"
        assert "反向" in text and "无对应" in text, "反向/无对应必须显式处理"
