"""生成一份示例报告 JSON，供临时渲染探针页使用（不提交）。

与真实链路一致：先排盘（紫微带流年）→ build_report_sections → 带上 markdown。
报告页的可画部分靠 `appendix.views`，探针要验的就是它。

用法：按 docs/26 的说明建好 `web/app/probe-report/page.tsx`（不提交）再跑本脚本；
验完删掉整个 `probe-report` 目录并重新 build。
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from api.report import build_report_sections, render_markdown
from engine.bazi.engine import build_bazi_chart
from engine.orchestrator.summary import SUMMARY
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.liunian import attach_liunian

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}

charts = {
    "ziwei": attach_liunian(build_ziwei_chart(dict(PAYLOAD)), date(2026, 6, 1)),
    "bazi": build_bazi_chart(dict(PAYLOAD)),
}
slots = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
         "birthplace": "杭州", "time_precision": "L0"}
messages = [
    {"role": "user", "content": "我想知道今年适合换工作吗"},
    {"role": "assistant", "content": "## 结论\n换不换取决于两件事。"},
]
sections = build_report_sections(
    session_id="probe", slots=slots, charts=charts,
    summaries={k: SUMMARY[k](v) for k, v in charts.items()},
    messages=messages,
)
snap = {**sections, "markdown": render_markdown(sections), "messages": len(messages)}

path = Path(r"D:\DeepSeek\紫薇斗数\web\app\probe-report\fixture.json")
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", path)
print("views:", sorted(snap["appendix"]["views"]))
print("ziwei 流年:", snap["appendix"]["views"]["ziwei"]["liunian"]["year_ganzhi"])
print("字节:", path.stat().st_size)
