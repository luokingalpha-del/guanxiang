import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")
import json

from engine.orchestrator.slots import city_coords
from engine.bazi.engine import build_bazi_chart
from engine.astro.engine import build_astro_chart

body = {"calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0"}

place = city_coords("景德镇")
print("=== 星盘顶层键 ===")
astro = build_astro_chart({**body, "birthplace": place})
print(sorted(astro.keys()))
print("=== 星盘里跟出生地有关的字段 ===")
for key in ("angles", "meta", "input", "birth", "place", "places", "location"):
    if key in astro:
        print(f"  {key} = {json.dumps(astro[key], ensure_ascii=False)[:300]}")

print()
print("=== 八字顶层键 ===")
bazi = build_bazi_chart({**body, "birthplace": place})
print(sorted(bazi.keys()))
for key in ("true_solar", "meta", "input", "adjust", "corrections", "warnings"):
    if key in bazi:
        print(f"  {key} = {json.dumps(bazi[key], ensure_ascii=False)[:300]}")