"""临时核查：历史时区是否真的改到了盘面上（对比 +9 与固定 +8）。"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart

BASE = {"birth": {"year": 1986, "month": 7, "day": 15, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.90, "longitude": 116.41,
                       "tz": "Asia/Shanghai"}}


def asc_of(payload):
    chart = build_astro_chart(json.loads(json.dumps(payload)))
    return (chart["input"]["tz_offset_minutes"], chart["angles"]["上升"],
            chart["input"]["utc"])


tz_used, asc, utc = asc_of(BASE)
print(f"按 IANA（+9）: tz={tz_used} UTC={utc} 上升={asc['sign']}{asc['deg_in_sign']}°")

naive = json.loads(json.dumps(BASE))
naive["birthplace"] = {k: v for k, v in BASE["birthplace"].items() if k != "tz"}
naive["birthplace"]["tz_offset_minutes"] = 480
tz_used2, asc2, utc2 = asc_of(naive)
print(f"固定 +8      : tz={tz_used2} UTC={utc2} 上升={asc2['sign']}{asc2['deg_in_sign']}°")

delta = (asc["lon"] - asc2["lon"]) % 360
print(f"上升差: {delta:.2f}°（约 {delta / 15:.2f} 小时的天球转动）")

print()
for label, payload in (("按 IANA", BASE), ("固定 +8", naive)):
    b = build_bazi_chart(json.loads(json.dumps(payload)))
    hour = (b.get("pillars") or {}).get("hour") or {}
    detail = (b.get("input") or {}).get("true_solar_time")
    corr = (detail or {}).get("longitude_correction_minutes")
    print(f"{label}: 时柱干支={hour.get('ganzhi')} 经度差修正={corr} 分 "
          f"真太阳时={ (detail or {}).get('corrected_datetime') }")
