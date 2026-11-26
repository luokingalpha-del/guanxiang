"""离线把 `anchor_not_used` 逐条落到证据上：这句话、这个锚点、差在哪。

为什么要这个脚本：`anchor_not_used` 是首版第一大问题（docs/27：24 次生成里 35 条），
它到底是"模型盖空章"还是"判据太死"——只看类别计数永远不知道，
而这两者的修法完全相反（前者改提示词，后者改代码）。
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.reading.barnum import (  # noqa: E402
    ANCHOR_RE,
    KEY_STOPWORDS,
    _echoed,
    _split_expected,
    _strip_anchors,
    scan_quality,
)

KINDS = ("bazi", "ziwei", "astro")


def explain(sentence: str) -> list[str]:
    """复现判定链，返回"每个锚点为什么没被认"的短说明。"""
    body = _strip_anchors(sentence)
    notes: list[str] = []
    for m in ANCHOR_RE.finditer(sentence):
        part = m.group(2)
        if "=" not in part:
            notes.append(f"{m.group(0)} → 无值锚点（不计）")
            continue
        key, expected = part.split("=", 1)
        tokens = _split_expected(expected) or {expected}
        ok = [t for t in tokens if _echoed(t, body, key)]
        last = [s for s in key.split(".") if s][-1]
        if ok:
            notes.append(f"{m.group(0)} → 命中 {ok}")
        elif last in KEY_STOPWORDS:
            notes.append(f"{m.group(0)} → 值 {sorted(tokens)} 未出现；键名 `{last}` 属泛用词，不算")
        else:
            notes.append(f"{m.group(0)} → 值 {sorted(tokens)} 未出现")
    return notes


def main() -> int:
    buckets: Counter = Counter()
    rows: list[str] = []
    for kind in KINDS:
        for path in sorted(ROOT.glob(f"_tools/live_out/r*-{kind}.md")):
            text = path.read_text(encoding="utf-8")
            for f in scan_quality(text, kind=kind, overview_limit=100):
                if f.kind != "anchor_not_used":
                    continue
                notes = explain(f.text)
                body = _strip_anchors(f.text)
                compact = re.sub(r"\s", "", body)
                reason = "其它"
                if any("无值锚点" in n for n in notes):
                    reason = "无值锚点"
                elif len(compact) <= 12:
                    reason = "正文极短（只剩结论）"
                elif any("键名" in n for n in notes):
                    reason = "键名是泛用词"
                else:
                    reason = "值确实没写进句子"
                buckets[reason] += 1
                rows.append(f"[{kind} {path.name}] {reason}\n    句：{f.text[:120]}\n    " +
                            "\n    ".join(notes))
    print("\n".join(rows))
    print("\n=== 归类 ===")
    for k, v in buckets.most_common():
        print(f"  {k}: {v}")
    print(f"  合计: {sum(buckets.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
