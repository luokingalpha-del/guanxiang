"""DeepSeek Provider 测试：不联网，用假的 urlopen 验证协议层。

这样"流式解析 + 鉴权头 + 缺 key 报错"是被验证过的，而不是"看起来对"。
"""

from __future__ import annotations

import json
import urllib.error

import pytest

from engine.common.errors import EngineUnavailableError
from engine.llm.base import DeepSeekProvider, Message, collect


class FakeResponse:
    def __init__(self, lines: list[str]):
        self._lines = [line.encode("utf-8") for line in lines]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        return iter(self._lines)


def _sse(chunks: list[str]) -> list[str]:
    lines = []
    for c in chunks:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"content": c}}]}, ensure_ascii=False))
    lines.append("data: [DONE]")
    return lines


@pytest.fixture()
def captured(monkeypatch):
    box = {"req": None, "lines": _sse(["你", "好"])}

    def fake_urlopen(req, timeout=None):
        box["req"] = req
        return FakeResponse(box["lines"])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    return box


def test_stream_parses_sse_and_joins(captured):
    provider = DeepSeekProvider(api_key="test-key-not-real")
    text = collect(provider, [Message("user", "hi")])
    assert text == "你好"


def test_request_headers_and_payload(captured):
    provider = DeepSeekProvider(api_key="test-key-not-real")
    collect(provider, [Message("system", "s"), Message("user", "u")], temperature=0.3, max_tokens=99)
    req = captured["req"]
    assert req.full_url.endswith("/chat/completions")
    assert req.get_header("Authorization") == "Bearer test-key-not-real"
    payload = json.loads(req.data.decode("utf-8"))
    assert payload["stream"] is True
    assert payload["temperature"] == 0.3
    assert payload["max_tokens"] == 99
    assert payload["model"] == "deepseek-flash"
    assert payload["messages"][0] == {"role": "system", "content": "s"}
    # 思考默认关闭：推理模型的 reasoning_content 计入 max_tokens，
    # 实测会把整份预算吃光、正文 0 字。这个开关必须在请求里带上。
    assert payload["thinking"] == {"type": "disabled"}


def test_thinking_can_be_turned_back_on(captured, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_THINKING", "auto")
    provider = DeepSeekProvider(api_key="test-key-not-real")
    collect(provider, [Message("user", "hi")])
    payload = json.loads(captured["req"].data.decode("utf-8"))
    assert "thinking" not in payload, "设为 auto 时不该再发这个字段"


def test_malformed_and_blank_lines_are_skipped(captured):
    captured["lines"] = [
        "",
        ": keep-alive",
        "data: not-json",
        'data: {"choices":[]}',
        'data: {"choices":[{"delta":{}}]}',
        'data: {"choices":[{"delta":{"content":"好"}}]}',
        "data: [DONE]",
    ]
    provider = DeepSeekProvider(api_key="k")
    assert collect(provider, [Message("user", "hi")]) == "好"


def test_missing_key_fails_loudly_without_leaking(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    provider = DeepSeekProvider(api_key="")
    assert provider.available() is False
    with pytest.raises(EngineUnavailableError) as ei:
        collect(provider, [Message("user", "hi")])
    msg = str(ei.value)
    assert "DEEPSEEK_API_KEY" in msg
    assert "当前无法正式排盘" in msg


def test_http_error_becomes_engine_unavailable(monkeypatch):
    def boom(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", boom)
    provider = DeepSeekProvider(api_key="bad")
    with pytest.raises(EngineUnavailableError) as ei:
        collect(provider, [Message("user", "hi")])
    assert "401" in str(ei.value)


def test_network_error_becomes_engine_unavailable(monkeypatch):
    def boom(req, timeout=None):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    provider = DeepSeekProvider(api_key="k")
    with pytest.raises(EngineUnavailableError) as ei:
        collect(provider, [Message("user", "hi")])
    assert "无法连接模型服务" in str(ei.value)


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://example.test/v1/")
    monkeypatch.setenv("DEEPSEEK_MODEL", "custom-model")
    provider = DeepSeekProvider(api_key="k")
    assert provider.base_url == "https://example.test/v1"
    assert provider.model == "custom-model"

# ---------------------------------------------------------------- 主备双通道

def _sse_body(chunks: list[str]) -> list[str]:
    return [f"data: {c}" for c in chunks]


class _HalfBroken:
    """吐一行就断的连接（模拟流式中途失败）。"""

    def __init__(self, first: str):
        self.first = first

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        yield f"data: {self.first}".encode()
        raise urllib.error.HTTPError("u", 500, "Server Error", {}, None)


def test_failover_to_fallback_when_primary_unreachable(monkeypatch):
    calls: list[str] = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        if "primary" in req.full_url:
            raise urllib.error.URLError("connection refused")
        return FakeResponse(_sse_body(['{"choices":[{"delta":{"content":"备"}}]}', "[DONE]"]))

    monkeypatch.setattr("urllib.request.urlopen", fake)
    provider = DeepSeekProvider(api_key="k", base_url="https://primary.test/v1",
                                fallback_base_url="https://backup.test/v1")
    assert collect(provider, [Message("user", "hi")]) == "备"
    assert len(calls) == 2
    assert provider.channels_tried == ["https://primary.test/v1", "https://backup.test/v1"]


def test_no_failover_on_auth_error(monkeypatch):
    calls: list[str] = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", fake)
    provider = DeepSeekProvider(api_key="bad", base_url="https://primary.test/v1",
                                fallback_base_url="https://backup.test/v1")
    with pytest.raises(EngineUnavailableError) as ei:
        collect(provider, [Message("user", "hi")])
    assert "401" in str(ei.value)
    assert len(calls) == 1


def test_no_failover_after_partial_output(monkeypatch):
    """已经吐出内容再失败，不能拼接别的通道的输出——直接报错。"""
    calls: list[str] = []

    def fake(req, timeout=None):
        calls.append(req.full_url)
        return _HalfBroken('{"choices":[{"delta":{"content":"半"}}]}')

    monkeypatch.setattr("urllib.request.urlopen", fake)
    provider = DeepSeekProvider(api_key="k", base_url="https://primary.test/v1",
                                fallback_base_url="https://backup.test/v1")
    with pytest.raises(EngineUnavailableError) as ei:
        collect(provider, [Message("user", "hi")])
    assert "中断" in str(ei.value)
    assert len(calls) == 1


def test_fallback_env_var(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_BASE_URL_FALLBACK", "https://backup.test/v1/")
    provider = DeepSeekProvider(api_key="k", base_url="https://primary.test/v1")
    assert provider.channels() == ["https://primary.test/v1", "https://backup.test/v1"]


def test_fallback_same_as_primary_is_deduped(monkeypatch):
    provider = DeepSeekProvider(api_key="k", base_url="https://same.test/v1",
                                fallback_base_url="https://same.test/v1")
    assert provider.channels() == ["https://same.test/v1"]
