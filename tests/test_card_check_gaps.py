# -*- coding: utf-8 -*-
"""卡片自检的两个缺口：体系缺席要报、正文黑话要报。

卡片路径（`orchestrator/cards.py`）与段级路径（`orchestrator/segment_check.py`）
是两条并行管线，同一条判据在两边必须给同一个答案。这里钉的两条，此前只有段级那边有：

1. `namespace_absent`：锚点引用了本会话**没排**的体系。卡片路径的 `_anchor_problems`
   遇到 `chart is None` 直接 `continue`——值可能对，但那套数据本会话压根不存在，
   用户点开「依据」核不到（docs/34 §2.3）。卡片偏偏**强制**写锚点，
   于是"引用得对不对"这一格从来没有闸门。
2. `untranslated`：正文里的术语没翻成白话。卡片路径原先只有一个自己写的词表
   （`insight:jargon`，只查洞察句），正文从来没跑过 `lexicon.scan`——卦板块的
   「用生体」「本卦」写成行话也能一路过自检，而 `lexicon` 里 `group="卦"` 的
   12 条词条正是为这件事加的（P5-17）。

严重性两边**都按"能不能复核"定，不按"严不严"定**：两条都是 advisory。
理由写在 `cards.py` 的 `_absent_namespace` / `_jargon_problems` 的 docstring 里，
这里只钉行为：`namespace_absent` 与报告路径的 `answer._is_fatal` 同判（不作废），
`untranslated` 与 `verify.fact_check` 同判（不进 `ok`）。
"""

from __future__ import annotations

import pytest

from engine.gua import record
from engine.orchestrator import cards
from engine.orchestrator.cards import Card, check_card, check_cards, parse_cards
from engine.orchestrator.segment_check import check_segment

# 一份真起卦记录（数字卦，可复现）：用来当"本会话只有卦这一张盘"的场景。
GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}


@pytest.fixture(scope="module")
def gua_chart() -> dict:
    return record.build(record.GuaRequest(**GUA)).to_dict()


def _jargon(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f.get("code") == "untranslated"]


def _absent(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f.get("code") == "namespace_absent"]


def _card(title: str = "要不要开口", *, observe: str = "", scenes: list[str] | None = None,
          tension: str = "", attempt: str = "", reflect: list[str] | None = None,
          anchor: str | None = None) -> Card:
    """一张"其余字段都干净"的卡：断言只看被测的那一条，别被别的 finding 带偏。"""
    return Card(
        title=title,
        observe=observe or "你先写了三行，又全删了。",
        scenes=list(scenes or ["收到那条消息，你先写了三行又全删了",
                               "你跟自己说再等等看，其实是在等一个不用负责的理由"]),
        tension=tension or "这样能让你少犯错，但也把主动权交到对方手里。",
        attempt=attempt or "今晚把想说的话写成一条草稿，不发送。",
        reflect=list(reflect if reflect is not None else ["你在等的是时机，还是等别人先动？"]),
        anchors=[anchor] if anchor else [],
    )


class TestAbsentNamespace:
    """缺口一：卦会话里写 `[八字.日主=甲]`——值可能对，但它引用的盘不存在。"""

    def test_absent_namespace_is_reported_on_the_card(self, gua_chart):
        """改动前：`_anchor_problems` 里 `chart is None → continue`，这条引用一个 finding
        都不产生，卡片照样"有锚点、合格"。"""
        findings = check_card(_card(anchor="[八字.日主=甲]"), {"gua": gua_chart})
        absent = _absent(findings)
        assert len(absent) == 1, f"体系缺席没有被报出来：{[f['kind'] for f in findings]}"
        assert absent[0]["kind"] == "anchor"
        assert absent[0]["anchor"] == "[八字.日主=甲]"
        assert absent[0]["card"] == "要不要开口"
        assert absent[0]["severity"] == "advisory"
        # 形状与段级校验一致：不是自己发明的一个 kind，而是 `kind="anchor"` + `code`。
        assert "本会话没有" in absent[0]["reason"]

    def test_the_same_anchor_gets_the_same_verdict_on_both_paths(self, gua_chart):
        """两条路径对同一条锚点必须给同一个 code、同一句理由。

        改动前：段级路径报 `namespace_absent`，卡片路径什么都不报——同一个锚点
        "一段里算问题、一张卡里不算问题"，这正是两套管线各写一份判据的典型症状。
        `detail` 也要一字不差：两边共用 `verify.namespace_hint`，漂移了就是有人又抄了一份。
        """
        anchor = "[八字.日主=甲]"
        charts = {"gua": gua_chart}
        segment = [f for f in check_segment("verdict", f"这事要看你日主{anchor}", charts)
                   if f["kind"] == "anchor"]
        card = [f for f in check_card(_card(anchor=anchor), charts) if f["kind"] == "anchor"]

        assert [f["code"] for f in segment] == [f["code"] for f in card] == ["namespace_absent"]
        assert segment[0]["reason"] == card[0]["reason"]
        assert segment[0]["detail"] == card[0]["detail"]
        # 改写建议跟着走：缺的是哪套数据、本会话能改用哪个体系，都要说到
        assert "八字" in card[0]["detail"] and "卦" in card[0]["detail"]

    def test_present_namespace_is_still_value_checked(self, gua_chart):
        """在场的盘照旧核值（值错 = fatal），缺席的那条单独报（advisory），两件事不互相顶替。

        改动前：前半段本来就通过（bad6525 已修），后半段是空的。这条一起钉住，
        免得有人为了报缺席，顺手把在场的值核对也弄成了"能过就行"。
        """
        real = gua_chart["anchors"]["本卦"]
        findings = check_card(
            _card(anchor=f"[卦.本卦={real}]"), {"gua": gua_chart})
        assert [f for f in findings if f["kind"] == "anchor"] == []

        wrong = check_card(_card(anchor="[卦.本卦=火水未济]"), {"gua": gua_chart})
        value_errors = [f for f in wrong if f.get("code") == "value_mismatch"]
        assert value_errors and value_errors[0]["severity"] == "fatal"
        assert _absent(wrong) == []          # 在场的体系不该被算成缺席

    def test_no_charts_is_not_read_as_an_absent_namespace(self, gua_chart):
        """没给盘面上下文时不许判"体系不存在"。

        `charts={}` 表示调用方没给盘（无盘自检 / 离线脚本），判据"本会话排了哪几张盘"
        在这种调用里没有定义：逐条报出来等于把 100% 的锚点判成编造。
        改动前：这条本来就"安静"（压根不报），所以它单独跑不算覆盖证据——
        它和下面那句一起构成一条断言：**报的前提是确实有盘可比**。
        """
        card = _card(anchor="[八字.日主=甲]")
        assert _absent(check_card(card, {})) == []
        assert _absent(check_card(card, {"gua": gua_chart})), "有盘时就必须报"

    def test_document_level_check_reports_it_too(self, gua_chart):
        """整份文档走 `check_cards` 也一样（流式收尾用的是这条路）。

        改动前：`check_cards` 只是把 `check_card` 的结果摊平，空缺的那条自然也没有。
        """
        text = ("<<<洞察>>>\n这事不是不能动，是你在等一个不会让你难堪的开场。\n\n"
                "<<<主题>>>\n"
                "## 要不要开口\n"
                "金句：先开口的人先赢一半。\n"
                "观察：你先写了三行，又全删了。\n"
                "场景：\n- 收到那条消息，你先写了三行又全删了\n- 你跟自己说再等等看\n"
                "张力：这样能让你少犯错，但也把主动权交到对方手里。\n"
                "尝试：今晚把想说的话写成一条草稿，不发送。\n"
                "反思：你在等的是时机，还是等别人先动？\n"
                "依据：[八字.日主=甲]\n"
                "<<<边界>>>\n- 这一卦只回答你问的这件事。\n")
        findings = check_cards(parse_cards(text), {"gua": gua_chart})
        absent = _absent(findings)
        assert [f["card"] for f in absent] == ["要不要开口"]


class TestCardBodyJargon:
    """缺口二：卡片正文从来没跑过 `lexicon.scan`。"""

    def test_gua_jargon_in_the_body_is_flagged(self, gua_chart):
        """改动前：正文只有 `tone:*` / `card:*` 那几条字面检查，术语表压根没被调用，
        于是「用生体」这种行话可以一路进报告。"""
        findings = check_card(
            _card(observe="这件事的卦象是用生体，你来我往都有余地。"),
            {"gua": gua_chart})
        jargon = _jargon(findings)
        assert [f["term"] for f in jargon] == ["用生体"]
        assert jargon[0]["kind"] == "card:jargon"
        assert jargon[0]["severity"] == "advisory"     # 风格级，不进 blocked
        assert jargon[0]["card"] == "要不要开口"
        # 白话答案要跟着 finding 走，界面上能直接照着改
        assert "事来帮你" in jargon[0]["reason"]

    def test_plain_language_right_after_the_term_is_accepted(self, gua_chart):
        """术语后面紧跟一句白话就不该报——否则"看得懂的句子"也会被挑，噪音就是这么来的。

        改动前：`bare`（去掉白话的那半句）在旧代码上一条都不报，第一条断言直接失败；
        所以这条既覆盖了"没白话要报"，也钉住了"有白话不许报"的上限。
        """
        charts = {"gua": gua_chart}
        bare = _card(observe="这件事的卦象是用生体，你来我往都有余地。")
        translated = _card(observe="这件事的卦象是用生体（事来帮你，容易有进展）。")

        assert [f["term"] for f in _jargon(check_card(bare, charts))] == ["用生体"]
        assert _jargon(check_card(translated, charts)) == []

    def test_the_same_term_is_reported_once_per_card(self, gua_chart):
        """同一张卡同一条 finding 只报一次：卡是一段话，`scan` 已按术语去重，
        这里再钉住"一张卡只扫一遍"（扫两次会变成两条一样的 finding）。

        改动前：没有这条检查，findings 是 0，`len == 1` 直接失败。
        """
        card = _card(
            observe="卦象是用生体，你来我往都有余地。",
            scenes=["用生体这件事，你出力在前",
                    "你还在用生体里打转"],
            tension="用生体让你省力，但也让你等着别人动手。")
        terms = [f["term"] for f in _jargon(check_card(card, {"gua": gua_chart}))]
        assert terms.count("用生体") == 1
        assert len(terms) == len(set(terms)), f"同一张卡里有重复 finding：{terms}"

    def test_anchor_text_is_not_read_as_prose(self, gua_chart):
        """锚点是机器语法，不算正文：`[卦.本卦=…]` 里的「本卦」不该被算成没翻译。

        `verify.fact_check` 扫之前也先 `ANCHOR_RE.sub("")`（verify.py:1406-1412），
        同一条处理。改动前：正文那条是空的（没有检查），所以只有"正文里出现才报"
        那半边会失败。
        """
        charts = {"gua": gua_chart}
        real = gua_chart["anchors"]["本卦"]
        clean = _card(anchor=f"[卦.本卦={real}]")
        assert [f["term"] for f in _jargon(check_card(clean, charts))] == []

        # 同样的词进了正文，就该报（正文里没给白话）
        prose = _card(observe="这个本卦说的是你还在等对方先动。", anchor=f"[卦.本卦={real}]")
        assert [f["term"] for f in _jargon(check_card(prose, charts))] == ["本卦"]

    def test_single_char_wuxing_is_not_jargon(self, gua_chart):
        """单字五行（木火土金水）不报：「救火」「金属」「土气」在中文里到处都是，
        按字匹配等于每一条生活场景都判成黑话（lexicon `_DIGNITY` / `_GUA` 的收词口径）。

        改动前：整条是 0 finding，`terms == ["用生体"]` 直接失败——所以它同时覆盖了
        "真术语要报"和"单字不报"两头。
        """
        card = _card(observe="你总在救火，事后自己憋着；卦象又是用生体，气都泄在外面。")
        terms = [f["term"] for f in _jargon(check_card(card, {"gua": gua_chart}))]
        assert terms == ["用生体"], terms
        assert "火" not in terms

    def test_scan_scope_follows_the_chart_in_session(self):
        """`kind` 决定哪些词条生效，口径取自 charts 的模块名（`verify.KIND_BY_PREFIX`
        的值域，也就是 `lexicon._KIND_ALIAS` 认的那套），不是自己编的字符串。

        `火星` 是那条"同名不同体系"的样板：占星里它是日常词（`_SYSTEM_BOUND_TERMS`
        把它绑在 ziwei 上），紫微里它是辅星、属黑话。

        改动前：两条都是空列表，`"火星" in ziwei_terms` 失败。
        """
        card = _card(observe="火星一直很硬，你也一直很硬。")   # 无锚点，只看术语
        astro_terms = [f["term"] for f in _jargon(check_card(card, {"astro": {}}))]
        ziwei_terms = [f["term"] for f in _jargon(check_card(card, {"ziwei": {}}))]
        assert "火星" not in astro_terms, f"占星里「火星」是日常词，不该报：{astro_terms}"
        assert "火星" in ziwei_terms, "紫微里「火星」是辅星，必须报"


class TestSeverityContract:
    """两条新判据的严重性：不是"越严越好"，是"能不能复核"。"""

    def test_neither_new_finding_blocks_the_card(self, gua_chart):
        """两条都进 `quality`，不进 `blocked`（待核）。

        `namespace_absent` 与 `answer._is_fatal` 同判（那套判据明确把它和
        `path_not_found` 放一档：值往往是对的，只是引错了数据源）；
        `untranslated` 与 `verify.fact_check` 同判（只记在 `jargon`，不影响 `ok`）。
        改动前：两条 finding 都不存在，这条断言取不到东西而失败。
        """
        card = _card(observe="卦象是用生体，气都泄在外面。", anchor="[八字.日主=甲]")
        findings = check_card(card, {"gua": gua_chart})
        new_codes = {f["code"] for f in findings if f.get("code") in
                     ("namespace_absent", "untranslated")}
        assert new_codes == {"namespace_absent", "untranslated"}
        assert [f for f in findings if f["severity"] == "fatal"] == []

    def test_existing_weak_insight_check_is_untouched(self):
        """洞察句的 `insight:jargon` 保持原样（advisory、只查洞察句）。

        它是另一条线上的检查，本轮没动它——列在这里是防止有人把两处合并成一处，
        顺手把"卡片路径的正文"又弄丢。
        """
        text = ("<<<洞察>>>\n你的月亮在第七宫，所以你很在意关系。\n\n"
                "<<<主题>>>\n## 主题\n金句：k\n观察：x\n场景：\n- a\n- b\n"
                "张力：y\n尝试：z\n反思：q？\n依据：[八字.日主.强弱=身弱]\n"
                "<<<边界>>>\n- 边界一条\n")
        findings = check_cards(parse_cards(text), {})
        insight = [f for f in findings if f["kind"] == "insight:jargon"]
        assert insight and insight[0]["severity"] == "advisory"
        assert cards.JARGON_WORDS and "月亮" in cards.JARGON_WORDS
