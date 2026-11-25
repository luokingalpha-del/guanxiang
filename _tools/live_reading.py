"""真实模型驱动：把某一体系跑通一遍，把骨架体检结论打出来。

与 HTTP 路径（`live_sse.py`）的分工：
- 这个脚本直接调 `build_reading`，能一次看穿"事实校验/降级原因/质量发现"；
- 那个脚本走 FastAPI + 分段写手，验证产品真实链路。
两条路都要过，缺一条就不算"能用了"。

用法：python _tools/live_reading.py [bazi|ziwei|astro|tarot]
密钥只从 `$env:DEEPSEEK_API_KEY` 读，不落盘。
"""

import json
import sys
import time

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.llm.base import DeepSeekProvider
from engine.reading.pipeline import build_reading
from engine.tarot.engine import build_tarot_draw
from engine.ziwei.engine import build_ziwei_chart

KIND = sys.argv[1] if len(sys.argv) > 1 else "bazi"

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.90, "longitude": 116.41,
                   "tz_offset_minutes": 480},
}

BUILDERS = {
    "bazi": build_bazi_chart,
    "ziwei": build_ziwei_chart,
    "astro": build_astro_chart,
    "tarot": build_tarot_draw,
}

if KIND == "tarot":
    PAYLOAD.update({"spread": "three", "question": "未来三个月该不该换工作",
                    "seed": 20261124})
chart = BUILDERS[KIND](dict(PAYLOAD))
provider = DeepSeekProvider()
print(f"通道 {provider.base_url} | 模型 {provider.model} | "
      f"思考={provider.thinking} | 密钥已设置={bool(provider.available())}")

started = time.time()
outcome = build_reading(KIND, chart, provider, max_rewrites=1, temperature=0.6,
                        max_tokens=6000)
took = time.time() - started

text = outcome.text or ""
print(f"耗时 {took:.1f}s | 重写 {outcome.rewrites} 次 | 降级={outcome.degraded} | 字数 {len(text)}")
print("三段标记:", {s: (s in text) for s in ("<<<结论>>>", "<<<依据>>>", "<<<建议>>>")})

facts = outcome.facts or {}
print("事实校验 ok =", facts.get("ok"), "| 需重写 =", facts.get("requires_rewrite"))
print("未知实体:", json.dumps(facts.get("unknown_entities") or [], ensure_ascii=False)[:400])
quality = facts.get("quality") or []
print(f"质量问题 {len(quality)} 条（致命={facts.get('quality_fatal')}）")
for item in quality[:10]:
    print("   -", json.dumps(item, ensure_ascii=False)[:200])
jargon = facts.get("jargon") or []
print(f"黑话提示 {len(jargon)} 条:", [j.get("term") for j in jargon][:16])
for attempt in outcome.attempts:
    print("体检:", json.dumps(attempt, ensure_ascii=False)[:220])
print("---- 正文前 600 字 ----")
print(text[:600])
