# -*- coding: utf-8 -*-
"""`quote:overweight`：正文里逐字原文占了多少字 —— 占比上限（P5-49）。

## 这条判据要解决的是什么

P5-46 把「依据：」行改成必填二选一之后，P5-47 的 12 份 A 臂样本里出现了**可读性
回退**：t3 有 466/1115、t4 有 346/750 的正文是**英文原文**（韦特 PKT 原句整段贴进
中文解读）。前三条引文判据（`not_verbatim` / `truncated` / `slot_missing`）对这一格
全部安静——它确实引了、引全了、槽也交代了。"引太多"是第四件事。

## 本文件钉四样东西

1. **口径**：正文 ≠ 「依据」。`cards._reader_prose` 是 `_card_text` 去掉 `raw`，
   `raw` 里装的正是依据行与锚点。把依据行算进分母，写手引得越多占比越低，判据当场反号。
2. **占比怎么算**：`quote_match.quote_share` 的窗口并集（≥6 字连续覆盖），
   与本模块其他判据同一份 `_compact`＋`_fold`。
3. **阈值的位置**：`QUOTE_SHARE_LIMIT` 必须落在 P5-47 那 24 份样本量出来的空档
   **22.6%–33.7%** 里（`_tools/_scratch/p549_measure.py` 的输出
   `p549_measure.txt`；本仓的 `_tools/_scratch` 不入库，所以把边界钉在这里，
   免得下次有人"顺手"调到 0.15 或 0.5）。
4. **出口**：advisory + `answer.ADVISORY_KINDS`（**绝不触发重写**，P5-38 血账）、
   卡片路径进 `style`（不点亮「· 待核」）。

## 不许做的事

判据**只报告、不改写、不截断原文**（本仓铁律：引文一字不改）。所以这里没有
"修好的文本"可断言，只有 finding 的数与字段。
"""

from __future__ import annotations

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator.answer import ADVISORY_KINDS, _Flag, _close_segment
from engine.orchestrator.cards import (QUOTE_OVERWEIGHT_KIND, STYLE_KINDS, Card, _card_text,
                                       _overweight_problems, _reader_prose, check_card,
                                       is_trust_finding)
from engine.orchestrator.segment_check import _overweight_findings, check_segment
from engine.reading.quote_match import (QUOTE_MIN_CHARS, QUOTE_SHARE_LIMIT,
                                        QUOTE_SHARE_WINDOW, _compact, quote_share)

# 韦特 PKT 的真引文（`engine/tarot` 数据层里就是这几句，一字未改）。
TAROT_QUEEN = ("A dark woman, countrywoman, friendly, chaste, loving, honourable. "
               "If the card beside her signifies a man, she is well disposed towards him; "
               "if a woman, she is interested in the Querent.")
TAROT_EIGHT = ("Work, employment, commission, craftsmanship, skill in craft and business, "
               "perhaps in the preparatory stage.")
TAROT_PAGE = ("Fair young man, one impelled to render service and with whom the Querent "
              "will be connected; a studious youth; news, message; application, reflection, "
              "meditation; also these things directed to business.")

TAROT_SEGMENTS = [("逆位·权杖皇后", TAROT_QUEEN), ("逆位·星币八", TAROT_EIGHT),
                  ("正位·圣杯侍从", TAROT_PAGE)]

# 真样本 A 臂 t3 的形状：三句英文整段贴进中文正文（`p547/A/t3_情绪_焦虑.json`）。
WALL = ("过去位是权杖皇后逆位，这张牌的引文讲的是「" + TAROT_QUEEN + "」——那是正位段的判语。"
        "现在位是星币八逆位，原典说这张牌是「" + TAROT_EIGHT + "」，正位讲的是扎实精进。"
        "未来位圣杯侍从正位，这张牌的原句是「" + TAROT_PAGE + "」。")
# 同一件事的合格写法：一句短引文 + 中文解读（占比远低于上限）
CLEAN = ("过去位是权杖皇后逆位，火元素的那股自信被内化了[塔罗.位置.过去.牌=权杖皇后]，"
         "变成对自己的反复怀疑；现在位星币八逆位，正位讲的是扎实精进，逆位是这份扎实卡住了。"
         "未来位圣杯侍从正位，是全盘唯一正位——心动的信号、敏感、直觉提示。")
# 一段"只引一句原文"的中文正文（≈150 字）：用来量同一句原文在长正文里的占比。
TAIL = ("正位讲的是扎实精进，逆位则是这份扎实卡住了：想做好却推进不动，手上那点本事还在，"
        "只是暂时发不上力。这时候最容易做的事是再报一门课、再换一套方法，"
        "而真正该做的是把手上这一件事做完整——先交出去，再谈好不好。"
        "你上周把那半成品改了四遍，改的都是封面和标题；这一周只改一处："
        "把最难的那一段写完，写完就发出去，剩下的等回应再说。")


def _charts(segments=TAROT_SEGMENTS) -> dict:
    """塔罗会话：`texts.cards` 就是 `cards._tarot_quotes` 读的那几个键。

    `draw.cards` 是锚点 `[塔罗.位置.过去.牌=…]` 的解析路径（`verify` 的动态别名），
    不还原它锚点校验会抛 TypeError——与本判据无关，但同一张卡上其他判据要跑。
    """
    cards = []
    for index, (label, quote) in enumerate(segments):
        orientation, name = (label.split("·") + [label])[:2]
        cards.append({"card": name, "orientation": orientation, "quote": quote})
    return {"tarot": {"texts": {"available": True, "cards": cards},
                      "draw": {"cards": [{"position": position,
                                          "card": card["card"],
                                          "orientation": card["orientation"]}
                                         for position, card in zip(POSITIONS, cards)]}}}


# 三牌阵的三个位置（塔罗视图里就叫这三个）
POSITIONS = ("过去", "现在", "未来")


def _card(*, prose: str = "", basis: str = "", anchor: str = "[卦.本卦=否]") -> Card:
    """一张"其余字段都干净"的卡：断言只看占比那一条。

    锚点用**卦**：卡片路径的原文表里只有卦与八字/紫微的判据（`cards._quote_sources`），
    塔罗不在里面——它走三段式，原文由 `_charts()` 那一份给出。
    """
    return Card(title="先别急着动",
                takeaway="先看清楚，再动。",
                observe=prose or "你先写了三行，又全删了。",
                scenes=["收到那条消息，你先写了三行又全删了", "你跟自己说再等等看"],
                tension="这让你少犯错，但也把主动权交到对方手里。",
                attempt="今晚把想说的话写成一条草稿，不发送。",
                reflect=["你在等的是时机，还是等别人先动？"],
                anchors=[anchor] if anchor else [],
                basis=basis,
                raw=basis)


@pytest.fixture(scope="module")
def gua_charts() -> dict:
    """蒙卦会话：原文表与运行期取的是同一份（`engine.gua.texts.for_cast`）。

    动爻给满六条，`yaoci` 才是完整的——**卦辞 23 字 + 六条爻辞 ≈ 80 字**，
    够把一张卡的正文填掉一半（"把原文表倒进正文"那种写法）。
    """
    from engine.gua import texts as gua_texts

    return {"gua": {"texts": gua_texts.for_cast("蒙", [1, 2, 3, 4, 5, 6])}}


@pytest.fixture(scope="module")
def gua_wall(gua_charts) -> str:
    """卡片正文几乎全是原文：卦辞 + 六条爻辞连着贴（"把原文表倒进正文"）。"""
    rows = gua_charts["gua"]["texts"]
    quotes = [rows["guaci"]] + [str(item.get("text") or "") for item in rows["yaoci"]]
    return "原文如下：" + "；".join("「%s」" % quote.strip() for quote in quotes if quote) + "。"


def _kinds(findings: list[dict], kind: str) -> list[dict]:
    return [finding for finding in findings if finding.get("kind") == kind]


# ── 1. 口径：正文 ≠ 「依据」 ──────────────────────────────────────────────
class TestProseIsNotTheBasis:
    def test_reader_prose_is_card_text_without_raw(self):
        """`_card_text` 的三段里去掉 `raw` 就是正文——两个函数读同一份字段表。"""
        card = _card(prose="正文一句话。", basis="依据：原文「" + TAROT_EIGHT + "」")
        prose = _reader_prose(card)
        assert card.basis not in prose
        assert "依据" not in prose
        assert prose == "\n".join(part for part in (card.takeaway, card.observe,
                                                    "\n".join(card.scenes), card.tension,
                                                    card.attempt, "\n".join(card.reflect))
                                  if part)
        # 三段的拼法：`_card_text` = raw + 正文（不成立时这条会红，改一处漏一处）
        assert _card_text(card) == "\n".join(part for part in (card.raw, prose) if part)

    def test_the_basis_line_does_not_count_towards_the_shares(self):
        """依据行里贴多少原文都合规（P5-46 的槽）：整段原文放进去，占比仍是 0。"""
        card = _card(basis="依据：" + TAROT_PAGE)
        assert quote_share(TAROT_SEGMENTS, _reader_prose(card))["share"] == 0.0
        assert _overweight_problems(card, _charts()) == []

    def test_the_same_english_in_the_prose_is_reported(self):
        """同一段英文放进正文（不是依据行）→ 报。这是本判据与「槽」的分界。"""
        card = _card(prose="这段牌说的是「" + TAROT_PAGE + "」。")
        data = quote_share(TAROT_SEGMENTS, _reader_prose(card))
        assert data["share"] > QUOTE_SHARE_LIMIT
        assert data["chars"] > 0


# ── 2. 占比怎么算 ────────────────────────────────────────────────────────
class TestShareArithmetic:
    def test_window_is_the_existing_quote_min_chars(self):
        """不新造"多长算一个字"的阈值：窗口就是"多长才算引到了"的那个数。"""
        assert QUOTE_SHARE_WINDOW == QUOTE_MIN_CHARS

    def test_a_body_with_no_quote_is_zero(self):
        data = quote_share(TAROT_SEGMENTS, CLEAN)
        assert data["judged"] is True
        assert data["share"] == 0.0
        assert data["chars"] == 0
        assert data["body_chars"] == len(_compact(CLEAN))

    def test_a_wall_is_high_and_a_short_quote_is_low(self):
        """同一条原文：整段贴进来 vs 只引一句——两档差得开，阈值才有意义。"""
        wall = quote_share(TAROT_SEGMENTS, WALL)
        short = quote_share(TAROT_SEGMENTS, "原典说「" + TAROT_EIGHT[:48] + "」，" + TAIL)
        assert wall["share"] > QUOTE_SHARE_LIMIT
        assert short["share"] < QUOTE_SHARE_LIMIT
        assert wall["chars"] > short["chars"]
        assert short["chars"] > 0, "构造失败：这一段里确实引了一句原文"

    def test_per_label_says_which_quotes_were_pasted(self):
        data = quote_share(TAROT_SEGMENTS, WALL)
        assert set(data["labels"]) >= {"逆位·权杖皇后", "逆位·星币八", "正位·圣杯侍从"}
        assert data["per_label"]["正位·圣杯侍从"] > 100
        assert sum(data["per_label"].values()) >= data["chars"]

    def test_source_shorter_than_the_window_is_not_judged(self):
        """原文全短于 6 字 → 判不了，调用方必须闭嘴（"宁可不判"）。"""
        data = quote_share([("卦辞", "利贞")], "这几句里利贞两个字到处都是。")
        assert data["judged"] is False
        assert data["share"] == 0.0

    def test_empty_body_is_not_judged(self):
        assert quote_share(TAROT_SEGMENTS, "")["judged"] is False

    def test_no_sources_is_not_judged(self):
        assert quote_share([], WALL)["judged"] is False

    def test_case_is_typography(self):
        """`The surety…` 被写成 `the surety…` 仍是逐字（`_fold` 的口径，P5-44）。"""
        source = [("塔罗", "The surety of possessions, cleaving to that which one has.")]
        lower = "牌面说的是 the surety of possessions, cleaving to that which one has。"
        assert quote_share(source, lower)["chars"] == len(_compact(source[0][1]))

    def test_punctuation_differences_do_not_break_the_count(self):
        source = [("卦辞", "元亨。利牝马之贞。")]
        body = "原文说「元亨，利牝马之贞」，顺着走。"
        assert quote_share(source, body)["chars"] == len(_compact("元亨利牝马之贞"))


# ── 3. 阈值位置（数据钉） ─────────────────────────────────────────────────
class TestThresholdSitsInTheMeasuredGap:
    """阈值必须落在 P5-47 那 24 份真样本量出来的空档里。

    `_tools/_scratch/p549_measure.py`（不入库）的输出：干净簇上界 **22.6%**
    （B 臂 t4：中文正文里夹一句英文原话）、英文墙下界 **33.7%**（A 臂 t6），
    空档 11.1 个百分点，取中点 28%。
    """

    def test_limit_is_inside_the_gap(self):
        assert 0.226 < QUOTE_SHARE_LIMIT < 0.337, \
            "阈值跑出了实测空档（22.6%–33.7%），要么改阈值，要么重跑 p549_measure.py"

    def test_the_two_samples_the_batch_targets_are_above_it(self):
        """A 臂 t3/t4（docs/68 §6.7 点名的那两份）的实测占比必须高于阈值。"""
        assert QUOTE_SHARE_LIMIT < 0.353        # A t4：132/374
        assert QUOTE_SHARE_LIMIT < 0.539        # A t3：303/562


# ── 4. 卡片路径接线 ──────────────────────────────────────────────────────
class TestCardPathIsWired:
    def test_a_card_that_pastes_the_originals_is_reported(self, gua_charts, gua_wall):
        """正文里贴上「卦辞＋六条爻辞」→ 报一条。"""
        findings = check_card(_card(prose=gua_wall), gua_charts)
        hits = _kinds(findings, QUOTE_OVERWEIGHT_KIND)
        assert len(hits) == 1, [f["kind"] for f in findings]
        finding = hits[0]
        assert finding["code"] == "overweight"
        assert finding["severity"] == "advisory"
        assert finding["system"] == "gua"
        assert finding["share"] > QUOTE_SHARE_LIMIT
        assert finding["quoted_chars"] and finding["body_chars"]
        # 报告要说清"是哪几句堆进来的"，否则修不动
        assert "卦辞" in finding["reason"] and "正文" in finding["reason"]
        assert "卦辞" in finding["detail"]

    def test_a_clean_card_stays_quiet(self, gua_charts):
        """引一句卦辞、其余写自己的话 → 不报（合法引用只占 2%）。"""
        card = _card(prose="原文说「亨。匪我求童蒙，童蒙求我」，放在你这件事上就是先别催。"
                           "你上周问了三个人同一个问题，问的都是别人怎么看；"
                           "而这周该问的是：你自己到底想不想做。")
        assert _kinds(check_card(card, gua_charts), QUOTE_OVERWEIGHT_KIND) == []

    def test_the_card_must_be_anchored_to_the_system(self, gua_charts, gua_wall):
        """只挂别的体系锚点的卡没有义务按卦的原文算占比（与本族另两条同一条边界）。"""
        card = _card(prose=gua_wall, anchor="[八字.日主.强弱=身强]")
        assert _overweight_problems(card, gua_charts) == []

    def test_nothing_given_means_nothing_judged(self, gua_wall):
        charts = {"gua": {"texts": {"available": False}}}
        assert _overweight_problems(_card(prose=gua_wall), charts) == []

    def test_one_finding_per_system(self, gua_charts, gua_wall):
        """按体系聚合（与本族其他判据一致）：卦辞与六条爻辞都属卦 → 只报一条。"""
        hits = _overweight_problems(_card(prose=gua_wall), gua_charts)
        assert len(hits) == 1
        assert len(hits[0]["segments"]) >= 2

    def test_it_reaches_the_style_bucket_and_not_the_trust_mark(self):
        """进 `style`（只进 metrics），不点亮「· 待核」——正文全是原文，读者核得最准。"""
        assert QUOTE_OVERWEIGHT_KIND in STYLE_KINDS
        assert is_trust_finding({"kind": QUOTE_OVERWEIGHT_KIND}) is False

    def test_metrics_count_it(self, gua_charts, gua_wall):
        """`metrics` 里要能数到（跨次对账用），与另三个引文计数并列。"""
        from engine.orchestrator.cards import metrics, parse_cards

        text = ("<<<洞察>>>\n这一卦说的是先顺着来。\n<<<主题>>>\n"
                "## 先别急着动\n金句：先看清楚，再动。\n"
                f"观察：{gua_wall}\n场景：\n- 收到那条消息，你先写了三行又全删了\n"
                "- 你跟自己说再等等看\n"
                "张力：这让你少犯错，但也把主动权交到对方手里。\n"
                "尝试：今晚把想说的话写成一条草稿，不发送。\n"
                "反思：你在等的是时机，还是等别人先动？\n"
                "依据：[卦.本卦=蒙]\n"
                "<<<边界>>>\n- 这一卦只回答你问的这件事。\n")
        doc = parse_cards(text)
        assert doc.cards, "构造失败：解析不出卡"
        facts = metrics(doc, text, gua_charts)
        assert facts["quote_overweight"] >= 1
        # 与另三个引文计数并列出现（账本要能一起读）
        for key in ("quote_misses", "quote_truncations", "quote_slot_missing"):
            assert key in facts


# ── 5. 三段式路径接线 ────────────────────────────────────────────────────
class TestSegmentPathIsWired:
    def test_the_reason_segment_is_reported(self):
        """英文墙在真样本里 7 处全部落在 reason 段（`p549_measure.txt`）——这一格不能豁免。"""
        hits = _kinds(_overweight_findings("reason", WALL, _charts()), QUOTE_OVERWEIGHT_KIND)
        assert len(hits) == 1, hits
        assert hits[0]["share"] > QUOTE_SHARE_LIMIT
        assert hits[0]["segment_label"] == "依据"

    def test_the_verdict_segment_is_reported_too(self):
        hits = _kinds(_overweight_findings("verdict", WALL, _charts()), QUOTE_OVERWEIGHT_KIND)
        assert len(hits) == 1

    def test_advice_and_form_are_outside_the_scope(self):
        """与另两条引文判据同一段范围（`QUOTE_SEGMENTS`）：建议里引原文是正常写法。"""
        for seg in ("advice", ev.SEG_FORM):
            assert _kinds(_overweight_findings(seg, WALL, _charts()),
                          QUOTE_OVERWEIGHT_KIND) == []

    def test_check_segment_actually_calls_it(self):
        """接线：不是"函数写好没人调"（P5-40 的教训）。"""
        findings = check_segment("reason", WALL, _charts())
        assert _kinds(findings, QUOTE_OVERWEIGHT_KIND), [f["kind"] for f in findings]

    def test_a_clean_segment_is_quiet(self):
        assert _kinds(check_segment("reason", CLEAN, _charts()),
                      QUOTE_OVERWEIGHT_KIND) == []

    def test_nothing_given_means_nothing_judged(self):
        assert _overweight_findings("reason", WALL, {}) == []


# ── 6. 出口：advisory、不重写、不降级 ─────────────────────────────────────
class TestExit:
    def test_it_is_advisory(self):
        assert QUOTE_OVERWEIGHT_KIND in ADVISORY_KINDS
        from engine.orchestrator.answer import _is_advisory

        assert _is_advisory({"kind": QUOTE_OVERWEIGHT_KIND}) is True

    def test_it_is_not_fatal(self):
        from engine.orchestrator.answer import _is_fatal

        findings = check_segment("reason", WALL, _charts())
        assert _kinds(findings, QUOTE_OVERWEIGHT_KIND), "构造失败：本段应当报占比"
        assert _is_fatal(findings) is False

    def test_it_spends_no_rewrite(self):
        """P5-38 的血账：引用类度量一旦触发重写，重写会把英文原句塞进中文正文。"""
        class _Writer:
            def __init__(self):
                self.calls: list[str] = []

            def rewrite(self, seg, text, findings, ctx):
                self.calls.append(seg)
                return text

        class _Tier:
            rewrites = 3

        flag = _Flag()
        writer = _Writer()
        events = list(_close_segment(writer, "reason", {"reason": WALL},
                                     {}, _charts(), _Tier(), flag))
        assert writer.calls == [], "advisory 判据花掉了重写预算"
        assert flag.value is False, "advisory 不许让整份解读降级"
        # 英文 scrub 会先发一条 `corrected`（P1-7），所以段事件不一定是第 0 条。
        segment = next(e for e in events if e.type == "segment")
        assert segment.data["status"] == "warn"
        assert QUOTE_OVERWEIGHT_KIND in [item["kind"] for item in segment.data["detail"]]

    def test_the_original_text_is_never_modified(self):
        """铁律：引文一字不改。判据只加 finding，不碰输入。"""
        body = WALL
        before = str(body)
        quote_share(TAROT_SEGMENTS, body)
        _overweight_findings("reason", body, _charts())
        assert body == before
        assert all(quote in before for _label, quote in TAROT_SEGMENTS)


@pytest.mark.parametrize("label", ["正文", "依据"])
def test_kind_name_is_stable(label):
    """kind 名对外就是 `quote:overweight`（界面/账本/报告都按字符串认）。"""
    assert QUOTE_OVERWEIGHT_KIND == "quote:overweight"
