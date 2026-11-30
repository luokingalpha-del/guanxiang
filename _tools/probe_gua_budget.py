"""直接量：卦的卡片契约在 2000 / 6000 / 8000 token 预算下各能出几张卡。

为什么不用 `pick_tier` 去测：`ctx["deep"]` 会把档位顶到 deep，量出来的永远是 8000。
这里只调 provider，把 max_tokens 钉死，看真实表现——结论决定要不要保留档位下限。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, ".")

from engine.gua import record as gua_record                       # noqa: E402
from engine.llm.base import DeepSeekProvider                      # noqa: E402
from engine.orchestrator import cards as cardmod                  # noqa: E402
from engine.orchestrator import oneshot                          # noqa: E402
from engine.orchestrator.llm_writer import _cards_prompt, build_messages  # noqa: E402

if not os.environ.get("DEEPSEEK_API_KEY"):
    raise SystemExit("没有 DEEPSEEK_API_KEY")

GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}
request = oneshot.ReadingRequest(mode="gua", question="这份工作要不要接", gua=dict(GUA))
record = gua_record.build(gua_record.GuaRequest(**GUA)).to_dict()
ctx = oneshot._description(request, {"gua": record}, __import__("datetime").date.today())
extra = ("按「卦象卡」契约输出：<<<洞察>>> → <<<主题>>> 2–3 张卡 → <<<边界>>>。"
         "只用梅花的术语（本卦/互卦/变卦/动爻/体用），不要用六亲、六神、世应、纳甲。")
system = _cards_prompt(("gua",))
provider = DeepSeekProvider()

for budget in (2000, 6000, 8000):
    meta: dict = {}
    text = "".join(provider.stream(build_messages(ctx, system=system, extra=extra),
                                   temperature=0.6, max_tokens=budget, meta=meta))
    doc = cardmod.parse_cards(text)
    print(f"max_tokens={budget:5} 卡={len(doc.cards)} 边界={len(doc.boundary)} "
          f"字数={len(text):5} finish={meta.get('finish_reason')} "
          f"reasoning={meta.get('reasoning_chars')}")
