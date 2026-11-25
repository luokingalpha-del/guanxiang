"""LLM 提供方抽象。

约束：
- 编排层只依赖本模块的 `LLMProvider` 协议，不直接碰 HTTP。
- **零新增依赖**：用标准库 `urllib` 实现，不引入 requests/httpx。
- 密钥只从环境变量读取，**不落日志、不进异常消息、不回显**。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Iterator, Protocol, runtime_checkable

from engine.common.errors import EngineUnavailableError


@dataclass(frozen=True)
class Message:
    role: str          # system | user | assistant
    content: str

    def to_dict(self) -> dict:
        return {"role": self.role, "content": self.content}


@runtime_checkable
class LLMProvider(Protocol):
    name: str

    def stream(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.6,
        max_tokens: int = 2048,
        meta: dict | None = None,
    ) -> Iterator[str]:
        """逐片吐出正文。`meta` 是调用方的**出参**，用来回收"这次调用怎么结束的"：

        - `finish_reason`：`stop` / `length` / `content_filter` …（`length` 表示被截断）
        - `reasoning_chars`：思考过程的字数（推理模型会有，正文之外的预算）
        - `channel`：实际用的通道（主通道失败切备用时能看出来）

        为什么要有它：只靠返回值是"文本 + 空字符串"，截断与正常结束长得一模一样。
        真实模型第一次跑就撞上了——2600 token 里一半被思考吃掉，正文写到一半停住，
        上层却当成完整报告渲染出去了。
        """
        ...


class _Retryable(Exception):
    """可在备用通道重试的错误（网络/超时/5xx/429）。鉴权失败不在此列。

    `code` 会被带到最终的错误契约里：切完通道仍失败时，用户看到的应该是
    「超时」还是「连不上」，取决于最后一次失败的原因。
    """

    def __init__(self, message: str, code: str = "llm_unavailable"):
        self.code = code
        super().__init__(message)


class DeepSeekProvider:
    """DeepSeek Chat Completions（OpenAI 兼容），流式，主备双通道。

    环境变量：`DEEPSEEK_API_KEY`（必需）、`DEEPSEEK_BASE_URL`（可选）、
    `DEEPSEEK_MODEL`（可选）、`DEEPSEEK_BASE_URL_FALLBACK`（可选，备用通道）。

    双通道规则（刻意保守）：
    - 只在**还没吐出任何内容**时切备用通道，避免半句话拼接；
    - 只对网络错误 / 超时 / 5xx / 429 切；401/403/400 属配置错误，直接报错；
    - 切过通道会在 `channels_tried` 里留痕，不静默降级。

    ## 思考开关（`DEEPSEEK_THINKING`，默认 `off`）

    推理模型会先吐 `reasoning_content`，这段思考**照样计入 `max_tokens`**。
    实测（deepseek-flash + 本项目 11k 字的解读 prompt）：思考 9900–11200 字，
    正文 **0 字**，`finish_reason=length`——用户什么都拿不到。
    同一份 prompt 换短问题重测，五种写法里只有 `thinking={"type":"disabled"}`
    真的生效（思考 231 字 → 0 字），`reasoning_effort=low` 只降到 149 字。

    所以默认关掉思考。代价要说清：需要多步推理的任务，关掉思考可能更笨；
    如果哪天的报告开始"浮于表面"，先把它设成 `auto` 复测，再决定留哪个。
    """

    name = "deepseek"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = 120,
        fallback_base_url: str | None = None,
    ):
        self._api_key = api_key or os.environ.get("DEEPSEEK_API_KEY", "")
        self.thinking = (os.environ.get("DEEPSEEK_THINKING") or "off").strip().lower()
        # 最近一次调用的体检结果：自检脚本要能说清"为什么是空的"
        self.last_thinking_chars = 0
        self.last_finish_reason: str | None = None
        self.base_url = (base_url or os.environ.get("DEEPSEEK_BASE_URL")
                         or "https://api.deepseek.com").rstrip("/")
        self.fallback_base_url = (fallback_base_url
                                  or os.environ.get("DEEPSEEK_BASE_URL_FALLBACK")
                                  or "").rstrip("/")
        # 默认值必须是该网关**实际存在**的模型 id。官网 v3 文档里的 `deepseek-chat`
# 在 2026-11 的 /models 列表里并不存在（实测只有 deepseek-flash / deepseek-v4-pro），
# 用它当默认值只会得到 400，然后应用报"生成失败"。
        self.model = model or os.environ.get("DEEPSEEK_MODEL") or "deepseek-flash"
        self.timeout = timeout
        self.channels_tried: list[str] = []

    def available(self) -> bool:
        return bool(self._api_key)

    def channels(self) -> list[str]:
        out = [self.base_url]
        if self.fallback_base_url and self.fallback_base_url != self.base_url:
            out.append(self.fallback_base_url)
        return out

    def stream(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.6,
        max_tokens: int = 2048,
        meta: dict | None = None,
    ) -> Iterator[str]:
        if not self._api_key:
            # 注意：错误消息里绝不包含密钥值
            raise EngineUnavailableError(
                "llm",
                "缺少 DEEPSEEK_API_KEY。请在环境变量中配置后再试；"
                "在此之前可以只查看结构化排盘结果。",
                code="llm_no_key", retryable=False,
            )

        last_error = ""
        last_code = "llm_unavailable"
        for base in self.channels():
            self.channels_tried.append(base)
            try:
                if meta is not None:
                    meta["channel"] = base
                yield from self._stream_from(base, messages, temperature, max_tokens, meta)
                return
            except _Retryable as exc:
                last_error = str(exc)
                last_code = getattr(exc, "code", None) or "llm_unavailable"
                continue
        raise EngineUnavailableError("llm", last_error or "模型服务不可用，请稍后重试",
                                     code=last_code, retryable=True)

    def _stream_from(
        self,
        base_url: str,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        meta: dict | None = None,
    ) -> Iterator[str]:
        payload = {
            "model": self.model,
            "messages": [m.to_dict() for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if self.thinking == "off":
            payload["thinking"] = {"type": "disabled"}
        req = urllib.request.Request(
            url=f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
                "Accept": "text/event-stream",
            },
            method="POST",
        )

        emitted = False
        finish_reason: str | None = None
        reasoning_chars = 0
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                for raw in resp:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    # 推理模型（如 v4 系列）会在正文之外先吐思考过程：
                    # 它占 token 预算但不该出现在报告里，所以只计数、不转发。
                    thinking = delta.get("reasoning_content")
                    if thinking:
                        reasoning_chars += len(thinking)
                    piece = delta.get("content")
                    if piece:
                        emitted = True
                        yield piece
                    if choices[0].get("finish_reason"):
                        finish_reason = choices[0]["finish_reason"]
        except urllib.error.HTTPError as exc:
            if exc.code in (408, 409, 425, 429) or exc.code >= 500:
                if emitted:
                    raise EngineUnavailableError(
                        "llm", f"模型服务返回 HTTP {exc.code}（{exc.reason}），输出中断",
                        code="llm_interrupted", retryable=True,
                    ) from None
                raise _Retryable(f"HTTP {exc.code}（{exc.reason}）",
                                 code="llm_unavailable") from None
            # 4xx 大多是配置问题，把网关自己给的原因带出来——
            # 否则用户只能看到"404 请检查配置"，而真正的原因可能是"模型名不在支持列表"
            detail = _error_message(exc)
            raise EngineUnavailableError(
                "llm",
                f"模型服务返回 HTTP {exc.code}（{exc.reason}）{detail}，请检查密钥、模型名与地址配置",
                code="llm_config", retryable=False,
                hint="改完密钥/模型名/地址后重启服务再试",
            ) from None
        except urllib.error.URLError as exc:
            if emitted:
                raise EngineUnavailableError(
                    "llm", f"与模型服务的连接中断：{exc.reason}",
                    code="llm_interrupted", retryable=True,
                ) from None
            raise _Retryable(f"无法连接模型服务：{exc.reason}",
                             code="llm_unavailable") from None
        except TimeoutError:
            if emitted:
                raise EngineUnavailableError(
                    "llm", "模型服务响应超时，输出中断",
                    code="llm_timeout", retryable=True,
                ) from None
            raise _Retryable("模型服务响应超时", code="llm_timeout") from None
        finally:
            # 无论正常结束还是抛错，都把这两项交回给调用方：
            # 截断（length）必须能被上层看见，否则半份报告会被当成完整报告。
            self.last_thinking_chars = reasoning_chars
            self.last_finish_reason = finish_reason
            if meta is not None:
                meta["finish_reason"] = finish_reason
                meta["reasoning_chars"] = reasoning_chars


def _error_message(exc: urllib.error.HTTPError) -> str:
    """从错误响应体里抠出网关给的原因（`msg` / `error.message` / `message`）。

    抠不出来就返回空串——绝不把整段响应体往错误信息里塞，那可能带敏感内容。
    """
    try:
        body = exc.read(2048).decode("utf-8", errors="replace")
        payload = json.loads(body)
    except Exception:      # noqa: BLE001 — 错误体格式不可预期，解析失败就放弃
        return ""
    if not isinstance(payload, dict):
        return ""
    message = payload.get("msg") or payload.get("message")
    if not message and isinstance(payload.get("error"), dict):
        message = payload["error"].get("message")
    if not isinstance(message, str) or not message.strip():
        return ""
    return f"：{message.strip()[:160]}"


def collect(
    provider: LLMProvider,
    messages: list[Message],
    meta: dict | None = None,
    **kwargs,
) -> str:
    """把流式结果收成完整文本（用于重写、非流式报告）。

    `meta` 透传给 provider，回收 `finish_reason` 等结束信息——
    调用方要靠它判断"这份文本是不是写完了"。
    """
    return "".join(provider.stream(messages, meta=meta, **kwargs))
