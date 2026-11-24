"""依赖装配：编排器需要一个 Writer 与一组引擎。

两种写手，按**环境**选择，不由业务代码判断：

| 条件 | 写手 | 效果 |
|---|---|---|
| 有 `DEEPSEEK_API_KEY` | `LLMWriter(DeepSeekProvider())` | 真模型，token 级流式 |
| 没密钥 / `LLM_DISABLED=1` | `ReplayWriter` | 回放占位，前端会显式标注 |

**没有"悄悄降级"这条路**：选了回放，`done` 事件会带 `writer: "replay"`，
前端据此打标；模型调用失败则抛 `EngineUnavailableError` → `error` 事件。
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from engine.llm.base import DeepSeekProvider
from engine.orchestrator.llm_writer import LLMWriter
from engine.orchestrator.replay import Answer, RealEngines, ReplayWriter

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "replay.json"


@lru_cache(maxsize=1)
def get_engines() -> RealEngines:
    return RealEngines()


@lru_cache(maxsize=1)
def get_replay_writer() -> ReplayWriter:
    fixtures: dict[str, Answer | dict] = {}
    if FIXTURE.exists():
        fixtures = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return ReplayWriter(fixtures)


def make_writer():
    """每次请求取写手：模型写手无状态，回放写手共享同一份夹具。"""
    if os.environ.get("LLM_DISABLED") == "1" or not os.environ.get("DEEPSEEK_API_KEY"):
        return get_replay_writer()
    return LLMWriter(DeepSeekProvider())


def writer_mode() -> str:
    if os.environ.get("LLM_DISABLED") == "1" or not os.environ.get("DEEPSEEK_API_KEY"):
        return "replay"
    return "llm"
