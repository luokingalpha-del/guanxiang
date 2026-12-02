# -*- coding: utf-8 -*-
"""P5-40：**整篇级判据的出口** + **标记尖括号数的显式容错**。

两件事的共同点不是"判据缺了"，而是"判据/解析器都在，只是没人把结果用上"：

1. `cards.check_cards` 同时有逐卡（`check_card`）与整篇（卡数 / 洞察 / 边界 / 计划对账 /
   句式复用）两半，而 `answer.stream_cards` 只调了前者——`card:repeated_frame`、
   `plan:uniform` 这类整篇级判据**从来没被调用过**。
   实测样本 `g6_雷山小过` 全文「不是A，是B」用了 4 次（上限 2），改前一条 finding 都没出。
2. `segments` 的标记只认三个尖括号。`<<建议>>>`（左 2 右 3）这种写法认不出来，
   于是**整段建议被并进上一段**，而 `degraded=false`——读者看到结构崩了，
   系统认为一切正常。真实样本：`_tools/_scratch/baseline/z3_双子.json`。

## 修的方向是"让偏差可见"，不是"更宽容"

`<<X>>` 现在能解析了（`form:marker_two_angle` 就是那条偏差），但这条 finding
**不是 fatal**：那份解读是可读的，作废它是过度惩罚。
同样的口径用在整篇级判据上：骨架不对 ≠ 某句话说错，所以它们全部 advisory
（归属与逐条理由写在 `answer._doc_level_findings` 的 docstring 里）。

## 本文件的样本

- **z3 的形状**（两尖括号 + 建议并进上一段）：原样抄自真实样本的 `delta` 事件流
  （`z3_双子.json` 里 `verdict` + `reason` 两段拼起来就是模型的原始输出——
  旧解析器没认出 `<<建议>>>`，所以它连标记一起留在 `reason` 正文里）。
- g6 的句式复用：4 处「不是A，是B」全部来自 `g6_雷山小过.json` 的卡片字段。
"""
from __future__ import annotations

import pytest

from engine.orchestrator import events as ev
from engine.orchestrator import segments
from engine.orchestrator.answer import ADVISORY_KINDS
from engine.orchestrator.cards import Card, check_cards, marker_deviations, parse_cards

MARKER_KIND = "form:marker_two_angle"
FRAME_KIND = "card:repeated_frame"
PLAN_KIND = "plan:uniform"

# g6_雷山小过：四处「不是A，是B」的原文（分布在 observe / tension / 场景里，
# 见 `_tools/_scratch/baseline/g6_雷山小过.json`）。上限是 `cards.FRAME_MAX=2`，
# 4 次远超——改前这条判据在卡片路径上一次都不会触发。
# 下面把它们铺到 3 张卡上：`frame_counts` 数的是整篇，字段位置不影响判据。
G6_FRAMES = [
    "最后不是不想搬，是累了。",
    "重量多半是钱、时间或人情上的加码，不是坏，是「比预想的大」。",
    "撑不住的人往往不是败在决定上，是败在中途没留余量。",
    "真正难的不是搬家那天，是周末没人约、生病没人搭把手的那种时刻。",
]

# z3_双子 的原始输出（两段 delta 原样拼起来）。
Z3 = """双子（05-21 至 06-21）整体运势的关键不是机会少，而是口子开太多。

你的太阳落在双子，属风元素、变动模式，守护星是水星[星座.太阳.元素=风][星座.太阳.形态=变动][星座.守护星=水星]，反应快、会表达、兴趣广是天然优势[星座.特质=反应快,会表达,兴趣广]。盲点在于同时开太多口子，每个都只挖了一铲[星座.盲点=同时开太多口子，每个都只挖了一铲]，运势上的卡点多半来自收尾而非起步。这是太阳星座的通用解读，不是你的本命盘[星座.太阳.星座=双子]。
<<建议>>>
1. [12 月 2 日至 12 月 8 日] 把手上所有在推进的事列成一张清单，只留 2 件标为"本周必交付"，其余写明搁置到哪一天（自检：清单上标"必交付"的条目不超过 2 条）
   依据：盲点=口子开太多
2. [12 月 9 日至 12 月 15 日] 挑其中 1 件，每天固定 30 分钟只做它，连续 5 天，第 5 天看它是否比上周更接近完成（自检：能说出这 5 天各推进了哪一步）
   依据：变动模式需外部节奏约束
3. [12 月 16 日前] 找一个人把你在做的两件事讲 5 分钟，讲完记下对方复述的版本，看是否和你以为的一致（自检：对方复述里有没有你没想到的偏差）
   依据：水星守护，表达即校验
"""


# ---------------------------------------------------------------- 构造器


def _card(title: str, takeaway: str, scenes: int = 2) -> Card:
    return Card(
        title=title,
        takeaway=takeaway,
        observe=f"{title}这件事上，你开口前会先把自己筛一遍。",
        scenes=[f"{title}的第 {index + 1} 个场面" for index in range(scenes)],
        tension=f"{title}能让你少犯错，代价是主动权交到对方手里。",
        attempt=f"今晚为{title}写一条草稿，不发送。",
        reflect=[f"{title}：你在等的时机，还是等别人先动？"],
        anchors=["[八字.日主=乙]"],
    )


def _block(card: Card) -> str:
    lines = [f"## {card.title}", f"金句：{card.takeaway}", f"观察：{card.observe}", "场景："]
    lines += [f"- {scene}" for scene in card.scenes]
    lines += [f"张力：{card.tension}", f"尝试：{card.attempt}"]
    lines += [f"反思：{question}" for question in card.reflect]
    lines += [f"依据：{card.anchors[0]}"]
    return "\n".join(lines) + "\n"


def _doc_text(cards: list[Card], *, insight: str = "这事不是不能动，是你在等一个开场。",
              plan: str = "", boundary: bool = True) -> str:
    """整份卡文本（`<<<洞察>>>` / `<<<计划>>>` / `<<<主题>>>` / `<<<边界>>>`）。"""
    text = f"<<<洞察>>>\n{insight}\n\n"
    if plan:
        text += f"<<<计划>>>\n{plan}\n\n"
    text += "<<<主题>>>\n" + "\n".join(_block(card) for card in cards)
    if boundary:
        text += "<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n"
    return text


class _ChunkWriter:
    """只吐固定文本的假写手（测编排，不测模型）。"""

    name = "fake"

    def __init__(self, body: str, size: int = 11) -> None:
        self.body = body
        self.size = size

    def stream_cards(self, ctx: dict):
        for index in range(0, len(self.body), self.size):
            yield self.body[index:index + self.size]


class _SegmentWriter:
    """三段路径的假写手：**用真的 `SegmentParser` 切**（与 `LLMWriter.stream` 同构）。

    偏差要由写手交出去（`marker_deviations`），所以这里不能直接 yield 段名——
    那会把"标记解析"这一环整个跳掉，而这正是本文件要测的东西。
    """

    name = "fake"

    def __init__(self, body: str, size: int = 13) -> None:
        self.body = body
        self.size = size

    def stream(self, ctx: dict):
        parser = segments.SegmentParser()
        for index in range(0, len(self.body), self.size):
            for seg, text in parser.feed(self.body[index:index + self.size]):
                yield seg, text
        for seg, text in parser.flush():
            yield seg, text
        self.marker_deviations = list(parser.deviations)

    def rewrite(self, seg, text, findings, ctx):
        """advisory 不该触发重写；真被调到就返回空串（"没改成"，调用方保留原文）。"""
        return ""


def _run_cards(body: str, charts: dict | None = None) -> tuple[list, tuple]:
    from engine.orchestrator.answer import stream_cards

    charts = charts or {}
    generator = stream_cards(_ChunkWriter(body), {"charts": charts,
                                                  "focus_label": ""}, charts=charts)
    out: list = []
    while True:
        try:
            out.append(next(generator))
        except StopIteration as stop:
            return out, stop.value


def _run_segments(body: str) -> tuple[list, tuple]:
    from engine.orchestrator.answer import stream_answer

    generator = stream_answer(_SegmentWriter(body), {"charts": {}}, charts={})
    out: list = []
    while True:
        try:
            out.append(next(generator))
        except StopIteration as stop:
            return out, stop.value


def _form_events(events: list) -> list:
    # `suggest` 事件的 `data` 是 list（`ev.suggest` 直接装条目），不是 dict
    return [event for event in events
            if isinstance(event.data, dict) and event.data.get("seg") == ev.SEG_FORM]


def _kinds(events: list) -> set[str]:
    return {finding.get("kind") for event in _form_events(events)
            for finding in (event.data.get("detail") or [])}


# ---------------------------------------------------------------- A：整篇级出口


class TestWholeDocFindingsReachTheStream:
    """改前这两条判据一次都不会触发：调用点只有逐卡的 `check_card`。"""

    def test_repeated_frame_is_reported(self):
        """g6 的形状：四处「不是A，是B」，远超上限 2。"""
        cards = [_card("表达", G6_FRAMES[0]), _card("关系", G6_FRAMES[1]),
                 _card("工作", G6_FRAMES[2])]
        # 第四处放进场景：判据量的是整篇，不只量金句
        cards[2].scenes.append(G6_FRAMES[3])
        events, _value = _run_cards(_doc_text(cards, insight="搬与不搬，这不是一道算术题，是一道承受力的题。"))
        assert FRAME_KIND in _kinds(events), [(e.type, e.data) for e in events]

    def test_plan_uniform_is_reported(self):
        """计划段：3 张卡都声明 3 条场景——连计划都没打算让形状不同。"""
        cards = [_card("表达", "先开口的人先赢一半。"),
                 _card("关系", "靠近是要花力气的。"),
                 _card("工作", "把话说清楚比说漂亮有用。")]
        events, _value = _run_cards(_doc_text(cards, plan="- 表达 | 3\n- 关系 | 3\n- 工作 | 3"))
        assert PLAN_KIND in _kinds(events), [(e.type, e.data) for e in events]

    def test_whole_doc_findings_do_not_degrade_the_reading(self):
        """整篇级判据是**骨架**判断，不是"某句话说错"：出提示，但整篇不作废。"""
        cards = [_card("表达", G6_FRAMES[0]), _card("关系", G6_FRAMES[1]),
                 _card("工作", G6_FRAMES[2])]
        events, value = _run_cards(_doc_text(cards, insight="搬与不搬，这不是算术题。"),
                                   charts={"gua": {}})
        _text, degraded, _facts, doc = value
        assert FRAME_KIND in _kinds(events)
        assert degraded is False, "整篇级 advisory 不该把这份解读判成降级"
        assert doc.get("cards"), "卡片内容仍在：判据只提示，不改内容"

    def test_the_whole_document_half_is_not_reported_twice(self):
        """逐卡那半自有出口（`card` 事件的 `style`/`blocked`），整篇检查不再报一遍。"""
        cards = [_card("表达", G6_FRAMES[0]), _card("关系", G6_FRAMES[1])]
        cards[1].takeaway = ""                      # 逐卡判据：card:no_takeaway
        doc = parse_cards(_doc_text(cards))
        whole_only = check_cards(doc, {}, per_card=False)
        assert {f["kind"] for f in whole_only}.isdisjoint({"card:no_takeaway"}), whole_only
        assert "card:no_takeaway" in {f["kind"] for f in check_cards(doc, {})}

    def test_whole_doc_half_keeps_the_judgements_it_owns(self):
        """`per_card=False` 只砍逐卡那半，整篇那半一条不少（防止开关把它一起关掉）。"""
        cards = [_card("表达", "先开口的人先赢一半。")]
        doc = parse_cards(_doc_text(cards, plan="- 表达 | 3\n- 关系 | 3",
                                    insight="", boundary=False))
        kinds = {f["kind"] for f in check_cards(doc, {}, per_card=False)}
        assert {PLAN_KIND, "shape:no_insight", "shape:no_boundary", "shape:card_count"} <= kinds, kinds

    def test_the_form_event_still_arrives_after_every_card(self):
        """整篇检查是整篇属性：必须在所有卡都发完之后才出。"""
        cards = [_card("表达", G6_FRAMES[0]), _card("关系", G6_FRAMES[1]),
                 _card("工作", G6_FRAMES[2])]
        events, _value = _run_cards(_doc_text(cards, insight="搬与不搬，这不是算术题。"))
        last_card = max(index for index, event in enumerate(events) if event.type == ev.CARD)
        form_index = next(index for index, event in enumerate(events)
                          if event.data.get("seg") == ev.SEG_FORM)
        assert form_index > last_card, [event.type for event in events]


# ---------------------------------------------------------------- B：标记容错


class TestMarkerAngleTolerance:
    def test_two_angles_still_split_the_segments(self):
        """`<<建议>>` 认成建议段——认，是这一轮的改动。"""
        buckets = segments.parse_segments("<<<结论>>>\n甲\n<<依据>>\n乙\n<<建议>>\n丙")
        assert buckets == {"verdict": "甲\n", "reason": "乙\n", "advice": "丙"}, buckets

    def test_the_deviation_is_recorded(self):
        parser = segments.SegmentParser()
        for chunk in ["<<<结论>>>\n甲\n", "<<建议>>\n1. [12 月 2 日] 做（自检：有）\n"]:
            parser.feed(chunk)
        parser.flush()
        assert [d["kind"] for d in parser.deviations] == [MARKER_KIND]
        finding = parser.deviations[0]
        assert finding["detail"] == "<<建议>>"
        assert finding["severity"] == "advisory"
        assert "左 2 个、右 2 个" in finding["reason"], finding["reason"]

    def test_mixed_angle_counts_are_reported_too(self):
        """真实样本是 `<<建议>>>`（左 2 右 3）——左右不等也算偏差。"""
        parser = segments.SegmentParser()
        parser.feed("甲\n<<建议>>>\n乙\n")
        parser.flush()
        assert [d["detail"] for d in parser.deviations] == ["<<建议>>>"]
        assert "左 2 个、右 3 个" in parser.deviations[0]["reason"]

    def test_the_contract_form_reports_nothing(self):
        parser = segments.SegmentParser()
        parser.feed("<<<结论>>>\n甲\n<<<依据>>>\n乙\n<<<建议>>>\n丙\n")
        parser.flush()
        assert parser.deviations == []

    def test_marker_split_across_chunks(self):
        """尖括号数放宽成区间之后，标记压在缓冲区末尾**不能提前消费**。

        否则 `<<<结论>>` 会先被吃掉，剩下的 `>` 漏进正文（chunk=1 时每个标记后面
        都残留一串 `>`，还凭空多报偏差）。这里逐字喂，钉住"逐字与整块结果相同"。
        """
        body = "甲<<<结论>>>乙<<<依据>>>丙<<<建议>>>丁"
        whole = segments.parse_segments(body)
        parser = segments.SegmentParser()
        chunks = []
        for char in body:
            chunks += parser.feed(char)
        chunks += parser.flush()
        assert "".join(text for _seg, text in chunks) == "甲乙丙丁"
        assert parser.deviations == []
        # 第一个标记之前的内容归结论段（`_push` 的既有口径），所以「甲」也在 verdict 里
        assert whole == {"verdict": "甲乙", "reason": "丙", "advice": "丁"}, whole

    def test_four_angles_are_parsed_and_reported(self):
        buckets = segments.parse_segments("<<<<结论>>>>\n甲")
        assert buckets == {"verdict": "甲"}, buckets
        parser = segments.SegmentParser()
        parser.feed("<<<<结论>>>>\n甲")
        parser.flush()
        assert [d["detail"] for d in parser.deviations] == ["<<<<结论>>>>"]


class TestTheZ3Shape:
    """固定用例：`<<建议>>>` + 建议并进上一段（真实样本 z3_双子）。"""

    def test_the_raw_sample_is_the_z3_shape(self):
        assert "<<<建议>>>" not in Z3
        assert "<<建议>>>" in Z3, "样本必须保留两尖括号的原始写法"

    def test_the_advice_reaches_the_reader_now(self):
        """改前：整段建议并进 `reason`，`suggest_items=0`、`degraded=false`。

        改后：建议条目解析出来（3 条），并且**报一条偏差**——不是静默容忍。
        """
        events, value = _run_segments(Z3)
        _joined, degraded, items = value
        assert len(items) == 3, [item.get("when") for item in items]
        assert degraded is False, "这份解读是可读的，不该判成降级"
        assert MARKER_KIND in {finding["kind"]
                              for finding in _form_events(events)[0].data["detail"]}

    def test_the_deviation_is_advisory_and_visible(self):
        events, _value = _run_segments(Z3)
        detail = _form_events(events)[0].data["detail"]
        finding = next(item for item in detail if item["kind"] == MARKER_KIND)
        assert finding["severity"] == "advisory"
        assert "已按「建议」段解析" in finding["reason"], finding["reason"]


class TestCardPathMarkers:
    def test_two_angle_card_marker_is_reported(self):
        """卡片路径的标记解析一直是容忍的——问题在容忍之后什么都不说。"""
        cards = [_card("表达", "先开口的人先赢一半。"), _card("关系", "靠近是要花力气的。"),
                 _card("工作", "把话说清楚比说漂亮有用。")]
        body = _doc_text(cards).replace("<<<主题>>>", "<<主题>>")
        events, _value = _run_cards(body)
        assert MARKER_KIND in _kinds(events), _kinds(events)
        assert len([event for event in events if event.type == ev.CARD]) >= 3, "卡照样切出来了"

    def test_the_contract_form_does_not_report_markers(self):
        cards = [_card("表达", "先开口的人先赢一半。"), _card("关系", "靠近是要花力气的。")]
        events, _value = _run_cards(_doc_text(cards))
        assert MARKER_KIND not in _kinds(events), _kinds(events)

    def test_marker_deviations_counts_both_sides(self):
        findings = marker_deviations("<<主题>>>\n## 甲\n<<<边界>>>\n- 一条\n")
        assert [f["detail"] for f in findings] == ["<<主题>>>"]
        assert "左 2 个、右 3 个" in findings[0]["reason"]


class TestItIsNotFatal:
    def test_the_kind_is_declared_advisory(self):
        """判成硬伤会让界面按硬伤处理（重写/降级）——它要的是被看见，不是被作废。"""
        assert MARKER_KIND in ADVISORY_KINDS

    def test_the_reason_says_which_segment_it_was_parsed_as(self):
        """偏差的后果要写出来：**已按建议段解析**——读者不用猜这份输出还能不能读。"""
        finding = segments.marker_deviation("建议", "<<建议>>", 2, 2)
        assert finding["kind"] == MARKER_KIND
        assert finding["severity"] == "advisory"
        assert finding["detail"] == "<<建议>>"
        assert "已按「建议」段解析" in finding["reason"], finding["reason"]

    def test_the_degraded_path_reports_no_double_bar(self):
        """解析不出卡时只有 `SEG_REASON` 一条黄条：`cards:none` 的后果已由 `degraded` 承担。"""
        events, value = _run_cards("这次模型没按格式输出，只有一段散文。")
        _text, degraded, _facts, _doc = value
        assert degraded is True
        assert _form_events(events) == [], [event.data for event in _form_events(events)]


@pytest.mark.parametrize("marker,opened,closed", [("<<洞察>>", 2, 2),
                                                  ("<<洞察>>>", 2, 3),
                                                  ("<<<<洞察>>>>", 4, 4)])
def test_every_deviation_says_what_it_saw(marker, opened, closed):
    """理由里必须写出**实际的**尖括号数：只说"写错了"没法照着改。"""
    finding = segments.marker_deviation("洞察", marker, opened, closed)
    assert f"左 {opened} 个、右 {closed} 个" in finding["reason"], finding["reason"]
    assert segments.ANGLE_OK == 3
