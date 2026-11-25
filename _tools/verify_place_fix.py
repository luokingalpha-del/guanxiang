"""验证出生地修复：新城市能出三盘，未知城市给出可行动的错误。

对着**真实运行的服务**打，不走 TestClient——TestClient 不经过 ASGI 之外的任何一层，
而这次要验的正是"用户拿到的响应长什么样"。
"""

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"


def slots(city):
    return {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
            "time_precision": "L0", "gender": "male",
            "birthplace": city, "calendar_type": "solar"}


def post_reading(city):
    body = json.dumps({"mode": "chart", "focus": "overall", "slots": slots(city)},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/api/reading", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def chart_kinds(text):
    kinds = []
    for line in text.splitlines():
        if not line.startswith("data: "):
            continue
        try:
            data = json.loads(line[6:])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("kind") in ("bazi", "ziwei", "astro"):
            if data.get("kind") not in kinds:
                kinds.append(data["kind"])
    return kinds


def main():
    ok = True
    for city in ("景德镇", "洛阳", "东莞", "绍兴"):
        status, text = post_reading(city)
        kinds = chart_kinds(text)
        good = status == 200 and set(kinds) == {"bazi", "ziwei", "astro"}
        ok &= good
        print(f"{'✅' if good else '❌'} {city:5} HTTP {status}  盘 = {kinds or '（无）'}")

    for city in ("火星城", "纽约"):
        status, text = post_reading(city)
        try:
            detail = json.loads(text).get("detail", "")
        except json.JSONDecodeError:
            detail = text[:120]
        good = status == 422 and "坐标" in detail and "重试" not in detail
        ok &= good
        print(f"{'✅' if good else '❌'} {city:5} HTTP {status}  {detail}")

    print("\n结果：" + ("全部符合预期" if ok else "存在不符合预期的项"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())