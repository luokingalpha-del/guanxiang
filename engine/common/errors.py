"""统一异常：区分「输入不足需追问」与「引擎不可用需告知无法排盘」。

**错误契约（3.2）**：所有对外的错误，无论是 HTTP 响应还是 SSE 的 `event: error`，
都只带这五个键，少一个就算 bug（`tests/test_error_contract.py` 逐条守）：

    {
      "code":      "place_unknown",        # 机器读，前端据此决定交互
      "field":     "birthplace" | null,    # 哪个输入字段有问题
      "retryable": false,                  # 重跑一次有没有可能成功
      "message":   "出生地「火星城」查不到可用坐标（经纬度）",
      "hint":      "换一个城市名试试"       # 用户下一步做什么
    }

为什么要收成一份：原先三层各写各的——`main.py` 有 `chart_input_error` /
`engine_unavailable` / `internal` 三个 handler，`answer.py` 直接拼
`code="llm_unavailable"`，`reading.py` 再用一个兜底 `except Exception` 拼
`"生成中断（LookupError），可以重试"`。同一件事三种说法，其中还漏了实现类名给用户看。
现在异常进来、契约出去，只有这一个转换点。
"""

from __future__ import annotations

ERROR_KEYS = ("code", "field", "retryable", "message", "hint")


class ChartInputError(ValueError):
    """必填信息缺失或非法。上层应转入追问流程，**不得**排盘。"""

    def __init__(self, problems: list[dict]):
        self.problems = problems
        super().__init__("; ".join(p.get("message", "") for p in problems))


class EngineUnavailableError(RuntimeError):
    """确定性引擎不可用（依赖缺失/脚本异常）。

    产品行为要求：明确告知「当前无法正式排盘」，**禁止**让 LLM 顶上推算。

    子类化理由：排盘引擎不可用与模型服务不可用对用户的含义完全不同——
    前者重试没用（缺依赖），后者重试有用（网络抖动）。所以异常自己带 `code` 与
    `retryable`，不让上层靠字符串猜。
    """

    def __init__(self, engine: str, reason: str, *,
                 code: str | None = None,
                 retryable: bool = False,
                 hint: str | None = None):
        self.engine = engine
        self.reason = reason
        self.code = code
        self.retryable = retryable
        self.hint = hint
        # 保留「当前无法正式排盘」这个产品口径（test_llm_deepseek.py 有断言守着）：
        # 区分「缺依赖」还是「模型抖动」由 code/retryable 承担，不改用户看到的这句话。
        super().__init__(f"当前无法正式排盘（{engine}）：{reason}")


def error_payload(code: str, message: str, *, field: str | None = None,
                  hint: str | None = None, retryable: bool = False) -> dict:
    """构造契约形状的错误。所有对外错误都必须从这里出。"""
    return {"code": code, "field": field, "retryable": retryable,
            "message": message, "hint": hint}


# 模型侧错误的默认提示：用户看得懂、并且知道下一步做什么
_LLM_HINTS = {
    "llm_no_key": "配置 DEEPSEEK_API_KEY 后重启服务，就可以看解读了",
    "llm_config": "多半是密钥、模型名或接口地址不对；改完重启服务再试",
    "llm_timeout": "网络慢或模型排队；重试一次通常就好",
    "llm_interrupted": "输出中断了，重试一次即可",
    "llm_unavailable": "模型服务暂时不可用，稍后重试",
}


def describe(exc: BaseException) -> dict:
    """异常 → 契约。**唯一**的转换点，不要在路由里再拼错误体。"""
    if isinstance(exc, ChartInputError):
        problems = exc.problems or [{}]
        first = problems[0]
        fields = [p.get("field") for p in problems if p.get("field")]
        code = "place_unknown" if "birthplace" in fields else "invalid_input"
        messages = [p.get("message", "") for p in problems if p.get("message")]
        hints = [p.get("hint") for p in problems if p.get("hint")]
        return error_payload(
            code,
            "；".join(messages) or "出生信息有问题，我不猜",
            field=first.get("field"),
            hint="；".join(hints) or None,
            retryable=False,          # 重试没用：缺的是输入，不是运气
        )

    if isinstance(exc, EngineUnavailableError):
        code = exc.code or ("llm_unavailable" if exc.engine == "llm" else "engine_unavailable")
        return error_payload(
            code,
            str(exc),
            hint=exc.hint or _LLM_HINTS.get(code),
            retryable=exc.retryable,
        )

    if isinstance(exc, TimeoutError):
        return error_payload("llm_timeout", "模型服务响应超时，输出中断",
                             hint=_LLM_HINTS["llm_timeout"], retryable=True)

    if isinstance(exc, NotImplementedError):
        return error_payload("unsupported", str(exc) or "这个功能还没做",
                             retryable=False)

    # 兜底：绝不把类名/堆栈给用户看。日志里有 traceback，用户那里只有一句话。
    return error_payload("engine_error", "服务开小差了，重试一次通常就好",
                         hint="如果一直这样，把时间点告诉我，我去查日志",
                         retryable=True)