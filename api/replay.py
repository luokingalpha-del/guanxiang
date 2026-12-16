"""离线重放：把**落库后的会话**重新跑一遍判据，不排盘、不调模型、不重写。

为什么需要这一层（P5-60）：复核一条 `anchor:` / `judgment:` / `quote:` 判据时，
以前只能重新起服务、重新采样——因为"会话里到底存了什么"没人说得清。
现在会话里存了三份东西，重放只读它们：

| 存哪 | 是什么 | 重放怎么用 |
|---|---|---|
| `sessions.charts` | 生成当时那一份完整盘（紫微已附流年） | 原样当 `charts` 传进去，**不重排** |
| `sessions.plan["cards_doc"]` | `CardsDoc.to_dict()`：洞察 / 卡片全字段 / 计划 / 边界 | 重建成读者看到的那份文档 |
| `messages[].events` | chart / suggest / reply / `segment(form)` | 报告页读 form；重放本身不依赖它 |

三条边界，写在这里免得下次把它当成缺陷：

1. **不重排盘**。重排会让"去年生成的解读今天重放"时流年变成今年——那不是复核，是篡改。
   会话里的盘就是唯一真源；离线重放与在线跑的是同一份。
2. **卡片路径的正文从 `cards_doc` 重建**，不从 assistant 消息的 `text`。卡片正文走
   `card` 事件，`text` 只累计「洞察」那一段 delta；拿它重放只会得到半篇。
3. **重建不回两处**：`<<<计划>>>` 段的原始写法与标记尖括号数（`form:marker_two_angle`），
   以及 `Card.raw`（依据行以外的散字）。前者靠 `cards_doc.plan` 还原成规范写法
   （条数对得上，`plan:*` 判据可信；尖括号偏差不可知），后者只影响
   `quote:` 判据里"依据行之外还有没有原话"这一层。所以对外的可信范围是
   `anchor:` / `judgment:` / `quote:` 三族——正是 P5-56 点名的那三类。

重放结果与在线采集是否逐条相等，由 `tests/test_p560_selfcheck_persist_and_replay.py`
逐字段对账：`(卡序号, 桶, kind, reason)` 四元组全等，不是"条数差不多"。
"""
from __future__ import annotations

from typing import Iterator

from engine.orchestrator import events as ev
from engine.orchestrator.answer import stream_cards
from engine.orchestrator.oneshot import FOCUS_LABEL
from api.publication_replay import publication_text


class _TextWriter:
    """把重建好的整份文档一次吐完的写手（重放不测流式手感）。"""

    name = "replay"

    def __init__(self, text: str) -> None:
        self.text = text

    def stream_cards(self, ctx: dict) -> Iterator[str]:      # noqa: ARG002 — 照写手契约
        yield self.text


def document_text(plan: dict | None) -> str:
    """`plan["cards_doc"]` → 读者看到的那份卡片文档（Markdown）。

    `cards_doc` 是 `CardsDoc.to_dict()`：`insight` / `cards`（`Card.to_dict()` 全字段）/
    `boundary` / `plan` / `plan_direction`。这里只做**排版还原**，不新增、不改写任何字：
    卡上的每个字段、每个场景、每条边界、每条判据 id 都原样落回它本来该在的行。
    缺字段就留空行——与写手少写一段等价，判据看得见这个缺口。
    """
    doc = (plan or {}).get("cards_doc") or {}
    lines: list[str] = ["<<<洞察>>>", doc.get("insight") or "", ""]
    plan_rows = doc.get("plan") or []
    direction = doc.get("plan_direction") or ""
    if plan_rows or direction:
        lines.append("<<<计划>>>")
        if direction:
            lines.append(f"方向：{direction}")
        lines += [f"- {row.get('title') or ''} | {row.get('scenes') or 0}"
                  for row in plan_rows]
        lines.append("")
    lines.append("<<<主题>>>")
    for card in doc.get("cards") or []:
        lines += [f"## {card.get('title') or ''}",
                  f"体系：{card.get('script') or ''}",
                  f"主命题：{card.get('main_claim') or ''}",
                  f"金句：{card.get('takeaway') or ''}",
                  f"盘面：{card.get('basis_line') or ''}",
                  f"观察：{card.get('observe') or ''}", "场景："]
        lines += [f"- {scene}" for scene in card.get("scenes") or []]
        lines += [f"张力：{card.get('tension') or ''}",
                  f"尝试：{card.get('attempt') or ''}"]
        lines += [f"反思：{question}" for question in card.get("reflect") or []]
        if card.get("tradition"):
            lines.append(f"传统：{card.get('tradition')}")
        lines += [f"依据：{card.get('basis') or ''}"]
        ids = [str(item) for item in card.get("judgments") or [] if item]
        if ids:
            lines.append(f"判据：{'、'.join(ids)}")
        elif card.get("judgment_note"):
            lines.append(f"判据：{card.get('judgment_note')}")
    boundary = doc.get("boundary") or []
    if boundary:
        lines += ["", "<<<边界>>>"] + [f"- {item}" for item in boundary]
    return "\n".join(lines).strip() + "\n"


def focus_label(plan: dict | None) -> str:
    """这次看的方向（中文标签）。`plan` 里存的是 `focus` 键，查表与 `oneshot` 同一份。"""
    return FOCUS_LABEL.get((plan or {}).get("focus") or "overall", "")


def replay_events(session) -> list[ev.Event]:
    """用会话里存的盘与文档重跑卡片路径，返回事件流（逐卡 findings 都在里面）。

    `session` 是 `engine.orchestrator.session.Session`（`api/store.load_session` 的返回）。
    没有 `cards_doc`（三段式入口、或 P5-60 之前的老会话）时抛 `ValueError` 而不是
    返回空事件：空事件会让调用方以为"重放通过、零 finding"，那是假绿。
    """
    plan = session.plan or {}
    snapshot = plan.get("judgment_snapshot") or {}
    if not (plan.get("cards_doc") or {}).get("cards"):
        raise ValueError("这个会话没有卡片文档：离线重放只覆盖主题卡路径（chart / gua）")
    text = document_text(plan)
    events: list[ev.Event] = []
    generator = stream_cards(_TextWriter(text),
                             {"charts": session.charts,
                              # 重放要带上方向（方案 R）：逐卡判据里有"这张卡答的是不是
                              # 本方向的问题"，不带 focus 会得到与在线不同的 finding 集合。
                              "focus": plan.get("focus") or "overall",
                              "focus_label": focus_label(plan),
                              # 旧存档没有 contract，按 legacy 验；新文档按生成时合同验。
                              "contract": plan.get("contract") or "",
                              "_judgment_snapshot": snapshot or None,
                              **(({"judgment_by_id": snapshot.get("by_id") or {}})
                                 if snapshot else {}),
                              **(({"judgment_ids": plan["judgment_ids"]})
                                 if "judgment_ids" in plan else {})},
                             charts=session.charts)
    while True:
        try:
            events.append(next(generator))
        except StopIteration:
            return events
