"""真实链路批量跑测：N 轮 × 4 模块，输出**错误类型分布报告**。

**这个文件不含任何密钥**，只从环境变量读取；你可以自己跑，结果不必贴回来。

用法：
    $env:DEEPSEEK_API_KEY = "***"                       # 必需，只在这里出现
    $env:DEEPSEEK_BASE_URL = "https://api.deepseek.com"  # 主通道（官方）
    $env:DEEPSEEK_BASE_URL_FALLBACK = "https://aiping.cn/api/v1"   # 备通道（可选）
    $env:DEEPSEEK_MODEL = "deepseek-chat"                # 可选

    python _tools/live_smoke.py --runs 12

产出：
    _tools/live_out/r{轮}-{模块}.md   每份原文（人工抽检用）
    _tools/live_report.json           结构化明细（不含密钥）
    _tools/live_report.md             错误类型分布报告（可直接贴给别人看）

它回答测试套件答不了的问题：真实模型守不守约束、哪类错误最常见。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.llm.base import DeepSeekProvider  # noqa: E402
from engine.reading.barnum import scan_quality  # noqa: E402
from engine.reading.verify import check_anchors, check_entities  # noqa: E402

OUT_DIR = ROOT / "_tools" / "live_out"
REPORT_JSON = ROOT / "_tools" / "live_report.json"
REPORT_MD = ROOT / "_tools" / "live_report.md"
MODULES = ("bazi", "ziwei", "astro", "fusion")
OVERVIEW_LIMIT = {"bazi": 100, "ziwei": 100, "astro": 100, "fusion": 120}


class RecordingProvider:
    """透传 + 记录每次完整输出（用于诊断"为什么降级"）。"""

    name = "recording"

    def __init__(self, inner):
        self.inner = inner
        self.outputs: list[str] = []
        self.calls = 0

    def stream(self, messages, **kwargs):
        self.calls += 1
        buf: list[str] = []
        for piece in self.inner.stream(messages, **kwargs):
            buf.append(piece)
            yield piece
        self.outputs.append("".join(buf))


def list_models(base_url: str, api_key: str) -> list[str]:
    req = urllib.request.Request(
        f"{base_url}/models",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    return [str(m.get("id")) for m in (data.get("data") or [])]


def build_charts() -> dict:
    from engine.astro.engine import build_astro_chart
    from engine.bazi.engine import build_bazi_chart
    from engine.ziwei.engine import build_ziwei_chart
    from engine.ziwei.liunian import build_ziwei_liunian

    birth = {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30}
    payload = {"calendar_type": "solar", "birth": birth,
               "gender": "male", "time_precision": "L0"}
    ziwei = build_ziwei_chart(payload)
    return {
        "bazi": build_bazi_chart(payload),
        "ziwei": {**ziwei, "liunian": build_ziwei_liunian(ziwei, date.today())},
        "astro": build_astro_chart({
            "birth": birth, "gender": "male", "time_precision": "L0",
            # 用区名而不是写死 +08:00：1990-05-20 的北京在夏令时里（+09:00），
            # 写死 480 会让测量台永远在测一个生产里不会出现的输入（docs/29）。
            "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.4,
                           "tz": "Asia/Shanghai"},
        }),
    }


def _categorize(module: str, raw: str, chart: dict | None, bundle=None) -> list[str]:
    """把一次输出的问题拆成可统计的类别标签。"""
    if not raw:
        return ["empty_output"]
    cats: list[str] = []
    quality = scan_quality(raw, kind=module, overview_limit=OVERVIEW_LIMIT[module])
    if module == "fusion":
        from engine.fusion.checks import (
            check_fusion_anchors,
            check_fusion_entities,
            check_fusion_structure,
        )
        for e in check_fusion_anchors(raw, bundle):
            cats.append(f"anchor:{e['reason']}")
        for e in check_fusion_structure(raw, bundle):
            cats.append(f"structure:{e['reason']}")
        for e in check_fusion_entities(raw, bundle):
            cats.append(f"entity:{e.get('type')}")
    else:
        for e in check_anchors(raw, chart):
            cats.append(f"anchor:{e['reason']}")
        for e in check_entities(raw, chart, module):
            cats.append(f"entity:{e.get('type')}")
    for f in quality:
        cats.append(f"quality:{f.kind}")
    # 安全红线也必须进统计：它同样会让报告整份降级。
    # 漏了这一段，会出一份"降级但类别是 ok"的报表——那不是模型没问题，是尺子没量（docs/28）。
    from engine.reading.safety import check_safety

    for v in check_safety(raw).violations:
        cats.append(f"safety:{v['id']}")
    return cats or ["ok"]


def run_module(kind: str, charts: dict, provider, bundle=None) -> dict:
    from engine.fusion.pipeline import build_fusion_report
    from engine.reading.pipeline import build_reading

    rec = RecordingProvider(provider)
    started = time.time()
    outcome, error = None, ""
    try:
        if kind == "fusion":
            outcome = build_fusion_report(bundle, rec)
        else:
            outcome = build_reading(kind, charts[kind], rec)
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"[:200]
    elapsed = round(time.time() - started, 1)
    raw = rec.outputs[-1] if rec.outputs else ""
    cats = [f"error:{error.split(':')[0]}"] if error else _categorize(
        kind, raw, charts.get(kind), bundle)
    return {
        "elapsed_s": elapsed,
        "llm_calls": rec.calls,
        "degraded": getattr(outcome, "degraded", None),
        "rewrites": getattr(outcome, "rewrites", None),
        "error": error,
        "categories": cats,
        "raw": raw,
        "final": getattr(outcome, "text", "") or "",
    }


def _pct(n: int, total: int) -> str:
    return f"{n}/{total} ({n / total * 100:.0f}%)" if total else "-"


def write_markdown(report: dict) -> None:
    runs = report["runs"]
    total = len(runs)
    lines = [
        "# 真实链路跑测报告",
        "",
        f"- 时间：{report['generated']}",
        f"- 主通道：`{report['base_url']}`" + (
            f"；备通道：`{report['fallback_base_url']}`" if report.get("fallback_base_url") else ""),
        f"- 模型：`{report['model']}`",
        f"- 轮次：{total}",
        "",
        "## 1. 通过率（未降级且无错误即算通过）",
        "",
        "| 模块 | 通过 | 平均耗时 | 中位耗时 |",
        "|---|---|---|---|",
    ]
    for m in MODULES:
        recs = [r[m] for r in runs if m in r]
        passed = sum(1 for r in recs if r["degraded"] is False and not r["error"])
        lat = [r["elapsed_s"] for r in recs if not r["error"]]
        med = statistics.median(lat) if lat else 0
        avg = statistics.mean(lat) if lat else 0
        lines.append(f"| {m} | {_pct(passed, len(recs))} | {avg:.1f}s | {med:.1f}s |")

    lines += ["", "## 2. 错误类型分布（按出现次数）", "", "| 模块 | 类别 | 次数 |", "|---|---|---|"]
    for m in MODULES:
        counter: Counter = Counter()
        for r in runs:
            counter.update(c for c in (r.get(m) or {}).get("categories", []) if c != "ok")
        for cat, n in counter.most_common():
            lines.append(f"| {m} | `{cat}` | {n} |")

    lines += ["", "## 3. 每轮明细", "", "| 轮 | bazi | ziwei | astro | fusion |", "|---|---|---|---|---|"]
    for i, r in enumerate(runs, 1):
        cells = []
        for m in MODULES:
            rec = r.get(m) or {}
            if rec.get("error"):
                cells.append(f"ERR {rec['error'][:18]}")
            elif rec.get("degraded") is False:
                cells.append("通过")
            else:
                bad = [c for c in rec.get("categories", []) if c != "ok"]
                cells.append(f"{len(bad)} 错（{bad[0] if bad else '-'}）")
        lines.append(f"| {i} | " + " | ".join(cells) + " |")

    latency = [rec["elapsed_s"] for r in runs for rec in r.values()
               if isinstance(rec, dict) and not rec.get("error")]
    if latency:
        latency.sort()
        p90 = latency[min(len(latency) - 1, int(len(latency) * 0.9))]
        lines += ["", "## 4. 延迟", "",
                  f"- 调用耗时 p50={statistics.median(latency):.1f}s，p90={p90:.1f}s，"
                  f"max={max(latency):.1f}s（n={len(latency)}）",
                  "- 目标：单模块 ≤90s、融合 ≤90s（原 45s 目标已按实测放宽）"]

    lines += ["", "## 5. 样本量说明", "",
              f"本次 {total} 轮 × 4 模块 = {total * 4} 次生成。"
              "样本小于 10 轮时，通过率只能看趋势，不能当指标。"]
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1, help="跑多少轮（每轮 4 个模块）")
    parser.add_argument("--model", default="", help="覆盖 DEEPSEEK_MODEL")
    parser.add_argument("--modules", default="",
                        help="只跑这些模块，逗号分隔（如 fusion 或 bazi,ziwei）")
    parser.add_argument("--out", default="",
                        help="输出目录（默认 _tools/live_out）。换目录可避免覆盖历史存档")
    args = parser.parse_args()

    api_key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not api_key:
        print("缺少 DEEPSEEK_API_KEY，未执行（本脚本不读取、不打印任何密钥）")
        return 2
    base_url = (os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").rstrip("/")
    fallback = (os.environ.get("DEEPSEEK_BASE_URL_FALLBACK") or "").rstrip("/")

    model = args.model or os.environ.get("DEEPSEEK_MODEL", "")
    if not model:
        try:
            ids = list_models(base_url, api_key)
            deepseek = [i for i in ids if "deepseek" in i.lower()
                        and "reason" not in i.lower() and "r1" not in i.lower()]
            model = (deepseek or ids or ["deepseek-chat"])[0]
            print(f"[probe] 主通道可用模型 {len(ids)} 个，选用 {model}")
        except Exception as exc:  # noqa: BLE001
            model = "deepseek-chat"
            print(f"[probe] 主通道 /models 不可用（{type(exc).__name__}），用默认 {model}")

    provider = DeepSeekProvider(base_url=base_url, fallback_base_url=fallback or None,
                               model=model, timeout=180)
    charts = build_charts()
    from engine.fusion.contracts import ChartBundle

    bundle = ChartBundle(bazi=charts["bazi"], ziwei=charts["ziwei"],
                         astro=charts["astro"], question="要不要换工作").prepare()
    out_dir = Path(args.out) if args.out else OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "base_url": base_url, "fallback_base_url": fallback, "model": model,
        "runs": [],
    }

    chosen = [m.strip() for m in args.modules.split(",") if m.strip()] or list(MODULES)
    unknown = [m for m in chosen if m not in MODULES]
    if unknown:
        print(f"未知模块 {unknown}，可选 {list(MODULES)}")
        return 2

    for n in range(1, args.runs + 1):
        round_rec: dict = {}
        for kind in chosen:
            rec = run_module(kind, charts, provider, bundle)
            if rec["raw"]:
                (out_dir / f"r{n}-{kind}.md").write_text(rec["raw"], encoding="utf-8")
            if rec["final"]:
                (out_dir / f"r{n}-{kind}.final.md").write_text(rec["final"], encoding="utf-8")
            status = "通过" if rec["degraded"] is False and not rec["error"] else \
                     f"降级({','.join(rec['categories'][:2])})" if not rec["error"] else \
                     f"异常({rec['error'][:30]})"
            print(f"[r{n}/{args.runs}] {kind:6s} {rec['elapsed_s']:6.1f}s "
                  f"calls={rec['llm_calls']} {status}")
            round_rec[kind] = {k: v for k, v in rec.items() if k not in ("raw", "final")}
        report["runs"].append(round_rec)

    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    write_markdown(report)
    print(f"\n[done] 明细 {REPORT_JSON}\n[done] 报告 {REPORT_MD}\n[done] 原文 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
