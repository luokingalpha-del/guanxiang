"""星座模式的锚点实测：重新跑一次，看它现在写什么前缀。

修复前：`[占星.上升.星座=处女]`（本会话没有本命盘，闸门静默放过）。
修复后应当看到 `[星座.…]`，或至少被改写成星座前缀。
"""
from __future__ import annotations

import json
import re
import urllib.request

BASE = "http://127.0.0.1:8000"
BODY = {"mode": "zodiac", "zodiac_sign": "处女", "focus": "overall",
        "slots": {"birth_date": "1990-09-05"}}
ANCHOR = re.compile(r"\[(八字|紫微|星盘|占星|星座|塔罗)\.[^\]\n]+\]")

def main() -> int:
    req = urllib.request.Request(f"{BASE}/api/reading",
                                 data=json.dumps(BODY).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=420) as resp:
        session_id = resp.headers.get("X-Session-Id")
        streamed = b""
        for chunk in resp:
            streamed += chunk
    text = streamed.decode("utf-8", "replace")

    with urllib.request.urlopen(f"{BASE}/api/session/{session_id}/report?format=json",
                                timeout=60) as resp:
        report = json.loads(resp.read().decode("utf-8"))

    answer = ""
    evidence: list[dict] = []
    for section in report["sections"]:
        for block in section.get("blocks") or []:
            if block.get("type") == "qa":
                answer = block.get("answer") or ""
                evidence = block.get("evidence") or []

    anchors = ANCHOR.findall(answer) if answer else []
    prefixes = sorted({match.group(1) for match in ANCHOR.finditer(answer)})
    print(f"会话 {session_id}")
    print(f"锚点 {len(anchors)} 条：{anchors}")
    print(f"前缀：{prefixes}")
    print(f"证据行：{[(e['anchor'], e['ok'], e['reason']) for e in evidence]}")
    warn = [s for s in report["sections"] if s.get("status") == "warn"]
    print(f"warn 段：{[s['id'] for s in warn]}")
    print("正文首行：", answer.splitlines()[0][:90] if answer else "(空)")

    ok = bool(anchors) and prefixes == ["星座"] and all(
        e["ok"] is not False for e in evidence)
    print("结论：", "✓ 只引星座前缀且无值错" if ok else "✗ 仍有跨体系引用或值错")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
