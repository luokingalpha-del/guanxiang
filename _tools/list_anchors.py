import sys
sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")
from engine.bazi.engine import build_bazi_chart
from engine.reading.verify import check_anchors

chart = build_bazi_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41, "tz_offset_minutes": 480},
})
cands = [
    "八字.pillars.day.ganzhi=乙酉",
    "八字.pillars.year.ganzhi=庚午",
    "八字.pillars.time.ganzhi=癸未",
    "八字.yongshen.favorable=['水','木']",
    "八字.day_master.strength.verdict=身弱",
    "八字.day_master.verdict=身弱",
    "八字.day_master.strength=身弱",
    "八字.strength.verdict=身弱",
    "八字.wuxing.percent.金=34.5",
]
for c in cands:
    bad = check_anchors(f"[{c}]", chart)
    print(("OK   " if not bad else "FAIL ") + c + ("" if not bad else f"  ← {bad[0].get('reason','')[:40]}"))
