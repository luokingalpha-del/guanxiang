# -*- coding: utf-8 -*-
"""P5-56：整篇级 / 半份级**出口**的回归测试。

这一批不是"又发现一条判据没写"，而是同一个病（判据写了、出口没接通/接错）第三次出现：

- P5-40：`check_cards` 的整篇那一半**没被调用过** → `card:repeated_frame` / `plan:uniform`
  在产线一条都不出；
- P5-55：`internal_language` 不是没发，是**按逐卡发**（3 张卡 3 条同样的「· 待核」）；
- P5-56（本文件）：把两个模块的**全部** kind 盘一遍，钉住两件事
  ①「**产得出 ⇒ 一定在事件里**」（没有零出口的判据），
  ② 两条被点名的桶位决定（`judgment:unknown_id` 该让读者看见、`judgment:none` 不该）。

## 为什么用"集合等式"而不是逐条断言

逐条写 30+ 个 `assert kind in ...` 会漏掉"以后新加的判据忘了接出口"——而那正是这个病。
所以第二组测试的做法是：**拿触发面最广的一份合成文档**，把
`check_cards(per_card=True)`（逐卡 + 整篇，判据的全集）产出的 kind 集合，
与事件流里实际出现的 kind 集合**做差集**，断言差集为空。新加判据没接出口 → 立刻红。

口径里有两个**有意排除**（写清理由，不是放宽）：

1. `quality:internal_language`：逐卡/逐段那一份被**刻意摘掉**（P5-55：一份解读只报一条），
   它的出口是整篇那一条，所以它出现在 FORM 黄条里、不出现在 card 事件里。
   下面的断言按"整份恰好一条"来验，不按"逐卡必现"。
2. `cards:none`：解析不出卡时整份降级，这条 fatal 的出口是 `done.degraded`，
   不是任何一条 finding 通道（`tests/test_doc_level_checks.py` 已钉住那条路）。

## 与既有文件的分工

- `tests/test_doc_level_checks.py`：整篇那一半**是否被调用**（P5-40）；
- `tests/test_p555_internal_language_doc_level.py`：内部语言**收成一条**（P5-55）；
- 本文件：**出口矩阵**本身（有没有、在哪个桶、哪一族被豁免）。
"""
from __future__ import annotations

from engine.orchestrator import events as ev
from engine.orchestrator.answer import ADVISORY_KINDS, stream_cards
from engine.orchestrator.cards import (Card, check_cards, is_trust_finding, parse_cards)
from engine.orchestrator.segment_check import INTERNAL_LANGUAGE_KIND

FRAME_KIND = "card:repeated_frame"
FIELD_KIND = "form:identical_card_fields"
SHAPE_KIND = "form:identical_card_shape"
UNKNOWN_ID_KIND = "judgment:unknown_id"

# 三处「不是A，是B」→ 超过 `cards.FRAME_MAX=2`（g6 真实样本的同形）。
FRAMES = ["最后不是不想搬，是累了。",
          "不是坏，是「比预想的大」。",
          "往往不是败在决定上，是败在中途没留余量。"]


class _ChunkWriter:
    """只吐固定文本的假写手（测编排，不测模型）。"""

    name = "fake"

    def __init__(self, body: str, size: int = 11) -> None:
        self.body = body
        self.size = size

    def stream_cards(self, ctx: dict):
        for index in range(0, len(self.body), self.size):
            yield self.body[index:index + self.size]


def _run(body: str, charts: dict | None = None) -> tuple[list, tuple]:
    charts = charts or {}
    generator = stream_cards(_ChunkWriter(body), {"charts": charts,
                                                  "focus_label": ""}, charts=charts)
    out: list = []
    while True:
        try:
            out.append(next(generator))
        except StopIteration as stop:
            return out, stop.value


def _block(card: Card) -> str:
    lines = [f"## {card.title}", f"金句：{card.takeaway}", f"观察：{card.observe}", "场景："]
    lines += [f"- {scene}" for scene in card.scenes]
    lines += [f"张力：{card.tension}", f"尝试：{card.attempt}"]
    lines += [f"反思：{question}" for question in card.reflect]
    lines += [f"依据：{card.anchors[0] if card.anchors else ''}"]
    if card.judgments:
        # 契约要求的那一行（`theme_cards.md:183-188`）；不写它，`check_card` 就看不到
        # 这张卡挂过哪条判据，`judgment:unknown_id` 永远不触发。
        lines += [f"判据：{'、'.join(card.judgments)}"]
    return "\n".join(lines)


def _doc(cards: list[Card], *, insight: str = "这事不是不能动，是你在等一个开场。",
         plan: str = "", boundary: bool = True) -> str:
    text = f"<<<洞察>>>\n{insight}\n\n"
    if plan:
        text += f"<<<计划>>>\n{plan}\n\n"
    text += "<<<主题>>>\n" + "\n".join(_block(card) for card in cards)
    if boundary:
        text += "<<<边界>>>\n- 这张盘只说明倾向，不预测时间。\n"
    return text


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


def _event_kinds(events: list) -> set[str]:
    """事件流里出现的**全部** kind（三处卡片桶 + 两条 segment 桶）。"""
    kinds: set[str] = set()
    for event in events:
        data = event.data if isinstance(event.data, dict) else {}
        if event.type == ev.CARD:
            for bucket in ("quality", "style"):
                kinds |= {finding.get("kind") for finding in (data.get(bucket) or [])}
        elif event.type == ev.SEGMENT:
            kinds |= {finding.get("kind") for finding in (data.get("detail") or [])}
    return kinds


def _form_detail(events: list) -> list:
    return [finding for event in events
            if isinstance(event.data, dict) and event.data.get("seg") == ev.SEG_FORM
            for finding in (event.data.get("detail") or [])]


def _card_findings(events: list) -> dict[str, list[str]]:
    """每张卡的 kind 落在哪个桶（`quality` / `style`；`blocked` 只有 reason，单列）。

    流式阶段与收尾阶段会**各发一次同一张卡**（`stream_cards` 收尾重发），客户端按
    `index` 覆盖——所以这里也按 index 覆盖，只留最后一次，否则条数会翻倍。
    """
    by_index: dict[int, dict] = {}
    for event in events:
        if event.type == ev.CARD:
            by_index[event.data.get("index")] = event.data
    out: dict[str, list[str]] = {}
    for data in by_index.values():
        for bucket in ("quality", "style"):
            for finding in (data.get(bucket) or []):
                out.setdefault(finding["kind"], []).append(bucket)
        if data.get("blocked"):
            out.setdefault("<blocked>", []).extend(data["blocked"])
    return out


# 判据索引的最小一条：`judgment_cards.card_of` 要 id / claim / evidence.text 三样齐全。
# 有它，`check_card` 才会区分"这张卡挂了真判据"与"挂了一条本会话没有的判据"。
KNOWN_KNOWLEDGE = [{
    "id": "zw.tianji.guanlu",
    "claim": "擅长把混乱的局面理成方案。",
    "evidence": {"text": "天机主谋略应变，作事有方", "book": "紫微斗數全書",
                 "paragraph": "卷一·問天機所主如何？"},
    "origin": {"verdict": "弱支持", "grade": "原典部分支持"},
}]
KNOWN_CHARTS = {"ziwei": {"knowledge": KNOWN_KNOWLEDGE}}


def _all_kinds(doc, body: str, events: list, charts: dict):
    """(判据产出的 kind 全集, FORM 事件**未截断前**的 finding 序列, 事件里见到的 kind)。

    `produced` 要包含三条来源，缺一条这个差集就测不到那一族：
    1. `check_cards(per_card=True)`：逐卡 + 整篇（`cards.py` 的全部判据）；
    2. `card_form.findings` / `field_findings`：只被 `answer._card_form_findings` 调用；
    3. `marker_deviations`：标记尖括号数（`segments.marker_deviation`）。
    `expected` 用**产线同一个函数**取，不另写一遍拼装顺序——否则测的是副本。
    """
    from engine.orchestrator.answer import _card_form_findings, _doc_level_findings
    from engine.orchestrator.cards import marker_deviations
    from engine.reading import card_form

    produced = {finding["kind"] for finding in check_cards(doc, charts)}
    produced |= {finding["kind"] for finding in card_form.findings(doc.cards)}
    produced |= {finding["kind"] for finding in card_form.field_findings(doc.cards)}
    produced |= {finding["kind"] for finding in marker_deviations(body)}
    produced -= {"cards:none"}
    # 逐卡发的内部语言**有意**不出现在 card 事件里，出口是整份那一条（P5-55）
    produced -= {INTERNAL_LANGUAGE_KIND}
    expected = [f for f in _doc_level_findings(doc, charts, "")
                if f.get("severity") != "fatal"]
    expected += _card_form_findings(doc, charts, body)
    return produced, expected, _event_kinds(events)


# ---------------------------------------------------------------- ① 没有零出口


class TestNoKindIsProducedWithoutAnOutlet:
    """**产得出的 kind，一定在事件里**（这是本批要防的那个病）。"""

    def test_every_produced_kind_reaches_an_event(self):
        """合成一份"什么都犯一点"的文档，逐个对账。

        触发面：3 张卡场景条数全同（`form:identical_card_shape`）、非空字段全同
        （`form:identical_card_fields`）、三处句式复用（`card:repeated_frame`）、
        计划三条全 3 条（`plan:uniform`）、缺金句 / 缺反思 / 只有 1 个场景（逐卡）、
        金句超长、张力只写一面、恐吓词、绝对化、通用句、反思预判最坏、
        洞察超 40 字 + 术语、缺边界、非契约标记（`form:marker_two_angle`）、
        内部语言（整份一条）。

        这份文档产出的整篇级 finding **超过 6 条**，所以顺带钉住 `ev.segment` 的
        `detail[:6]`（`events.py:139`）：差集里只允许出现"被 6 条上限截掉"的那几条——
        截断本身由下一个测试单独钉住。
        """
        cards = [_card("表达", FRAMES[0], scenes=3),
                 _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        # 逐卡判据各挂一条（同一张卡上放，避免互相影响形状）
        cards[1].takeaway = ""                                   # card:no_takeaway
        cards[1].reflect = []                                    # card:no_reflection
        cards[2].scenes = ["只有这一个场面", FRAMES[2]]           # 仍是 2 条，形状不变
        cards[2].takeaway = "金句" * 20                            # card:takeaway_too_long
        cards[2].tension = "这份敏感让你能提前感知到别人察觉不到的东西。"   # 只写能力面
        cards[2].observe = "注定躲不过，你一定会孤独终老，内心深处的危险。"  # harsh + generic
        cards[2].attempt = "你会永远这样下去，这是必然的。"          # absolute
        cards[2].reflect = ["万一失败了怎么办？"]                   # reflection:fear
        body = _doc(cards,
                    insight="你的第七宫里有很重的宫位与相位，这不是人际问题，是一个结构问题。",
                    plan="- 表达 | 3\n- 关系 | 3\n- 工作 | 3",
                    boundary=False).replace("<<<主题>>>", "<<主题>>")
        body += "另外，判据卡里的禄神一条 verdict 为「无对应」。\n"   # 内部语言（整份一条）
        events, value = _run(body, {"bazi": {}})

        doc = parse_cards(body)
        produced, expected, seen = _all_kinds(doc, body, events, {"bazi": {}})
        missing = produced - seen
        overflow = {f["kind"] for f in expected[6:]}
        assert missing <= overflow, {
            "missing": sorted(missing),
            "overflow": sorted(overflow),
            "produced": sorted(produced),
            "seen": sorted(seen),
        }
        assert len(expected) > 6, "这份样本必须撑破 6 条上限，否则上一条断言没测到截断"
        # 内部语言的整份一条必须恰好一条（不是被顺手删掉）
        internal = [f for f in _form_detail(events) if f.get("kind") == INTERNAL_LANGUAGE_KIND]
        assert len(internal) == 1, _form_detail(events)
        _text, degraded, _facts, _document = value
        assert degraded is False, "advisory 族不该把这份解读判成降级"

    def test_under_the_cap_every_kind_is_there(self):
        """**6 条以内**时是严格相等：这份文档没有东西被截断。"""
        cards = [_card("表达", FRAMES[0], scenes=3), _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        body = _doc(cards, boundary=False)
        events, _value = _run(body, {"bazi": {}})
        doc = parse_cards(body)
        produced, expected, seen = _all_kinds(doc, body, events, {"bazi": {}})
        assert len(expected) <= 6, [f["kind"] for f in expected]
        assert produced <= seen, {
            "missing": sorted(produced - seen),
            "produced": sorted(produced),
            "seen": sorted(seen),
        }

    def test_overflow_is_dropped_by_the_event_contract_not_by_a_filter(self):
        """超过 6 条时，事件里剩下的恰好是**产出的前 6 条**（顺序没被谁重排/丢弃）。"""
        cards = [_card("表达", FRAMES[0], scenes=3), _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        cards[2].tension = "这份敏感让你能提前感知到别人察觉不到的东西。"
        cards[2].observe = "注定躲不过，你会孤独终老。"
        body = _doc(cards, boundary=False, plan="- 表达 | 3\n- 关系 | 3\n- 工作 | 3",
                    insight="你的第七宫与第八宫之间有对分相位，这不是人际问题。")
        body += "判据卡里的禄神一条 verdict 为「无对应」。\n"
        events, _value = _run(body, {"bazi": {}})
        doc = parse_cards(body)
        _produced, expected, _seen = _all_kinds(doc, body, events, {"bazi": {}})
        detail = _form_detail(events)
        assert len(expected) > 6, [f["kind"] for f in expected]
        assert [f["kind"] for f in detail] == [f["kind"] for f in expected[:6]], \
            [f["kind"] for f in expected]

    def test_the_card_buckets_are_not_empty(self):
        """反向：合成文档确实把三条通道（quality/style/blocked）都撑起来了。

        没有这一条，上面那个差集在"什么都没产出"时也会绿。
        """
        cards = [_card("表达", FRAMES[0], scenes=3), _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        cards[0].anchors = []                     # card:no_anchor → blocked（fatal）
        cards[0].observe = "你会永远这样下去。"    # tone:absolute → style
        cards[1].anchors = ["[八字.日主=甲]"]      # 盘面里没有这个值 → quality（信任类）
        body = _doc(cards, plan="- 表达 | 3\n- 关系 | 3\n- 工作 | 3")
        events, _value = _run(body, {"bazi": {}})
        kinds = _card_findings(events)
        assert any("没有引用任何盘面字段" in reason
                   for reason in kinds.get("<blocked>", [])), kinds
        assert "style" in kinds.get("tone:absolute", []), kinds
        assert "quality" in kinds.get("anchor", []), kinds


# ---------------------------------------------------------------- ② P5-53 的两条


class TestTheTwoKindsP553Named:
    """「四卡字段全同 + 「不是A，是B」×3」到底出不出得去。

    结论（P5-56 盘查）：**两条都在 `type=segment seg=form` 的 detail 里**，
    但它们**不该**再给逐卡出口——4/4 份真样本都命中 `form:identical_card_fields`，
    逐卡挂上去就是"每份解读常驻一条"，正是 P5-32/P5-55 清掉的噪声。
    """

    def test_identical_card_fields_is_in_the_form_event(self):
        cards = [_card("表达", "一", scenes=2), _card("关系", "二", scenes=3),
                 _card("工作", "三", scenes=4)]
        events, _value = _run(_doc(cards))
        detail = _form_detail(events)
        kinds = {finding["kind"] for finding in detail}
        assert FIELD_KIND in kinds, detail
        finding = next(f for f in detail if f["kind"] == FIELD_KIND)
        assert finding["severity"] == "advisory"
        assert "非空字段完全一样" in finding["reason"]

    def test_repeated_frame_is_in_the_form_event(self):
        cards = [_card("表达", FRAMES[0]), _card("关系", FRAMES[1]),
                 _card("工作", FRAMES[2])]
        events, _value = _run(_doc(cards))
        assert FRAME_KIND in {finding["kind"] for finding in _form_detail(events)}

    def test_neither_kind_is_flooded_per_card(self):
        """逐卡那半不许再报这两条：它们量的是**整篇**的骨架，不是某张卡说错了。"""
        cards = [_card("表达", FRAMES[0], scenes=3), _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        events, _value = _run(_doc(cards))
        per_card = {finding["kind"] for event in events if event.type == ev.CARD
                    for bucket in ("quality", "style")
                    for finding in (event.data.get(bucket) or [])}
        assert per_card.isdisjoint({FIELD_KIND, SHAPE_KIND, FRAME_KIND}), per_card

    def test_both_reach_the_same_single_form_event(self):
        """一条 form 事件里能同时装下两条：整篇只报一次，不各发一条。"""
        cards = [_card("表达", FRAMES[0], scenes=3), _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        events, _value = _run(_doc(cards))
        forms = [event for event in events
                 if isinstance(event.data, dict) and event.data.get("seg") == ev.SEG_FORM]
        assert len(forms) == 1, [event.data for event in forms]
        kinds = {finding["kind"] for finding in forms[0].data["detail"]}
        assert {FIELD_KIND, SHAPE_KIND, FRAME_KIND} <= kinds, kinds
        assert forms[0].data["status"] == "warn"


# ---------------------------------------------------------------- ③ 桶位决定


class TestJudgmentUnknownIdIsTrust:
    """`judgment:unknown_id` 该让读者看见；`judgment:none` 不该（P5-56 定案）。"""

    def test_it_is_a_trust_finding(self):
        assert is_trust_finding({"kind": UNKNOWN_ID_KIND}), \
            "编造的判据 id 与 quote:truncated 同类：读者按它查不到东西"

    def test_it_reaches_the_quality_bucket_in_production(self):
        card = _card("表达", "先开口的人先赢一半。")
        card.anchors = ["[紫微.命宫=丑]"]
        card.judgments = ["zw.buCunZai.deTiaoMu"]     # 本会话没有这条
        body = _doc([card, _card("关系", "靠近是要花力气的。"),
                     _card("工作", "把话说清楚比说漂亮有用。")])
        events, _value = _run(body, KNOWN_CHARTS)
        buckets = _card_findings(events)
        assert "quality" in buckets.get(UNKNOWN_ID_KIND, []), buckets
        finding = next(f for event in events if event.type == ev.CARD
                       for f in (event.data.get("quality") or [])
                       if f["kind"] == UNKNOWN_ID_KIND)
        assert "编造出处" in finding["reason"]

    def test_judgment_none_stays_style(self):
        """反方向：模型还没学会写 `判据：` 行时，不许 3/3 张卡一起挂「· 待核」。"""
        assert not is_trust_finding({"kind": "judgment:none"})
        card = _card("表达", "先开口的人先赢一半。")
        card.anchors = ["[紫微.命宫=丑]"]
        body = _doc([card, _card("关系", "靠近是要花力气的。"),
                     _card("工作", "把话说清楚比说漂亮有用。")])
        events, _value = _run(body, KNOWN_CHARTS)
        buckets = _card_findings(events)
        assert set(buckets.get("judgment:none") or []) == {"style"}, buckets

    def test_the_whole_judgment_family_is_advisory(self):
        """桶换了一格，severity 没动：这两条都不该触发重写、更不该降级。"""
        from engine.orchestrator.cards import _judgment_problems

        card = _card("表达", "先开口的人先赢一半。")
        card.anchors = ["[紫微.命宫=丑]"]
        card.judgments = ["zw.buCunZai.deTiaoMu"]
        for finding in _judgment_problems(card, KNOWN_CHARTS):
            assert finding["severity"] == "advisory", finding


# ---------------------------------------------------------------- ④ 出口的全部四桶


class TestTheOutletSetIsWhatTheTableSays:
    """把"出口只有这四种"钉住：以后加第五种，这个测试会先红。"""

    def test_card_event_carries_exactly_three_buckets(self):
        events, _value = _run(_doc([_card("表达", "一"), _card("关系", "二"),
                                    _card("工作", "三")]))
        card = next(event for event in events if event.type == ev.CARD)
        assert {"quality", "style", "blocked"} <= set(card.data)
        # `quality`/`style`/`blocked` 是三条通道，不是三份拷贝：
        # 同一个 kind 只会出现在其中一条（失败的卡进 blocked，不再重复进 quality）。
        for bucket in ("quality", "style"):
            kinds = {finding["kind"] for finding in (card.data.get(bucket) or [])}
            assert kinds.isdisjoint(set(card.data.get("blocked") or []))

    def test_form_findings_are_all_advisory(self):
        """FORM 黄条这一族**不许**有 fatal：fatal 的出口是 `degraded`（另一条路）。"""
        cards = [_card("表达", FRAMES[0], scenes=3), _card("关系", FRAMES[1], scenes=3),
                 _card("工作", FRAMES[2], scenes=3)]
        events, _value = _run(_doc(cards, boundary=False))
        detail = _form_detail(events)
        assert detail, "这份文档应当产出至少一条整篇级 finding"
        assert all(finding["severity"] == "advisory" for finding in detail), detail

    def test_form_kinds_are_declared_advisory_to_the_rewriter(self):
        """`form:*` 与两条卡片形态判据必须在 `ADVISORY_KINDS` 里：否则会触发整份重写。"""
        for kind in (SHAPE_KIND, FIELD_KIND, "form:marker_two_angle"):
            assert kind in ADVISORY_KINDS, kind
