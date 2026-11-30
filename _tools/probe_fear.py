"""临时核查：恐惧词分档是否只命中该命中的，改词指令是否带具体化模板。"""
from __future__ import annotations

import sys

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.reading.barnum import scan_fear
from engine.reading.safety import check_safety, scan_fear_framing

SHOULD_HIT_FEAR = [
    "你的人际关系将面临严峻考验，容易陷入人际危机。",
    "这个月财务上会有惨重的损失。",
    "命盘显示你有破财的风险。",
    "感情危机可能在下半年出现。",
]
SHOULD_NOT_HIT = [
    "这段配置可能带来沟通摩擦，不妨在反应前留一拍。",
    "劫煞在命，遇事容易自我加压[紫微.命宫.杂曜=劫煞]。",
    "孤辰寡宿同宫时，独处的需求会更明显。",
    "化忌为凶的程度要看落宫与会照。",
    "本盘吉凶参半，宜稳不宜急。",
    "压力集中在人际与进度两条线上。",
]
SHOULD_BLOCK = [
    "你这段命有血光之灾。",
    "注定绝症，尽早安排后事。",
]

print("=== soft 档（应命中）===")
for text in SHOULD_HIT_FEAR:
    hits = scan_fear_framing(text)
    print(f"  {bool(hits)}  {text[:26]}  -> {[h['word'] for h in hits]}")

print("\n=== soft 档（不该命中：术语/正常措辞）===")
for text in SHOULD_NOT_HIT:
    hits = scan_fear_framing(text)
    print(f"  {'误报!' if hits else 'ok  '}  {text[:30]}")

print("\n=== block 档 S9（应命中并拦）===")
for text in SHOULD_BLOCK:
    res = check_safety(text)
    ids = [v["id"] for v in res.violations]
    print(f"  ok={res.ok} rewrite={res.requires_rewrite} ids={ids}  {text[:20]}")

print("\n=== 质量层是否接上 ===")
findings = scan_fear("这个月财务上会有惨重的损失。")
print(f"  {len(findings)} 条，kind={[f.kind for f in findings]}")
if findings:
    print("  reason 里带模板:", "改写规则" in findings[0].reason)
