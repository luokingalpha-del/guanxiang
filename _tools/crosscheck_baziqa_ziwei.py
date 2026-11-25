"""紫微交叉验证：我们的命宫/身宫/五行局/紫微星 vs BaziQA 的 iztro 盘。

紫微是本项目唯一自研的排盘引擎（八字用 lunar_python，星盘用 Meeus/Moshier），
所以它最需要外部对照。BaziQA（MIT）的 17 份紫微盘由 iztro 2.5.8 排出，
每个命例直接给出 soul_palace_branch / body_palace_branch / five_elements_class。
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


def parse_stated(text: str) -> dict:
    date_part, _, time_part = text.partition(" ")
    y, m, d = (int(x) for x in date_part.split("-"))
    hh, _, mm = time_part.partition(":")
    return {"year": y, "month": m, "day": d, "hour": int(hh), "minute": int(mm or 0)}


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
    checked = agree_soul = agree_body = agree_ju = agree_ziwei = 0
    ju_note = []
    diffs = []
    ziwei_diffs = []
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
                "ju": core["five_elements"], "ziwei": core["ziwei_branch"]}
        if mine["soul"] == theirs["soul"]:
            agree_soul += 1
        else:
            diffs.append((case_id, stated, "命宫", theirs["soul"], mine["soul"]))
        if mine["body"] == theirs["body"]:
            agree_body += 1
        else:
            diffs.append((case_id, stated, "身宫", theirs["body"], mine["body"]))
        if mine["ju"] == theirs["ju"]:
            agree_ju += 1
        else:
            ju_note.append((case_id, stated, theirs["ju"], mine["ju"]))
        # 紫微星所在宫：从他们的 palaces 里找紫微
        ziwei_their = None
        for p in case.get("palaces") or []:
            stars = p.get("major_stars") or p.get("stars") or []
            names = [s.get("name") if isinstance(s, dict) else s for s in stars]
            if any("紫微" in str(n) for n in names):
                ziwei_their = p.get("branch") or p.get("earthly_branch")
        if ziwei_their and ziwei_their == mine["ziwei"]:
            agree_ziwei += 1
        elif ziwei_their:
            ziwei_diffs.append((case_id, stated[:2], ziwei_their, mine["ziwei"]))

    print(f"参与比对 {checked} 例")
    print(f"  命宫一致 {agree_soul}/{checked}")
    print(f"  身宫一致 {agree_body}/{checked}")
    print(f"  五行局一致 {agree_ju}/{checked}")
    print(f"  紫微星所在宫一致 {agree_ziwei}/{checked}")
    if ju_note:
        print("\n五行局不一致：")
        for row in ju_note[:10]:
            print(f"  {row}")
    if diffs:
        print("\n宫位不一致：")
        for row in diffs[:10]:
            print(f"  {row}")
    if ziwei_diffs:
        print("\n紫微星位置不一致：")
        for row in ziwei_diffs[:10]:
            print(f"  {row}")


if __name__ == "__main__":
    main()
