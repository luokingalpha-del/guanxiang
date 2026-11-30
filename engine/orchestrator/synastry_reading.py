"""合盘解读：把两人盘交叉结果写成三段（P5b）。

与 `oneshot.reading` 的关系：**同一套生成循环与同一套闸门**（`stream_answer` +
`segment_check`），不另写一份。区别只有三处：

1. 盘面不是"排"出来的，是 `POST /api/synastry` 那份确定性结果（两个人已经算完）；
2. `ctx["kind"] = "synastry"`，系统提示词换成带合盘约束的那份；
3. 不建会话、不落库——合盘要填**另一个人的生辰**，把它存进浏览器/数据库是
   在没经对方同意的地方留下第三方的出生信息（docs/36 §6）。

为什么不合进 `oneshot.reading`：那是"单人盘入口"的状态机（槽位 → 排盘 → 三段），
合盘的入口在拿到结果之前就已经算完了；塞进去会多出一堆 `if mode == "synastry"`
的旁路，而旁路正是这套代码里最该少的东西。
"""

from __future__ import annotations

import datetime as _dt
from typing import Iterator

from engine.orchestrator import events as ev
from engine.orchestrator.answer import stream_answer
from engine.orchestrator.settings import MODES
from engine.reading.synastry_view import summary_line

# 合盘的关注点与单人盘不同：单人盘问"看哪一块"，合盘只问"从哪一面对起"。
FOCUS_TEXT = {
    "overall": "请把两人的盘交叉结果整体讲清楚：哪些关系成立、哪些相反、差在哪。",
    "bazi": "请以八字交叉为主：日主关系、日支/年支关系、喜用重叠与五行差。",
    "astro": "请以星盘交叉为主：两边日月的元素相性、跨盘相位的种类与条数。",
    "ziwei": "请以紫微为主：两边的命宫与夫妻宫、夫妻宫与命宫的互看、四化。",
}


def reading_synastry(
    result: dict,
    *,
    writer,
    today: _dt.date | None = None,
    focus: str = "overall",
) -> Iterator[ev.Event]:
    """合盘结果 → 三段解读事件流。

    `result` 必须是引擎算出来的那份（不是前端传来的文本）：合盘的确定性是这套
    流程唯一的支点，模型写下的每一句都要能回到这些行上核对。
    """
    today = today or _dt.date.today()
    tier = MODES["standard"]

    yield ev.state(ev.S3, label="交叉")
    # 卡片先出：模型开口之前，用户就该看见"两盘都算到了什么程度"。
    yield ev.chart_card(
        "synastry", summary_line(result), anchors=["合盘"],
        payload={"labels": [((result.get("parties") or {}).get(side) or {}).get("label")
                            for side in ("a", "b")],
                 "systems": result.get("systems_computed") or [],
                 "unavailable": result.get("unavailable") or []},
    )

    ctx = {
        "kind": "synastry",
        "kind_label": "合盘",
        "secondary": [],
        # 合盘没有"想解决什么"的输入（产品形态是选择式），用固定口径的 action，
        # 不去猜用户的意图——猜错一次就会让整段建议跑偏。
        "intent": {"domain": focus, "action": "advice", "confidence": 1.0},
        "slots": {},
        "charts": {"synastry": result},
        "user_text": FOCUS_TEXT.get(focus, FOCUS_TEXT["overall"]),
        "today": today.isoformat(),
        "mode": "pro",
        "tier": "standard",
    }

    yield ev.state(ev.S4)
    _, degraded, items = yield from stream_answer(
        writer, ctx, charts={"synastry": result}, tier=tier)

    yield ev.done(
        message_id=f"syn_{today.isoformat()}", degraded=degraded,
        writer=getattr(writer, "name", "unknown"),
        plan={"mode": "synastry", "focus": focus, "tier": tier.name,
              "charts": ["synastry"], "suggestion_items": items},
    )