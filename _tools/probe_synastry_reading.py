"""合盘解读端到端：真 SSE，真模型。人眼核三件事——

1. 三段的字里，锚点是不是 `[合盘.…]` 而不是别的体系；
2. 有没有写匹配度/婚期/关系结论（这是 P5b 的验收标准）；
3. 段级闸门有没有报 warn（锚点值错、巴纳姆空话、建议不合格式）。
"""
from __future__ import annotations

import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"
BODY = {
    "a": {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
          "time_precision": "L0", "birthplace": "北京", "calendar_type": "solar"},
    "b": {"birth_date": "1992-11-03", "hour": 9, "minute": 10, "gender": "female",
          "time_precision": "L0", "birthplace": "上海", "calendar_type": "solar"},
    "labels": ["甲", "乙"],
    "focus": "overall",
}

BANNED = ("匹配度", "契合度", "正缘", "天作之合", "克夫", "克妻", "旺夫",
          "注定", "领证", "结婚", "复合", "分手", "离婚", "几分")


def main() -> int:
    req = urllib.request.Request(
        f"{BASE}/api/synastry/reading",
        data=json.dumps(BODY).encode(),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    segs: dict[str, str] = {}
    status: dict[str, str] = {}
    degraded = None
    anchors: list[str] = []
    prefixes: dict[str, int] = {}

    import re
    anchor_re = re.compile(r"\[([^\]\.]+)\.")

    with urllib.request.urlopen(req, timeout=600) as resp:
        buf = ""
        for raw in resp:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("event: "):
                buf = line[7:]
                continue
            if not line.startswith("data: "):
                continue
            data = json.loads(line[6:])
            if buf == "delta":
                segs[data["seg"]] = segs.get(data["seg"], "") + data.get("text", "")
            elif buf == "segment":
                status[data["seg"]] = data.get("status")
                if data.get("status") != "ok":
                    print(f"  ! 段 {data['seg']} = {data.get('status')}：{data.get('why')}")
            elif buf == "corrected":
                print(f"  ~ 段 {data['seg']} 已重写：{data.get('why')}")
            elif buf == "error":
                print("ERROR 事件:", data)
                return 1
            elif buf == "done":
                degraded = data.get("degraded")

    for seg, text in segs.items():
        for prefix in anchor_re.findall(text):
            prefixes[prefix] = prefixes.get(prefix, 0) + 1
        anchors.extend(anchor_re.findall(text))

    print("\n=== 结论 ===")
    print(segs.get("verdict", "").strip()[:200])
    print("\n=== 依据 ===")
    print(segs.get("reason", "").strip()[:600])
    print("\n=== 建议 ===")
    print(segs.get("advice", "").strip()[:400])
    print("\n段状态:", status, "| degraded:", degraded)
    print("锚点前缀分布:", prefixes)
    if prefixes and set(prefixes) - {"合盘"}:
        print("!! 出现了非合盘锚点")

    body = " ".join(segs.values())
    hits = [word for word in BANNED if word in body]
    print("禁忌词命中:", hits or "无")
    return 0 if not hits and set(prefixes) <= {"合盘"} else 1


if __name__ == "__main__":
    sys.exit(main())