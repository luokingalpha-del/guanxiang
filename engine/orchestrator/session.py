"""会话记录：给持久化与导出报告用的最小结构。

它不含任何行为——状态机删掉之后，"会话"退化成一次解读的容器：
id、出生信息、算出的盘、生成结果、可执行建议。
`api/store.py` 按这些字段落库，`api/routes/report.py` 按这些字段导出。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.orchestrator import events as ev
from engine.orchestrator.slots import Slots


@dataclass
class Session:
    id: str
    state: str = ev.S0
    slots: Slots = field(default_factory=Slots)
    charts: dict = field(default_factory=dict)
    messages: list[dict] = field(default_factory=list)
    turn: int = 0
    domain: str | None = None
    plan: dict | None = None
    last_intent: dict | None = None

    def to_dict(self) -> dict:
        return {"id": self.id, "state": self.state, "slots": self.slots.to_dict(),
                "charts": sorted(self.charts), "turn": self.turn,
                "domain": self.domain, "plan": self.plan,
                "messages": self.messages}
