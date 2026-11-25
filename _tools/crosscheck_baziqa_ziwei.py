"""紫微交叉验证：我们的盘 vs BaziQA 的 iztro 盘（逐宫，不只看命宫）。

紫微是本项目唯一自研的排盘引擎（八字用 lunar_python，星盘用 Meeus/Moshier），
所以它最需要外部对照。BaziQA（MIT）的 17 份紫微盘由 iztro 2.5.8 排出，
每个命例直接给出命宫/身宫支、五行局，以及逐宫的主星、辅星、38 杂曜、长生十二神。

比的是"集合"不是"顺序"：宫位内星曜顺序不属于口径，属于排版。
"""

from __future__ import annotations

import json
import sys
import urllib.request

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.ziwei.engine import build_ziwei_chart  # noqa: E402

REPO = "ChenJiangxi/BaziQA"
HEADERS = {"User-Agent": "dsh-survey"}
FILES = [
    "charts/ziwei/hkjfma_2010.json", "charts/ziwei/hkjfma_2011.json",
    "charts/ziwei/hkjfma_2012.json", "charts/ziwei/hkjfma_2013.json",
    "charts/ziwei/hkjfma_2014.json", "charts/ziwei/hkjfma_2015.json",
    "charts/ziwei/hkjfma_2016.json", "charts/ziwei/hkjfma_2017.json",
    "charts/ziwei/hkjfma_2018.json", "charts/ziwei/hkjfma_2019.json",
    "charts/ziwei/hkjfma_2020.json", "charts/ziwei/contest8_2021.json",
    "charts/ziwei/contest8_2022.json", "charts/ziwei/contest8_2023.json",
    "charts/ziwei/contest8_2024.json", "charts/ziwei/contest8_2025.json",
    "charts/ziwei/contest8_2026.json",
]


def raw(path: str):
    url = f"https://raw.githubusercontent.com/{REPO}/main/{path}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def main() -> None:
    cases = []
    for path in FILES:
        try:
            data = raw(path)
        except Exception as exc:  # noqa: BLE001
            print(f"{path} 抓取失败：{exc}")
            continue
        for case_id, case in (data.get("charts") or {}).items():
            # 紫微盘这一侧的时间是 `input.date` + `timeIndex`（时辰序号），不是 datetime 串
            inp = case.get("input") or {}
            date = inp.get("date")
            idx = inp.get("timeIndex")
            if not date or idx is None:
                continue
            cases.append((case_id, case, (date, int(idx), inp.get("gender"))))

    print(f"紫微命例 {len(cases)} 个\n")
    checked = 0
    agree = {"soul": 0, "body": 0, "ju": 0,
             "major": 0, "minor": 0, "adjective": 0, "changsheng": 0}
    diffs: list[tuple] = []

    for case_id, case, stated in cases:
        theirs = {
            "soul": case.get("soul_palace_branch"),
            "body": case.get("body_palace_branch"),
            "ju": case.get("five_elements_class"),
        }
        if not all(theirs.values()):
            continue
        checked += 1
        date, idx, gender = stated
        y, m, d = (int(x) for x in date.split("-"))
        # timeIndex 0..11 = 子..亥，区间 00:00~01:00、01:00~03:00 …；取区间**起点**
        # 落进早子时。第一版写成 23 点，等于把早子时当晚子时，自己制造了 1 例假不符。
        hour = 23 if idx >= 12 else idx * 2   # iztro 的 12 = 晚子时
        mine_chart = build_ziwei_chart({
            "calendar_type": "solar",
            "birth": {"year": y, "month": m, "day": d, "hour": hour, "minute": 0},
            "gender": "female" if (gender or "").startswith("女") else "male",
            "time_precision": "L0",
        })
        core = mine_chart["core"]
        mine = {"soul": core["soul_branch"], "body": core["body_branch"],
                "ju": core["five_elements"]}
        for key in ("soul", "body", "ju"):
            if mine[key] == theirs[key]:
                agree[key] += 1
            else:
                diffs.append((case_id, key, theirs[key], mine[key]))

        by_branch = {p["branch"]: p for p in mine_chart["palaces"]}
        for p in case.get("palaces") or []:
            branch = p.get("branch")
            myp = by_branch.get(branch)
            if not myp:
                diffs.append((case_id, "宫位缺失", branch, None))
                continue
            pairs = (
                ("major", [s["name"] for s in p["major_stars"]],
                 [s["name"] for s in myp["major_stars"]]),
                ("minor", [s["name"] for s in p["minor_stars"]],
                 [s["name"] for s in myp["minor_stars"]]),
                ("adjective", p.get("adjective_stars") or [],
                 [s["name"] for s in myp["adjective_stars"]]),
                ("changsheng", [p.get("changsheng12")] if p.get("changsheng12") else [],
                 [myp["changsheng"]] if myp["changsheng"] else []),
            )
            for key, want, got in pairs:
                if sorted(want) == sorted(got):
                    agree[key] += 1
                else:
                    diffs.append((case_id, f"{key}@{branch}", want, got))

    total_cells = checked * 12
    print(f"参与比对 {checked} 例（{total_cells} 个宫位格）")
    for key, label in (("soul", "命宫"), ("body", "身宫"), ("ju", "五行局"),
                       ("major", "主星集合"), ("minor", "辅星集合"),
                       ("adjective", "38 杂曜"), ("changsheng", "长生十二神")):
        unit = checked if key in ("soul", "body", "ju") else total_cells
        flag = "OK  " if agree[key] == unit else "FAIL"
        print(f"  [{flag}] {label:<8} {agree[key]}/{unit}")

    if diffs:
        print(f"\n不一致 {len(diffs)} 处，前 12 条：")
        for row in diffs[:12]:
            print(f"  {row}")


if __name__ == "__main__":
    main()