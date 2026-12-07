# -*- coding: utf-8 -*-
"""P5-34 原典判据层：判据卡怎么裁、卡片怎么挂、编造 id 怎么判。

## 这一批要解决的问题（Fact）

引擎早就算出了 `knowledge`（八字 10 条，含原典原文、出处、反方、适用条件、同向性），
但 `llm_writer.BAZI_KEYS` 把它整段挡在写手外面，`prompts/` 里「原典」出现 0 次。
写手只拿到"偏财格/身弱/喜金水"这类结论碎片，写"事"只能靠一般社会经验——
这就是套话与通用标题的根因。

所以测试要钉三件事：
1. **材料够不够**：裁出来的判据卡必须带原文（`quote`，逐字来自 `sources[].quote`）
   与我们的读法（`reading`）**分开**的两个字段；两样都空的条目不许放行。
2. **不能编**：卡片写了一个不存在的判据 id 必须报出来；
3. **不误报**：会话里根本没有判据时（占星 0 条、调用方没传盘），不许说"你没挂判据"。

## 两档形状（后续修正，用户定案）

`quote` 曾经装的是 `evidence["text"]`——**我们的读法**被当成"原典原文"发给写手、
也画在读者面前。真实原文在 `evidence["sources"][i]["quote"]`。修法不是一刀切，
而是两档：写手侧（`cards_from`）两档都发（星座 36 条没有底本，那是它唯一的材料）；
读者侧（`resolve`）只发能逐字核对的那一档。本文件同时钉住这两条路。
"""
from __future__ import annotations

from pathlib import Path

from engine.orchestrator.cards import Card, check_card, parse_cards
from engine.orchestrator.llm_writer import build_payload
from engine.reading import judgment_cards as jc

KNOWLEDGE = [
    # ① 有底本：`sources[].quote` 是原话，`text` 是我们的读法。
    {"id": "bz.tiande", "claim": "天德在盘：遇到麻烦时容易出现化解口。",
     "strength": "旁证", "topic": "关系",
     "evidence": {"text": "天德贵人主回凶作善，遇难有解", "book": "三命通會（维基文库电子本）",
                  "paragraph": "卷三·论天月德", "verified": False,
                  "sources": [{"book": "三命通會", "paragraph": "卷三·论天月德",
                               "quote": "天德：十二位宫，回凶作善"}]},
     "counter": "德星不抵结构性的冲克。", "when": [["神煞", "天德贵人"]],
     "origin": {"verdict": "支持", "grade": "原典直引"}},
    {"id": "bz.zhengyin.yuegan", "claim": "学习与吸收是主要路径。",
     "evidence": {"text": "正印在月干主受荫与吸纳，重学理",
                  "book": "三命通會", "paragraph": "卷六·论印绶",
                  "sources": [{"book": "三命通會", "paragraph": "卷六·论印绶",
                               "quote": "印绶者，乃五行生我之名"}]},
     "counter": "印重而食伤弱时只进不出。", "when": [["十神干", "month", "正印"]],
     "origin": {"verdict": "弱支持", "grade": "原典部分支持"}},
    # ③ 两样都空：连"我们在说什么"都给不出，不放行。
    {"id": "bz.noquote", "claim": "既没有原文也没有读法的条目不该出现在判据卡里。",
     "evidence": {"text": "", "book": "三命通會"}, "origin": {"verdict": "支持"}},
]

# ② 只有通行说法、没有底本（星座 36 条与八字/紫微里的「通行读法」都是这一档）。
NO_SOURCE = {"id": "bz.tongxing", "claim": "通行说法：印重的人先守住已有的那摊。",
             "evidence": {"text": "印重的人先守住已有的那摊，再谈开拓",
                          "book": "子平通行读法"}}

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

    def test_item_without_quote_or_reading_is_dropped(self):
        assert jc.card_of(KNOWLEDGE[2]) is None, "两样都空的条目连读法都没有"

    def test_when_is_humanized(self):
        card = jc.card_of(KNOWLEDGE[1])
        assert card["when"] == "十神干·月柱·正印", card["when"]
        assert "month" not in card["when"]

    def test_verdict_and_grade_are_kept(self):
        card = jc.card_of(KNOWLEDGE[0])
        assert card["verdict"] == "支持" and card["grade"] == "原典直引"


class TestQuoteAndReadingAreTwoThings:
    """`quote` 是原话，`reading` 是我们的读法——旧实现把后者塞进了前者。"""

    def test_the_quote_is_the_source_quote_and_the_reading_is_our_text(self):
        evidence = KNOWLEDGE[0]["evidence"]
        card = jc.card_of(KNOWLEDGE[0])
        assert card["quote"] == evidence["sources"][0]["quote"], "引文逐字取自底本快照"
        assert card["reading"] == evidence["text"], "读法是 `evidence.text`"
        assert card["quote"] != card["reading"], "两者不许是同一句（旧实现混成了一个字段）"
        assert card["verbatim"] is True

    def test_the_first_non_empty_source_quote_wins(self):
        """主源没带引文（`attributed_common` / 未校勘）时取次源的原文，不返回空。"""
        item = {"id": "bz.two.sources", "claim": "主源没带引文，次源有原文",
                "evidence": {"text": "我们的读法",
                             "sources": [{"quote": "   "},
                                         {"quote": "甲書云：此說通行。"},
                                         {"quote": "再往后的另一句"}]}}
        assert jc.card_of(item)["quote"] == "甲書云：此說通行。"

    def test_an_item_with_no_original_still_reaches_the_writer(self):
        """通行说法这一档：写手侧要在（那是唯一材料），读者侧不在（那不是原文）。"""
        charts = {"bazi": {"knowledge": [NO_SOURCE]}}
        cards = jc.cards_from(charts)
        assert [card["id"] for card in cards] == ["bz.tongxing"]
        card = cards[0]
        assert card["quote"] == "" and card["verbatim"] is False
        assert card["reading"] == NO_SOURCE["evidence"]["text"]
        # 索引里要有：`judgment:unknown_id` 判的是"本会话有没有给过这条"，
        # 通行说法也给过，判成编造出处就是误报。
        assert "bz.tongxing" in jc.index_of(charts)
        assert jc.resolve(["bz.tongxing"], charts) == []

    def test_a_real_zodiac_chart_reaches_the_writer_but_not_the_reader(self):
        """真星座盘（36 条全部 `quote` 恒空）：3 条进写手材料，0 条进「原典判据」。"""
        from engine.zodiac.knowledge import facts

        charts = {"zodiac": facts("白羊", 4, 1)}
        cards = jc.cards_from(charts)
        assert len(cards) == 3, [card["id"] for card in cards]
        assert all(card["verbatim"] is False and card["quote"] == "" for card in cards)
        assert all(card["reading"] for card in cards), "通行说法是星座唯一的材料，不能空"
        assert len(jc.index_of(charts)) == 3
        assert jc.resolve(list(jc.index_of(charts)), charts) == []


class TestSelection:
    def test_cards_from_skips_items_without_any_text(self):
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

    def test_a_five_letter_namespace_is_parsed_whole(self):
        """`astro` 是 5 个字母的前缀：P5-81 之前正则写死 `[a-z]{2,4}`，
        真样本里 `判据：astro.venus.saturn.square` 被读成 `stro.venus.saturn.square`，
        解析出来的 id 一条都对不上，卡片上出现一条空白的 unknown 判据。"""
        text = ("<<<主题>>>\n## 甲\n观察：x\n场景：\n- a\n依据：[占星.行星.火星.宫位=7]\n"
                "判据：astro.mars.house7、astro.venus.saturn.square\n<<<边界>>>\n- 一条\n")
        assert parse_cards(text).cards[0].judgments == [
            "astro.mars.house7", "astro.venus.saturn.square"]

    def test_the_plate_line_is_parsed(self):
        """`盘面：` 是"这张卡像命理"的那一口气：术语 + 白话 + 所以（P5-96）。"""
        text = ("<<<主题>>>\n## 甲\n金句：短句\n观察：x\n"
                "盘面：月干庚金正官合日主（规则感来自外部框架）→ 规则越清楚你越稳\n"
                "场景：\n- a\n依据：[八字.日主=乙]\n<<<边界>>>\n- 一条\n")
        card = parse_cards(text).cards[0]
        assert card.basis_line.startswith("月干庚金正官合日主")
        assert card.to_dict()["basis_line"] == card.basis_line

    def test_the_script_line_is_parsed(self):
        """`体系：` 是分栏的依据（P5-102）：生辰测算要分「八字 / 紫微」两部分输出。"""
        text = ("<<<主题>>>\n## 甲\n体系：八字\n金句：短句\n观察：x\n"
                "依据：[八字.日主=乙]\n<<<边界>>>\n- 一条\n")
        card = parse_cards(text).cards[0]
        assert card.script == "八字"
        assert card.to_dict()["script"] == "八字"

    def test_title_with_second_person_is_flagged(self):
        """标题也是读者可见的正文（P5-108：标题不许有「你」）；旧字段表漏了它。"""
        card = _card(title="关系里你先算靠不靠得住",
                     observe="开口前先把句子改三遍。",
                     scenes=["开会时想到问题又咽回去", "分歧时先说明天再谈"],
                     tension="很少说错话，代价是判断被当成没意见。",
                     attempt="先把那句话写在便签上。",
                     reflect=["希望怎样被回应？"])
        findings = [f for f in check_card(card, CHARTS)
                    if f["kind"] == "style:subject_you"]
        assert findings and "标题" in findings[0]["reason"], findings

    def test_soft_frame_in_takeaway_is_flagged(self):
        """「你不是…是…」这类软句式换个人也成立（用户实测点名"软绵绵"）。"""
        card = _card(takeaway="你不是不想靠近，是要先弄清关系算什么")
        kinds = {f["kind"] for f in check_card(card, CHARTS)}
        assert "style:soft_frame" in kinds

    def test_hard_takeaway_passes(self):
        card = _card(takeaway="七杀贴身：压力一撤，人就空转")
        kinds = {f["kind"] for f in check_card(card, CHARTS)}
        assert "style:soft_frame" not in kinds

    def test_inner_monologue_scenes_are_flagged(self):
        card = _card(scenes=["对方改约，你心里想着是不是自己没做好",
                             "朋友问进展，你嘴上说顺其自然，心里记了一笔"])
        kinds = {f["kind"] for f in check_card(card, CHARTS)}
        assert "style:inner_monologue" in kinds

    def test_ascii_quotes_in_scenes_are_flagged(self):
        """实测对白全是 ASCII `"`（docs/78 H4）：只认「」时 38 处引号 0 命中。"""
        card = _card(scenes=['对方问"你到底怎么想"，答的是"都行"',
                             "话到嘴边又咽回去"])
        kinds = {f["kind"] for f in check_card(card, CHARTS)}
        assert "style:invented_dialogue" in kinds

    def test_curly_quotes_in_scenes_are_flagged(self):
        """弯引号 `“”` 与「」、ASCII `"` 同一待遇——判据不能取决于排版。"""
        card = _card(scenes=["对方问“你到底怎么想”，答的是“都行”",
                             "话到嘴边又咽回去"])
        kinds = {f["kind"] for f in check_card(card, CHARTS)}
        assert "style:invented_dialogue" in kinds

    def test_inner_monologue_is_counted_by_occurrence(self):
        """同一个场景里两处内心词算两处——旧版按场景条数只算 1，永远到不了阈值。"""
        card = _card(observe="被追问时先替对方想好怎么接。",
                     scenes=["被追问时嘴上说都行，心里又记了一笔",
                             "会后自己坐着不说话"])
        findings = [f for f in check_card(card, CHARTS)
                    if f["kind"] == "style:inner_monologue"]
        assert findings and "2 处" in findings[0]["reason"], findings

    def test_inner_monologue_in_tension_and_attempt_is_flagged(self):
        """张力与尝试也扫（旧版只扫观察 + 场景）。"""
        card = _card(observe="被追问时先替对方想好怎么接。",
                     scenes=["会后又把对话过了一遍", "第二天照常上班"],
                     tension="好处是很少说错话；代价是心里那本账越记越厚。",
                     attempt="先在心里排一遍要说的话，再开口。")
        kinds = {f["kind"] for f in check_card(card, CHARTS)}
        assert "style:inner_monologue" in kinds

    def test_known_id_passes(self):
        kinds = {f["kind"] for f in check_card(_card(judgments=["bz.tiande"]), CHARTS)}
        assert "judgment:unknown_id" not in kinds
        assert "judgment:none" not in kinds

    def test_explicit_abstention_is_not_a_gap(self):
        """`判据：无（原因）` 是交代，不是漏写：P5-87 起每张卡都必须写这一行。

        为什么这条重要：实测一份 4 张卡的样本 **4/4 都没写判据行**——模型把
        "挑不出就不写"理解成"整行可以省掉"。所以提示词改成"必须写，写无+理由"，
        解析器把「无」记成 `judgment_note`（与 `judgment:none` 分开计量）。
        """
        text = ("<<<主题>>>\n## 甲\n金句：短句\n观察：x\n场景：\n- a\n- b\n"
                "张力：y\n尝试：z\n反思：q？\n依据：[八字.日主=乙]\n"
                "判据：无（这一条讲节奏，条目都在讲宫位结构）\n<<<边界>>>\n- 一条\n")
        doc = parse_cards(text)
        card = doc.cards[0]
        assert card.judgments == []
        assert "这一条讲节奏" in card.judgment_note
        assert card.to_dict()["judgment_note"] == card.judgment_note
        assert [f for f in check_card(card, CHARTS)
                if f["kind"].startswith("judgment:")] == []

    def test_missing_line_is_still_reported(self):
        """整行省掉与写「无」必须分开：前者是缺口，后者是交代。"""
        text = ("<<<主题>>>\n## 甲\n金句：短句\n观察：x\n场景：\n- a\n- b\n"
                "张力：y\n尝试：z\n反思：q？\n依据：[八字.日主=乙]\n<<<边界>>>\n- 一条\n")
        card = parse_cards(text).cards[0]
        assert card.judgments == [] and card.judgment_note == ""
        assert "judgment:none" in {f["kind"] for f in check_card(card, CHARTS)}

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


class TestQuoteLanguage:
    """`lang` 标的是**引文**的语言，不是板块名：星盘底本是英文（Tetrabiblos）。

    为什么要有它：§10 第 1 错是"英文原文进中文正文"。版面按中文读法展示，
    英文原文留在数据里供核对——前端只认这个字段，不靠"看起来有没有汉字"猜。
    """

    def test_astro_quotes_are_marked_english(self):
        from engine.knowledge import rules_for

        rule = next(r for r in rules_for("astro") if r.id == "astro.mars.house7")
        card = jc.card_of(rule.to_dict())
        assert card is not None and card["lang"] == "en", card
        assert card["quote"] and card["reading"], card

    def test_chinese_sources_are_marked_zh(self):
        from engine.knowledge import rules_for

        rule = next(r for r in rules_for("bazi") if r.id == "bz.tiande")
        card = jc.card_of(rule.to_dict())
        assert card is not None and card["lang"] == "zh", card

    def test_resolve_carries_the_language(self):
        from engine.knowledge import rules_for

        rule = next(r for r in rules_for("astro") if r.id == "astro.mars.house7")
        charts = {"astro": {"knowledge": [rule.to_dict()]}}
        rows = jc.resolve(["astro.mars.house7"], charts)
        assert rows and rows[0]["lang"] == "en", rows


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
