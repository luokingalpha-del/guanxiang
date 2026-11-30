"""确定性核查（事实层一致性）：同一出生信息排多次盘，必须逐字节一致。

用户第七点里"事实层一致性"的最小可执行版本——不依赖任何主观评分。
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.astro.engine import build_astro_chart  # noqa: E402

PAYLOAD = {
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                   "tz_offset_minutes": 480},
}

runs = [json.dumps(build_astro_chart(json.loads(json.dumps(PAYLOAD))),
                   sort_keys=True, ensure_ascii=False) for _ in range(3)]
print("astro 三次逐字节一致:", len(set(runs)) == 1, "| 长度", len(runs[0]))

chart = json.loads(runs[0])
planets = chart.get("planets") or []
print("行星数:", len(planets))
for p in planets[:2]:
    print("  ", {k: p.get(k) for k in ("name", "sign", "deg_in_sign", "retrograde", "house")})
houses = chart.get("houses") or {}
print("宫头:", list(houses)[:4] if isinstance(houses, dict) else type(houses))
aspects = chart.get("aspects") or []
print("相位数:", len(aspects))
for a in aspects[:2]:
    print("  ", a)

# 时间精度 L2（只知道时辰范围）时，星盘是否拒绝排盘（= 不替用户补洞）
try:
    build_astro_chart({**json.loads(json.dumps(PAYLOAD)),
                       "time_precision": "L2", "hour_branch_hint": ["未", "申"],
                       "birth": {"year": 1990, "month": 5, "day": 20}})
    print("L2 星盘: 排出了盘（需要人工判断是否合规）")
except Exception as exc:  # noqa: BLE001
    print("L2 星盘: 拒绝排盘 ->", str(exc)[:120])
