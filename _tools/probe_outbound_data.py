"""出站数据审计：发给模型的消息里到底有什么。

隐私不是口号，是可枚举的字段。这里把四种解读的 prompt_view 顶层键、以及
消息全文里是否出现出生日期/城市/性别等原始输入，逐项列出来。
"""

import json
import sys

sys.path.insert(0, ".")

from api.deps import get_engines
from engine.orchestrator.slots import Slots
from engine.reading.prompt_builder import build_messages, prompt_view
from engine.tarot.engine import build_tarot_draw

SLOTS = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京", calendar_type="solar")

engines = get_engines()
charts = {
    "bazi": engines.build("bazi", SLOTS),
    "ziwei": engines.build("ziwei", SLOTS),
    "astro": engines.build("astro", SLOTS),
    "tarot": build_tarot_draw({"spread": "three", "question": "要不要换工作",
                              "seed": 424242, "time_factor": "afternoon"}),
}

SENSITIVE = ("1990-05-20", "1990", "北京", "male", "男", "14:30", "birth_date", "birthplace")

for kind, chart in charts.items():
    view = prompt_view(kind, chart)
    body = "\n".join(m.content for m in build_messages(kind, chart))
    print("=" * 70)
    print(f"{kind}: prompt_view 顶层键 = {list(view)}")
    print(f"  消息总长 {len(body)} 字符")
    hits = [s for s in SENSITIVE if s in body]
    print(f"  命中敏感串：{hits if hits else '无'}")
    # 逐条指出命中的上下文
    for s in hits:
        idx = body.find(s)
        print(f"    「{s}」→ …{body[max(0, idx - 40):idx + 40]}…".replace("\n", " "))
