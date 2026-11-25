import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import json, sys
from engine.bazi.engine import build_bazi_chart

CASES = [
    ("A", 1990, 5, 20, 14, 30, "male"),
    ("B", 1987, 1, 30, 12, 0, "female"),
    ("C", 2020, 5, 23, 9, 0, "male"),
]
out = {}
for name, y, mo, d, h, mi, g in CASES:
    chart = build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": y, "month": mo, "day": d, "hour": h, "minute": mi},
        "gender": g, "time_precision": "L0", "query_year": 2026,
    })
    out[name] = {
        "input": f"{y}-{mo:02d}-{d:02d} {h:02d}:{mi:02d} {g}",
        "pillars": {k: chart["pillars"][k]["ganzhi"] for k in ("year", "month", "day", "time")},
        "shishen_gan": {k: chart["pillars"][k]["shishen_gan"] for k in ("year", "month", "day", "time")},
        "nayin": {k: chart["pillars"][k]["nayin"] for k in ("year", "month", "day", "time")},
        "wuxing_weighted": chart["wuxing_balance"]["weighted"],
        "strength": [chart["day_master_strength"]["verdict"], chart["day_master_strength"]["score"]],
        "pattern": chart["pattern"]["selected"],
        "yongshen": [chart["yongshen"]["favorable"], chart["yongshen"]["unfavorable"]],
        "dayun_direction": chart["dayun"]["direction"],
        "dayun_first3": [d["ganzhi"] for d in chart["dayun"]["list"][:3]],
        "dayun_start_offset": chart["dayun"]["start_offset"],
        "start_solar": chart["dayun"]["start_solar"],
        "liunian_2026": chart["liunian"]["ganzhi"],
        "taiyuan": chart["extra"]["taiyuan"],
        "minggong": chart["extra"]["minggong"],
        "shengong": chart["extra"]["shengong"],
        "xunkong": {k: chart["pillars"][k]["xunkong"] for k in ("year", "month", "day", "time")},
    }
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("OK")

