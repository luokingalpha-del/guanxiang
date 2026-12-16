"""反馈回路：只调整**下次先看哪一块**，绝不改盘面与建议本身。

这条线的边界（用户 2026-11-26 第六点，写死在这里也写进测试）
--------------------------------------------------------
反馈能做的事非常窄：

- **能**：影响下一次起盘时默认选中的议题顺序（"上次这条没落地，这次先看它"）。
- **不能**：改变任何盘面数值；改变已生成解读的任何一句话；把「凶」信号说轻。
  凶信号不是营销口径，是用户花钱要买的东西；一旦允许反馈软化它，
  产品就变成了"你想听什么我说什么"。

所以本模块的函数**只读反馈计数**，签名里没有 chart、没有正文。
`tests/test_feedback_loop.py::TestFactsAreNotAffected` 会在报告层面再守一道：
同一份盘，有没有反馈，`appendix.charts` 与四段正文逐字节相同。

为什么以"议题"为单位
--------------------
反馈按建议条目记（做到/一部分/没做），但产品动作只能落在议题上：
「事业」这一块你三条建议一条没做，下次就先看事业。把建议条目本身排序会
让用户看到的内容顺序变，那是内容干预，不是个性化。
"""

from __future__ import annotations

from engine.orchestrator.publication_document import published_cards_from_plan

# 与前端 `FOCUS_OPTIONS`、后端 `ReadingIn.focus` 同一套取值
#
# `academic`（学业）= 升学/考试/求学/专业选择，与 `study`（成长）是两个方向，
# 不合并。排序把 academic 放在 study 之前：学业是具体处境（与事业/感情/钱财同级），
# `study` 是更泛的那一格，留在末尾当兜底；前端「换个方向再看」与这张表同序。
FOCUS_ORDER = ("overall", "career", "love", "money", "academic", "study")
# 说明一处**顺手修的既有口径不一致**：`study` 原标签是「学业」，与
# `oneshot.FOCUS_LABEL`（学习成长）和前端（成长）都对不上；加上 academic 之后
# 更会出现两个方向都叫「学业」（「承接上次」里分不清该看哪块）。
# 按权威口径统一成「成长」——改的是标签，不是方向本身。
FOCUS_LABEL = {"overall": "整体", "career": "事业", "love": "感情",
               "money": "钱财", "academic": "学业", "study": "成长"}
DONE_WEIGHT = {"done": 1.0, "partial": 0.5, "not_done": 0.0}


def focus_stats(history: list[dict]) -> dict[str, dict]:
    """按议题聚合"建议落地情况"。没有反馈记录的议题不出现在这里。"""
    stats: dict[str, dict] = {}
    for session in history or []:
        focus = session.get("focus") or "overall"
        verdicts = [v.get("verdict") for v in (session.get("feedback") or {}).values()]
        verdicts = [v for v in verdicts if v in DONE_WEIGHT]
        if not verdicts:
            continue
        bucket = stats.setdefault(focus, {"done": 0, "partial": 0, "not_done": 0,
                                          "rated": 0, "score": 0.0})
        for verdict in verdicts:
            bucket[verdict] += 1
            bucket["score"] += DONE_WEIGHT[verdict]
        bucket["rated"] += len(verdicts)
    for bucket in stats.values():
        # 落地率：0 = 一条没做到，1 = 全做到。它是"下次该不该先看这块"的唯一依据
        bucket["done_rate"] = round(bucket["score"] / bucket["rated"], 3) if bucket["rated"] else None
    return stats


def rank_focus(history: list[dict], order: tuple[str, ...] = FOCUS_ORDER) -> list[dict]:
    """按落地率重排议题：**最没做的那块排前面**。

    规则刻意保守：
    1. 有记录的议题按 `done_rate` 升序（同分时记录多的优先，再按原顺序）；
    2. 没记录的议题保持原相对顺序，排在后面；
    3. 输出必须是输入的顺序的一个排列——不增、不减、不凭空造议题。
    """
    stats = focus_stats(history)
    known = [focus for focus in order if focus in stats]
    unknown = [focus for focus in order if focus not in stats]
    known.sort(key=lambda focus: (stats[focus]["done_rate"],
                                  -stats[focus]["rated"],
                                  order.index(focus)))
    ranked: list[dict] = []
    for focus in known + unknown:
        bucket = stats.get(focus)
        if bucket is None:
            reason = "还没有可核对的记录"
        elif bucket["done_rate"] == 0:
            reason = f"上次 {bucket['rated']} 条建议一条都没做到，先看这块"
        else:
            reason = (f"上次 {bucket['rated']} 条里做到 {bucket['done'] + 0.5 * bucket['partial']:g} 条")
        ranked.append({"focus": focus, "label": FOCUS_LABEL.get(focus, focus),
                       "reason": reason, "stats": bucket or {}})
    return ranked


def summarise(history: list[dict]) -> dict:
    """给前端的一句话总结：这些反馈能不能支撑任何结论。"""
    rated = sum(len([v for v in (session.get("feedback") or {}).values()
                     if v.get("verdict") in DONE_WEIGHT]) for session in history or [])
    by_focus = focus_stats(history)
    return {
        "sessions": len(history or []),
        "rated_items": rated,
        # 0 就是 0：没有反馈时不许装作"个性化已生效"
        "has_data": rated > 0,
        "by_focus": by_focus,
    }


# 「不太像」= 这条判断没说到他/她身上；「想深入」= 说中了但太浅。
# 两者都不改盘面，只改**下一次怎么措辞/往哪写深**（与 docs/32 的边界一致）。
CARD_VERDICT_LABEL = {"fit": "符合我", "off": "不太像", "think": "想深入"}


def _published_cards(session: dict) -> dict[int, dict]:
    """Only frozen published cards; legacy fallback only when no publication."""
    return published_cards_from_plan(session.get("plan"))


def _card_titles(history: list[dict], verdicts: tuple[str, ...], limit: int = 5) -> list[str]:
    """从历史里捞"被标记为 off / think 的卡片标题"，去重、保序、限量。

    只在**有 plan.cards_doc** 的会话里找：老会话（三段式）没有卡，跳过而不是猜。
    """
    titles: list[str] = []
    for session in history or []:
        cards = _published_cards(session)
        for raw_index, mark in (session.get("card_feedback") or {}).items():
            if (mark or {}).get("verdict") not in verdicts:
                continue
            card = cards.get(int(raw_index))
            title = (card.get("title") or "").strip() if card else ""
            if title and title not in titles:
                titles.append(title)
    return titles[:limit]


def avoid_themes(history: list[dict], limit: int = 5) -> list[str]:
    """上一轮被用户说"不太像"的主题。下一次**不要重复同样的判断角度**。"""
    return _card_titles(history, ("off",), limit)


def deeper_themes(history: list[dict], limit: int = 3) -> list[str]:
    """上一轮被用户说"想深入"的主题。下一次把这张卡写得比别的更具体。"""
    return _card_titles(history, ("think",), limit)


def carryover(history: list[dict], order: tuple[str, ...] = FOCUS_ORDER) -> dict:
    """「承接上次」：上次那几条建议 + 你的标记 + 这次先看哪块。

    `history` 是 `Store.client_history()` 的返回（新→旧），没数据时返回
    `{"last_session": None, ...}`，前端据 `has_data` 隐藏整块，而不是显示空壳。
    """
    ranked = rank_focus(history, order)
    summary = summarise(history)
    last = (history or [None])[0]
    advice: list[dict] = []
    if last:
        items = (last.get("plan") or {}).get("suggestion_items") or []
        marked = last.get("feedback") or {}
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            entry = {"index": index, "when": item.get("when") or "",
                     "do": item.get("do") or "", "verify": item.get("verify") or ""}
            mark = marked.get(index) or marked.get(str(index)) or {}
            entry["verdict"] = mark.get("verdict") or None
            entry["note"] = mark.get("note") or None
            advice.append(entry)
    # 上次的主题卡与各自的标记：反馈入口已经按卡记录（target='card'），
    # 但"我上次说过哪张不像"必须能回显，否则用户点了也不知道有没有生效。
    last_cards: list[dict] = []
    if last:
        for index, card in _published_cards(last).items():
            mark = (last.get("card_feedback") or {}).get(index) or {}
            last_cards.append({"index": index, "title": card.get("title") or "",
                               "observe": card.get("observe") or "",
                               "verdict": mark.get("verdict") or None})
    return {
        "has_data": summary["has_data"],
        "last_cards": last_cards,
        "avoid_themes": _card_titles(history, ("off",)),
        "deeper_themes": _card_titles(history, ("think",)),
        "summary": summary,
        "last_session": ({"session_id": last["session_id"], "focus": last.get("focus"),
                          "created_at": last.get("created_at")} if last else None),
        "advice": advice,
        "next_focus": ranked[0]["focus"] if ranked else order[0],
        "ranking": ranked,
    }
