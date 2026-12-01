"""博士十二神 / 长生十二神：我们 vs iztro（195 例）——**手工探针**。

BaziQA 的盘里没有 boshi12，所以这一层单独直连 iztro 取金样本。
样本覆盖 15 个出生日 × 13 个时辰序号（含晚子时 12）× 男女交替。

与自动化测试的关系（别弄混）：
- 自动化版是 `tests/test_ziwei_shishen12.py`（同一份金样本、逐宫比对，CI 会跑）；
- 本脚本只做**人能看的人工对照**：打印前若干条差异，不做断言、不阻断任何流程。
  它原先没有 pytest 消费者，等于"有证据没人用"；现在有了自动化版，它的定位就只剩"想看细节时跑一下"。
- 注意：这里把 iztro 的 timeIndex 当 `idx * 2` 小时用，是**近似映射**（同一时辰内结果相同）。
  正式映射是 `tests/test_ziwei_alignment._hour_from_time_index`，两边不要各写一套还各说各的。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.ziwei.engine import build_ziwei_chart  # noqa: E402

GOLDEN = Path(r"D:\DeepSeek\紫薇斗数\_tools\iztro-oracle\shishen12_golden.json")


def main() -> None:
    cases = json.loads(GOLDEN.read_text(encoding="utf-8"))
    ok = {"changsheng": 0, "boshi": 0}
    total = {"changsheng": 0, "boshi": 0}
    diffs: list[tuple] = []

    for case in cases:
        y, m, d = (int(x) for x in case["date"].split("-"))
        idx = int(case["timeIndex"])
        hour = 23 if idx >= 12 else idx * 2
        chart = build_ziwei_chart({
            "calendar_type": "solar",
            "birth": {"year": y, "month": m, "day": d, "hour": hour, "minute": 0},
            "gender": "female" if case["gender"] == "女" else "male",
            "time_precision": "L0",
        })
        by_branch = {p["branch"]: p for p in chart["palaces"]}
        for p in case["palaces"]:
            mine = by_branch[p["branch"]]
            for key, theirs_key, mine_key in (
                ("changsheng", "changsheng12", "changsheng"),
                ("boshi", "boshi12", "boshi"),
            ):
                total[key] += 1
                theirs = p[theirs_key]
                got = mine[mine_key]
                if (theirs or None) == (got or None):
                    ok[key] += 1
                else:
                    diffs.append((case["date"], idx, case["gender"], p["branch"],
                                  theirs, got))

    print(f"样本 {len(cases)} 例（{total['boshi']} 个宫位格）")
    for key, label in (("changsheng", "长生十二神"), ("boshi", "博士十二神")):
        flag = "OK  " if ok[key] == total[key] else "FAIL"
        print(f"  [{flag}] {label} {ok[key]}/{total[key]}")
    if diffs:
        print(f"\n不一致 {len(diffs)} 处，前 12 条：")
        for row in diffs[:12]:
            print(f"  {row}")


if __name__ == "__main__":
    main()