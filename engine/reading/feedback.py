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

# 与前端 `FOCUS_OPTIONS`、后端 `ReadingIn.focus` 同一套取值
FOCUS_ORDER = ("overall", "career", "love", "money", "study")
FOCUS_LABEL = {"overall": "整体", "career": "事业", "love": "感情",
               "money": "钱财", "study": "学业"}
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
    return {
        "has_data": summary["has_data"],
        "summary": summary,
        "last_session": ({"session_id": last["session_id"], "focus": last.get("focus"),
                          "created_at": last.get("created_at")} if last else None),
        "advice": advice,
        "next_focus": ranked[0]["focus"] if ranked else order[0],
        "ranking": ranked,
    }
