"""解读编排层：选择式入口（`oneshot`）+ 流式答案的校验循环（`answer`）。

历史：M1 这里放的是对话状态机（`machine.Orchestrator`），产品在 M4 改成
"选一样 → 给结果"之后状态机被删除——追问、意图分类、一次只问一项
这些能力连同测试一起下线，不保留双路径。

本包只用标准库，不引入 FastAPI/SQLAlchemy —— 那属于 api/ 层。
"""

from engine.orchestrator.events import Event
from engine.orchestrator.oneshot import ReadingRequest, reading
from engine.orchestrator.replay import ReplayWriter, ScriptedEngines
from engine.orchestrator.session import Session
from engine.orchestrator.slots import Slots, city_coords

__all__ = [
    "Event",
    "ReadingRequest",
    "ReplayWriter",
    "ScriptedEngines",
    "Session",
    "Slots",
    "city_coords",
    "reading",
]
