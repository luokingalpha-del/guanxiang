"""把两张示例盘的视图快照写成 JSON，供临时渲染探针页使用（不提交）。

紫微侧带上流年（与 /api/chart 一致），这样才能验流年块真的画出来了。

用法：先按 docs/23 §5 / docs/24 §8 的说明建好 `web/app/probe-render/page.tsx`（不提交），
再跑本脚本；验完把整个 `probe-render` 目录删掉并重新 build。
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from api.viewmodel import bazi_view, ziwei_view
from engine.orchestrator.replay import RealEngines
from engine.orchestrator.slots import Slots
from engine.ziwei.liunian import attach_liunian

slots = Slots(birth_date="1990-05-20", hour=14, minute=30, time_precision="L0",
              gender="male", birthplace="北京")
engines = RealEngines()
ziwei = attach_liunian(engines.build("ziwei", slots), date(2026, 6, 1))
snap = {"ziwei": ziwei_view(ziwei), "bazi": bazi_view(engines.build("bazi", slots))}

path = r"D:\DeepSeek\紫薇斗数\web\app\probe-render\fixture.json"
# 探针路由本身不进版本库（验完即删），所以这里把目录建出来，跑到这一步不必先手工准备。
Path(path).parent.mkdir(parents=True, exist_ok=True)
with open(path, "w", encoding="utf-8") as fh:
    json.dump(snap, fh, ensure_ascii=False, indent=1)
print("wrote", path)
print("ziwei cells:", len(snap["ziwei"]["cells"]), "knowledge:", len(snap["ziwei"]["knowledge"]))
print("将前首格:", snap["ziwei"]["cells"][0]["jiangqian"], "岁前首格:", snap["ziwei"]["cells"][0]["suiqian"])
print("流年:", snap["ziwei"]["liunian"]["year_ganzhi"], snap["ziwei"]["liunian"]["soul"])