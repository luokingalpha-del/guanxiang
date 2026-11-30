"""验证卦的会话能出报告：总览有卦行、金句来自结果、导出不崩。

报告是"用户会带走的东西"，它崩了比页面崩更糟——用户看到的是 500。
"""
from __future__ import annotations

import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8000"
GUA = {"method": "数字卦", "when": "2026-11-30 15:22", "place": "北京", "numbers": [8, 8, 1]}


def main() -> int:
    body = json.dumps({"mode": "gua", "question": "这份工作要不要接", "gua": GUA},
                      ensure_ascii=False).encode()
    request = urllib.request.Request(f"{BASE}/api/reading", data=body,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        session_id = response.headers.get("X-Session-Id")
        for _ in response:
            pass
    print("session:", session_id)
    if not session_id:
        print("✗ 没拿到 X-Session-Id")
        return 1

    # 端点形状是 /session/{id}/report?format=json（不是 /report/{id}）
    url = f"{BASE}/api/session/{session_id}/report?format=json"
    with urllib.request.urlopen(url, timeout=120) as response:
        report = json.loads(response.read().decode("utf-8"))

    sections = {item.get("id"): item for item in report.get("sections") or []}
    rows = (sections.get("overview") or {}).get("rows") or []
    keys = [row.get("key") for row in rows]
    print("总览行:", keys)
    quote = (sections.get("line") or {}).get("text")
    print("金句:", quote)
    ok = True
    if "本卦" not in keys:
        print("✗ 总览里没有「本卦」行"); ok = False
    if not any(key == "起卦" for key in keys):
        print("✗ 总览里没有「起卦」行"); ok = False
    if not quote:
        print("✗ 金句为空"); ok = False
    print("通过" if ok else "未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
