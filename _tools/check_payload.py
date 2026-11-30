"""检查 SSE 里的盘面卡片是否带上了「三盘一瞥」需要的数据。

界面上的三列卡片（八字八个字 / 紫微四化 / 星盘元素条）只吃 `chart` 事件的
`payload`，所以这里直接看那条事件，而不是看 `/api/chart`——
后者本来就有整盘，看不出"卡片有没有数据"。

用法：.\\_tools\\python311\\python.exe _tools\\check_payload.py
"""
from __future__ import annotations

import json
import urllib.request

BODY = {
    "mode": "chart", "focus": "overall", "tier": "quick",
    "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
              "time_precision": "L0", "gender": "male", "birthplace": "北京"},
}


def main() -> int:
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/reading",
        data=json.dumps(BODY).encode(),
        headers={"Content-Type": "application/json"},
    )
    seen: list[str] = []
    with urllib.request.urlopen(req, timeout=300) as resp:
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\n")
            if not line.startswith("data: "):
                continue
            try:
                payload = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue
            kind = payload.get("kind") or ""
            card = payload.get("payload") or {}
            if isinstance(card, dict) and card.get("facts"):
                seen.append(kind)
                print(f"{kind}: {list(card.keys())}")
                print(f"   facts: {[f['k'] for f in card['facts']]}")
                if kind == "bazi":
                    print(f"   pillars: {[p['gan'] + p['zhi'] for p in card.get('pillars', [])]}")
                    print(f"   elements: {card.get('elements')}")
                if kind == "ziwei":
                    print(f"   sihua: {card.get('sihua')}")
            if payload.get("type") == "done":
                break

    missing = [k for k in ("bazi", "ziwei", "astro") if k not in seen]
    if missing:
        print(f"缺少一瞥数据的盘：{missing}")
        return 1
    print("三张盘都带上了 facts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
