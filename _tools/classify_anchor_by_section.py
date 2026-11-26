"""看 `anchor_not_used` 落在报告的哪一节——决定该改提示词还是改闸门。

如果集中在「建议」节，说明模型把建议句当成了盘面断言的落点：
建议是行动，不该挂盘面锚点；这种情况改模板（建议不挂锚点）比加一万句叮嘱有效。
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.reading.barnum import scan_quality  # noqa: E402

HEAD_RE = re.compile(r"^#{1,3}\s")
ADVICE_WORDS = ("建议", "本周", "本月", "第 1 周", "第 2 周", "可观察结果", "验证", "回看",
                "动作", "先", "试着")


def section_of(lines: list[str], target: str) -> str:
    current = "(前言)"
    for line in lines:
        if HEAD_RE.match(line.strip()):
            current = line.strip()[:30]
        if target[:24] in line:
            return current
    return "(未定位)"


def main() -> int:
    counter: Counter = Counter()
    detail: dict[str, list[str]] = {}
    for kind in ("bazi", "ziwei", "astro", "fusion"):
        for path in sorted(ROOT.glob(f"_tools/live_out/r*-{kind}.md")):
            text = path.read_text(encoding="utf-8")
            lines = text.splitlines()
            for f in scan_quality(text, kind=kind, overview_limit=100):
                if f.kind != "anchor_not_used":
                    continue
                sec = section_of(lines, f.text)
                looks_advice = any(w in f.text for w in ADVICE_WORDS)
                bucket = f"{kind} · {sec}" + (" [建议语气]" if looks_advice else "")
                counter[bucket] += 1
                detail.setdefault(bucket, []).append(f.text[:90])
    for bucket, n in counter.most_common():
        print(f"\n### {bucket}  ×{n}")
        for s in detail[bucket][:3]:
            print("   ", s)
    print("\n合计", sum(counter.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
