import os, sys, io
sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")
from engine.bazi.engine import build_bazi_chart
from engine.llm.base import DeepSeekProvider, collect
from engine.reading.prompt_builder import build_messages

chart = build_bazi_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41, "tz_offset_minutes": 480},
})
meta = {}
text = collect(DeepSeekProvider(), build_messages("bazi", chart),
               meta=meta, temperature=0.6, max_tokens=6000)
io.open(r"_tools\live_bazi_raw.md", "w", encoding="utf-8").write(text)
print("finish:", meta.get("finish_reason"), "思考字数:", meta.get("reasoning_chars"), "正文字数:", len(text))
mark = "## 4" if "## 4" in text else "## 3"
idx = text.find(mark)
print("---- 建议段 ----")
print(text[idx: idx + 1200])

