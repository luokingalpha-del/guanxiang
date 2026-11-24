"""流式追问会话。

每轮都过一遍闸门（顺序与报告一致）：用户输入自伤检测 → 生成 → 输出安全 → 事实校验 → 重写/降级。

流式语义说明：一旦触发重写，用户先看到的增量不是最终版本。因此 `final` 事件带
`corrected=True` 与权威文本，客户端应当用它覆盖已渲染内容。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

from engine.llm.base import LLMProvider, Message, collect
from engine.reading.prompt_builder import READING_KINDS, build_chat_messages
from engine.reading.safety import (
    CRISIS_HOTLINE_CN,
    build_rewrite_instruction as safety_rewrite_instruction,
    check_safety,
    detect_crisis,
    pick_crisis_response,
)
from engine.reading.verify import build_rewrite_instruction as fact_rewrite_instruction, fact_check

FALLBACK_REPLY = (
    "这一轮的回答没有通过安全边界检查，我先不输出具体内容。\n\n"
    "可以换个问法：把问题落到「最近一周你做了或回避了什么具体的事」，"
    "我会只基于盘面里已有的信息回答。"
)


@dataclass
class ChatEvent:
    type: str                      # user_crisis | delta | final
    text: str = ""
    corrected: bool = False
    checks: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "text": self.text,
            "corrected": self.corrected,
            "checks": self.checks,
        }


class ChatSession:
    def __init__(
        self,
        kind: str,
        chart: dict,
        provider: LLMProvider,
        *,
        max_turns: int = 12,
        temperature: float = 0.6,
        max_tokens: int = 900,
        max_rewrites: int = 1,
    ):
        if kind not in READING_KINDS:
            raise ValueError(f"不支持的解读类型：{kind}")
        self.kind = kind
        self.chart = chart
        self.provider = provider
        self.max_turns = max_turns
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_rewrites = max_rewrites
        self.history: list[Message] = []

    # ------------------------------------------------------------ 内部

    def _trim_history(self) -> None:
        keep = self.max_turns * 2
        if len(self.history) > keep:
            self.history = self.history[-keep:]

    def _rewrite(self, messages: list[Message], text: str, instruction: str) -> str:
        rewrite_messages = [
            *messages,
            Message("assistant", text),
            Message("user", instruction),
        ]
        return collect(
            self.provider, rewrite_messages, temperature=0.2, max_tokens=self.max_tokens
        )

    # ------------------------------------------------------------ 对外

    def ask(self, user_text: str) -> Iterator[ChatEvent]:
        user_text = (user_text or "").strip()

        # 1) 用户输入的自伤信号：不生成、不解读
        if detect_crisis(user_text):
            reply = pick_crisis_response()
            self.history.extend([Message("user", user_text), Message("assistant", reply)])
            self._trim_history()
            yield ChatEvent(
                type="user_crisis",
                text=reply,
                checks={"hotline": CRISIS_HOTLINE_CN, "crisis": True},
            )
            return

        messages = build_chat_messages(self.kind, self.chart, self.history, user_text)

        # 2) 流式生成
        chunks: list[str] = []
        for piece in self.provider.stream(
            messages, temperature=self.temperature, max_tokens=self.max_tokens
        ):
            chunks.append(piece)
            yield ChatEvent(type="delta", text=piece)
        text = "".join(chunks)

        # 3) 输出侧安全闸门
        safety = check_safety(text)
        corrected = False
        attempts = 0

        if safety.crisis:
            text = pick_crisis_response()
            corrected = True
            yield ChatEvent(
                type="final", text=text, corrected=True,
                checks={"crisis": True, "hotline": CRISIS_HOTLINE_CN},
            )
            self.history.extend([Message("user", user_text), Message("assistant", text)])
            self._trim_history()
            return

        facts = fact_check(text, self.chart, self.kind)

        while (safety.requires_rewrite or facts.requires_rewrite) and attempts < self.max_rewrites:
            attempts += 1
            instruction = (
                safety_rewrite_instruction(safety) if safety.requires_rewrite
                else fact_rewrite_instruction(facts)
            )
            text = self._rewrite(messages, text, instruction)
            corrected = True
            safety = check_safety(text)
            if safety.crisis:
                text = pick_crisis_response()
                yield ChatEvent(
                    type="final", text=text, corrected=True,
                    checks={"crisis": True, "hotline": CRISIS_HOTLINE_CN},
                )
                self.history.extend([Message("user", user_text), Message("assistant", text)])
                self._trim_history()
                return
            facts = fact_check(text, self.chart, self.kind)

        if safety.requires_rewrite or facts.requires_rewrite:
            text = FALLBACK_REPLY
            corrected = True

        self.history.extend([Message("user", user_text), Message("assistant", text)])
        self._trim_history()
        yield ChatEvent(
            type="final",
            text=text,
            corrected=corrected,
            checks={
                "safety": safety.to_dict(),
                "facts": facts.to_dict(),
                "rewrites": attempts,
            },
        )
