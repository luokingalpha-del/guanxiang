"""统一异常：区分「输入不足需追问」与「引擎不可用需告知无法排盘」。"""

from __future__ import annotations


class ChartInputError(ValueError):
    """必填信息缺失或非法。上层应转入追问流程，**不得**排盘。"""

    def __init__(self, problems: list[dict]):
        self.problems = problems
        super().__init__("; ".join(p.get("message", "") for p in problems))


class EngineUnavailableError(RuntimeError):
    """确定性引擎不可用（依赖缺失/脚本异常）。

    产品行为要求：明确告知「当前无法正式排盘」，**禁止**让 LLM 顶上推算。
    """

    def __init__(self, engine: str, reason: str):
        self.engine = engine
        self.reason = reason
        super().__init__(f"当前无法正式排盘（{engine}）：{reason}")
