"""P2 真跑测复核：9 份新生成里，恐惧语气的分布与改写痕迹。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.reading.barnum import scan_fear  # noqa: E402
from engine.reading.safety import check_safety  # noqa: E402

OUT = ROOT / "_tools" / "live_out_p3"
total_files = total_hits = 0
for path in sorted(OUT.glob("r*-*.md")):
    if path.name.endswith(".final.md"):
        continue
    text = path.read_text(encoding="utf-8")
    total_files += 1
    fear = scan_fear(text)
    blocked = [v["id"] for v in check_safety(text).violations]
    total_hits += len(fear)
    print(f"{path.name:<14} 恐惧语气 {len(fear)} 条  安全拦截 {blocked or '—'}")
    for item in fear[:3]:
        print(f"    「{item.text[:40]}」← {item.reason.split('。')[0]}")

print(f"\n汇总：{total_files} 份，恐惧语气共 {total_hits} 条")

report = ROOT / "_tools" / "live_report.json"
if report.exists():
    data = json.loads(report.read_text(encoding="utf-8"))
    rows = data.get("rows") or data.get("records") or []
    rewrites = [(r.get("kind"), r.get("rewrites")) for r in rows if isinstance(r, dict)]
    print("改写次数（模块, 次数）:", rewrites)
