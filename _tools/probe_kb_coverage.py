"""覆盖探测（终版）：凡条目必须能在这套网格里被真实盘命中。

网格的设计意图：
- 12 个公历月 × 2 个日 × 12 个时辰序号 × 2 个年份 × 2 性别 = 1152 盘；
- **必须覆盖全部 12 个时辰序号**：月系星（天刑/天姚/天月等）只按生月安，
  要落进命宫就等价于"某个固定时辰"，只抽样几个时辰会让这类条目假性死亡；
- 年份要跨两个，否则年支固定，三合类条目（需三支齐备）概率被压得极低。
"""
import sys
import time

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine import knowledge
from engine.bazi.engine import build_bazi_chart
from engine.ziwei.engine import build_ziwei_chart

ziwei_hits: dict[str, int] = {}
bazi_hits: dict[str, int] = {}
charts = 0
start = time.time()

for year in (1988, 1990):
    for month in range(1, 13):
        for day in (3, 17):
            for hour in range(0, 24, 2):
                for gender in ("male", "female"):
                    payload = {"calendar_type": "solar",
                               "birth": {"year": year, "month": month, "day": day,
                                         "hour": hour, "minute": 0},
                               "gender": gender, "time_precision": "L0"}
                    z = build_ziwei_chart(dict(payload))
                    b = build_bazi_chart(dict(payload))
                    charts += 1
                    for hit in z["knowledge"]:
                        ziwei_hits[hit["id"]] = ziwei_hits.get(hit["id"], 0) + 1
                    for hit in b["knowledge"]:
                        bazi_hits[hit["id"]] = bazi_hits.get(hit["id"], 0) + 1

print(f"盘数 {charts}，耗时 {time.time() - start:.1f}s")
dead_total = 0
for kind, hits in (("ziwei", ziwei_hits), ("bazi", bazi_hits)):
    rules = knowledge.rules_for(kind)
    dead = [r.id for r in rules if not hits.get(r.id)]
    dead_total += len(dead)
    print(f"\n{kind}: 命中 {len(hits)}/{len(rules)}  死条目 {len(dead)}")
    for rid in dead:
        print("   NEVER:", rid)
    for rid, n in sorted(hits.items(), key=lambda kv: kv[1])[:5]:
        print(f"   rare {rid}: {n}/{charts}")
print("\n死条目合计:", dead_total)