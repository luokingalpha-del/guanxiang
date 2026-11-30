"""验证一件事：卦的卡片契约在 quick/standard 档位上会不会被截断。

做法：绕开 tier floor，直接调写手，看不同档位下真实模型回了几张卡、为什么停。
结论会写进 docs/52；如果没截断，就把 tier floor 撤掉——不留没证据的规则。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, ".")

from engine.llm.base import DeepSeekProvider                        # noqa: E402
from engine.orchestrator import cards as cardmod                     # noqa: E402
from engine.orchestrator import oneshot                              # noqa: E402
from engine.orchestrator.llm_writer import LLMWriter                 # noqa: E402
from engine.orchestrator.settings import MODES                       # noqa: E402

if not os.environ.get("DEEPSEEK_API_KEY"):
    raise SystemExit("没有 DEEPSEEK_API_KEY")

GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}
COUNT = int(os.environ.get("PROBE_RUNS", "2"))

for tier_name in ("quick", "standard"):
    for run in range(COUNT):
        writer = LLMWriter(DeepSeekProvider())
        request = oneshot.ReadingRequest(mode="gua", question="这份工作要不要接",
                                         gua=dict(GUA), tier=tier_name)
        # 用 ctx 直接驱动写手：这样 tier floor 不生效，看到的是"档位本身"的表现
        built = oneshot._charts_of(request, None) or {}
        record = __import__("engine.gua.record", fromlist=["build"]).build(
            __import__("engine.gua.record", fromlist=["GuaRequest"]).GuaRequest(**GUA)).to_dict()
        charts = {"gua": record}
        ctx = oneshot._description(request, charts, __import__("datetime").date.today())
        ctx["mode"] = tier_name
        text = "".join(writer.stream_cards(ctx))
        doc = cardmod.parse_cards(text)
        print(f"[{tier_name} run{run}] 档位={writer.last_mode.name} "
              f"卡={len(doc.cards)} 边界={len(doc.boundary)} 字数={len(text)} "
              f"finish={writer.last_meta.get('finish_reason')} "
              f"reasoning={writer.last_meta.get('reasoning_chars')}")
