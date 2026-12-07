# -*- coding: utf-8 -*-
"""P5-54：读者可见文本里不许出现内部判定语言与条目 id。

## 这条判据为什么存在

P5-53 的 6 份真模型样本里，3 份把**我们内部的话**写给了读者：

- c1 卡 4 依据行：「本盘无合适可引原文，原因：判据卡里的禄神一条 verdict 为「无对应」…
  其余条目落在桃花、六害、太极贵与紫微宫位上」
- z1 建议段：「依据：zd.shizi.temper 的 counter」
- z1 依据段：「本仓未收西方占星底本，只有通行读法、无底本可校」

这三句都不是"说得对不对"，是**读者根本不该看见这一层**：他不知道
verdict/counter 是什么，也没法拿 `zd.shizi.temper` 去核任何东西。

## 这条判据不做什么

- 不判"像不像 AI 腔"：只认契约里点名的那批字段名 / 条目 id / 实现说明，
  泛化判断会把正常书面语一起打进来。
- 不比对原文：归一化复用 `verify.strip_anchors`（与 `check_entities` / `barnum`
  同一份口径），先摘掉锚点与 `[citation:…]` 外壳，再判读者真正看到的散文。
- 不触发重写：出口 `quality:internal_language`，advisory（P5-38 血账）。
"""
from __future__ import annotations

import types

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator.answer import ADVISORY_KINDS, _is_fatal
from engine.orchestrator.cards import Card, check_card, is_trust_finding
from engine.orchestrator.segment_check import (
    INTERNAL_LANGUAGE_KIND,
    check_segment,
    internal_language_findings,
    internal_language_hits,
)
from engine.reading.prompt_builder import anchor_rules

ANCHOR = "[八字.日主.强弱=身弱]"

# 下面三句**原样抄自** `_tools/_scratch/p553/` 的真实样本（c1 / z1 / z2）。
# 不在测试里读那份目录：`_tools/_scratch` 是采样本地产物，不进 CI；
# 把原文抄进来，测试才对"当时到底写了什么"负责。
C1_BASIS = (f"{ANCHOR}，本盘无合适可引原文，原因：判据卡里的禄神一条 verdict 为「无对应」，"
            "其余条目落在桃花、六害、太极贵与紫微宫位上，没有一条对应「收入入口」这个结论。")
Z1_REASON = ("传统读法认为你愿意站出来兜面子，代价是讨论容易变成立场之争"
             "[citation:zd.shizi.work]；原典这一格：本盘无合适可引原文，"
             "原因：本仓未收西方占星底本，只有通行读法、无底本可校。")
Z1_ADVICE = ("1. [12 月 10 日前] 把手上推进中的事列 3 件，标出哪件有明确反馈"
             "（数据、评审、交付验收），优先做那件"
             "（自检：一周后你能指出哪件事在没被夸的情况下也往前走了）\n"
             "   依据：zd.shizi.temper 的 counter")


def _hits(text: str) -> list[str]:
    return [term for term, _snippet in internal_language_hits(text)]


def _card(basis: str = "") -> Card:
    return Card(
        title="收入入口不在快钱上",
        takeaway="你的钱更像攒出来的，不是抢出来的。",
        observe="你对「这波能赚多少」兴趣不大，更在意这份收入明年还在不在。",
        scenes=["有人拉你做一个来钱快但说不清明年的事，你嘴上说考虑，心里已经拒了"],
        tension="这让你避开了很多坑，代价是机会窗口打开时你会慢半拍。",
        attempt="先写下它最坏的情况你能不能承受，写不出来就先放三天。",
        reflect=["你希望三年后的收入靠一份更硬的资历，还是靠一次抓住了的机会？"],
        anchors=[ANCHOR],
        basis=basis,
        # 生产路径里 `raw` 是整张卡的原文（含「依据：」行）；这里只造依据行，
        # 因为要钉的正是"依据行也在 `_card_text` 里"。
        raw=basis,
    )


# ── 1. 命中了什么：字段名 / 条目 id / 实现说明 ───────────────────────────────


class TestWhatCounts:
    @pytest.mark.parametrize("word", ["verdict", "counter", "evidence", "knowledge", "anchors"])
    def test_every_internal_field_name_is_reported(self, word):
        assert word in _hits(f"这一条的 {word} 是「无对应」")

    @pytest.mark.parametrize("ident", ["zd.shizi.temper", "bz.taohua", "zw.tianji.guanlu",
                                       "KB.bz.taohua", "zd.shizi.work"])
    def test_every_knowledge_id_is_reported(self, ident):
        assert ident in _hits(f"依据：{ident} 的失效条件")

    @pytest.mark.parametrize("phrase,term", [("本仓未收", "本仓"),
                                            ("无底本", "底本"),
                                            ("判据卡", "判据卡"),
                                            ("知识条目", "知识条目"),
                                            ("没命中", "没命中")])
    def test_implementation_talk_is_reported(self, phrase, term):
        """命中词报的是**最小可改的那个词**（「本仓」），不是整句。"""
        assert term in _hits(f"原因：{phrase}")

    def test_the_three_real_samples_are_caught(self):
        assert "verdict" in _hits(C1_BASIS) and "判据卡" in _hits(C1_BASIS)
        assert {"本仓", "底本"} <= set(_hits(Z1_REASON))
        assert {"zd.shizi.temper", "counter"} <= set(_hits(Z1_ADVICE))

    def test_each_hit_points_at_what_it_saw(self):
        """命中时必须能指出**哪个词/哪个 id**，否则维护者不知道该改哪一处。"""
        findings = internal_language_findings(Z1_ADVICE)
        terms = {finding["term"] for finding in findings}
        assert {"zd.shizi.temper", "counter"} <= terms
        for finding in findings:
            assert finding["kind"] == INTERNAL_LANGUAGE_KIND
            assert finding["severity"] == "advisory"
            assert finding["term"] in finding["reason"]
            assert finding["term"] in finding["detail"], finding


# ── 2. 不命中什么：引用外壳、普通英文、正常中文 ──────────────────────────────


class TestWhatDoesNotCount:
    def test_a_citation_shell_is_machine_syntax_not_internal_language(self):
        """`[citation:zd.shizi.work]` 是契约要求的引用外壳；读者看到的是引用，不是 id。"""
        assert _hits("结论成立[citation:zd.shizi.work]。") == []
        assert _hits("结论成立[KB.bz.taohua]。") == []
        assert _hits("结论成立[八字.日主.强弱=身弱]。") == []

    def test_ordinary_english_is_not_flagged(self):
        """只认点名的字段名；`strength`（塔罗牌名）这类普通词不许误伤。"""
        assert _hits("这张牌是 Strength，讲的是耐心。") == []
        assert _hits("The evidence of things not seen.") == []

    def test_reader_friendly_rewrites_pass(self):
        assert _hits("依据：对方明确否定方案本身时，这条读法就不成立。") == []
        assert _hits("本盘无合适可引原文，原因：这一条只有通行说法，"
                     "找不到可逐字核对的原著出处。") == []

    def test_the_clean_samples_stay_clean(self):
        """z2 与 g1/g2 的样本没有这类话——判据不该把它们也点亮。"""
        z2 = ("你的推进力来自被看见——有观众时愿意把场面撑住"
              "[citation:zd.shizi.temper]；但任务本身自带反馈时，这条依赖就不成立。")
        assert _hits(z2) == []


# ── 3. 两条路径的接线 ────────────────────────────────────────────────────────


class TestThreePartPath:
    def test_each_segment_is_scanned(self):
        assert "verdict" in _hits(C1_BASIS)          # 结论段同样要扫
        reason = [f for f in check_segment("reason", Z1_REASON, {})
                  if f["kind"] == INTERNAL_LANGUAGE_KIND]
        advice = [f for f in check_segment("advice", Z1_ADVICE, {})
                  if f["kind"] == INTERNAL_LANGUAGE_KIND]
        assert {f["term"] for f in reason} >= {"本仓", "底本"}
        assert {f["term"] for f in advice} >= {"zd.shizi.temper", "counter"}
        assert all(f["kind"] == INTERNAL_LANGUAGE_KIND for f in reason + advice)

    def test_it_is_advisory_and_never_rewrites(self):
        """P5-38 的血账：让"改文章"去修这类句子，实测越改越糟。

        P5-55 改了出口：产线从"每段各报一条"变成"收尾 `SEG_FORM` 整份一条"，
        所以下面把 `SEG_FORM` 的 detail 一起收进来，并断言**恰好一条**——
        这是收紧，不是放宽（改前这里是 3 段 × 2 个词 = 6 条）。
        """
        assert INTERNAL_LANGUAGE_KIND in ADVISORY_KINDS
        assert _is_fatal([{"kind": INTERNAL_LANGUAGE_KIND}]) is False

        class Writer:
            def __init__(self):
                self.rewrites = 0

            def stream(self, ctx):
                yield "verdict", "12 月 3 日前把方案写完，原因：本仓未收底本。"
                yield "reason", Z1_REASON
                yield "advice", Z1_ADVICE

            def rewrite(self, seg, text, findings, ctx):
                self.rewrites += 1
                raise AssertionError("内部语言判据不该触发重写")

        from engine.orchestrator.answer import stream_answer

        writer = Writer()
        events = list(stream_answer(writer, {"charts": {}}, charts={},
                                    tier=types.SimpleNamespace(rewrites=2)))
        assert writer.rewrites == 0
        # 允许的 `corrected` 只有一种：删掉内部 id（P1-7 的 scrub）。
        # 重写接口一次都没被调用，这才是"不花钱"的真正含义。
        for event in (e for e in events if e.type == ev.CORRECTED):
            assert "citation:" not in event.data.get("text", "")
            assert "内部" in event.data.get("why", "") or "英文" in event.data.get("why", "")
        detail = [finding for e in events
                  if isinstance(e.data, dict)
                  and e.data.get("seg") in ev.SEGMENTS + (ev.SEG_FORM,)
                  for finding in (e.data.get("detail") or [])]
        doc_level = [f for f in detail if f["kind"] == INTERNAL_LANGUAGE_KIND]
        assert len(doc_level) == 1, doc_level
        assert set(doc_level[0]["terms"]) >= {"本仓", "底本",
                                              "zd.shizi.temper", "counter"}
        assert doc_level[0]["severity"] == "advisory"


class TestCardPath:
    def test_basis_line_is_scanned_not_only_prose(self):
        """c1 那句话在**依据行**里（`raw`），只扫 `_prose_text` 会漏掉它。"""
        findings = [f for f in check_card(_card(C1_BASIS), {})
                    if f["kind"] == INTERNAL_LANGUAGE_KIND]
        assert {f["term"] for f in findings} == {"判据卡", "verdict"}
        assert all(f["card"] == "收入入口不在快钱上" for f in findings)

    def test_it_lands_in_the_quality_bucket(self):
        """读者真会看见不该看的东西 → quality（点亮「· 待核」），不是 style。"""
        finding = [f for f in check_card(_card(C1_BASIS), {})
                   if f["kind"] == INTERNAL_LANGUAGE_KIND][0]
        assert is_trust_finding(finding) is True
        assert finding["severity"] == "advisory"

    def test_a_clean_card_has_no_such_finding(self):
        findings = check_card(_card(f"{ANCHOR}，本盘无合适可引原文，"
                                    "原因：这一条只有通行说法，找不到可逐字核对的原著出处。"), {})
        assert not [f for f in findings if f["kind"] == INTERNAL_LANGUAGE_KIND]


# ── 4. 契约真的在提示词里（三份写手入口都要拿到） ────────────────────────────


class TestPromptCarriesTheContract:
    def test_shared_anchor_rules_state_the_list_and_examples(self):
        rules = anchor_rules(("bazi",))
        for word in ("verdict", "counter", "evidence", "knowledge", "anchors"):
            assert word in rules, word
        for prefix in ("zd.", "bz.", "zw.", "KB."):
            assert prefix in rules, prefix
        for phrase in ("本仓未收", "无底本", "判据卡", "读者可见文本里不许出现内部语言"):
            assert phrase in rules, phrase
        # 正例/反例都要有：只写禁令的契约，模型不知道该写成什么。
        assert "✘" in rules and "✅" in rules

    def test_every_writer_entry_gets_it(self):
        from engine.orchestrator.llm_writer import _cards_prompt, _system_prompt

        for prompt in (_system_prompt(("bazi",)), _cards_prompt(("bazi",))):
            assert "读者可见文本里不许出现内部语言" in prompt
            assert "zd.shizi.temper" in prompt

    def test_card_and_three_part_prompts_name_the_advice_slot(self):
        """两处真实漏点：卡片的「依据：」行、三段式的建议「依据」行。"""
        from engine.orchestrator.llm_writer import (CARDS_PATH, PROMPT_PATH,
                                                    BASICS_PATH)
        for path in (CARDS_PATH, PROMPT_PATH, BASICS_PATH):
            text = path.read_text(encoding="utf-8")
            assert "zd.shizi.temper" in text, path.name
