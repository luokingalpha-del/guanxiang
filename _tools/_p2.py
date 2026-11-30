import json, sys
sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")
from engine.astro.engine import build_astro_chart
base = {"birth": {"year": 1986, "month": 7, "day": 15, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.90, "longitude": 116.41,
                       "tz": "Asia/Shanghai"}}
chart = build_astro_chart(json.loads(json.dumps(base)))
print("顶层键:", list(chart))
print("input:", json.dumps(chart.get("input"), ensure_ascii=False)[:400])
print("angles:", json.dumps(chart.get("angles"), ensure_ascii=False)[:200])
print("houses 类型:", type(chart.get("houses")).__name__)