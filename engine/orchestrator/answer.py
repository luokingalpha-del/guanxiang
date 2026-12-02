"""三段式答案的生成循环（流式 + 逐段验收 + 失败段重写）。

**这是唯一一份**：对话框流程和"选择式"流程都调它。
先前这段逻辑长在 `machine.py` 里，产品形态改成"选择+推荐"后如果照抄一份，
两边的校验行为迟早会漂移——所以把它抽出来，让两条路径共用同一套判据。
"""

from __future__ import annotations

from typing import Iterator

from engine.common.errors import EngineUnavailableError, describe
from engine.orchestrator import events as ev
from engine.orchestrator.segment_check import check_segment, parse_suggestions, summarize


class _Flag:
    """降级标记。用可变对象在生成器之间传，避免把 `nonlocal` 玩成状态机。"""

    __slots__ = ("value",)

    def __init__(self) -> None:
        self.value = False


def stream_cards(writer, ctx: dict, *, charts: dict | None = None,
                 tier=None) -> Iterator[ev.Event]:
    """主题卡路径：边收边切卡，一张卡写完就发出去。

    为什么不是"段切换时校验"（`stream_answer` 那套）：卡路径没有段，
    校验的最小单位是**一张卡**——它自带五个字段和一行锚点，够了。

    切卡时机：一张卡只有**下一张卡的头**或 `<<<边界>>>` 出现时才算写完。
    否则最后那张会以"半张卡"的形式先发出去，用户看着它慢慢长出来——
    流的应该是"卡一张张出现"，不是"卡里的字一个个长"。

    降级：整份跑完仍解析不出卡（模型跑题/被截断）→ `degraded=True`，
    原文当一段散文发出去，**不假装有卡**。
    """
    charts = charts if charts is not None else (ctx.get("charts") or {})
    from engine.orchestrator.cards import (MARK_BOUNDARY, card_range, check_card, metrics,
                                          parse_cards)
    limit = card_range(charts)[1]

    text = ""
    sent_cards = 0
    sent_insight = 0
    # 已经发出去的卡长什么样：收尾时只补发**内容变过**的那些
    sent_signature: dict[int, tuple] = {}
    try:
        for chunk in writer.stream_cards(ctx):
            text += chunk
            doc = parse_cards(text)
            # 洞察先逐字冒出来：读者第一眼要的是"它说中了我"，不是等 40 秒
            if doc.insight and len(doc.insight) > sent_insight:
                yield ev.delta(ev.SEG_VERDICT, doc.insight[sent_insight:])
                sent_insight = len(doc.insight)
            sealed = MARK_BOUNDARY in text
            ready = len(doc.cards) if sealed else max(len(doc.cards) - 1, 0)
            ready = min(ready, limit)           # 契约上限：多写的直接不发
            while sent_cards < ready:
                candidate = doc.cards[sent_cards]
                # 只挡"还没写完"的卡：字段没到齐就发，界面上会先出现一张半张卡
                # （实测见过「尝试：空」），然后被最终版本覆盖——闪一下比晚一点更糟。
                # **内容提示不挡**：张力只写一面、缺金句这类 advisory 是"写完但可以更好"，
                # 拿它们当门槛的后果是整篇卡都留到最后一次性冒出来（实测过）。
                if _incomplete(candidate):
                    break
                yield _card_event(candidate, sent_cards, charts, check_card)
                sent_signature[sent_cards] = _signature(candidate)
                sent_cards += 1
    except EngineUnavailableError as exc:
        yield ev.error(**describe(exc))
        return "", True, {}, {}

    doc = parse_cards(text)
    # 契约是 3–5 张。模型偶尔写到 8 张（实测两轮里见过一次），
    # 那不是"更丰富"，是把一个领域拆成三份说——正是"全领域覆盖"那条反模式。
    # 只展示前 5 张，并把"多写了几张"写进边界：删的是它多写的，不是它写对的。
    extra_cards = max(len(doc.cards) - limit, 0)
    if extra_cards:
        doc.cards = doc.cards[:limit]
    # 收尾：**用最终文档把所有卡重发一遍**。流式过程中切出来的卡可能是
    # "字段还没到"的版本（模型先写标题再补内容），前端按 index 覆盖，
    # 所以重发既安全又能保证「页面看到的」与「自检量的」是同一份东西。
    for index, card in enumerate(doc.cards):
        # 没发过的必须发（哪怕自检有 findings：卡片带标注比整张消失好）；
        # 发过且一字未改的不重发——事件数与卡数要能对上。
        if index in sent_signature and sent_signature[index] == _signature(card):
            continue
        yield _card_event(card, index, charts, check_card)
        sent_signature[index] = _signature(card)
    # 这里原来还有一个 `while sent_cards < len(doc.cards)` 的"补齐"循环。
    # 它是死代码：上面的 for 已经把每个 index 都处理过，但**不推进 sent_cards**，
    # 所以只要流式阶段一张卡都没发（例如每张卡都带 advisory），while 就会把
    # 全部卡再发一遍——事件数是卡数两倍（docs/55 §8 实测）。删掉。
    sent_cards = len(doc.cards)
    boundary = list(doc.boundary)
    if extra_cards:
        boundary.append(f"这次模型多写了 {extra_cards} 张卡，已按契约只展示前 {limit} 张。")
    if boundary:
        yield ev.boundary(boundary)

    facts = metrics(doc, text, charts)
    # 原始张数单独记：报告里"这次写了 8 张、展示了 5 张"要能对上
    facts["cards_written"] = len(doc.cards) + extra_cards
    # 发出去的张数：它与 `cards` 不等就说明有卡没能渲染到页面上（实测见过一次 5/4）
    facts["cards_emitted"] = len(sent_signature)
    degraded = not doc.cards
    if degraded:
        if text.strip():
            yield ev.reply(text.strip(), kind="note")
        yield ev.segment(ev.SEG_REASON, status="warn",
                         why="这次没按主题卡格式输出，下面是原始文本")
    return text, degraded, facts, doc.to_dict()


# 契约「3–5 张」的上限：一张卡是一个主题，超过五张不是更丰富，是拆碎了说
CARD_LIMIT = 5


def _incomplete(card) -> bool:
    """卡片是否还"没写完"：字段缺、没锚点、场景不够。

    只看结构，不看语气/内容提示——那些是写完之后的评价，不该挡住流式。
    """
    from engine.orchestrator.cards import REQUIRED_FIELDS, SCENE_MIN
    if not card.anchors or len(card.scenes) < SCENE_MIN:
        return True
    return any(not getattr(card, {"观察": "observe", "场景": "scenes", "张力": "tension",
                                  "尝试": "attempt"}[name]) for name in REQUIRED_FIELDS)


def _signature(card) -> tuple:
    """卡的指纹：标题 + 各字段 + 锚点。用来判断"这张卡收尾时要不要重发"。"""
    return (card.title, card.observe, tuple(card.scenes), card.tension,
            card.attempt, tuple(card.reflect), tuple(card.anchors))


def _card_event(card, index: int, charts: dict, check_card) -> ev.Event:
    """一张卡 + 它自己的自检结果。fatal 的卡也发，但把原因写进 `blocked`：
    少一张卡比"整篇没了"好，界面会把它标成待核。"""
    from engine.orchestrator.evidence import explain

    findings = check_card(card, charts)
    return ev.card({**card.to_dict(),
                    # 溯源层：锚点翻成人话，相位补容许度（只有完整盘面里有）
                    "evidence": explain(card.anchors, charts),
                    "quality": [{"kind": f["kind"], "reason": f["reason"]}
                                for f in findings if f["severity"] != "fatal"],
                    "blocked": [f["reason"] for f in findings
                                if f["severity"] == "fatal"]},
                   index=index)


def stream_answer(writer, ctx: dict, *, charts: dict | None = None,
                  tier=None) -> Iterator[ev.Event]:
    """边流边校验。生成器**返回值**是 `(全文, 是否降级)`，用 `yield from` 接。

    只在一个时刻校验：**段切换的时候**。逐 token 校验判断不了"这句话有没有用到锚点值"，
    等全文又违背流式的意义——段是这两种极端之间唯一可用的粒度。
    """
    charts = charts if charts is not None else (ctx.get("charts") or {})
    flag = _Flag()
    buffers: dict[str, str] = {}
    current: str | None = None

    try:
        for seg, chunk in writer.stream(ctx):
            if not chunk:
                continue
            if current is None:
                current = seg
                buffers.setdefault(seg, "")
            elif seg != current:
                yield from _close_segment(writer, current, buffers, ctx, charts, tier, flag)
                current = seg
                buffers.setdefault(seg, "")
            buffers[seg] = buffers.get(seg, "") + chunk
            yield ev.delta(seg, chunk)
    except EngineUnavailableError as exc:
        yield ev.error(**describe(exc))
        return "", True, []

    if current is not None:
        yield from _close_segment(writer, current, buffers, ctx, charts, tier, flag)

    # 全文拼好之后跑一次形态检查（整篇属性，分不出段）。只出 advisory：
    # 不改内容、不消耗重写预算、不降级——它回答的是「能不能扫读」，不是「值对不对」。
    joined = "\n".join(buffers.get(seg, "") for seg in ev.SEGMENTS if buffers.get(seg))
    form_findings = check_segment(ev.SEG_FORM, joined, charts, deep=False)
    if form_findings:
        yield ev.segment(ev.SEG_FORM, status="warn",
                         why=summarize(form_findings), detail=form_findings)

    advice = buffers.get("advice", "")
    items = parse_suggestions(advice)
    if items:
        yield ev.suggest(items)
    elif advice:
        flag.value = True             # 建议段没解析出合格条目 → 不假装有建议

    return joined, flag.value, items


# 提示级问题：不判死、不重写、不降级，只让界面标一条黄提示。
# 这些是**格式判断**（字数、分层、有没有写分歧），不是事实错误；
# 用它们换一次整段重写，实测会把 1600 字的四层依据压成更短的一段——越修越薄。
ADVISORY_KINDS = {"quality:thin_reason", "quality:unstructured_reason",
                  "quality:missing_counter", "quality:prose_reason",
                  "quality:long_bullets",
                  # 形态（P5-25）：节数/分点/加粗/emoji/对照写法，全是「怎么排」。
                  # 判成硬伤会让报告为排版重写，实测越修越薄。
                  "form:too_few_sections", "form:section_without_bullets",
                  "form:too_many_bullets", "form:bullet_too_long",
                  "form:too_many_bold", "form:bold_without_explanation",
                  "form:emoji_in_body", "form:contrast_without_form",
                  "form:too_many_meta_openers"}


def _is_advisory(finding: dict) -> bool:
    return str(finding.get("kind") or "") in ADVISORY_KINDS


def _is_fatal(findings: list[dict]) -> bool:
    """哪些 findings 值得把整段/整篇作废。
    事实类必须作废：值错（`value_mismatch`）、盘面没这个对象（`entity`）——那是编造。
    结论空洞、巴纳姆空话也作废：那是产品的核心承诺。

    两类**形式问题**只记 warn、不作废：
    - `path_not_found`：模型把锚点字段名写错（写 `大运.当前.干支`，白名单只认
      `大运.当前`）。它引用的数据通常是真的、值也在盘里；因为一个字段名断句
      就把整份解读降级成裸盘面，用户拿到的是"什么都没有"，比一句别扭的引用糟得多。
    - `namespace_absent`：引用了本会话没排的体系（太阳星座模式下写 `[占星.上升…]`）。
      同理——值往往是对的（处女确实是处女），只是引错了数据源；该做的是让它改写成
      `[星座.…]`，而不是把整份报告作废（docs/34）。
    - 建议排版、总览超字数、锚点像盖章（真实模型只因句末多个「。」就被判死过）。
    """
    for f in findings:
        kind = str(f.get("kind") or "")
        if kind == "anchor":
            if f.get("code") in ("path_not_found", "namespace_absent"):
                continue
            return True
        if kind == "entity" or kind.startswith("safety"):
            return True
        # `quality:relation_verdict` 是合盘专属：产品承诺"不写关系结论"，
        # 与"结论空洞"同级——不是文风问题，是把没有依据的判断说成了结论（docs/36 §4）。
        if kind in ("quality:hollow_verdict", "quality:generic_claim",
                    "quality:relation_verdict"):
            return True
    return False


def _close_segment(writer, seg: str, buffers: dict, ctx: dict, charts: dict,
                   tier, flag: _Flag) -> Iterator[ev.Event]:
    text = buffers.get(seg, "")
    deep = bool(ctx.get("deep"))
    findings = check_segment(seg, text, charts, deep=deep)
    budget = getattr(tier, "rewrites", 0)
    rewriter = getattr(writer, "rewrite", None)

    # 提示级问题不花重写预算。重写的接口是"整段重写"，实测里它会把一段 1600 字、
    # 四层齐全的依据压成一段更短的文字——为了修格式反而丢内容，方向是反的。
    # 所以只有**事实类/风格硬伤**才进重写；结构提示只记 warn（界面上黄条），
    # 不改变已生成的内容，也不消耗重写次数。
    advisory = [f for f in findings if _is_advisory(f)]
    findings = [f for f in findings if not _is_advisory(f)]

    # 深版的依据段**不进重写**，只标 warn。两条实测：
    #   ① 1587 字四层 → 重写后约 900 字、层数掉到 2；
    #   ② 1472 字四层（16 个分点）→ 重写后 347 字、0 层、分点全丢。
    # 重写的接口是"整段重写"，它不知道四层契约，只能按"修掉这一句锚点"的口吻重写，
    # 于是结构被压平。结构是这个功能存在的理由，锚点只是其中一句的瑕疵——
    # 让界面标「待核」比偷偷换掉整段更诚实。
    allow_rewrite = not (deep and seg == "reason")

    if findings and budget > 0 and callable(rewriter) and allow_rewrite:
        try:
            fixed = rewriter(seg, text, findings, ctx)
        except EngineUnavailableError:
            fixed = ""
        if fixed:
            after = check_segment(seg, fixed, charts, deep=deep)
            buffers[seg] = fixed
            yield ev.corrected(seg, fixed, why=summarize(findings))
            if after:
                if _is_fatal(after):
                    flag.value = True
                yield ev.segment(seg, status="warn", why=summarize(after), detail=after)
            else:
                yield ev.segment(seg, status="ok")
            return
        if _is_fatal(findings):
            flag.value = True
        yield ev.segment(seg, status="warn", why=summarize(findings), detail=findings)
        return

    if findings:
        if _is_fatal(findings):
            flag.value = True
        yield ev.segment(seg, status="warn", why=summarize(findings), detail=findings)
        return

    if advisory:
        yield ev.segment(seg, status="warn", why=summarize(advisory), detail=advisory)
        return

    yield ev.segment(seg, status="ok")
