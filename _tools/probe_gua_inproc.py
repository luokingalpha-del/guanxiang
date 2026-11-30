"""在进程内跑一次卦象解读，看写手实际用的档位与结束原因。

用来判断"只有一句话"到底是档位预算、还是提示词没生效——
HTTP 那条链上看不到 `last_mode` 与 `finish_reason`。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, ".")

from engine.llm.base import DeepSeekProvider                     # noqa: E402
from engine.orchestrator import events as ev                     # noqa: E402
from engine.orchestrator.llm_writer import LLMWriter, _cards_prompt  # noqa: E402
from engine.orchestrator.oneshot import ReadingRequest, reading  # noqa: E402

GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}

if not os.environ.get("DEEPSEEK_API_KEY"):
    raise SystemExit("没有 DEEPSEEK_API_KEY，跑不了真模型")

writer = LLMWriter(DeepSeekProvider())
request = ReadingRequest(mode="gua", question="这份工作要不要接", gua=dict(GUA),
                         tier="standard")
prompt = _cards_prompt(("gua",))
print("system prompt 长度:", len(prompt))
print("含卦象卡契约:", "卦象卡（梅花易数）输出契约" in prompt)
print("含主题卡契约:", "theme_cards" in prompt.lower(), "/ 含「三盘合参」字样:",
      "三盘合参" in prompt)

text = ""
for event in reading(request, writer=writer, engines=None):
    if event.type == ev.DELTA:
        text += event.data.get("text", "")
    if event.type == ev.DONE:
        plan = event.data.get("plan") or {}
        print("cards:", (plan.get("cards") or {}).get("cards"), "degraded:", event.data.get("degraded"))

print("实际档位:", writer.last_mode.name, "max_tokens:", writer.last_mode.max_tokens)
print("结束信息:", writer.last_meta)
print("正文长度:", len(text))
print(text[:500])
