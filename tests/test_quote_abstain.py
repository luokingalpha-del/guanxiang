# -*- coding: utf-8 -*-
"""`quote:not_verbatim` 对**合规弃权**闭嘴（P5-48）：两条判据不许互相打架。

## 为什么这是"修矛盾"，不是"放宽判据"

P5-46 把 `依据：` 行改成必填二选一：抄一句原文，**或**写一句弃权语并给出理由。
契约改完之后，`quote:slot_missing` 对合规弃权闭嘴了，可 `quote:not_verbatim` 还在同一条
正文上说"一句原话都没照抄：要引就整句照抄"——它要求写手去做契约刚刚允许他不做的事。
实测（P5-47 A 臂 24 份，`_tools/_scratch/p548_replay.py`，改前/改后同一次跑出来）：

    改前：`quote:not_verbatim` 13 条，其中 **6 条**落在合规弃权的卡上（误报）
    改后：7 条，误报 **0** 条；`quote:slot_missing` 仍是 1 条（那一份是真不合规）

## 合规的标准只有一份

"合规弃权"的判定**不在这份文件里、也不在 `cards.py` / `segment_check.py` 里**：
`quote_match.slot_abstained()` 就是 `quote_slot()` 的是非题（同一条弃权语正则、同一套
"理由算不算给了"）。消费者若各写一半，两份实现必然漂移，而漂移之后两边都"看起来对"
（本仓为"两份裁剪逻辑"付过一次返工，见 `quote_match` 的模块说明）。

## 这份测试钉的六件事

1. `slot_abstained` 与 `quote_slot` 同源（五态逐一对照，不是另写一套）；
2. 既有判据的口径一个字没动（`quote_slot` 五态照旧、`quote_audit` 照旧判"没引到"）；
3. 卡片路径：合规弃权 → 不报 `not_verbatim`；不合规（没理由 / 空 / 只贴锚点）→
   **照报**，而且此时两条判据可以同时报（问的不是同一件事）；
4. 三段式路径：依据段合规弃权 → 不报；结论段不因依据段的弃权而免责（槽只长在依据段上）；
5. 出口与聚合口径没被顺手改掉（`quote_misses` 这个度量跟着 findings 走）；
6. 真实样本的形状（P5-47 A 臂 g1「慢半拍的路」那句弃权语）在真数据上不再报。

## 断言纪律：没有任何一条既有断言被改弱

改这一条**没有让任何既有测试变红**（全量 3402 passed / 7 skipped，与本批之前逐字相同）。
也就是说，旧口径下"弃权也报 `not_verbatim`"这件事**从来没有被断言过**——它只存在于真
样本里（上表那 6 条）。本文件的断言比旧行为**更强**：不合规的三种情形都不是只断言
"报了 `not_verbatim`"，而是同时断言"`slot_missing` 也报了、且 code 与理由对得上"；
合规的那种则同时断言"两条都不报、`quote_misses` 归零"。
"""

from __future__ import annotations

import pathlib

import pytest

from engine.orchestrator import segment_check
from engine.orchestrator.cards import QUOTE_KIND, Card, check_card, metrics, parse_cards
from engine.reading import quote_match
from engine.reading.quote_match import quote_audit, quote_slot, slot_abstained

SLOT_KIND = "quote:slot_missing"
ROOT = pathlib.Path(__file__).resolve().parents[1]

ANCHOR = "[卦.本卦=否]"

# P5-47 A 臂 g1「慢半拍的路」的依据行，**一字未改**（真样本的形状，不是手写的）。
P5_47_ABSTAIN = (f"{ANCHOR}，本盘无合适可引原文，原因：卦辞只讲否卦整体不通之象，"
                 "与\"节奏快慢\"这一层对不上，爻辞本盘为空（无动爻）。")
# 同一句只留弃权语、把理由砍掉：这是"不合规"的那一档。
ABSTAIN_NO_REASON = f"{ANCHOR}，本盘无合适可引原文。"
# 只贴锚点，既不引也不弃权：实测里写手最常见的形状。
ANCHOR_ONLY = f"{ANCHOR}"
# 一张没引到任何原文的卡／段正文（否卦卦辞与上九爻辞都对不上它）。
PARAPHRASE = "你最近总是把话咽回去，等一个绝对安全的时机，结果时机一直在别人手里。"


@pytest.fixture(scope="module")
def fou_texts() -> dict:
    """否卦的卦辞 + 上九爻辞，从数据层取（与生产同一份）。"""
    from engine.gua import texts as gua_texts

    return gua_texts.for_cast("否", [6])


@pytest.fixture(scope="module")
def gua_charts(fou_texts) -> dict:
    return {"gua": {"texts": fou_texts}}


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


def _card(body: str = PARAPHRASE, *, basis: str = "", anchors=(ANCHOR,)) -> Card:
    """一张"其余字段干净"的卡；`raw` 里带上依据行（生产里 `Card.raw` 就是整张卡）。"""
    return Card(title="要不要开口",
                takeaway="先看清楚，再动。",
                observe=body,
                scenes=["收到那条消息，你先写了三行又全删了", "你跟自己说再等等看"],
                tension="这让你少犯错，但也把主动权交到对方手里。",
                attempt="今晚把想说的话写成一条草稿，不发送。",
                reflect=["你在等的是时机，还是等别人先动？"],
                anchors=list(anchors),
                basis=basis,
                raw=f"{body}\n依据：{basis}" if basis else body)


def _kinds(findings: list[dict], kind: str) -> list[dict]:
    return [finding for finding in findings if finding.get("kind") == kind]


# ── 1. 同源：`slot_abstained` 就是 `quote_slot` 的是非题 ────────────────────
class TestSameSource:
    """合规弃权的定义只许长在 `quote_match` 里（`SLOT_ABSTAIN_RE` / `SLOT_REASON_RE`）。

    这一组是**同源证明**：五种状态逐一对照 `slot_abstained` 与 `quote_slot` 的结论。
    若哪天有人在消费者里另写一个"有弃权语就算"的判断，这里不会红——但下面
    `TestSingleImplementation` 会；两组一起才锁得住"只有一份实现"。
    """

    CASES = [("", "empty"),
             (P5_47_ABSTAIN, "abstained"),
             (ABSTAIN_NO_REASON, "abstain_no_reason"),
             (ANCHOR_ONLY, "no_quote_no_abstain")]

    def test_the_exemption_is_exactly_the_abstained_state(self, fou_texts):
        segments = [("卦辞", fou_texts["guaci"])]
        for text, state in self.CASES:
            assert quote_slot(text, segments)["state"] == state, text
            assert slot_abstained(text, segments) is (state == "abstained"), text

    def test_a_verbatim_quote_is_not_an_abstention(self, fou_texts):
        """引到了不算弃权——两条判据在"引到了"这一格上本来就一致（都不该报）。"""
        slot = f"{ANCHOR}，卦辞「{fou_texts['guaci']}」——不当人。"
        segments = [("卦辞", fou_texts["guaci"])]
        assert quote_slot(slot, segments)["state"] == quote_match.SLOT_QUOTED
        assert slot_abstained(slot, segments) is False

    def test_quote_slot_keeps_all_five_states(self, fou_texts):
        """既有判据的口径一个字没动：五态仍由 `quote_slot` 自己给。"""
        segments = [("卦辞", fou_texts["guaci"])]
        assert quote_match.SLOT_QUOTED == "quoted"
        assert quote_match.SLOT_ABSTAINED == "abstained"
        assert quote_match.SLOT_ABSTAIN_NO_REASON == "abstain_no_reason"
        assert quote_match.SLOT_DODGED == "no_quote_no_abstain"
        assert quote_match.SLOT_EMPTY == "empty"
        assert [quote_slot(text, segments)["state"] for text, _ in self.CASES] == \
            [state for _text, state in self.CASES]

    def test_quote_audit_still_says_the_quote_is_missing(self, fou_texts):
        """**豁免的是"报不报"，不是"有没有引"**：这条事实仍然成立。

        为什么这一条必须钉：合规弃权不是"引到了"，判据被豁免之后，"材料送出去、
        原话没抄回来"这件事仍然是真的——只是契约允许它发生，所以不再当问题报。
        """
        audit = quote_audit([("卦辞", fou_texts["guaci"])], PARAPHRASE)
        assert audit["judged"] is True and audit["quoted"] is False


# ── 2. 卡片路径 ───────────────────────────────────────────────────────────
class TestCardPath:
    def test_compliant_abstention_is_not_reported(self, gua_charts):
        """真样本的形状：正文没引、依据行写了弃权语＋理由 → 两条判据都闭嘴。"""
        findings = check_card(_card(basis=P5_47_ABSTAIN), gua_charts)
        assert _kinds(findings, QUOTE_KIND) == [], "契约允许弃权，不许再要求整句照抄"
        assert _kinds(findings, SLOT_KIND) == [], "弃权语带理由就是交代过了"

    def test_abstention_without_reason_reports_both(self, gua_charts):
        """不合规的弃权：两条判据**同时**报，而且它们说的不是同一件事。

        一条说"你没引"，一条说"你弃权没理由"——两个事实同时为真，不是重复报。
        """
        findings = check_card(_card(basis=ABSTAIN_NO_REASON), gua_charts)
        quotes = _kinds(findings, QUOTE_KIND)
        slots = _kinds(findings, SLOT_KIND)
        assert len(quotes) == 1 and len(slots) == 1, [f["kind"] for f in findings]
        assert slots[0]["code"] == "abstain_without_reason"
        assert "没给理由" in slots[0]["reason"]
        assert "一段原话都没照抄" in quotes[0]["reason"]
        assert quotes[0]["reason"] != slots[0]["reason"]

    def test_empty_basis_line_reports_both(self, gua_charts):
        """依据行空着：既没引、也没弃权，"空"不是弃权的一种。"""
        findings = check_card(_card(basis=""), gua_charts)
        assert len(_kinds(findings, QUOTE_KIND)) == 1
        slots = _kinds(findings, SLOT_KIND)
        assert len(slots) == 1 and slots[0]["code"] == "empty_slot"

    def test_a_dodging_basis_line_reports_both(self, gua_charts):
        """只贴锚点（实测里最常见的形状）：豁免对它不生效。"""
        findings = check_card(_card(basis=ANCHOR_ONLY), gua_charts)
        assert len(_kinds(findings, QUOTE_KIND)) == 1
        slots = _kinds(findings, SLOT_KIND)
        assert len(slots) == 1 and slots[0]["code"] == "no_quote_no_abstain"

    def test_the_exemption_is_per_system(self, gua_charts, bazi_chart):
        """引了卦辞不能替八字免责（与 `quote_audit` 的聚合口径同源）。

        依据行逐字引了卦辞、却对八字一个字没交代：卦那一侧该安静（引到了），
        八字那一侧该照报（既没引也没弃权）。
        """
        charts = {"gua": gua_charts["gua"], "bazi": bazi_chart}
        verdict = bazi_chart["day_master_strength"]["verdict"]
        quoted = f"{ANCHOR}，卦辞「{gua_charts['gua']['texts']['guaci']}」——不当人。"
        card = _card(anchors=(ANCHOR, f"[八字.日主.强弱={verdict}]"), basis=quoted)
        assert [finding["system"] for finding in _kinds(check_card(card, charts),
                                                        QUOTE_KIND)] == ["bazi"]

    def test_metrics_counts_the_abstaining_card_as_handled(self, gua_charts):
        """`quote_misses` / `quote_slot_missing` 跟着 findings 走，没有第二套口径。"""

        def doc(basis: str) -> str:
            return ("<<<洞察>>>\n你等的不是一个时机，是一个不用负责的理由。\n"
                    "<<<主题>>>\n## 要不要开口\n"
                    "金句：先看清楚，再动。\n"
                    "观察：你先写了三行，又全删了。\n"
                    "场景：\n- 收到那条消息，你先写了三行又全删了\n"
                    "- 你跟自己说再等等看\n"
                    "张力：这样能让你少犯错，但也把主动权交到对方手里。\n"
                    "尝试：今晚把想说的话写成一条草稿，不发送。\n"
                    "反思：你在等的是时机，还是等别人先动？\n"
                    f"依据：{basis}\n"
                    "<<<边界>>>\n- 这一卦只回答你问的这件事。\n")

        abstained = metrics(parse_cards(doc(P5_47_ABSTAIN)), doc(P5_47_ABSTAIN), gua_charts)
        dodged = metrics(parse_cards(doc(ANCHOR_ONLY)), doc(ANCHOR_ONLY), gua_charts)
        assert (abstained["quote_misses"], abstained["quote_slot_missing"]) == (0, 0)
        assert (dodged["quote_misses"], dodged["quote_slot_missing"]) == (1, 1)


# ── 3. 三段式路径 ─────────────────────────────────────────────────────────
class TestSegmentPath:
    def test_reason_segment_abstention_is_quiet(self, gua_charts):
        assert segment_check._quote_findings("reason", P5_47_ABSTAIN, gua_charts) == []
        assert segment_check._slot_findings("reason", P5_47_ABSTAIN, gua_charts) == []
        kinds = [finding["kind"] for finding in
                 segment_check.check_segment("reason", P5_47_ABSTAIN, gua_charts)]
        assert SLOT_KIND not in kinds and QUOTE_KIND not in kinds

    def test_reason_segment_without_a_reason_reports_both(self, gua_charts):
        quotes = segment_check._quote_findings("reason", ABSTAIN_NO_REASON, gua_charts)
        slots = segment_check._slot_findings("reason", ABSTAIN_NO_REASON, gua_charts)
        assert [finding["kind"] for finding in quotes] == [QUOTE_KIND]
        assert [finding["code"] for finding in slots] == ["abstain_without_reason"]

    def test_verdict_is_not_excused_by_the_slot(self, gua_charts):
        """**槽只长在依据段上**（`SLOT_SEGMENT`）：结论段不因依据段的弃权而免责。

        这是本批最需要写下来的边界：P5-46 把「依据」这一格定义在依据段
        （`SLOT_SEGMENT == "reason"`），结论段从来不是槽；三条出口判据也是逐段判的
        （`_quote_findings` 一次只看一段）。所以一段写在结论段里的弃权语，既不能替
        依据段交代，也不改变"结论段没抄原话"这个事实。
        """
        assert segment_check.SLOT_SEGMENT == "reason"
        assert len(segment_check._quote_findings("verdict", P5_47_ABSTAIN, gua_charts)) == 1
        assert segment_check._slot_findings("verdict", P5_47_ABSTAIN, gua_charts) == []

    def test_advice_is_still_outside_the_judged_segments(self, gua_charts):
        """建议段本来就不判：豁免不该在这上面多开一道口子。"""
        assert segment_check._quote_findings("advice", P5_47_ABSTAIN, gua_charts) == []


# ── 4. 真样本：P5-47 A 臂那句弃权语在真数据上不再报 ──────────────────────
class TestRealSampleShape:
    def test_the_p5_47_card_is_no_longer_a_miss(self, gua_charts):
        findings = check_card(_card(basis=P5_47_ABSTAIN), gua_charts)
        assert [finding["kind"] for finding in findings
                if str(finding.get("kind") or "").startswith("quote:")] == []

    def test_the_same_card_still_reports_when_the_abstention_is_gone(self, gua_charts):
        """同一张卡、同一段正文，把弃权语换回只贴锚点 → 立刻报。

        这条与上一条是**一对**：豁免只对"写了理由"的那一句生效，不是对这张卡生效。
        """
        findings = check_card(_card(basis=ANCHOR_ONLY), gua_charts)
        assert len(_kinds(findings, QUOTE_KIND)) == 1
        assert len(_kinds(findings, SLOT_KIND)) == 1


# ── 5. 只有一份实现（消费者不许自己判"算不算弃权"） ──────────────────────
class TestSingleImplementation:
    def test_both_consumers_go_through_the_same_function(self):
        for name in ("engine/orchestrator/cards.py", "engine/orchestrator/segment_check.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            assert "slot_abstained(" in source, name
            assert "SLOT_ABSTAIN_RE" not in source, f"{name} 里又写了一份弃权语正则"
            assert "SLOT_REASON_RE" not in source, f"{name} 里又写了一份理由判据"

    def test_the_helper_is_not_a_second_criterion(self):
        """它只读 `quote_slot` 的结论，不带自己的阈值（改了这里必须改那里）。"""
        import inspect

        source = inspect.getsource(slot_abstained)
        assert "quote_slot(" in source, "豁免必须问 `quote_slot`，不许自己判"
        assert "SLOT_ABSTAIN_RE" not in source and "re." not in source
