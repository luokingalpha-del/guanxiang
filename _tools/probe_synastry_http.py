"""合盘端到端：真 HTTP 打 /api/synastry，人眼核一遍差异表。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
PAIR = {
    "a": {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
          "time_precision": "L0", "birthplace": "北京", "calendar_type": "solar"},
    "b": {"birth_date": "1992-11-03", "hour": 9, "minute": 10, "gender": "female",
          "time_precision": "L0", "birthplace": "上海", "calendar_type": "solar"},
    "labels": ["他", "她"],
}


def post(body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(f"{BASE}/api/synastry",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def main() -> int:
    status, body = post(PAIR)
    print("HTTP", status)
    result = body.get("result") or body
    print("体系:", result.get("systems_computed"), "| 缺席:", result.get("unavailable"))
    print("标签:", result["parties"]["a"]["label"], "×", result["parties"]["b"]["label"])
    print("score:", result["score"], "→", result["score_absent_reason"][:26])

    print("\n日主:", result["bazi"]["day_master"]["relation"]["text"])
    print("日支:", result["bazi"]["day_branch"]["a"], "×", result["bazi"]["day_branch"]["b"],
          "→", [r["type"] for r in result["bazi"]["day_branch"]["relations"]] or "无关系")
    print("五行差:", json.dumps(result["bazi"]["wuxing"]["delta"], ensure_ascii=False))
    print("跨盘相位:", result["astro"]["cross_aspects_total"], "条，",
          json.dumps(result["astro"]["aspect_counts"], ensure_ascii=False))
    for row in result["astro"]["cross_aspects"][:3]:
        print(f"   {row['a_planet']} {row['type']} {row['b_planet']}"
              f"  orb={row['orb']}  {row['a_sign']}/{row['b_sign']}  family={row['family']}")
    print("紫微互看:", result["ziwei"]["spouse_vs_soul"][0]["pair"],
          [r["type"] for r in result["ziwei"]["spouse_vs_soul"][0]["branch_relations"]] or "两支无关系")
    print("\n差异表:")
    for row in result["differences"]:
        print(f"   {row['dimension']}: {row['a']} × {row['b']} — {row['note'][:46]}")
    print("\n未计算:", "；".join(result["absent"][:3]), "…")
    return 0 if status == 200 and result["score"] is None else 1


if __name__ == "__main__":
    raise SystemExit(main())