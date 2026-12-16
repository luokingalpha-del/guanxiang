"""三段式答案的生成循环（流式 + 逐段验收 + 失败段重写）。

**这是唯一一份**：对话框流程和"选择式"流程都调它。
先前这段逻辑长在 `machine.py` 里，产品形态改成"选择+推荐"后如果照抄一份，
两边的校验行为迟早会漂移——所以把它抽出来，让两条路径共用同一套判据。
"""

from __future__ import annotations

import re
from typing import Iterator

from engine.common.errors import EngineUnavailableError, describe
from engine.orchestrator import events as ev
from engine.orchestrator.segment_check import (INTERNAL_LANGUAGE_KIND, SLOT_SEGMENT,
                                               check_segment,
                                               internal_language_doc_findings,
                                               parse_suggestions, summarize)


class _Flag:
    """降级标记。用可变对象在生成器之间传，避免把 `nonlocal` 玩成状态机。"""

    __slots__ = ("value",)

    def __init__(self) -> None:
        self.value = False


def _early_card_diagnostics(ctx: dict, text: str, *, stage: str, error: Exception,
                             chunks: int = 0) -> None:
    candidates = len(re.findall(r"^\s*##\s+", text, flags=re.MULTILINE)) if text else 0
    ctx["card_diagnostics"] = {
        "schema_version": 1,
        "stage": stage,
        "output_chars": len(text),
        "chunk_count": chunks,
        "finish_reason": None,
        "finish_known": False,
        "error_code": getattr(error, "code", None) or type(error).__name__,
        "cards_written_candidates": candidates,
        "cards_parsed": 0,
        "cards_selected": 0,
        "cards_published": 0,
        "cards_unpublished": 0,
        "empty_reason": "engine_unavailable",
    }


def stream_cards(writer, ctx: dict, *, charts: dict | None = None,
                 tier=None, scope=None, evaluation_queries=None) -> Iterator[ev.Event]:
    """主题卡路径：边收边切卡，一张卡写完就发出去。

    为什么不是"段切换时校验"（`stream_answer` 那套）：卡路径没有段，
    校验的最小单位是**一张卡**——它自带五个字段和一行锚点，够了。

    切卡时机：一张卡只有**下一张卡的头**或 `<<<边界>>>` 出现时才算写完。
    否则最后那张会以"半张卡"的形式先发出去，用户看着它慢慢长出来——
    流的应该是"卡一张张出现"，不是"卡里的字一个个长"。

    降级：整份跑完仍解析不出卡（模型跑题/被截断）→ `degraded=True`，
    原文当一段散文发出去，**不假装有卡**。

    收尾做两件整篇级的事（P5-40）：
    - `check_cards(..., per_card=False)`——整篇那一半判据（卡数 / 洞察 / 计划对账 /
      句式复用）。此前卡片路径只调了逐卡的 `check_card`，这一半从来没跑过；
    - 形态提示（`SEG_FORM` warn）：整篇 findings + `card_form` 骨架判据 +
      标记尖括号写错（`form:marker_two_angle`），全部 advisory，不改内容、不降级。
    """
    charts = charts if charts is not None else (ctx.get("charts") or {})
    contract = str(ctx.get("contract") or "")
    allowed_judgments = None
    from engine.orchestrator.cards import (MARK_BOUNDARY, card_range, check_card, metrics,
                                          parse_cards)
    limit = card_range(charts)[1]

    text = ""
    cursor = 0          # 已处理到 doc.cards 的第几张（可能被跳过）
    emitted = 0         # 已真正发给前端的张数（去重后）
    unpublished_ids: set[int] = set()
    sent_insight = 0
    # 本方向（P1-11）：逐卡判据要用它查标题术语越界；整篇级那条也用同一份值。
    focus_key = ctx.get("focus") or (ctx.get("intent") or {}).get("domain")
    # 已经发出去的卡长什么样：收尾时只补发**内容变过**的那些
    sent_signature: dict[int, tuple] = {}
    # 发过的卡签名：模型偶尔把整组卡写两遍（真样本 8 张 = 4 张 × 2），
    # 流式阶段就按签名去重，否则前端会先收到 8 个 index、收尾只覆盖前 4 个。
    seen_signatures: set[tuple] = set()  # (标题, 解释)
    try:
        chunk_count = 0
        for chunk in writer.stream_cards(ctx):
            chunk_count += 1
            text += chunk
            # 首次 chunk 前，build_payload 已把实际送达清单写进 ctx。
            # 空列表是“本次没有送达证据”，不能折成 None 再回退整盘 index。
            ids = ctx.get("judgment_ids")
            allowed_judgments = set(ids) if ids is not None else None
            doc = parse_cards(text)
            doc.contract = contract
            # 洞察先逐字冒出来：读者第一眼要的是"它说中了我"，不是等 40 秒
            if doc.insight and len(doc.insight) > sent_insight:
                yield ev.delta(ev.SEG_VERDICT, doc.insight[sent_insight:])
                sent_insight = len(doc.insight)
            sealed = MARK_BOUNDARY in text
            ready = len(doc.cards) if sealed else max(len(doc.cards) - 1, 0)
            ready = min(ready, limit)           # 契约上限：多写的直接不发
            while cursor < ready:
                candidate = doc.cards[cursor]
                # 只挡"还没写完"的卡：字段没到齐就发，界面上会先出现一张半张卡
                # （实测见过「尝试：空」），然后被最终版本覆盖——闪一下比晚一点更糟。
                # **内容提示不挡**：张力只写一面、缺金句这类 advisory 是"写完但可以更好"，
                # 拿它们当门槛的后果是整篇卡都留到最后一次性冒出来（实测过）。
                if _incomplete(candidate, contract):
                    break
                signature = _signature(candidate)
                # 去重键用"标题 + 解释"：这两样是模型重复整组卡时逐字相同的部分；
                # `_signature` 还含锚点/字段顺序，重复写两遍时可能因顺序微差而不等。
                dedupe_key = ((candidate.title or "").strip(),
                              (candidate.observe or "").strip())
                if dedupe_key in seen_signatures:
                    cursor += 1
                    continue
                event = _card_event(candidate, cursor, charts, check_card, focus_key,
                                    contract=contract,
                                    allowed_judgment_ids=allowed_judgments,
                                    delivered_judgments=ctx.get("judgment_by_id"),
                                    scope=scope, evaluation_queries=evaluation_queries)
                if event is None:
                    unpublished_ids.add(cursor)
                else:
                    yield event
                    seen_signatures.add(dedupe_key)
                    sent_signature[cursor] = signature
                    emitted += 1
                cursor += 1
    except EngineUnavailableError as exc:
        _early_card_diagnostics(ctx, text, stage="cards", error=exc, chunks=chunk_count)
        yield ev.error(**describe(exc))
        return "", True, {}, {}

    # 第一遍写卡结束立即冻结 meta：第二轮 insight 会重置 writer.last_meta。
    cards_meta = dict(getattr(writer, "last_meta", {}) or {})
    ids = ctx.get("judgment_ids")
    allowed_judgments = set(ids) if ids is not None else None
    doc = parse_cards(text)
    doc.contract = contract
    # 第二遍：洞察（P5-117，用户选两次生成）。第一遍只写卡片，这里把卡片标题回喂，
    # 让模型写一句不与任何卡重复的洞察；写手没有这个方法（回放/桩）就跳过。
    if not doc.insight and hasattr(writer, "insight"):
        titles = [card.title for card in doc.cards]
        from engine.orchestrator.cards import repeated_card_terms

        try:
            verdict = "".join(writer.insight(ctx, titles)).strip()
            # 一次重写（P1-1）：模型常把某张卡的术语写进洞察句里。命中就带着
            # "换掉这些词"再要一遍；第二版仍重复就保留第一版（不空手而归）。
            if verdict:
                hits = repeated_card_terms(verdict, titles)
                if hits:
                    # 别名也要一起避开：「夫妻宫」与「第七宫」是同一个位置，
                    # 只让模型换掉前者，它会写后者，重复照旧。
                    from engine.orchestrator.cards import _HOUSE_ALIAS

                    alias = {palace: number for number, palace in _HOUSE_ALIAS.items()}
                    avoid = list(hits)
                    for hit in hits:
                        for palace, number in alias.items():
                            if palace in hit and number not in avoid:
                                avoid.append(number)
                    retry = "".join(writer.insight(ctx, titles, avoid=avoid)).strip()
                    if retry and not repeated_card_terms(retry, titles):
                        verdict = retry
        except EngineUnavailableError as exc:
            _early_card_diagnostics(ctx, text, stage="insight", error=exc, chunks=chunk_count)
            yield ev.error(**describe(exc))
            return "", True, {}, {}
        if verdict:
            doc.insight = verdict
            yield ev.delta(ev.SEG_VERDICT, verdict)
            sent_insight = len(verdict)
    # 收尾再对齐一次（P5-116）：流式过程中洞察可能还没到，parse 里的对齐会空跑；
    # 定稿这一次洞察一定在，所以再跑一遍——幂等，跑两次不会重复改名。
    from engine.orchestrator.cards import _align_titles_with_insight
    _align_titles_with_insight(doc)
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
        if index in unpublished_ids:
            continue
        # 没发过的必须发（哪怕自检有 findings：卡片带标注比整张消失好）；
        # 发过且一字未改的不重发——事件数与卡数要能对上。
        if index in sent_signature and sent_signature[index] == _signature(card):
            continue
        event = _card_event(card, index, charts, check_card, focus_key,
                            contract=contract,
                            allowed_judgment_ids=allowed_judgments,
                            delivered_judgments=ctx.get("judgment_by_id"),
                            scope=scope, evaluation_queries=evaluation_queries)
        if event is None:
            unpublished_ids.add(index)
            continue
        yield event
        sent_signature[index] = _signature(card)
    # 这里原来还有一个 `while sent_cards < len(doc.cards)` 的"补齐"循环。
    # 它是死代码：上面的 for 已经把每个 index 都处理过，但**不推进 sent_cards**，
    # 所以只要流式阶段一张卡都没发（例如每张卡都带 advisory），while 就会把
    # 全部卡再发一遍——事件数是卡数两倍（docs/55 §8 实测）。删掉。
    boundary = list(doc.boundary)
    if extra_cards:
        boundary.append(f"这次模型多写了 {extra_cards} 张卡，已按契约只展示前 {limit} 张。")
    # 取用分歧由引擎补一条到「边界」：调候与扶抑给出不同答案时，这是读者该知道的事。
    #
    # 为什么由后端补、不交给模型写：实测（P5-34b，真模型 1 次）卡片正文里
    # 「用神/调候/扶抑」出现 0 次——卡片文体讲处境不讲取用，所以让写手"记得说分歧"
    # 等于让它违反自己的文体。这句是盘面层的事实，由引擎逐字给出最可靠。
    divergence = ((charts or {}).get("bazi") or {}).get("yongshen") or {}
    if divergence.get("agrees") is False and divergence.get("divergence"):
        line = f"取用有分歧：{divergence['divergence']}。两种取法都成立，取决于你更需要哪一种。"
        if not any("取用" in item for item in boundary):
            boundary.append(line)
    unpublished = len(unpublished_ids)
    if unpublished:
        boundary.append(f"有 {unpublished} 条解读因缺少可核验的盘面依据，本次未展示。")
        ctx["unpublished_cards"] = unpublished
    # 统一发表文档：以原序号为稳定身份，封稿一次；后续报告/回放/反馈消费它。
    from engine.orchestrator.publication_document import build_publication
    findings_by_index = {
        index: (check_card(card, charts, contract=contract,
                           allowed_judgment_ids=allowed_judgments,
                           delivered_judgments=ctx.get("judgment_by_id")))
        for index, card in enumerate(doc.cards)
    }
    ctx["publication"] = build_publication(
        doc.cards, findings_by_index, contract=contract,
        delivered=ctx.get("judgment_by_id"), insight=doc.insight, boundary=boundary,
        charts=charts, scope=scope, evaluation_queries=evaluation_queries)
    if boundary:
        yield ev.boundary(boundary)

    # 方向（用户选的那一个，中文标签）一路传下去：check_cards 要拿它和计划里
    # 声明的方向对账。卡片路径此前完全没有方向的概念，实测「选事业」那次
    # 四张卡里三张是通用标题。
    facts = metrics(doc, text, charts, focus_label=ctx.get("focus_label") or "")
    # 原始张数单独记：报告里"这次写了 8 张、展示了 5 张"要能对上
    facts["cards_written"] = len(doc.cards) + extra_cards
    # 发出去的张数：它与 `cards` 不等就说明有卡没能渲染到页面上（实测见过一次 5/4）
    facts["cards_emitted"] = len(sent_signature)
    facts["cards_unpublished"] = unpublished
    publication = ctx.get("publication") or {}
    published_count = len(publication.get("cards") or [])
    candidates = len(re.findall(r"^\s*##\s+", text, flags=re.MULTILINE)) if text else 0
    if not text.strip():
        empty_reason = "writer_empty"
    elif not doc.cards:
        empty_reason = "format_invalid"
    elif not published_count:
        empty_reason = "all_filtered"
    else:
        empty_reason = ""
    ctx["card_diagnostics"] = {
        "schema_version": 1,
        "output_chars": len(text),
        "chunk_count": chunk_count,
        "finish_reason": cards_meta.get("finish_reason") or cards_meta.get("stop_reason"),
        "finish_known": bool(cards_meta.get("finish_reason") or cards_meta.get("stop_reason")),
        "cards_written_candidates": candidates,
        # parsed = 裁切前（parse 后去重口径）；selected = 最终展示的裁切后张数。
        "cards_parsed": len(doc.cards) + extra_cards,
        "cards_selected": len(doc.cards),
        "cap_dropped": extra_cards,
        "cards_published": published_count,
        "cards_unpublished": len(publication.get("unpublished") or []),
        "empty_reason": empty_reason,
    }
    # ── 整篇级自检（P5-40）────────────────────────────────────────────────
    # `cards.check_cards` 一直有整篇那一半（卡数 / 洞察 / 边界 / 计划对账 / 句式复用），
    # 但卡片路径只调了**逐卡**的 `check_card`，整篇那一半从来没被调用过：
    # 实测 g6 整篇「不是A，是B」4 次、g4 3 次（上限 2），一条 finding 都没出。
    # 判据没错，是没人调它——这里补上出口。
    #
    # 只取整篇那一半（`per_card=False`）：逐卡结论已经由 `_card_event` 分别进了
    # `quality` / `style` / `blocked`，再报一遍会让「· 待核」翻倍。
    doc_findings = _doc_level_findings(doc, charts, ctx.get("focus_label") or "", facts,
                                      contract=contract,
                                      allowed_judgment_ids=allowed_judgments)
    # 方向越界（P1-3 收尾）：前面的 hint 只到写手指标；这里接上读者可见的出口，
    # 与其它整篇级判据同一条黄条（`SEG_FORM`）。命中的术语来自卡片标题。
    focus_finding = _focus_form_finding(doc, focus_key)
    if focus_finding:
        doc_findings.append(focus_finding)
    # 跨方向重复（方案 R 收尾）：同一个 client 最近的解读里出现过同一个主语。
    recent = ctx.get("recent_titles") or {}
    if recent:
        doc_findings.extend(
            _cross_repeat_findings([card.title for card in doc.cards], recent, focus_key))
    # 方向问题覆盖率（P5-128）：逐卡那条只进 `style`、界面不渲染，这里收成整篇一条。
    # 放最前面：`Event.segment` 的 detail 只带前 6 条（events.py:139），排在队尾会被截掉。
    gap = _question_gap_finding(doc, focus_key)
    if gap:
        doc_findings.insert(0, gap)
    # 严重性不在这里另判一套，就按 finding 自己声明的：fatal → 整篇不可读，
    # 与 `cards:none` 同一条约定（`degraded`：不假装这是卡文档，原文照发）。
    # 今天唯一的整篇级 fatal 就是 `cards:none`，所以这条等价于原来的 `not doc.cards`；
    # 写成"看 severity"是为了以后新增整篇判据时不必回来改这里。
    degraded = not doc.cards or any(f.get("severity") == "fatal" for f in doc_findings)
    if degraded:
        if text.strip():
            yield ev.reply(text.strip(), kind="note")
        yield ev.segment(ev.SEG_REASON, status="warn",
                         why="这次没按主题卡格式输出，下面是原始文本")
    # 整篇级形态检查（卡片路径）：判的是「整篇能不能扫读」，与报告路径
    # （`stream_answer` 末尾那次 `check_segment(SEG_FORM, joined, charts)`）同一套判据。
    # 卡片路径此前一条都没有：实测一次真实解读的事件流里没有任何 segment 事件——
    # 形态检查只接在三段路径上，而真实用户走的是 `mode=chart` 的这里。
    # 只出 advisory：不改内容、不触发重写、不降级；卡全发完了才跑，不影响流式手感。
    #
    # 顺序：**整篇级判据（`card:repeated_frame` / `plan:uniform` 那批）排在前面**。
    # 不是因为它们更重要，而是因为它们此前完全没有出口（`check_cards` 的整篇一半
    # 在卡片路径上从没被调用过），而 `form:*` 那批早就有了。`why` 只带前三条理由、
    # `detail` 只带前六条——先让从来看不见的那些看见。
    #
    # fatal 不进这条 warn：它的出口是上面那次 `degraded`（同一条事实不报两次——
    # 降级时已经有一条 `SEG_REASON` 的黄条，再叠一条"没有解析出卡"没有新信息）。
    #
    # ── 出口（P5-56 盘查的旧结论已在 P5-128 更正）─────────────────────────
    # `seg=form` 是**整篇级判据唯一的出口**（连同 `_card_form_findings` 与
    # `marker_deviations`）。它以前在 `web/` 里被丢掉（`prev.map` 只更新已存在的段，
    # 而 `form` 段从来没有 `delta`）；现在 `ReadingView.tsx:209-217` 把这条事件
    # 单独收进 `selfCheck`，页脚 `SelfCheckFold` 渲染，报告页也读同一份 `self_check`。
    # 真实约束只剩两条：`why` 只带前三条理由，`detail` 只带前六条（`events.py:139`）。
    advisory_doc = [f for f in doc_findings if f.get("severity") != "fatal"]
    form_findings = advisory_doc + _card_form_findings(doc, charts, text)
    if form_findings:
        yield ev.segment(ev.SEG_FORM, status="warn",
                         why=summarize(form_findings), detail=form_findings)

    return text, degraded, facts, _with_questions(doc, focus_key)


def _with_questions(doc, focus_key: str | None) -> dict:
    """落库用的卡片文档：每张卡补上它答的那条问题（P5-128）。

    为什么补在这里：`card` 事件**不落库**（`api/routes/reading.py:47` 只存
    chart/suggest/reply），历史回看读的是 `plan.cards_doc`。不补的话，
    "每卡能标出问题编号"只在实时那一遍成立，回看与离线审计都复算不出来。
    """
    payload = doc.to_dict()
    if not focus_key:
        return payload
    from engine.reading.directions import question_for

    for card, item in zip(doc.cards, payload.get("cards") or []):
        matched = question_for(card.title or "", focus_key)
        if matched:
            item["question"] = {"id": matched["id"], "text": matched["question"]}
    return payload


# 契约「3–5 张」的上限：一张卡是一个主题，超过五张不是更丰富，是拆碎了说
CARD_LIMIT = 5


def _incomplete(card, contract: str = "") -> bool:
    """卡片是否还"没写完"：字段缺、没锚点、场景不够。

    只看结构，不看语气/内容提示——那些是写完之后的评价，不该挡住流式。
    """
    from engine.orchestrator.cards import REQUIRED_FIELDS, SCENE_MIN
    if contract == "term_v1" and (not card.basis_line or not card.tradition or not card.main_claim):
        return True
    if not card.anchors or len(card.scenes) < SCENE_MIN:
        return True
    return any(not getattr(card, {"观察": "observe", "场景": "scenes", "张力": "tension",
                                  "尝试": "attempt"}[name]) for name in REQUIRED_FIELDS)


def _signature(card) -> tuple:
    """卡的指纹：标题 + 各字段 + 锚点 + 依据行。用来判断"这张卡收尾时要不要重发"。

    `basis` 在里面：依据行是「引用槽」的落点（P5-46），收尾重发若因为别处没变而跳过，
    页面上那张卡的依据行就是流式阶段那一版——而自检量的是最终版。两侧必须是同一份东西。
    """
    return (card.title, card.observe, tuple(card.scenes), card.tension,
            card.attempt, tuple(card.reflect), card.tradition, card.basis_line,
            card.main_claim, tuple(card.anchors), card.basis)


def _resolve_judgments(ids, charts, delivered: dict | None = None) -> list[dict]:
    """判据 id → 可展示的原典条目。**不改引文**，只做查表。

    有本次送达快照时只查快照：方向补充条目不在全盘 index 里，查全盘会显示 unknown。
    """
    if delivered is not None:
        wanted = [str(item) for item in (ids or ()) if str(item) in delivered]
        return [delivered[str(item)] for item in wanted]
    from engine.reading.judgment_cards import resolve

    return resolve(list(ids or ()), charts)


def _card_event(card, index: int, charts: dict, check_card,
                focus: str | None = None, contract: str = "",
                allowed_judgment_ids: set[str] | None = None,
                delivered_judgments: dict | None = None,
                scope=None, evaluation_queries=None) -> ev.Event | None:
    """一张卡 + 它自己的自检结果。fatal 的卡也发，但把原因写进 `blocked`：
    少一张卡比"整篇没了"好，界面会把它标成待核。"""
    from engine.orchestrator.evidence import explain

    findings = (check_card(card, charts, focus, contract=contract,
                           allowed_judgment_ids=allowed_judgment_ids,
                           delivered_judgments=delivered_judgments) if focus
                else check_card(card, charts, contract=contract,
                                allowed_judgment_ids=allowed_judgment_ids,
                                delivered_judgments=delivered_judgments))
    # 内部语言（P5-55）：一份解读只报一条，出口在整篇那一半
    # （`_doc_level_findings` → `SEG_FORM` 黄条）。逐卡再报一遍的话，
    # 3 张卡就是 3 条同样的「· 待核」——同一件事被数了三遍。
    # 判据本体仍在 `cards.check_card` 里（单元级照报），这里只换出口。
    findings = [f for f in findings if f.get("kind") != INTERNAL_LANGUAGE_KIND]
    # `quality` 只装"读者无法核实"的那一类（见 cards.is_trust_finding）：
    # 它驱动界面上的「· 待核」。风格类（金句型太长、句式重复、少了某个字段）
    # 走 `style`，进 metrics、不进界面——审计实测 70% 的卡原本都挂着「待核」，
    # 绝大多数原因是"金句长了三个字"，那会让整个标记失去意义。
    from engine.orchestrator.cards import is_trust_finding

    from engine.orchestrator.publication import project_card

    projected = project_card(card, findings, contract=contract,
                             delivered=delivered_judgments or {}, charts=charts,
                             scope=scope, evaluation_queries=evaluation_queries)
    if projected["skip"]:
        card.publication_status = "unpublished"
        card.unsupported = True
        card.published_anchors = []
        card.published_judgments = []
        return None
    data = projected["data"]
    card.publication_status = str(projected["status"])
    card.unsupported = bool(data.get("unsupported"))
    card.published_anchors = list(data.get("anchors") or [])
    card.published_judgments = list(data.get("judgments") or [])
    # 方向问题（P5-128）：这张卡答的是哪一条必答问题。`cards.check_card` 里只用它
    # 判"对不上"，这里把 id 与问题原文带上——读者侧（自检折叠）与审计脚本都要能
    # 复算，不能只有一个布尔。
    if focus:
        from engine.reading.directions import question_for

        matched = question_for(card.title or "", focus)
        if matched:
            data["question"] = {"id": matched["id"], "text": matched["question"]}
    # 外文引文（P5-86）：写手有时把英文原句抄进依据行（P5-84 真样本 4 张卡里 2 张）。
    # 提示词压不住，所以在**发出去之前**换掉：外文段换成「原文见《书名》」，
    # 中文引文一个字符不动。同时记一条 advisory，供复盘看频次。
    from engine.orchestrator.cards import FOREIGN_QUOTE_KIND, scrub_foreign_quotes

    scrubbed = 0
    for key in ("takeaway", "observe", "tension", "attempt", "tradition", "basis"):
        if isinstance(data.get(key), str):
            data[key], hits = scrub_foreign_quotes(data[key])
            scrubbed += hits
    for key in ("scenes", "reflect"):
        if isinstance(data.get(key), list):
            items = []
            for item in data[key]:
                if isinstance(item, str):
                    item, hits = scrub_foreign_quotes(item)
                    scrubbed += hits
                items.append(item)
            data[key] = items
    if scrubbed:
        findings.append({"kind": FOREIGN_QUOTE_KIND, "severity": "advisory",
                         "card": card.title,
                         "reason": f"这张卡有 {scrubbed} 处把外文原句贴进正文，"
                                   "已按「原文见《书名》」展示（原文见原典依据）"})

    # 套话（P5-95）：用户实测投诉「套话太多」。这里只计数、进 metrics，
    # 不改写正文——真正的修法在 prompt（basics.md「不许写套话」）。
    from engine.reading import boilerplate

    body_text = "\n".join(
        str(data.get(key) or "") for key in ("takeaway", "observe", "tension", "attempt")
    ) + "\n" + "\n".join(data.get("scenes") or [])
    measured = boilerplate.measure(body_text)
    if measured["over_threshold"]:
        findings.append({"kind": "style:boilerplate", "severity": "advisory",
                         "card": card.title,
                         "reason": f"这张卡有 {measured['boilerplate_hits']} 处套话："
                                   + "、".join(measured["boilerplate_phrases"][:6])})

    # 术语白话（P5-99）：盘面行里**每个术语都要有自己的括号白话**。
    # 用户实测原句是「金星落第二宫（钱与自我价值绑在一起）」——括号解释的是整句的意思，
    # 不是这两个词各是什么，读者仍然不知道"金星""第二宫"指什么。
    # 粗判：认出几个术语，就至少要几个括号；不够记一条 advisory（不改写）。
    line = str(data.get("basis_line") or "")
    if line:
        from engine.orchestrator.cards import TERM_RE

        terms = {match.group(0) for match in TERM_RE.finditer(line)}
        glosses = re.findall(r"[（(][^）)]{2,40}[）)]", line)
        if terms and len(glosses) < len(terms):
            findings.append({"kind": "style:thin_gloss", "severity": "advisory",
                             "card": card.title,
                             "reason": f"盘面行里有 {len(terms)} 个术语、"
                                       f"只有 {len(glosses)} 个括号白话："
                                       "每个术语各要一句白话，不能只给整句一个解释"})

    return ev.card({**data,
                    # 溯源层：锚点翻成人话，相位补容许度（只有完整盘面里有）
                    "evidence": explain(data.get("anchors") or [], charts),
                    # 只解析投影后的判据；推读投影的 judgments 是空数组，不能再从原卡补。
                    "judgments": _resolve_judgments(data.get("judgments") or [], charts,
                                                     delivered_judgments),
                    "quality": [{"kind": f["kind"], "reason": f["reason"]}
                                for f in findings
                                if f["severity"] != "fatal" and is_trust_finding(f)],
                    "style": [{"kind": f["kind"], "reason": f["reason"]}
                              for f in findings
                              if f["severity"] != "fatal" and not is_trust_finding(f)],
                    "blocked": [f["reason"] for f in findings
                                if f["severity"] == "fatal"]},
                   index=index)


def _card_body(doc) -> str:
    """把卡片文档拼成一份整篇 markdown，**只给形态检查看**（不发出去、不落库）。

    拼的是**读者实际看到的那份文字**：开头那句洞察 + 每张卡一节（标题就是卡名）+
    落款那几条边界声明。

    四条刻意的取舍：
    1. **锚点不进正文**：`[八字.格局=伤官格]` 是机器语法，不是给人读的散文——
       卡片自检（`cards._prose_text`）与 `verify.fact_check` 扫之前也都先把它剔掉。
    2. **场景/反思落成分点**：它们本来就是 list[str]，一行一条才是读者看到的排版；
       拼成一段会让「一点一件事」这条判据（>90 字）凭空误报。
    3. **洞察与边界只写内容、不造小节标题**。曾经在这里拼过「## 总览」「## 口径」
       两个标题，用途只有一个：让 `too_few_sections` / `section_without_bullets`
       这两条报告门槛闭嘴。那是喂甜——让判据通过，而不是让输出变好，
       而且以后没人看得出来曾经遮过什么。正确的做法是**声明这两条不适用于卡片**
       （见 `card_form.SECTION_CODES`），而不是给文档套一层读者根本没见到的外壳。
    4. **卡片标题保留 `## {卡名}`**：这是真的——界面上每张卡就以它的名字起头。
    """
    lines: list[str] = []
    if doc.insight:
        lines += [doc.insight, ""]
    for card in doc.cards:
        lines += ["", f"## {card.title or '主题'}", ""]
        if card.takeaway:
            lines.append(f"金句：{card.takeaway}")
        if card.tradition and card.basis_line:
            lines.append(f"盘面：{card.basis_line}")
        if card.observe:
            lines.append(f"观察：{card.observe}")
        lines += [f"- 场景：{scene}" for scene in card.scenes if str(scene).strip()]
        if card.tension:
            lines.append(f"张力：{card.tension}")
        if card.attempt:
            lines.append(f"尝试：{card.attempt}")
        lines += [f"- 反思：{question}" for question in card.reflect
                  if str(question).strip()]
        if card.tradition:
            lines.append(f"传统：{card.tradition}")
    boundary = [item for item in (doc.boundary or []) if str(item).strip()]
    if boundary:
        lines.append("")
        lines += [f"边界：{item}" for item in boundary]
    return "\n".join(lines)


def _cross_repeat_findings(current: list[str], recent: dict[str, list[str]],
                           focus: str | None) -> list[dict]:
    """跨方向重复（方案 R 收尾）：同一个主语在别的方向已经出现过。

    `recent` 是同一个 client 最近几次解读的 {方向: 标题列表}。只报 advisory——
    它说明"这次和上次看到的是同一个东西"，读者感受得到，但改写会伤内容。
    """
    if not focus or not current or not recent:
        return []
    from engine.reading.directions import cross_repeat

    merged = dict(recent)
    merged[focus] = list(merged.get(focus, [])) + list(current)
    # 只有**这次真的写了**的主语才报：历史里两个别的方向重复过，不该在第三次解读里
    # 再报一遍（P5-128 实测：academic 收到一条「钱从哪进」的重复提示，它自己根本没写）。
    current_heads = {(title or "").partition("：")[0].strip() for title in current}
    findings: list[dict] = []
    for head, tail, focuses in cross_repeat(merged):
        if head not in current_heads:
            continue
        others = [item for item in focuses if item != focus]
        if not others:
            continue
        label = f"{head}：{tail}" if tail else head
        findings.append({
            "kind": "focus:cross_repeat",
            "severity": "advisory",
            "reason": f"「{label}」在 {'/'.join(sorted(set(others)))} 方向已经出现过："
                      "同一个主语，换个方向又讲一遍",
        })
    return findings


def _question_gap_finding(doc, focus_key: str | None) -> dict | None:
    """有多少张卡对不上本方向的必答问题（整篇一条，advisory）。

    逐卡那条 `focus:no_question` 只进卡片事件的 `style`，`ReadingView` 不渲染
    （P5-128 核实），所以这里收成整篇一条进 `SEG_FORM`：读者点开「本篇自检」能看见，
    又不会给每张卡挂一条「· 待核」（那会让信任标记失去意义）。
    """
    if not focus_key or not doc.cards:
        return None
    from engine.reading.directions import question_for

    missing = [card.title for card in doc.cards
               if card.title and not question_for(card.title, focus_key)]
    if not missing:
        return None
    return {
        "kind": "focus:no_question",
        "severity": "advisory",
        "reason": (f"本次 {len(doc.cards)} 张卡里有 {len(missing)} 张对不上本方向的必答问题："
                   + "、".join(missing[:4])
                   + "——这些句子换到别的方向也成立"),
    }


def _focus_form_finding(doc, focus_key: str | None) -> dict | None:
    """方向越界 → 整篇级 advisory（P1-3 收尾）。

    只查卡片标题：标题是"这张卡属于哪个方向"最明确的声明；正文里的术语由
    `cards.check_card` 的 `style:off_focus_term` 管。两处都只标黄条、不改写。
    """
    if not focus_key:
        return None
    from engine.reading.focus import off_focus_finding

    titles = "；".join(card.title for card in doc.cards if card.title)
    finding = off_focus_finding(titles, focus_key)
    if finding:
        finding["seg"] = "form"
    return finding


def _doc_level_findings(doc, charts: dict, focus_label: str,
                        facts: dict | None = None, contract: str = "",
                        allowed_judgment_ids: set[str] | None = None) -> list[dict]:
    """整篇级自检：`cards.check_cards` 里**不属于任何单张卡**的那一半。

    取数只做一件事：`per_card=False`（不重复报逐卡结论，那部分自有出口）。

    ## 每一条整篇判据的归属与理由

    口径：**骨架不对 ≠ 某句话说错**。整篇级判据伤的是"读起来像模板 / 少了半块结构"，
    不是"这句话是编的"。fatal 的语义在卡片路径上是"对盘面断言了不存在的事实"
    （`anchor:value_mismatch`）或"信任链断了"（`card:no_anchor`）——那些才该让读者
    停止相信这份解读。所以除下面明说的 `cards:none` 之外，整篇级一律 advisory：

    - `card:repeated_frame`（同一个句式骨架全文用了 3 次以上）→ advisory。
      它量的是文风：句式复用读起来像模板，但每句的内容仍然是读者能核的东西。
    - `plan:uniform` / `plan:mismatch` / `plan:focus_mismatch`（计划对账）→ advisory。
      计划段是**实验性结构**（`cards.plan_findings` 的模块说明就写着"缺了不报"），
      模型没学会它不等于这份解读错了；三条量的是"说与做一致"，
      而读者拿到的那份文字并没有因此不可读。
    - `shape:card_count` / `shape:no_insight` / `shape:no_boundary` /
      `shape:long_insight`（张数、洞察句、边界声明）→ advisory。
      缺一条边界声明不影响卡片正文的可核性；张数差一张也不等于内容错。
    - `insight:jargon`（洞察句里出现术语）→ advisory，但注意它**是信任类**
      （`cards.is_trust_finding` 为真：看不懂和没依据对读者后果相同）。
      它没有别的出口可走：卡片事件的「· 待核」是**逐卡**的（`_card_event` 的
      `quality`），而这条 finding 挂在洞察句上、不挂任何一张卡。所以它进整篇 warn——
      这与它"此前从未发出过"相比已经是改进；要让它点亮标记，得先有「洞察」自己的
      界面位，那是产品决定，不在这一轮。
    - `quality:internal_language`（读者可见文本里的内部语言，P5-55）→ advisory，
      同样**是信任类**（`cards.TRUST_KINDS`），但它的产物是"整篇一条"：
      `cards._doc_internal_language_problems` 把整份的命中词去重后收进一条，
      detail 列全。逐卡出口（`_card_event`）与逐段出口（`_close_segment`）都
      不再发它——同一份解读里报 N 次只是把同一个标记重复点亮，读者分不出
      这是一处还是三处。它**不触发重写**（P5-38 血账），所以只走这条 warn。
    - `cards:none`（解析不出卡）→ **fatal**，但出口不是这里：它与 `degraded` 是同一条
      事实（不假装这是卡文档、原文照发），由 `degraded` 那一路承担，不重复报一条黄条。
      这也是今天唯一的整篇级 fatal——`check_cards` 里 `severity="fatal"` 只出现在它身上。

    反方（记下来，供复核时推翻）：`shape:no_insight` 也许该算 fatal——洞察句是读者
    第一眼看到的"它说中了我"，缺了整篇就只剩卡片。本轮按"解读仍可读"取 advisory；
    若台账要它进 `degraded`，`check_cards` 里改一个字段即可，这里不需要动
    （分流读的是 finding 自己的 severity）。
    """
    from engine.orchestrator.cards import (check_cards, judgment_coverage_finding,
                                            quote_coverage_finding)

    findings = check_cards(doc, charts, focus_label=focus_label, per_card=False,
                           contract=contract,
                           allowed_judgment_ids=allowed_judgment_ids)
    # 引文质量的四个计数（P5-66）：此前只活在 `done.plan` 里，view 没字段、前端没位置
    # （`docs/69` §2 的断点）。它们量的正是这几批投入最大的方向，读者却一个字看不到。
    # 收成**整份一条**进自检块——与 `quality:internal_language` 同一个形态，
    # 不逐卡刷屏；四个数全为 0 时不出（0 是常态，给常态也发一条就等于常亮一盏灯）。
    coverage = quote_coverage_finding(facts or {})
    if coverage:
        findings.append(coverage)
    # 「几张卡没挂原典判据」（P5-75）：同一形态。这一条原来只进 `card.style`，
    # 而那个桶没有界面位——读者看到的是"这张卡本来就没有出处入口"，而不是"它缺出处"。
    judgment_coverage = judgment_coverage_finding(facts or {})
    if judgment_coverage:
        findings.append(judgment_coverage)
    return findings


def _marker_deviations(writer) -> list[dict]:
    """写手在解析标记时记下的「尖括号数不对」（`segments.SegmentParser.deviations`）。

    为什么要绕写手一圈：标记在解析器里就被吃掉了，`stream_answer` 手上只有
    「段名 + 正文」，看不到标记本身。
    为什么要 `getattr`：写手是鸭子类型的（`stream` / `rewrite`），测试里的假写手、
    `replay` 的回放写手都没有这个属性——那表示"它不解析标记，因此没有偏差"，
    不是"判据不成立"。
    """
    return list(getattr(writer, "marker_deviations", ()) or ())


def _card_form_findings(doc, charts: dict, text: str = "") -> list[dict]:
    """卡片路径的整篇形态 findings（空列表＝没有可提示的）。

    三段拼起来，都只出 advisory：
    - `card_form.findings`：卡片独有的判据（骨架同形），判据本体在新模块里；
    - `check_segment(SEG_FORM, …)`：复用报告路径那一套（节数/分点/加粗/emoji/对照），
      喂的是 `_card_body` 拼出来的读者视角文档，**不新写检查逻辑**；
    - `cards.marker_deviations(text)`：标记的尖括号写少了（`<<主题>>`）。
      卡片路径的标记解析一直容忍这种写法，但**容忍了却不说**就是这条判据要补的：
      读者看到的分节与契约不符，系统却认为一切正常。

    骨架那条排在前面：事件里的 `why` 只带前三条理由，而它是卡片路径独有、
    也最可改的一条——先看到它，才知道该动哪里。（整篇级判据由调用方排在这一批
    之前，理由见 `stream_cards`。）

    `text` 缺省为空：那表示调用方没把原始文本交进来，**没有标记可查**，不是判据不成立
    （`test_card_form.py` 里那几处两参调用测的是别的判据）。生产路径只有
    `stream_cards` 一处，它恒传 `text`，端到端由 `tests/test_doc_level_checks.py` 钉住。

    没解析出卡（降级）时直接返回空：那段已经有一条 `SEG_REASON` 的 warn，
    空文本再跑一次形态检查只会报「只有 0 个节」这种没有信息量的条目。
    """
    from engine.reading import card_form

    if not doc.cards:
        return []
    findings = card_form.findings(doc.cards)
    # 字段集合同形：比"场景条数同形"更全的一层，两条可以同时报（条数一样 ≠ 字段一样）。
    findings.extend(card_form.field_findings(doc.cards))
    # 报告门槛类判据（≥4 节、每节 ≥2 分点）不适用于卡片：卡片的"节"就是卡片本身，
    # 3 张卡的输出永远够不到 4 节。这里**显式豁免**，并在 `card_form.SECTION_CODES`
    # 里写清为什么——而不是给文档拼两个假小节让判据闭嘴（那叫喂甜）。
    #
    # 这条豁免只按 `code` 挡 `SECTION_CODES` 那两条节判据。`quality:internal_language`
    # （P5-55）的整篇出口走 `_doc_level_findings`，不经过这里——它不该被 P5-29 的
    # 节形状豁免顺手挡掉（那是给 `too_few_sections` / `section_without_bullets` 定的）。
    findings.extend(
        finding for finding in check_segment(ev.SEG_FORM, _card_body(doc), charts,
                                             deep=False, shape="cards")
        if card_form.keep(finding))
    # 标记的尖括号写错了（`<<主题>>`）：`doc` 里已经没有标记了（`parse_cards` 吃掉了），
    # 偏差只能从**原始文本**里看出来——所以这里要 `text`，不能只靠 `doc`。
    from engine.orchestrator.cards import marker_deviations
    findings.extend(marker_deviations(text or ""))
    return findings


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
    # 暂扣的段：只有「结论段等依据段」这一次（P5-52）。
    # 结论段的引文豁免要读依据段有没有合规弃权，而依据段总在结论段**之后**才到；
    # 不扣住的话，`_close_segment` 手里永远只有结论段自己，豁免等于没做。
    # 扣住的只是验收徽标（正文 deltas 早已流出去），提交顺序仍是 结论→依据→建议。
    held: list[str] = []

    try:
        for seg, chunk in writer.stream(ctx):
            if not chunk:
                continue
            if current is None:
                current = seg
                buffers.setdefault(seg, "")
            elif seg != current:
                if current == "verdict" and seg == SLOT_SEGMENT:
                    # 依据段还没写完，先扣住结论段（理由见上面 `held` 的注释）。
                    held.append(current)
                else:
                    # 到了这里：依据段已收齐，或这份解读根本没有依据段（截断输出）。
                    # 先把暂扣的段按现在的兄弟段判掉，再判当前段。
                    for pending in held:
                        yield from _close_segment(writer, pending, buffers, ctx,
                                                  charts, tier, flag)
                    held.clear()
                    yield from _close_segment(writer, current, buffers, ctx,
                                              charts, tier, flag)
                current = seg
                buffers.setdefault(seg, "")
            buffers[seg] = buffers.get(seg, "") + chunk
            yield ev.delta(seg, chunk)
    except EngineUnavailableError as exc:
        # 与旧行为对齐：结论段在对依据段的切换时就已经提交过了；
        # 现在它被暂扣，异常退出前要补交，否则这一段会凭空少一条验收结果。
        for pending in held:
            yield from _close_segment(writer, pending, buffers, ctx, charts, tier, flag)
        held.clear()
        yield ev.error(**describe(exc))
        return "", True, []

    # 收尾顺序：先交暂扣的结论段（此时依据段若存在已在 `buffers` 里），再交当前段。
    for pending in held:
        yield from _close_segment(writer, pending, buffers, ctx, charts, tier, flag)
    held.clear()
    if current is not None:
        yield from _close_segment(writer, current, buffers, ctx, charts, tier, flag)

    # 全文拼好之后跑一次形态检查（整篇属性，分不出段）。只出 advisory：
    # 不改内容、不消耗重写预算、不降级——它回答的是「能不能扫读」，不是「值对不对」。
    #
    # 标记的尖括号数不对（`<<建议>>>`）排在最前面：它是**新变可见**的那一类。
    # 解析器现在认得它（`segments.MARKER_RE` 的 2–4 个尖括号），但认出来不等于没事——
    # 样本 z3_双子 就是 `<<建议>>>`，旧解析器把整段建议并进了上一段，
    # 而 `degraded=false`：读者看到结构崩了，系统认为一切正常。
    joined = "\n".join(buffers.get(seg, "") for seg in ev.SEGMENTS if buffers.get(seg))
    # `shape="three_part"`：三段式的契约里没有 `## ` 节（`chat_system.md` 只要求
    # 结论/依据/建议三段）。不声明形状的话，报告/卡片的「≥4 个 `## ` 节」会量到它头上，
    # 实测星座 2/2 每份都挂一条「只有 0 个节」——那是判据套错了入口，不是输出变差。
    #
    # 内部语言（P5-55）排在第一位：它是三段式**整份一条**的出口（逐段那三处
    # 已经在 `_close_segment` 收掉了）。理由见 `segment_check.internal_language_doc_findings`：
    # 同一句「本仓未收底本」在结论段和依据段各报一次，读者分不出是一处还是三处。
    # 这里扫的是**终稿** `joined`（重写后的正文），所以重写把它改掉了就不会报。
    #
    # 与卡片路径同一个出口：这条 `seg=form` 事件由 `ReadingView.tsx:209-217` 收进
    # `selfCheck`，页脚 `SelfCheckFold` 渲染（P5-128 更正：早前注释说"web 没有渲染位"，
    # 那条已经过时）。`detail` 仍只带前 6 条，见 `events.py:139`。
    form_findings = (internal_language_doc_findings(joined)
                     + _marker_deviations(writer)
                     + check_segment(ev.SEG_FORM, joined, charts, deep=False,
                                     shape="three_part"))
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
                  # 套话（P5-95）：只标黄条、不进重写。理由与上面几条相同——
                  # 重写会把有内容的段落压薄，而套话的根子在提示词与材料，不在这一段的措辞。
                  "style:boilerplate",
                  # 缺盘面句（P5-98）：同理，标黄条提醒写法，不触发重写。
                  "quality:no_plate_line",
                  # 用了"你"（P5-108）：整卡说明书写法，这条是文风判据，不该花重写预算。
                  "style:subject_you",
                  # 方向越界（P1-3 收尾）：标题里出现别的方向的术语，只标黄条。
                  "focus:off_terms",
                  # 结尾不完整（P1-8）：已经替读者收在完整句子上，不需要再重写一遍。
                  "quality:truncated",
                  # 跨方向重复（方案 R 收尾）：只标黄条，它说明读者会觉得"又是这句"。
                  "focus:cross_repeat",
                  # 形态（P5-25）：节数/分点/加粗/emoji/对照写法，全是「怎么排」。
                  # 判成硬伤会让报告为排版重写，实测越修越薄。
                  "form:too_few_sections", "form:section_without_bullets",
                  "form:too_many_bullets", "form:bullet_too_long",
                  "form:too_many_bold", "form:bold_without_explanation",
                  "form:emoji_in_body", "form:contrast_without_form",
                  "form:too_many_meta_openers",
                  # 卡片骨架同形（`engine/reading/card_form.py`）：卡片路径独有的判据。
                  # 它的 reason 是「每张卡的场景条数完全一样」这种**排版**判断，
                  # 不是事实错误——漏在这里会让它按硬伤处理，直接触发整份重写。
                  "form:identical_card_shape",
                  # 字段集合同形（`card_form.field_findings`）：同样是排版判断，不是事实错误。
                  "form:identical_card_fields",
                  # 标记的尖括号数不对（`segments.marker_deviation`，P5-40）：
                  # `<<建议>>>` 这种写法**已经按对应段解析了**（那份解读可读），
                  # 判成硬伤去重写整段是过度惩罚；它要的是被看见，不是被作废。
                  # 两条路径共用同一个 kind（卡片标记 `洞察/主题/边界/计划` 也在内）。
                  "form:marker_two_angle",
                  # 「材料送到写手了，正文里有没有照抄原话」（P5-38）。
                  # 它是**度量**，不是合规：契约允许改写（"要引就整句照抄"，不引也行），
                  # 所以判它"没引"不该换来一次整段重写。实测代价很具体：塔罗样本
                  # 2 条 → 重写把整段 100+ 词的英文 PKT 原句塞进中文结论段；星座样本
                  # 重写两次仍然报（只对上 5 个字），白花两次预算、问题还在。
                  # 与卡片路径同一个取舍：那边这条进 `style`（只进 metrics），不进 `quality`。
                  "quote:not_verbatim",
                  # 「引了原文的前半句、把尾巴掐掉了」（P5-45）。同为引用类**度量**，
                  # 所以同样不重写——理由与上一条一字不差：引用怎么引是写手的句子问题，
                  # 拿整段重写去修它，实测会把英文原句塞进中文正文（P5-38）。
                  # 与上一条不同的是**出口**：这条进 `quality`（读者拿半句回原文查，
                  # 查不到），上一条进 `style`（正文根本没挂引号，没有"对不上"的东西）。
                  "quote:truncated",
                  # 「依据」这一格既没抄原文、也没写弃权语（P5-46）。同为引用类**度量**，
                  # 所以同样不重写，理由与上面两条一字不差——而且这一条更不该重写：
                  # 它量的是"写手躲没躲"，重写只会让同一段再躲一次（实测里引用类重写
                  # 的花费全是白花）。出口与 `not_verbatim` 同桶：`cards.STYLE_KINDS`
                  # （只进 metrics，不点亮「· 待核」）。
                  "quote:slot_missing",
                  # 「某一张塔罗牌」这一格既没引原文、也没写弃权语（P5-52）。
                  # 与 `quote:slot_missing` 同族、同一档：它量的是**某一处躲没躲**，
                  # 不是整段有没有内容。同样 advisory、**不重写**——这一条的修法是
                  # "为这一张补一句"，整段重写不知道补哪一张，只会把同一段再写一遍。
                  # 出口与 `quote:slot_missing` 同桶（`cards.STYLE_KINDS`）。
                  "quote:card_slot_missing",
                  # 「正文里逐字原文占了多少字」超了上限（P5-49）。同为引用类**度量**，
                  # 所以同样不重写——而且这一条的理由最硬：违规现象本身就是"正文里
                  # 出现了一大段英文原文"，让整段重写去修它，P5-38 实测的结果是把
                  # 100+ 词的英文原句塞进中文结论段。**只记账，不修**。
                  # 出口与 `not_verbatim` 同桶（`cards.STYLE_KINDS`，卡片不进「· 待核」）；
                  # 三段式那边没有 style/quality 两桶，advisory 一律进 `ev.segment` 的黄条。
                  "quote:overweight",
                  # 「依据」这一格引的原文**没有内容可承载**（P5-50）：太短 / 只有吉凶
                  # 断语（「元亨」这种）/ 被两张以上卡反复拿来当依据。同为引用类**度量**，
                  # 所以同样不重写——理由与上面两条一字不差，另加一条它特有的：
                  # 修法是"换一句有内容的原文来引"，而整段重写不知道要引哪一句，
                  # 实测里它只会把同一段再写一遍，或者写得更短。
                  # 出口与 `not_verbatim` 同桶（`cards.STYLE_KINDS`，不点亮「· 待核」）：
                  # 引文是逐字的，读者核得到——问题不是"核不到"，是"核到了也没用"。
                  "quote:padding",
                  # 读者可见文本里的内部语言（P5-54）：内部字段名、知识条目 id、
                  # "本仓未收/无底本"这类实现说明。**绝不让它触发重写**——P5-38 的
                  # 血账是"改文章会越改越糟"（1600 字压成 900 字、四层结构掉两层）；
                  # 这条要的是被看见、被记账，不是让系统替写手再写一遍。
                  # 分桶是 quality（读者真会看见不该看的东西，与"看不懂/核不到"同类），
                  # 卡片路径的「· 待核」靠 `cards.TRUST_KINDS` 里的同名 kind 点亮。
                  "quality:internal_language"}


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


def _trim_to_sentence(text: str) -> tuple[str, bool]:
    """把被 token 上限截断的段落收在最后一个完整句子上（P1-5）。

    实测：建议段偶尔在 max_tokens 处断掉，读者看到的是「依据：星币九逆位，体面在耗神」
    这种半句尾巴。判决改不了已经花掉的预算，但可以不让它露出来。
    """
    if not text:
        return text, False
    # 尾部的「依据：…」半句是典型的截断形态：先切到它前面，再找最后一个句号。
    cut_at = text.rfind("依据：")
    if cut_at > 0:
        text = text[:cut_at].rstrip()
    for mark in "。！？…":
        index = text.rfind(mark)
        if index >= 0:
            return text[:index + 1], index + 1 != len(text)
    return text, False


def _close_segment(writer, seg: str, buffers: dict, ctx: dict, charts: dict,
                   tier, flag: _Flag) -> Iterator[ev.Event]:
    text = buffers.get(seg, "")
    deep = bool(ctx.get("deep"))
    # `buffers` 就是这份解读的**兄弟段**：结论段的引文豁免要读依据段（P5-52）。
    # 逐段判据本身没有变——多给的只是"同一份里别的段写了什么"这个上下文。
    findings = check_segment(seg, text, charts, deep=deep, siblings=buffers)
    # 内部语言（P5-55）：这里**不出口**。一份解读只在收尾的 `SEG_FORM` 黄条里
    # 报一条（见 `stream_answer`）；逐段各报一遍等于同一件事数三遍。
    # 判据本体没动——`check_segment` 单测仍逐段照报，只是产线换出口。
    findings = [f for f in findings if f.get("kind") != INTERNAL_LANGUAGE_KIND]
    # 结尾不完整（P1-8）：三段都可能以半句收尾，尤其尾部挂着「依据：…」时。
    # 统一收在最后一个完整句子上，并留一条 advisory——读者不该看到半句话。
    trimmed, cut = _trim_to_sentence(text)
    if cut:
        text = trimmed
        buffers[seg] = text
        findings.append({"kind": "quality:truncated",
                         "reason": "这段结尾不完整（末尾可能挂着半句依据），已收在最后一个完整句子上",
                         "severity": "advisory"})
    # 英文原文不进正文（P1-7，用户拍板）：判据先按**原文**量（这样 quote:overweight 仍会报），
    # 再把发给读者的文本洗一遍，并用 `corrected` 让界面与落库同步。
    from engine.orchestrator.cards import scrub_foreign_runs

    text, foreign_hits = scrub_foreign_runs(text)
    if foreign_hits:
        buffers[seg] = text
        yield ev.corrected(seg, text, why="英文原文不进正文，原文见原典依据")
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
            # 重写后的复核同样不出口内部语言：整篇那一遍会扫最终 `buffers`。
            after = [f for f in check_segment(seg, fixed, charts, deep=deep,
                                              siblings=buffers)
                     if f.get("kind") != INTERNAL_LANGUAGE_KIND]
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
