# -*- coding: utf-8 -*-
"""`quote:not_verbatim`：材料给了、原话没引，这一格要能看出来。

## 为什么必须钉住

两批实测是同一个形状：**材料送达了，模型仍然改写**。

- P5-34 A/B（3 盘 × 2 组真模型，`_tools/_scratch/ab_judgment.json`）：带判据材料的
  一组 `判据：` 行 100% 会写（3.67/3.67 张卡、5.0 个 id），`quotes_verbatim` 两侧
  都是 **0.0**——判据写得很齐，原话一句没抄。
- P5-36（1 份真跑）：`GUA_KEYS` 补上 `texts` 之后 payload 确实带上了卦辞爻辞
  （`_tools/_scratch/na3_payload.py` 输出 `gua_texts_sent_to_writer=true`），而
  否卦样本里「否之匪人，不利君子贞，大往小来。」与「上九，倾否，先否后喜。」
  一次都没出现，只出现了「爻辞」这个词。

判据本身不难，难的是"什么时候**不**报"：没给过原文却要求引用、卡没挂这个体系的
锚点却去查它，都会变成逐条误报（`judgment:none` 第一版踩的就是第一个坑）。
所以下面六组测试里有一半是"必须不报"。
"""

from __future__ import annotations

import pytest

from engine.gua import record
from engine.gua import texts as gua_texts
from engine.orchestrator.answer import _card_event
from engine.orchestrator.cards import (QUOTE_KIND, QUOTE_MIN_CHARS, QUOTE_RATIO, Card,
                                       check_card, check_cards, is_trust_finding, metrics,
                                       parse_cards)
from engine.orchestrator.cards import _longest_common_run as cards_longest

# 一份真起卦记录（数字卦，可复现）：地地坤。
# 它的卦辞是「元亨。利牝马之贞。」——去掉标点只有 7 个字，正好卡在
# `QUOTE_MIN_CHARS` 边上，是"阈值不能定得更高"的活样本。
GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}

CLEAN_TEXT = ("<<<洞察>>>\n这事不是不能动，是你在等一个不会让你难堪的开场。\n\n"
              "<<<主题>>>\n## 要不要开口\n"
              "金句：先开口的人先赢一半。\n"
              "观察：你先写了三行，又全删了。\n"
              "场景：\n- 收到那条消息，你先写了三行又全删了\n- 你跟自己说再等等看\n"
              "张力：这让你少犯错，但也把主动权交到对方手里。\n"
              "尝试：今晚把想说的话写成一条草稿，不发送。\n"
              "反思：你在等的是时机，还是等别人先动？\n"
              "依据：{anchor}\n"
              "<<<边界>>>\n- 这一卦只回答你问的这件事。\n")


@pytest.fixture(scope="module")
def gua_chart() -> dict:
    return record.build(record.GuaRequest(**GUA)).to_dict()


@pytest.fixture(scope="module")
def gua_no_texts(gua_chart) -> dict:
    """同一张真卦，但原文表里没有这一卦（`texts.available = false`）。"""
    return {**gua_chart, "texts": {"available": False, "reason": "原文表里没有「坤」"}}


@pytest.fixture(scope="module")
def fou_texts() -> dict:
    """否卦的卦辞与上九爻辞——直接从真数据层取，不是手写字符串。"""
    return gua_texts.for_cast("否", [6])


@pytest.fixture(scope="module")
def tarot_chart() -> dict:
    from engine.tarot.engine import build_tarot_draw

    return build_tarot_draw({"spread": "three", "question": "要不要换工作", "seed": 7,
                             "time_factor": "morning"})


@pytest.fixture(scope="module")
def astro_chart() -> dict:
    from engine.astro.engine import build_astro_chart

    return build_astro_chart({
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male",
        "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.4,
                       "tz_offset_minutes": 480},
    })


@pytest.fixture(scope="module")
def bazi_chart() -> dict:
    from engine.bazi.engine import build_bazi_chart

    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                       "tz_offset_minutes": 480},
    })


def _card(text: str = "", *, anchor: str = "[卦.本卦=地地坤]", **fields) -> Card:
    """一张"其余字段都干净"的卡：断言只看引文那一条，别被别的 finding 带偏。"""
    base = dict(title="要不要开口",
                observe=text or "你先写了三行，又全删了。",
                scenes=["收到那条消息，你先写了三行又全删了",
                        "你跟自己说再等等看，其实是在等一个不用负责的理由"],
                tension="这样能让你少犯错，但也把主动权交到对方手里。",
                attempt="今晚把想说的话写成一条草稿，不发送。",
                reflect=["你在等的是时机，还是等别人先动？"])
    base.update(fields)
    return Card(anchors=[anchor] if anchor else [], **base)


def _quotes(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f.get("kind") == QUOTE_KIND]


# ── 1. 引了 → 不报 ─────────────────────────────────────────────────────────
class TestVerbatimQuoteIsNotReported:
    def test_gua_ci_quoted_in_prose(self, gua_chart):
        """正文里逐字引了卦辞：这一格就该安静。

        改动前 `_quote_problems` 不存在，这条断言在旧代码上也是绿的——所以它单独
        不算覆盖证据；它和 `TestParaphraseIsReported` 一起才构成一条判据的两半。
        """
        card = _card("这一卦说「元亨。利牝马之贞。」——顺着走、守着不动，反而有利。")
        assert _quotes(check_card(card, {"gua": gua_chart})) == []

    def test_quote_in_the_evidence_line_counts(self, gua_chart):
        """契约把原文放在「依据」行（`prompts/gua_cards.md:59-60`），而「依据」行
        除了锚点以外**不落在任何字段上**（`_parse_card` 只抽 `ANCHOR_RE` 命中的段）。

        只查字段的话，一张照契约写在依据行里的合格卡会被判"没引"——那是这条判据
        最不该出的错。`_card_text` 把 `raw` 算进来，就是为了这一格。
        """
        text = CLEAN_TEXT.format(anchor="[卦.本卦=地地坤]，卦辞「元亨。利牝马之贞。」——先积蓄再动。")
        doc = parse_cards(text)
        assert doc.cards and doc.cards[0].raw, "前提：raw 里得留着依据行"
        assert "元亨" not in doc.cards[0].observe, "前提：这段原文只在依据行里"
        assert _quotes(check_cards(doc, {"gua": gua_chart})) == []

    def test_punctuation_differences_do_not_matter(self, gua_chart):
        """断句是排版：原数据是「元亨。利牝马之贞。」，写手写成逗号也还是同一句。"""
        card = _card("原话是元亨，利牝马之贞")
        assert _quotes(check_card(card, {"gua": gua_chart})) == []

    def test_yao_ci_without_its_line_label_counts(self, gua_chart):
        """爻辞「六五：黄裳，元吉。」里的「六五」是第几爻的编号，不是原文正文。

        写手写「黄裳，元吉」而不重复爻名，仍然是逐字引用；两边都剥掉爻名前缀之后
        比的是同一句。这一句去标点只有 4 字（短于 `QUOTE_MIN_CHARS`），所以它只能
        "证明引过"、不能"证明没引"——两个方向都钉在这里。
        """
        card = _card("爻辞说「黄裳，元吉」——把好看的东西穿在里面。")
        assert _quotes(check_card(card, {"gua": gua_chart})) == []
        # 反方向：只引这 4 个字，不足以让整张卡过关（卦辞同样没引）
        short = _card("这一卦说的是先顺着来，别急着往前。")
        assert len(_quotes(check_card(short, {"gua": gua_chart}))) == 1


# ── 2. 只改写 → 报 ────────────────────────────────────────────────────────
class TestParaphraseIsReported:
    def test_rewritten_gua_ci_is_reported(self, gua_chart):
        card = _card("这一卦说的是先顺着来，别急着往前，守着自己那份反而稳。")
        findings = _quotes(check_card(card, {"gua": gua_chart}))
        assert len(findings) == 1, [f["kind"] for f in check_card(card, {"gua": gua_chart})]
        finding = findings[0]
        assert finding["kind"] == "quote:not_verbatim"
        assert finding["severity"] == "advisory", "advisory 不 fatal：契约允许不引"
        assert finding["card"] == "要不要开口"
        assert finding["system"] == "gua"
        assert finding["segments"] == ["卦辞"], "要报出缺的是哪一段"
        assert "元亨" in finding["reason"], "要报出原文前几个字，才核得动"
        assert "整句照抄" in finding["reason"], "要写出要求是什么"
        assert finding["overlap"] == 0

    def test_the_p5_36_sample_is_reported(self, gua_chart, fou_texts):
        """P5-36 的真跑形状：卦辞爻辞都给了，输出里只有「爻辞」这个词。

        这一段是这条判据存在的原因——材料到位、模型改写，离线只能靠脚本对账，
        现在卡片自检自己就能说。
        """
        charts = {"gua": {**gua_chart, "texts": fou_texts}}
        card = _card("爻辞讲的是先坏后好，你现在还在坏的那半段里。")
        findings = _quotes(check_card(card, charts))
        assert len(findings) == 1, findings
        assert findings[0]["segments"] == ["卦辞", "爻辞（上九）"]
        assert findings[0]["quote_head"].startswith("否之匪人"), findings[0]["quote_head"]

    def test_the_p5_36_sample_passes_when_it_quotes(self, gua_chart, fou_texts):
        """同一份材料，真把爻辞抄出来（含爻名）就不报了——这条防的是"新判据永远报"。"""
        charts = {"gua": {**gua_chart, "texts": fou_texts}}
        card = _card("爻辞「上九，倾否，先否后喜」——先闭着，后来才开。")
        assert _quotes(check_card(card, charts)) == []


# ── 3. 没给过原文 → 不报（最重要的一条） ─────────────────────────────────
class TestNoSourceNoReport:
    def test_gua_without_available_texts_is_not_checked(self, gua_no_texts):
        """`texts.available = false`：原文表里没有这一卦，等于没给过。

        没给过却要求"逐字引"，就是逐条误报——与 `judgment:none`
        （"没有判据就不要求写判据"）是同一条边界。
        """
        card = _card("这一卦说的是先顺着来，别急着往前。")
        assert _quotes(check_card(card, {"gua": gua_no_texts})) == []

    def test_gua_without_a_texts_key_at_all(self, gua_chart):
        """旧记录没有 `texts` 键，同样算没给过（不是"给了空原文"）。"""
        chart = {key: value for key, value in gua_chart.items() if key != "texts"}
        assert _quotes(check_card(_card("这一卦说的是先顺着来。"), {"gua": chart})) == []

    def test_astro_session_does_not_require_verbatim_english(self, astro_chart):
        """星盘有原典条目，但底本是**英文**：不要求写手在中文正文里逐字复现外文。

        为什么这不是"放宽"：要求逐字抄外文，测的是复制粘贴，不是引用（与星座那条同理）。
        原文由「原典依据」块自己展示，读者点开就能核；P5-84 据此把 astro 从"必引"集合里排除。
        真样本证据：love 场景第一版 4 张卡里 2 张把 250 字英文抄进依据行——那正是
        docs/70 §10 第 1 错（英文原文进中文正文）的形状。
        """
        from engine.orchestrator.cards import _quote_sources

        assert _quote_sources({"astro": astro_chart}) == {}
        card = _card("你在关系里先看可靠，推进比多数人慢。", anchor="[占星.太阳.星座=金牛]")
        assert _quotes(check_card(card, {"astro": astro_chart})) == []

    def test_tarot_session_has_nothing_to_quote(self, tarot_chart):
        """塔罗盘面里没有「原文」这种东西：`draw` 只有牌名/位置/正逆位，
        `positions` 是我们自己写的一句位置语义，`analysis` 是统计。

        没有原典可逐字引，就不该报"没引用"——这条正是"塔罗若没有原文就不报"。
        """
        from engine.orchestrator.cards import _quote_sources

        assert _quote_sources({"tarot": tarot_chart}) == {}
        card = _card("过去那张权杖四说的是你先把地基打稳了。", anchor="[塔罗.过去.牌=权杖四]")
        assert _quotes(check_card(card, {"tarot": tarot_chart})) == []

    def test_no_charts_at_all(self):
        """离线自检（没有盘面上下文）时这条判据没有定义，一条都不许报。"""
        assert _quotes(check_card(_card("这一卦说的是先顺着来。"), {})) == []


# ── 4. 卡没挂那个体系的锚点 → 不报 ────────────────────────────────────────
class TestAnchorGate:
    def test_card_that_does_not_anchor_the_system_is_not_checked(self, gua_chart, bazi_chart):
        """只挂八字锚点的卡，没有义务抄卦辞——与 `judgment:none` 的"没挂判据就不管"同构。

        同时钉住"该报的那一边照报"：同一张卡、同一份盘面里，八字那条仍然要报，
        所以这条断言不是"判据整个失效"。
        """
        verdict = bazi_chart["day_master_strength"]["verdict"]
        charts = {"gua": gua_chart, "bazi": bazi_chart}
        card = _card("你遇事总想先把话在心里过一遍，等确认安全了才开口。",
                     anchor=f"[八字.日主.强弱={verdict}]")
        findings = _quotes(check_card(card, charts))
        assert [f["system"] for f in findings] == ["bazi"], findings

    def test_same_card_is_checked_once_it_anchors_the_system(self, gua_chart):
        card = _card("这一卦说的是先顺着来，别急着往前。")
        assert card.anchors == ["[卦.本卦=地地坤]"]
        assert len(_quotes(check_card(card, {"gua": gua_chart}))) == 1


# ── 5. 归一化不许过宽 ─────────────────────────────────────────────────────
class TestNormalizationIsNotTooLoose:
    def test_a_few_matching_characters_is_still_a_rewrite(self, bazi_chart):
        """「桃花沐浴这些事」只对得上两个字，那正是改写的形状，必须仍然报。"""
        card = _card("桃花和沐浴这两件事，说的都是你身上那点体面。",
                     anchor=f"[八字.日主.强弱={bazi_chart['day_master_strength']['verdict']}]")
        findings = _quotes(check_card(card, {"bazi": bazi_chart}))
        assert findings, "只重合几个字不算引过"
        assert findings[0]["overlap"] < 8, findings[0]["overlap"]

    def test_a_real_clause_is_accepted(self, gua_chart, fou_texts):
        """否卦卦辞 13 字（去标点），引其中一整句「不利君子贞，大往小来」= 10 字，
        占 77%，过线；这正是"引一句、翻一句"的合法写法（`gua_cards.md:59`）。"""
        charts = {"gua": {**gua_chart, "texts": fou_texts}}
        card = _card("卦辞「不利君子贞，大往小来」——硬撑没用，该退就退。")
        assert _quotes(check_card(card, charts)) == []

    def test_the_ratio_is_a_stated_number_not_a_vibe(self, gua_chart, fou_texts):
        """比例是写死的 0.6，不是"看着差不多"。13 字的卦辞要求连续对上 8 个字：
        7 个字过不了、8 个字过得了——差一个字结果就翻，说明它真的在算。"""
        charts = {"gua": {**gua_chart, "texts": fou_texts}}
        short = _card("卦辞「否之匪人不利君」——眼下这一步不合适。")   # 7 字
        assert len(_quotes(check_card(short, charts))) == 1
        enough = _card("卦辞「否之匪人不利君子」——眼下这一步不合适。")  # 8 字
        assert _quotes(check_card(enough, charts)) == []
        assert QUOTE_RATIO == 0.6 and QUOTE_MIN_CHARS == 6


# ── 6. 真数据一致性：真卦 / 真塔罗 / 真八字 ──────────────────────────────
class TestRealDataConsistency:
    def test_real_bazi_knowledge_is_judged_on_what_was_actually_sent(self, bazi_chart):
        """只查**真发给写手的那几条**（`judgment_cards.cards_from` 每体系上限 `MAX_PER_SYSTEM`）。

        查第 `MAX_PER_SYSTEM + 1` 条等于要求模型引用它没见过的原文——那是最典型的误报。
        """
        from engine.reading.judgment_cards import MAX_PER_SYSTEM
        from engine.orchestrator.cards import _quote_sources

        segments = _quote_sources({"bazi": bazi_chart})["bazi"]
        assert len(bazi_chart["knowledge"]) > len(segments), "前提：本条盘面本就有被裁掉的条目"
        assert len(segments) == MAX_PER_SYSTEM, [label for label, _quote in segments]

    def test_real_bazi_card_that_quotes_the_classic_is_clean(self, bazi_chart):
        """真八字 + 真原典整句照抄 → 0 条引文 finding（真输出不会被全量误报）。

        引的是 `sources[0].quote`（判据卡现在给写手的就是这句逐字原文），
        不是 `evidence.text`——后者是我们的读法，不能当原文引。
        """
        quote = bazi_chart["knowledge"][2]["evidence"]["sources"][0]["quote"]
        verdict = bazi_chart["day_master_strength"]["verdict"]
        card = _card(f"原典说「{quote}」，放到你身上就是遇事总有人接一句。",
                     anchor=f"[八字.日主.强弱={verdict}]")
        assert _quotes(check_card(card, {"bazi": bazi_chart})) == []

    def test_real_bazi_card_without_any_quote_is_reported_once_per_system(self, bazi_chart):
        """同一张盘、只改写不引 → **一个体系一条**，不是六条。

        六个体系六条、每卡四条 finding 是噪音；这条判据要的是"送出去的原文有没有
        被用上"这一个数，`metrics` 里也只有一个 `quote_misses`。
        """
        verdict = bazi_chart["day_master_strength"]["verdict"]
        from engine.reading.judgment_cards import MAX_PER_SYSTEM
        card = _card("原典里讲的是这种位置带来的体面，你身上也有。",
                     anchor=f"[八字.日主.强弱={verdict}]")
        findings = _quotes(check_card(card, {"bazi": bazi_chart}))
        assert len(findings) == 1, findings
        assert len(findings[0]["segments"]) == MAX_PER_SYSTEM

    def test_real_gua_output_without_the_classic_is_reported(self, gua_chart):
        """真卦 + 一句没引（P5-36 的真跑就是 0 条）：必须报，且报得出缺哪段。"""
        card = _card("这一卦的象是地在下、地在上，说的是你现在只想稳住。")
        findings = _quotes(check_card(card, {"gua": gua_chart}))
        assert findings and findings[0]["segments"] == ["卦辞"]

    def test_metrics_records_the_miss(self, gua_chart):
        doc = parse_cards(CLEAN_TEXT.format(anchor="[卦.本卦=地地坤]"))
        stats = metrics(doc, CLEAN_TEXT.format(anchor="[卦.本卦=地地坤]"), {"gua": gua_chart})
        assert stats["quote_misses"] == 1, stats


# ── 最长连续公共段：自算的那十行要经得起对照 ──────────────────────────────
class TestLongestCommonRun:
    """`_longest_common_run` 不用 `difflib`（理由写在函数 docstring 里），
    所以这里拿 `difflib` 当**对照答案**钉住它——只出现在测试里，不引入运行时依赖。"""

    def test_a_few_cases(self):
        assert cards_longest("", "任何") == 0
        assert cards_longest("元亨利贞", "元亨利贞") == 4
        assert cards_longest("元亨利贞", "先说元亨）再说利贞") == 2      # 拆开引的对齐度
        assert cards_longest("否之匪人不利", "否之匪人不利君子贞") == 6   # 短边整段命中
        assert cards_longest("甲乙", "乙甲") == 1                        # 顺序不能乱

    def test_matches_difflib_on_random_pairs(self):
        import difflib
        import random

        rng = random.Random(20261202)
        alphabet = "否之匪人不利君子贞大往小来元亨利牝马"
        for _ in range(300):
            left = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 18)))
            right = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40)))
            expected = difflib.SequenceMatcher(
                None, left, right, autojunk=False).find_longest_match(
                0, len(left), 0, len(right)).size if left and right else 0
            assert cards_longest(left, right) == expected, (left, right)


# ── 出口：进 style，不进 quality ──────────────────────────────────────────
class TestBucket:
    def test_it_is_a_style_finding(self):
        """「材料给了、原话没抄」是生产侧的度量，不是"读者无法核实"：
        依据折叠里仍然是可核的锚点、判据 id 也照旧展开，读者没有东西核不到。

        `quote` 前缀在 `TRUST_KIND_PREFIXES` 里（留给 `quote:mismatch`），所以这条
        必须走 `STYLE_KINDS` 的例外——这就是那个例外的用途。
        """
        assert is_trust_finding({"kind": "quote:not_verbatim"}) is False
        assert is_trust_finding({"kind": "quote:mismatch"}) is True

    def test_it_lands_in_style_not_quality(self, gua_chart):
        """卡片事件里：`style` 有一条、`quality`（「· 待核」）为空、`blocked` 为空。"""
        card = _card("这一卦说的是先顺着来，别急着往前。")
        payload = _card_event(card, 0, {"gua": gua_chart}, check_card).data
        assert [item["kind"] for item in payload["style"]].count(QUOTE_KIND) == 1
        assert payload["quality"] == []
        assert payload["blocked"] == []
