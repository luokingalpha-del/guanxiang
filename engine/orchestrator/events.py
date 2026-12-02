"""SSE 事件契约（问答主通道）。

与 `docs/10-技术方案-问答版.md` §4.2 一一对应。前后端只共用这一份契约：
前端按 `type` 分发渲染，后端只构造 `Event`，不允许各自扩展私有字段。

一条硬规则：`data` 必须是可 JSON 序列化的纯数据，不放对象、不放异常。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

# 事件类型（与文档一致，新增类型必须同步改前端）
STATE = "state"
REPLY = "reply"
CHART = "chart"
DELTA = "delta"
SEGMENT = "segment"
CORRECTED = "corrected"
SUGGEST = "suggest"
# 主题卡（docs/46）：一张卡一个事件，卡写完就发，读者不必等整篇写完。
CARD = "card"
# 边界声明：跟着卡一起到，进页脚那条"这盘哪里不可靠"。
BOUNDARY = "boundary"
# 出生信息确认卡：日期/时刻/精度/坐标/时区/宫制，全是计算与输入，不含解读。
SUBJECT = "subject"
DONE = "done"
PING = "ping"
ERROR = "error"

TYPES = (STATE, REPLY, CHART, DELTA, SEGMENT, CORRECTED, SUGGEST, CARD, BOUNDARY,
         SUBJECT, DONE, PING, ERROR)

# 段落名（一次回复固定三段，见 docs/10 §6.1）
SEG_VERDICT = "verdict"
SEG_REASON = "reason"
SEG_ADVICE = "advice"
SEGMENTS = (SEG_VERDICT, SEG_REASON, SEG_ADVICE)

# 整篇级提示段（P5-25）：形态检查回答的是「整篇能不能扫读」，
# 不是「某一段写得对不对」，所以它塞不进上面三段里的任何一段。
# 单独列常量而不是加进 SEGMENTS：SEGMENTS 是「生成器按顺序吐的三段」，
# 加进去会连带改变「缺段」的判定与 `joined` 的拼装。
SEG_FORM = "form"  # 与 engine.reading.form.SEGMENT_NAME 同值（有测试钉住）
EMITTABLE = SEGMENTS + (SEG_FORM,)

# 状态名（docs/09 §3）
S0, S1, S2, S3, S4, S5, SX = "S0", "S1", "S2", "S3", "S4", "S5", "SX"

STATE_LABELS = {
    S0: "新会话",
    S1: "正在了解你的出生信息",
    S2: "确认你想看的方向",
    S3: "正在排盘",
    S4: "正在解读",
    S5: "可以继续追问",
    SX: "暂停占卜",
}


@dataclass(frozen=True)
class Event:
    """一个 SSE 事件。`sse()` 产出标准 `text/event-stream` 帧。"""

    type: str
    data: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.type not in TYPES:
            raise ValueError(f"未知事件类型：{self.type}")
        if not isinstance(self.data, (dict, list)):
            raise ValueError("事件 data 必须是 dict 或 list")

    def to_dict(self) -> dict:
        return {"type": self.type, "data": self.data}

    def sse(self) -> str:
        payload = json.dumps(self.data, ensure_ascii=False, separators=(",", ":"))
        return f"event: {self.type}\ndata: {payload}\n\n"


# ---------------------------------------------------------------- 构造器


def state(code: str, *, label: str | None = None, **extra: Any) -> Event:
    if code not in STATE_LABELS:
        raise ValueError(f"未知状态：{code}")
    data = {"state": code, "label": label or STATE_LABELS[code]}
    data.update(extra)
    return Event(STATE, data)


def chart_card(kind: str, summary: str, *, anchors: list[str] | None = None,
               payload: dict | None = None) -> Event:
    """盘面卡片：让用户在模型开口之前就看见"盘真的排好了"。"""
    data: dict = {"kind": kind, "summary": summary, "anchors": anchors or []}
    if payload:
        data["payload"] = payload
    return Event(CHART, data)


def reply(text: str, *, kind: str = "note", chips: list[dict] | None = None) -> Event:
    """非分段回复：追问、澄清选项、危机话术。

    `kind`：ask（追问）/ chips（给选项）/ crisis（危机）/ note（普通说明）。
    这三类都不该套进"结论-依据-建议"三段式，所以单独一种事件。
    """
    if kind not in ("ask", "chips", "crisis", "note"):
        raise ValueError(f"未知回复类型：{kind}")
    data: dict = {"text": text, "kind": kind}
    if chips:
        data["chips"] = chips
    return Event(REPLY, data)


def delta(seg: str, text: str) -> Event:
    if seg not in SEGMENTS:
        raise ValueError(f"未知段落：{seg}")
    return Event(DELTA, {"seg": seg, "text": text})


def segment(seg: str, *, status: str = "ok", anchors: list[dict] | None = None,
            why: str = "", detail: list[dict] | None = None) -> Event:
    """`detail` 是把 findings 原样带出来：warn 的具体原因（哪个锚点、哪句话）。

    只给 `why` 的话，用户看到"锚点校验失败"，而排查的人不知道失败在哪——
    真实链路里这意味着每次都要重跑一遍模型才能定位。
    """
    if seg not in EMITTABLE:
        raise ValueError(f"未知段落：{seg}")
    data: dict = {"seg": seg, "status": status}
    if anchors:
        data["anchors"] = anchors
    if why:
        data["why"] = why
    if detail:
        data["detail"] = detail[:6]
    return Event(SEGMENT, data)


def corrected(seg: str, text: str, why: str) -> Event:
    """替换语义：前端收到后整段替换并高亮一次。"""
    if seg not in SEGMENTS:
        raise ValueError(f"未知段落：{seg}")
    return Event(CORRECTED, {"seg": seg, "text": text, "why": why})


def card(payload: dict, *, index: int, total_hint: int | None = None) -> Event:
    """一张主题卡。`index` 从 0 开始，前端按它排序（流式到达顺序可能乱）。"""
    data: dict = {"index": index, **payload}
    if total_hint:
        data["total_hint"] = total_hint
    return Event(CARD, data)


def boundary(items: list[str]) -> Event:
    """边界声明：时间精度、宫位是否跨界、行运只是倾向。"""
    return Event(BOUNDARY, {"items": [item for item in items if item]})


def subject(fields: dict) -> Event:
    """出生信息确认卡的数据**全部来自输入与规则集**，不许出现任何解读。

    这里刻意只放可核对的项：日期 / 时刻 / 精度 / 地点与坐标 / 时区 / 宫制 / 黄道。
    精度是**一等字段**：出生时间不确定时，宫位结论的可靠性要跟着降级。
    """
    return Event(SUBJECT, fields)


def suggest(items: list[dict]) -> Event:
    for it in items:
        for key in ("when", "do", "verify"):
            if key not in it:
                raise ValueError(f"建议缺 {key}：{it}")
    return Event(SUGGEST, list(items))


def done(message_id: str, *, degraded: bool = False,
         usage: dict | None = None, plan: dict | None = None,
         writer: str = "") -> Event:
    data: dict = {"message_id": message_id, "degraded": degraded}
    if usage:
        data["usage"] = usage
    if plan:
        data["plan"] = plan
    if writer:
        data["writer"] = writer
    return Event(DONE, data)


def ping() -> Event:
    return Event(PING, {})


def error(code: str, message: str, *, retryable: bool = True,
          field: str | None = None, hint: str | None = None) -> Event:
    """错误事件。形状与 HTTP 侧一致，见 `engine/common/errors.py:describe`。"""
    data: dict = {"code": code, "field": field, "retryable": retryable,
                  "message": message, "hint": hint}
    return Event(ERROR, data)
