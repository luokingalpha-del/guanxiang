# -*- coding: utf-8 -*-
"""把 `docs/79-样本评分表.csv` 的分数汇总成基线（docs/74 P2-7 的第二步）。

三个维度各 1–5 分（1 最差、5 最好）：
- 具体性：有没有具体到能对号入座的行为，而不是"性格温和"；
- 可核对性：每个判断能不能回到盘面/原文；
- 专业性：术语用得对不对、有没有白话解释。

用法：
    .\\_tools\\python311\\python.exe _tools\\score_baseline.py
    .\\_tools\\python311\\python.exe _tools\\score_baseline.py --csv 别的表.csv

行为：
- 只统计**三列都填了数字**的行；没填的行计入 `pending`，不算 0 分；
- 分数不是 1–5 的整数 → 报错并指出行号（不静默吞）；
- 输出总体均值、各维度均值、分位与最差 10 条；`--json` 打一份机器可读结果。
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

CSV_DEFAULT = Path("docs/79-样本评分表.csv")
DIMS = ("具体性(1-5)", "可核对性(1-5)", "专业性(1-5)")


def load(path: Path) -> tuple[list[dict], list[int]]:
    scored: list[dict] = []
    pending: list[int] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            values = []
            missing = False
            for dim in DIMS:
                raw = (row.get(dim) or "").strip()
                if not raw:
                    missing = True
                    continue
                try:
                    value = int(raw)
                except ValueError as exc:
                    raise SystemExit(f"第 {row.get('编号')} 行「{dim}」不是数字：{raw!r}") from exc
                if not 1 <= value <= 5:
                    raise SystemExit(f"第 {row.get('编号')} 行「{dim}」超出 1–5：{value}")
                values.append(value)
            if missing:
                pending.append(int(row.get("编号") or 0))
                continue
            scored.append({
                "id": row.get("编号"),
                "mode": row.get("模块"),
                "scores": dict(zip(DIMS, values)),
                "total": sum(values),
            })
    return scored, pending


def summarize(scored: list[dict]) -> dict:
    if not scored:
        return {"n": 0}
    out: dict = {"n": len(scored)}
    for dim in DIMS:
        values = [item["scores"][dim] for item in scored]
        out[dim] = {
            "mean": round(statistics.mean(values), 2),
            "median": statistics.median(values),
            "min": min(values),
        }
    totals = [item["total"] for item in scored]
    out["total"] = {
        "mean": round(statistics.mean(totals), 2),
        "median": statistics.median(totals),
        "p10": sorted(totals)[max(0, int(len(totals) * 0.1) - 1)],
    }
    by_mode: dict[str, list[float]] = {}
    for item in scored:
        by_mode.setdefault(str(item["mode"]), []).append(item["total"])
    out["by_mode"] = {mode: round(statistics.mean(vals), 2) for mode, vals in sorted(by_mode.items())}
    out["worst"] = sorted(scored, key=lambda item: item["total"])[:10]
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=CSV_DEFAULT)
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args()
    if not args.csv.exists():
        raise SystemExit(f"找不到评分表：{args.csv}（先跑 _tools/export_scoring_samples.py）")
    scored, pending = load(args.csv)
    result = summarize(scored)
    result["pending"] = len(pending)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0
    if not scored:
        print(f"还没有打分：共 {len(pending)} 行待评（三列填满才算一条）")
        return 0
    print(f"样本数 {result['n']}（待评 {result['pending']}）")
    for dim in DIMS:
        stat = result[dim]
        print(f"  {dim}: 均值 {stat['mean']} / 中位 {stat['median']} / 最低 {stat['min']}")
    total = result["total"]
    print(f"  三维合计: 均值 {total['mean']} / 中位 {total['median']} / p10 {total['p10']}")
    print("  按模块合计均值:", result["by_mode"])
    print("  最差 10 条:")
    for item in result["worst"]:
        print(f"    #{item['id']} [{item['mode']}] 合计 {item['total']} {item['scores']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
