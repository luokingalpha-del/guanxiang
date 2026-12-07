# -*- coding: utf-8 -*-
"""评分汇总脚本的验收（docs/74 P2-7）。

钉三件事：
1. 没填齐的行进"待评"，**不当 0 分**；
2. 分数越界/非数字要报错，不静默；
3. 均值/分位/最差 10 条算得对。
"""
from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "_tools" / "score_baseline.py"
HEADER = ["编号", "会话id", "模块", "方向", "生成时间", "正文（截断，评分对照原文请按会话id回查）",
          "具体性(1-5)", "可核对性(1-5)", "专业性(1-5)", "备注"]


def _write(tmp_path: Path, rows: list[list[str]]) -> Path:
    path = tmp_path / "scores.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(rows)
    return path


def _run(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--csv", str(path), "--json"],
                          capture_output=True, text=True, encoding="utf-8")


def test_unfilled_rows_are_pending_not_zero(tmp_path):
    path = _write(tmp_path, [
        ["1", "s1", "chart", "career", "", "x", "5", "4", "5", ""],
        ["2", "s2", "chart", "career", "", "x", "", "", "", ""],
    ])
    result = _run(path)
    assert result.returncode == 0, result.stderr
    import json

    data = json.loads(result.stdout)
    assert data["n"] == 1 and data["pending"] == 1
    assert data["total"]["mean"] == 14


def test_out_of_range_is_rejected(tmp_path):
    path = _write(tmp_path, [["1", "s1", "chart", "", "", "x", "9", "4", "5", ""]])
    result = _run(path)
    assert result.returncode != 0
    assert "1–5" in (result.stdout + result.stderr)


def test_worst_list_is_sorted(tmp_path):
    path = _write(tmp_path, [
        ["1", "s1", "chart", "", "", "x", "5", "5", "5", ""],
        ["2", "s2", "tarot", "", "", "x", "1", "2", "1", ""],
    ])
    result = _run(path)
    import json

    data = json.loads(result.stdout)
    assert data["worst"][0]["id"] == "2"
    assert data["by_mode"]["tarot"] == 4.0
