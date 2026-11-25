"""把两张示例盘的视图快照写成 JSON，供临时渲染探针页使用（不提交）。"""
import json
import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from api.viewmodel import bazi_view, ziwei_view
from engine.orchestrator.replay import RealEngines
from engine.orchestrator.slots import Slots

slots = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京")
engines = RealEngines()
snap = {"ziwei": ziwei_view(engines.build("ziwei", slots)),
        "bazi": bazi_view(engines.build("bazi", slots))}
path = r"D:\DeepSeek\紫薇斗数\web\app\probe-render\fixture.json"
with open(path, "w", encoding="utf-8") as fh:
    json.dump(snap, fh, ensure_ascii=False, indent=1)
print("wrote", path)
print("ziwei cells:", len(snap["ziwei"]["cells"]), "knowledge:", len(snap["ziwei"]["knowledge"]))
print("bazi relations:", len(snap["bazi"]["relations"]),
      "shensha hits:", len(snap["bazi"]["shensha"]["hits"]),
      "knowledge:", len(snap["bazi"]["knowledge"]))
