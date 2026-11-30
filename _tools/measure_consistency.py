"""P3 一致性度量实测：跨次一致 + 与盘面一致。

用法：
    .\\_tools\\python311\\python.exe _tools\\measure_consistency.py
    .\\_tools\\python311\\python.exe _tools\\measure_consistency.py --chart   # 加上盘面真值核对

`--chart` 会用存档那套固定输入重排一次盘，然后拿 `verify.anchor_evidence`
逐条核对每轮解读里的每个锚点——这是"事实层一致性"的真值版本：
既看两次解读彼此是否自洽，也看每次解读跟盘面是否一致。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))   # 为了 from live_smoke import ...

from engine.reading.consistency import report  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# 存档那 6 轮用的固定输入（与 _tools/live_smoke.py 一致）
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
         "time_precision": "L0", "birthplace": "北京"}


def load(mod: str, out_dir: str = "_tools/live_out") -> list[str]:
    """按模块把 `r<N>-<mod>.md` 归组（同一张盘、不同轮的输出）。"""
    pattern = re.compile(rf"^r\d+-{mod}\.md$")
    out: list[str] = []
    for path in sorted((ROOT / out_dir).glob("*.md")):
        if pattern.match(path.name):
            out.append(path.read_text(encoding="utf-8"))
    return out


def build_charts() -> dict:
    """与测量台 `live_smoke.build_charts` 同一套建盘：紫微必须带流年。

    自己另写一遍会漏掉 `attach_liunian`，于是解读里的 `[紫微.流年.*]` 全部
    判成 path_not_found——那不是模型编造，是核对端少拼了一块（实测 83 条假不符）。
    """
    from live_smoke import build_charts as smoke_charts

    return smoke_charts()


def check_against_chart(texts: list[str], charts: dict) -> dict:
    """每一轮的每个锚点，跟盘面实际值对一遍。"""
    from engine.reading.verify import anchor_evidence

    rows = 0
    wrong: list[dict] = []
    unknown = 0
    for index, text in enumerate(texts, start=1):
        for row in anchor_evidence(text, charts):
            if row["kind"] == "kb":
                continue
            rows += 1
            if row["ok"] is False:
                wrong.append({"run": index, "key": row["key"],
                              "claimed": row["claimed"], "actual": row["actual"],
                              "reason": row["reason"]})
            elif row["ok"] is None:
                unknown += 1
    return {"rows": rows, "wrong": wrong, "unknown": unknown}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modules", default="bazi,ziwei,astro,fusion")
    parser.add_argument("--dir", default="_tools/live_out", help="存档目录")
    parser.add_argument("--chart", action="store_true", help="加上与盘面真值的核对")
    args = parser.parse_args()

    modules = [m.strip() for m in args.modules.split(",") if m.strip()]
    totals = {"runs": 0, "anchor_keys": 0, "conflict_keys": 0, "partial_keys": 0}
    texts_by_mod: dict[str, list[str]] = {}
    for mod in modules:
        texts = load(mod, args.dir)
        if not texts:
            print(f"[{mod}] 没有存档输出（{args.dir}/r*-{mod}.md）")
            continue
        texts_by_mod[mod] = texts
        summary = report(texts)
        for key in ("runs", "anchor_keys", "conflict_keys", "partial_keys"):
            totals[key] += summary[key]
        flag = {"consistent": "一致", "conflict": "冲突",
                "no_anchors": "无锚点可查"}[summary["verdict"]]
        print(f"[{mod}] {summary['runs']} 轮 · 锚点字段 {summary['anchor_keys']} 个 · "
              f"真矛盾 {summary['conflict_keys']} · 详略不同 {summary['partial_keys']} → {flag}")
        for key, values in summary["conflicts"].items():
            print(f"    ✗ {key}: {' / '.join(values)}")
        for key, values in summary["partial"].items():
            print(f"    ~ {key}: {' / '.join(values)}")

    if args.chart and texts_by_mod:
        charts = build_charts()
        print()
        total_rows = total_wrong = 0
        for mod, texts in texts_by_mod.items():
            result = check_against_chart(texts, charts)
            total_rows += result["rows"]
            total_wrong += len(result["wrong"])
            print(f"[{mod}] 盘面核对锚点 {result['rows']} 条 · 不符 {len(result['wrong'])} 条"
                  f" · 无法核对 {result['unknown']} 条")
            for item in result["wrong"][:6]:
                print(f"    ✗ 第{item['run']}轮 {item['key']}: 声称={item['claimed']} "
                      f"盘面={item['actual']} ({item['reason']})")
        totals["chart_rows"] = total_rows
        totals["chart_wrong"] = total_wrong

    print()
    print(json.dumps(totals, ensure_ascii=False))
    return 0 if totals["conflict_keys"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
