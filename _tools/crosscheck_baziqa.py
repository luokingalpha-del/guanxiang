"""用 BaziQA 的 117 个命例做外部交叉验证：我们的四柱 vs 他们的四柱。

为什么这件事值得做：我们现有的 1100+ 测试全是"自己跟自己"——fixture 与 golden
文件都是本仓库写的。BaziQA（MIT）的 117 个命例由出题老师用另两个引擎
（lunar-python / iztro）排出，且附主办方真实答案，是**外部**对照。

口径对齐（都按他们的 default_time_convention = "stated"）：
- 用 `time.stated.datetime`，即"原文写的时辰取中点"，不做真太阳时校正；
- 他们 23:00 换日（晚子时取次日日柱），我们默认 same_day，所以两种都跑并分别统计；
- 不传 birthplace → 我们的引擎不会做经度校正，与 stated 口径一致。
"""

from __future__ import annotations

import json
import sys
import urllib.request

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.bazi.engine import build_bazi_chart  # noqa: E402

REPO = "ChenJiangxi/BaziQA"
HEADERS = {"User-Agent": "dsh-survey"}

FILES = [
    "charts/bazi/hkjfma_2010.json", "charts/bazi/hkjfma_2011.json",
    "charts/bazi/hkjfma_2012.json", "charts/bazi/hkjfma_2013.json",
    "charts/bazi/hkjfma_2014.json", "charts/bazi/hkjfma_2015.json",
    "charts/bazi/hkjfma_2016.json", "charts/bazi/hkjfma_2017.json",
    "charts/bazi/hkjfma_2018.json", "charts/bazi/hkjfma_2019.json",
    "charts/bazi/hkjfma_2020.json", "charts/bazi/contest8_2021.json",
    "charts/bazi/contest8_2022.json", "charts/bazi/contest8_2023.json",
    "charts/bazi/contest8_2024.json", "charts/bazi/contest8_2025.json",
    "charts/bazi/contest8_2026.json",
]


def raw(path: str) -> str:
    url = f"https://raw.githubusercontent.com/{REPO}/main/{path}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return resp.read().decode("utf-8", "replace")


def parse_stated(text: str) -> dict:
    """'1954-03-18 16:00' → birth dict"""
    date_part, _, time_part = text.partition(" ")
    y, m, d = (int(x) for x in date_part.split("-"))
    hh, _, mm = time_part.partition(":")
    return {"year": y, "month": m, "day": d, "hour": int(hh), "minute": int(mm or 0)}


def ours(birth: dict, gender: str, late_zi: str) -> dict:
    chart = build_bazi_chart({
        "calendar_type": "solar",
        "birth": birth,
        "gender": gender if gender in ("male", "female") else "male",
        "time_precision": "L0",
        # 口径走 options 子对象；放顶层会被静默忽略（第一次就是这么跑出 111/116 的）
        "options": {"late_zi_rule": late_zi, "true_solar_time": False},
    })
    pillars = chart["pillars"]
    return {k: pillars[k]["ganzhi"] for k in ("year", "month", "day", "time")}


def main() -> None:
    cases = []
    for path in FILES:
        try:
            data = json.loads(raw(path))
        except Exception as exc:  # noqa: BLE001
            print(f"{path} 抓取失败：{exc}")
            continue
        for case_id, case in (data.get("charts") or {}).items():
            stated = ((case.get("time") or {}).get("stated") or {}).get("datetime")
            if not stated:
                continue
            cases.append((path.split("/")[-1], case_id, case, stated))

    print(f"命例 {len(cases)} 个\n")

    stats = {"same_day": {"match": 0, "diff": 0}, "next_day": {"match": 0, "diff": 0}}
    details = []
    skipped: list[tuple[str, str]] = []
    for _, case_id, case, stated in cases:
        pillars = (case.get("chart") or {}).get("pillars") or {}
        # 他们的第四柱叫 hour，我们叫 time
        if not all(k in pillars for k in ("year", "month", "day", "hour")):
            # 时辰未知的命例没有时柱，无法逐柱比对；单独计数，不混进分母
            skipped.append((case_id, "缺时柱"))
            continue
        theirs = {"year": pillars["year"]["ganzhi"], "month": pillars["month"]["ganzhi"],
                  "day": pillars["day"]["ganzhi"], "time": pillars["hour"]["ganzhi"]}
        birth = parse_stated(stated)
        for rule in ("same_day", "next_day"):
            mine = ours(birth, case.get("gender") or "male", rule)
            same = mine == theirs
            stats[rule]["match" if same else "diff"] += 1
            if not same and rule == "next_day":
                details.append((case_id, stated, theirs, mine))

    for rule, s in stats.items():
        total = s["match"] + s["diff"]
        print(f"晚子时口径 {rule:<9} 完全一致 {s['match']}/{total}")

    if skipped:
        print(f"\n跳过 {len(skipped)} 例（{'、'.join(sorted({r for _, r in skipped}))}）："
              f"{', '.join(c for c, _ in skipped)}")

    print(f"\n按 next_day 口径不一致的 {len(details)} 例：")
    for case_id, stated, theirs, mine in details[:15]:
        diff = {k: (theirs[k], mine[k]) for k in theirs if theirs[k] != mine[k]}
        print(f"  {case_id:<22} {stated}  {diff}")
    print("\n把未修好的两例以上路径落盘，便于逐个查：_tools/baziqa_mismatch.json")
    with open(r"D:\DeepSeek\紫薇斗数\_tools\baziqa_mismatch.json", "w", encoding="utf-8") as fh:
        json.dump([{"case": c, "stated": s, "theirs": t, "mine": m}
                   for c, s, t, m in details], fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
