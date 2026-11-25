"""线上验证：三盘合参的紫微卡里有没有流年（P2-5.3）。

命令行 curl 在 Windows 下会把中文请求体弄坏，所以用 urllib 自己发。
"""

import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
         "gender": "male", "birthplace": "北京", "calendar_type": "solar"}


def main() -> int:
    body = json.dumps({"mode": "chart", "focus": "overall", "slots": SLOTS},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/reading", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read().decode("utf-8")

    charts = []
    for block in raw.split("\n\n"):
        lines = [line for line in block.split("\n") if line.strip()]
        kind = next((line[7:] for line in lines if line.startswith("event: ")), None)
        data = next((line[6:] for line in lines if line.startswith("data: ")), None)
        if kind == "chart" and data:
            charts.append(json.loads(data))
        if kind == "error":
            print("❌ 流里报错：", data)
            return 1

    ok = True
    for card in charts:
        print(f"{card['kind']:6s} | {card['summary']}")
    ziwei = next((c for c in charts if c["kind"] == "ziwei"), None)
    if ziwei is None:
        print("❌ 没有紫微卡")
        return 1
    if "流年" not in ziwei["summary"]:
        print("❌ 紫微摘要里没有流年")
        ok = False
    if "命宫" not in ziwei["summary"]:
        print("❌ 摘要里没有流年命宫")
        ok = False
    print("\n" + ("流年已在盘面上露出" if ok else "流年仍未露出"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())