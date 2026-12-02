# -*- coding: utf-8 -*-
"""`quote:truncated`：引了原文的前半句、把尾巴掐掉了 —— 接线与短档规则（P5-45）。

## 为什么这条判据必须接线

`engine/reading/quote_match.py::quote_truncation` 在 P5-44 就写好了（27 条测试），
但**没有任何出口**：卡片路径不调、三段式路径不调。判据存在却没人问它，等于没做
（P5-40 的教训：`check_cards` 的整篇一半写了两个月没人调）。这份测试钉接线：
两个消费者（`cards.check_card` / `segment_check._quote_findings`）都要报，
报出来的 kind 只许叫 `quote:truncated`。

## 出口：quality 桶 + advisory（本批的定案）

- **quality（「· 待核」）**：截断的那一截（「元亨。利牝马」）按原样在原文里**查不到**，
  读者核的时候对不上。这与 `quote:not_verbatim` 正好相反——那条的正文根本没挂引号，
  读者没有"对不上"的东西，所以它进 `style`。
- **advisory（不重写）**：P5-38 的血账——让引用类度量触发重写，塔罗样本把 100+ 词的
  英文 PKT 原句塞进了中文结论段。引用怎么引是写手的句子问题，不是事实错误。

## 短原文那一档（本批真正的设计问题）

旧口径的尾巴门槛复用 `QUOTE_MIN_CHARS=6`，而 `len - ceil(0.6×len) >= 6` 的最小解是
15——**原文短于 15 字一条都判不了**。`yijing.json` 里 67% 的原文落在那一档
（卦辞 42/64、爻辞 258/386）。P5-45 给短档单列规则：尾巴下限 6 → 2，断点必须落在
字中间（停在句读上 = 节选整句，契约禁的是"节选半句"，`prompts/theme_cards.md:192`）。

为什么短档不能用"引用率"当分离器：两类断点在引用率上几乎完全重合
（`_tools/_scratch/p545_cuts.py` 枚举 450 条真原文的每一个断点：句中断切 548 个
最小 0.600 / 中位 0.700 / 最大 0.857；句读处停下 214 个 最小 0.600 / 中位 0.692 /
最大 0.857）。下面 `TestShortBandIsNotARatio` 直接把这两个分布钉在测试里，
免得下次有人"顺手"改回引用率阈值。
"""

from __future__ import annotations

import math

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator.cards import (QUOTE_KIND, QUOTE_TRUNCATED_KIND, Card, check_card,
                                       is_trust_finding, _quote_problems)
from engine.orchestrator.segment_check import (_quote_findings, check_segment,
                                               _quote_sources_for_segment)
from engine.reading import quote_match
from engine.reading.quote_match import (CLAUSE_MARKS, QUOTE_MIN_CHARS, QUOTE_RATIO,
                                        QUOTE_SHORT_CHARS, QUOTE_SHORT_TAIL, _compact,
                                        _raw_prefix_end, quote_truncation,
                                        quote_truncations)

# 坤卦卦辞：7 字（去标点），落在短档。原文从数据层取，不手写。
KUN_GUACI = "元亨。利牝马之贞。"
# 短档里的真截断：引到「元亨。利牝马」为止，砍掉「之贞。」（断在「牝马|之贞」中间）
KUN_CUT = "原文说「元亨。利牝马」，顺着的都合适。"
# 段级判据还要过 `quality:hollow_verdict`（结论要有具体内容）：加一个时间窗，
# 好让这条测试只测引文那一条，不被"结论太空"带偏。引文部分一字不动。
KUN_CUT_SEGMENT = "卦辞「元亨。利牝马」——2026 年上半年先守住手上那份，别急着换赛道。"
# 同一个断点如果落在「。」上（只引「元亨」），就是节选整句，不报
KUN_CLAUSE = "原文说「元亨」，顺着的都合适。"

# 否卦卦辞：13 字，短档。
FOU_GUACI = "否之匪人，不利君子贞，大往小来。"
# 句中切断（断在「君子|贞」之间）→ 报
FOU_MID_CUT = "卦辞「否之匪人，不利君子」——眼下这一步不合适。"
# 句读处停下（断在「，」上）→ 节选整句，不报
FOU_CLAUSE_CUT = "卦辞「否之匪人，不利君子贞」——眼下这一步不合适。"
# 只引第一句（4/13）→ 连 QUOTE_RATIO 都过不去：不是截断，是没引
FOU_HALF_CLAUSE = "卦辞「否之匪人」——眼下这一步不合适。"

# 长档（≥15 字）的对照：蒙卦辞 23 字，断在「，」上（16/23 = 0.70）。
# 长档**不看断点位置**（真样本那一刀就切在逗号上），所以这条要报。
MENG_GUACI = "亨。匪我求童蒙，童蒙求我。初筮告，再三渎，渎则不告。利贞。"
MENG_CLAUSE_CUT = "卦辞「亨。匪我求童蒙，童蒙求我。初筮告，再三渎」——先问清楚再动。"


def _card(text: str, *, anchor: str = "[卦.本卦=坤]") -> Card:
    """一张"其余字段都干净"的卡：断言只看引文那一条。"""
    return Card(title="先别急着动",
                takeaway="先看清楚，再动。",
                observe=text or "你先写了三行，又全删了。",
                scenes=["收到那条消息，你先写了三行又全删了", "你跟自己说再等等看"],
                tension="这让你少犯错，但也把主动权交到对方手里。",
                attempt="今晚把想说的话写成一条草稿，不发送。",
                reflect=["你在等的是时机，还是等别人先动？"],
                anchors=[anchor] if anchor else [],
                raw=text or "")


def _kinds(findings: list[dict], kind: str) -> list[dict]:
    return [finding for finding in findings if finding.get("kind") == kind]


@pytest.fixture(scope="module")
def kun_charts() -> dict:
    """坤卦会话：原文表与运行期取的是同一份（`engine.gua.texts.for_cast`）。"""
    from engine.gua import texts as gua_texts

    return {"gua": {"texts": gua_texts.for_cast("坤", [5])}}


@pytest.fixture(scope="module")
def fou_charts() -> dict:
    from engine.gua import texts as gua_texts

    return {"gua": {"texts": gua_texts.for_cast("否", [6])}}


@pytest.fixture(scope="module")
def meng_charts() -> dict:
    from engine.gua import texts as gua_texts

    return {"gua": {"texts": gua_texts.for_cast("蒙", [])}}


# ── 1. 卡片路径接线 ───────────────────────────────────────────────────────
class TestCardPathIsWired:
    def test_a_truncated_quote_on_a_card_is_reported(self, kun_charts):
        card = _card(KUN_CUT)
        hits = _kinds(check_card(card, kun_charts), QUOTE_TRUNCATED_KIND)
        assert len(hits) == 1, [f["kind"] for f in check_card(card, kun_charts)]
        finding = hits[0]
        assert finding["code"] == "truncated"
        assert finding["system"] == "gua"
        assert finding["segment"] == "卦辞"
        assert finding["severity"] == "advisory"
        # 定位要能修：引到哪、砍了什么，都写出来
        assert finding["quoted"] == "元亨。利牝马"
        assert finding["tail"] == "之贞。"
        assert (finding["quoted_chars"], finding["tail_chars"]) == (5, 2)
        assert "元亨" in finding["reason"] and "之贞" in finding["reason"]

    def test_the_same_card_does_not_report_not_verbatim(self, kun_charts):
        """两条判据互斥：截断的前提是"引到了"，所以那一条必须闭嘴。"""
        card = _card(KUN_CUT)
        findings = check_card(card, kun_charts)
        assert _kinds(findings, QUOTE_KIND) == []
        assert len(_kinds(findings, QUOTE_TRUNCATED_KIND)) == 1

    def test_a_quiet_card_stays_quiet(self, kun_charts):
        """引全了的卡一条引文 finding 都不该有（这张卡其余字段也是干净的）。"""
        card = _card("原话「元亨。利牝马之贞。」——顺着走、守着不动。")
        findings = check_card(card, kun_charts)
        assert _kinds(findings, QUOTE_TRUNCATED_KIND) == []
        assert _kinds(findings, QUOTE_KIND) == []

    def test_a_clause_boundary_stop_is_not_a_truncation(self, kun_charts):
        """短档：停在「。」上 = 节选整句。**但卦辞只引了 2 字，`not_verbatim` 照报**。"""
        findings = check_card(_card(KUN_CLAUSE), kun_charts)
        assert _kinds(findings, QUOTE_TRUNCATED_KIND) == []

    def test_the_card_must_be_anchored_to_the_system(self, kun_charts):
        """只挂八字锚点的卡没有义务抄卦辞（与 `not_verbatim` 同一条边界）。"""
        card = _card(KUN_CUT, anchor="[八字.日主.强弱=身强]")
        assert _kinds(check_card(card, kun_charts), QUOTE_TRUNCATED_KIND) == []
        assert _quote_problems(card, kun_charts) == []

    def test_nothing_given_means_nothing_judged(self, kun_charts):
        """原文表里没有这一卦（`available=false`）→ 没给过原文，判不了。"""
        charts = {"gua": {"texts": {"available": False}}}
        assert _kinds(check_card(_card(KUN_CUT), charts), QUOTE_TRUNCATED_KIND) == []

    def test_one_finding_per_source_not_per_system(self, fou_charts):
        """聚合口径：按**原文段**逐条报（修法不同），不像 `not_verbatim` 那样按体系一条。"""
        rows = quote_truncations(_quote_sources_for_segment(fou_charts)["gua"],
                                 FOU_MID_CUT)
        assert [row["label"] for row in rows] == ["卦辞"], rows
        # 爻辞（上九）在原文表里，但这一段没引它，所以它既不是截断也没有"没引到"的资格
        labels = [label for label, _q in _quote_sources_for_segment(fou_charts)["gua"]]
        assert "卦辞" in labels and len(labels) > 1


# ── 2. 三段式路径接线 ─────────────────────────────────────────────────────
class TestSegmentPathIsWired:
    def test_verdict_reports_the_truncation(self, kun_charts):
        hits = _kinds(_quote_findings("verdict", KUN_CUT, kun_charts), QUOTE_TRUNCATED_KIND)
        assert len(hits) == 1, hits
        assert hits[0]["quoted"] == "元亨。利牝马"
        assert hits[0]["tail"] == "之贞。"

    def test_reason_reports_it_too(self, kun_charts):
        hits = _kinds(_quote_findings("reason", KUN_CUT, kun_charts), QUOTE_TRUNCATED_KIND)
        assert len(hits) == 1

    def test_advice_and_form_are_outside_the_scope(self, kun_charts):
        """与 `not_verbatim` 同一段范围（`QUOTE_SEGMENTS`）：建议段引半句是常见写法。"""
        assert _kinds(_quote_findings("advice", KUN_CUT, kun_charts),
                      QUOTE_TRUNCATED_KIND) == []
        assert _kinds(_quote_findings(ev.SEG_FORM, KUN_CUT, kun_charts),
                      QUOTE_TRUNCATED_KIND) == []

    def test_the_long_band_still_reports_at_a_comma(self, meng_charts):
        """长档（≥15 字）不看断点：真样本那一刀就切在逗号上，它仍然是掐断。"""
        hit = quote_truncation(MENG_GUACI, MENG_CLAUSE_CUT)
        assert hit is not None
        assert hit["quoted"].endswith("再三渎")
        assert hit["tail"] == "，渎则不告。利贞。"
        hits = _kinds(_quote_findings("verdict", MENG_CLAUSE_CUT, meng_charts),
                      QUOTE_TRUNCATED_KIND)
        assert len(hits) == 1, hits


# ── 3. 出口：quality 桶 + advisory，不降级 ─────────────────────────────────
class TestExit:
    def test_it_is_a_trust_finding(self):
        """读者拿半句回原文查、查不到 → 它与 `quote:mismatch` 同一桶，点亮「· 待核」。"""
        assert is_trust_finding({"kind": QUOTE_TRUNCATED_KIND}) is True
        from engine.orchestrator.cards import STYLE_KINDS
        assert QUOTE_TRUNCATED_KIND not in STYLE_KINDS, \
            "截断不是 quote:not_verbatim 那种「没有对不上的东西」的情形"

    def test_it_is_advisory_and_spends_no_rewrite(self):
        """P5-38 的血账：引用类度量不许触发重写。"""
        from engine.orchestrator.answer import ADVISORY_KINDS, _Flag, _close_segment

        assert QUOTE_TRUNCATED_KIND in ADVISORY_KINDS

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
        charts = {"gua": {"texts": {"available": True, "guaci": KUN_GUACI,
                                    "yaoci": []}}}
        events = list(_close_segment(writer, "verdict", {"verdict": KUN_CUT_SEGMENT},
                                     {}, charts, _Tier(), flag))
        assert writer.calls == [], "advisory 判据花掉了重写预算"
        assert flag.value is False, "advisory 不许让整份解读降级"
        assert events[0].data["status"] == "warn"
        assert QUOTE_TRUNCATED_KIND in [item["kind"] for item in events[0].data["detail"]]

    def test_it_is_not_fatal_for_the_segment(self, kun_charts):
        from engine.orchestrator.answer import _is_fatal

        findings = check_segment("verdict", KUN_CUT_SEGMENT, kun_charts)
        assert _kinds(findings, QUOTE_TRUNCATED_KIND), "构造失败：本段应当报截断"
        assert _is_fatal(findings) is False

    def test_degraded_stays_false_on_the_card_path(self, kun_charts):
        """卡片路径：`degraded` 只看整篇级 fatal，逐卡 quality 不改它。"""
        from engine.orchestrator.answer import stream_cards

        text = ("<<<洞察>>>\n这一卦说的是先顺着来。\n<<<主题>>>\n"
                "## 先别急着动\n金句：先看清楚，再动。\n"
                f"观察：{KUN_CUT}\n场景：\n- 收到那条消息，你先写了三行又全删了\n"
                "- 你跟自己说再等等看\n"
                "张力：这让你少犯错，但也把主动权交到对方手里。\n"
                "尝试：今晚把想说的话写成一条草稿，不发送。\n"
                "反思：你在等的是时机，还是等别人先动？\n依据：[卦.本卦=坤]\n"
                "<<<边界>>>\n- 这一卦只回答你问的这件事。\n")

        class _Writer:
            def stream_cards(self, ctx):
                yield text

        generator = stream_cards(_Writer(), {}, charts=kun_charts)
        while True:                      # 驱动到 StopIteration 才拿得到生成器的返回值
            try:
                next(generator)
            except StopIteration as stop:
                _text, degraded, facts, _doc = stop.value
                break
        assert degraded is False, "advisory 的引文判据把整份卡片降级了"
        assert facts["cards"] >= 1
        assert facts["quote_truncations"] >= 1, "metrics 里要能数到这次截断"


# ── 4. 短档：反例（不许判成截断的那些形状） ────────────────────────────────
class TestShortShortIsNotTruncation:
    """「只引半句」里有一类**不是**掐断：它连"引到了"都不成立。

    截断的前提是"引过"（`quote:not_verbatim` 的对立面）。13 字里引 4 个字连
    `QUOTE_RATIO`(0.6) 都过不去，那归 `quote:not_verbatim`（"一句原话都没照抄"）
    管，不是"掐掉尾巴"。这条界线是判据能站住的地基：没有它，"只引了开头一句"
    与"掐了尾巴"就再也分不开，而前者是契约允许的写法（`gua_cards.md:59`）。
    """

    def test_fou_first_clause_only_is_not_a_truncation(self):
        assert len(_compact(FOU_GUACI)) == 13
        assert quote_match._quote_hit(FOU_GUACI, FOU_HALF_CLAUSE)[0] is False
        assert quote_truncation(FOU_GUACI, FOU_HALF_CLAUSE) is None

    def test_and_it_lands_in_the_other_judgment(self, fou_charts):
        """它的出口是 `not_verbatim`，不是 `truncated`——两条 finding 不会同时出现。"""
        findings = _quote_findings("verdict", FOU_HALF_CLAUSE, fou_charts)
        assert [finding["kind"] for finding in findings] == [QUOTE_KIND]

    def test_a_clause_boundary_stop_is_a_selection(self):
        """否卦引到「不利君子贞」为止（9/13 过线）：断在「，」上 → 节选整句，不报。"""
        assert quote_match._quote_hit(FOU_GUACI, FOU_CLAUSE_CUT)[0] is True
        covered = len(_compact("否之匪人不利君子贞"))
        assert FOU_GUACI[_raw_prefix_end(FOU_GUACI, covered)] in CLAUSE_MARKS
        assert quote_truncation(FOU_GUACI, FOU_CLAUSE_CUT) is None

    def test_a_whole_clause_source_at_two_chars_is_still_not_judged(self):
        """「利贞」2 字：短段只能"证明引过"，不能当"没引全"的证据（旧边界没动）。"""
        assert quote_truncation("利贞", "大壮卦辞「利贞」——该硬的时候硬。") is None

    def test_a_one_character_tail_is_not_enough(self):
        """尾巴只有 1 个字：与"句尾收笔"分不开，短档下限是 2（`QUOTE_SHORT_TAIL`）。"""
        body = "原文说「元亨。利牝马之」，顺着的都合适。"
        covered = len(_compact("元亨利牝马之"))
        assert len(_compact(KUN_GUACI)) - covered == 1
        assert KUN_GUACI[_raw_prefix_end(KUN_GUACI, covered)] in "贞"      # 句中，不是句读
        assert quote_truncation(KUN_GUACI, body) is None

    def test_the_tail_re_quoted_later_still_excuses_it(self):
        """短档的"选引"也豁免（闸门 4 退化成"整条尾巴都要出现"）。"""
        body = "卦辞「否之匪人，不利君子」……后半句「贞，大往小来」才是落点。"
        assert quote_truncation(FOU_GUACI, body) is None


# ── 5. 短档的分界与阈值是算出来的，不是拍的 ────────────────────────────────
class TestShortBandIsNotARatio:
    def test_the_boundary_is_the_arithmetic_of_the_old_gates(self):
        """15 这个数由旧口径自己决定：`len - ceil(0.6×len) >= 6` 的最小解。"""
        assert (QUOTE_SHORT_CHARS, QUOTE_SHORT_TAIL) == (15, 2)
        assert QUOTE_RATIO == 0.6 and QUOTE_MIN_CHARS == 6
        reachable = [size for size in range(6, 30)
                     if size - math.ceil(size * QUOTE_RATIO) >= QUOTE_MIN_CHARS]
        assert min(reachable) == QUOTE_SHORT_CHARS
        assert all(size - math.ceil(size * QUOTE_RATIO) < QUOTE_MIN_CHARS
                   for size in range(QUOTE_MIN_CHARS, QUOTE_SHORT_CHARS))

    def test_the_corpus_gap_is_real(self):
        """`yijing.json` 的实测分布：67% 的原文落在旧口径判不到的那一档。

        数来自 `_tools/_scratch/p545_cuts.py`；这里只钉"这一档不是边角料"，
        原文条数与爻名剥除口径都从数据层现算。
        """
        import io
        import json
        import pathlib

        root = pathlib.Path(__file__).resolve().parent.parent
        data = json.load(io.open(root / "engine/gua/data/yijing.json", encoding="utf-8"))
        sizes: list[int] = []
        for item in data["hexagrams"]:
            if item.get("guaci"):
                sizes.append(len(_compact(item["guaci"])))
            for line in item.get("lines") or []:
                text = str(line).strip()
                hit = quote_match.YAO_LABEL_RE.match(text)
                if hit:
                    text = text[hit.end():].strip()
                if text:
                    sizes.append(len(_compact(text)))
        judged = [size for size in sizes if size >= QUOTE_SHORT_CHARS]
        blind = [size for size in sizes if QUOTE_MIN_CHARS <= size < QUOTE_SHORT_CHARS]
        assert len(sizes) == 450
        assert len(blind) == 294, len(blind)
        assert len(judged) == 53, len(judged)
        assert len(blind) > len(judged), "旧口径能判的比判不了的还少——这就是要补的那一档"

    def test_a_ratio_threshold_cannot_separate_the_two_shapes(self):
        """引用率分不开"句中切断"与"句读处停下"：两个分布几乎重合，钉住这个事实。

        枚举 450 条真原文的每一个可判断点（过闸门 1、过尾巴下限），按断点是否紧跟
        句读分两类，比它们引用率的四分位。若哪天有人想"简单点，只看引用率"，
        这条测试会给出反例数字而不是一句"感觉更简单"。
        """
        import io
        import json
        import pathlib

        root = pathlib.Path(__file__).resolve().parent.parent
        data = json.load(io.open(root / "engine/gua/data/yijing.json", encoding="utf-8"))
        mid: list[float] = []
        clause: list[float] = []
        for item in data["hexagrams"]:
            sources = [str(item.get("guaci") or "")]
            for line in item.get("lines") or []:
                text = str(line).strip()
                hit = quote_match.YAO_LABEL_RE.match(text)
                sources.append(text[hit.end():].strip() if hit else text)
            for source in sources:
                want, size = _compact(source), len(_compact(source))
                if size < QUOTE_MIN_CHARS:
                    continue
                floor = QUOTE_SHORT_TAIL if size < QUOTE_SHORT_CHARS else QUOTE_MIN_CHARS
                for covered in range(1, size):
                    if covered < math.ceil(size * QUOTE_RATIO) or size - covered < floor:
                        continue
                    end = _raw_prefix_end(source, covered)
                    cut = source[end:end + 1]
                    bucket = clause if cut in CLAUSE_MARKS else mid
                    bucket.append(covered / size)
        assert mid and clause
        # 两个分布的中位数相差不到 0.02，最大值相同 —— 引用率做不了分离器
        assert abs(sorted(mid)[len(mid) // 2] - sorted(clause)[len(clause) // 2]) < 0.02
        assert round(max(mid), 3) == round(max(clause), 3) == 0.857
        # 而且"误报"这一侧不是边角：句读断点占了可判断点的三成以上
        assert len(clause) / (len(mid) + len(clause)) > 0.28
