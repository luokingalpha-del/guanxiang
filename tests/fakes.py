"""测试替身：不联网也能覆盖编排全链路。"""

from __future__ import annotations

from typing import Iterator

from engine.common.errors import EngineUnavailableError
from engine.llm.base import Message


class FakeProvider:
    """按顺序吐出预置文本；默认耗尽后重复最后一条（用于测「重写仍失败 → 降级」）。"""

    name = "fake"

    def __init__(self, responses: list[str], repeat_last: bool = True, chunk_size: int = 7):
        if not responses:
            raise ValueError("FakeProvider 至少需要一条响应")
        self.responses = list(responses)
        self.repeat_last = repeat_last
        self.chunk_size = chunk_size
        self.calls: list[dict] = []
        self._idx = 0

    def stream(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.6,
        max_tokens: int = 2048,
        meta: dict | None = None,
    ) -> Iterator[str]:
        self.calls.append({
            "messages": [(m.role, m.content) for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        })
        if meta is not None:
            meta.setdefault("finish_reason", "stop")
            meta.setdefault("reasoning_chars", 0)
        if self._idx < len(self.responses):
            text = self.responses[self._idx]
            self._idx += 1
        elif self.repeat_last:
            text = self.responses[-1]
        else:
            text = ""
        for i in range(0, len(text), self.chunk_size):
            yield text[i:i + self.chunk_size]

    @property
    def call_count(self) -> int:
        return len(self.calls)


class BrokenProvider:
    """模拟模型不可用：必须让上层明确报错，而不是静默降级为模型推算。"""

    name = "broken"

    def stream(self, messages, *, temperature: float = 0.6, max_tokens: int = 2048, meta=None):
        raise EngineUnavailableError("llm", "测试注入：模型服务不可用")
        yield ""  # pragma: no cover
