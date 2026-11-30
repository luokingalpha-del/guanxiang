"""追问的真实一轮：起盘 → 拿 session → 问一句 → 看回答。

为什么不用 curl 手搓：`/api/followup` 的 session_id 在 SSE 的响应头
`X-Session-Id` 里，必须真的把一轮解读跑起来才有。

用法：
    .\\_tools\\python311\\python.exe _tools\\probe_followup.py
"""
from __future__ import annotations

import json
import time
import urllib.request

BASE = "http://127.0.0.1:8000"
BIRTH = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}
QUESTION = "2026 这一年哪几个月最要紧？"


def start_session() -> str:
    body = {"mode": "chart", "focus": "career", "tier": "quick", "slots": BIRTH}
    req = urllib.request.Request(f"{BASE}/api/reading",
                                data=json.dumps(body).encode(),
                                headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        session_id = resp.headers.get("X-Session-Id") or ""
        for _line in resp:               # 把流读完，解读才算落库
            pass
    return session_id


def ask(session_id: str, question: str) -> dict:
    body = {"session_id": session_id, "question": question}
    req = urllib.request.Request(f"{BASE}/api/followup",
                                data=json.dumps(body).encode(),
                                headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    session_id = start_session()
    print(f"会话：{session_id}")
    if not session_id:
        print("没有拿到 X-Session-Id，起盘这一步就没成")
        return 1

    started = time.time()
    got = ask(session_id, QUESTION)
    took = time.time() - started

    answer = got.get("answer", "")
    sentences = answer.count("。") + answer.count("！") + answer.count("？")
    print(f"问：{QUESTION}")
    print(f"答（{len(answer)} 字 / {sentences} 句 / {took:.1f}s）：{answer}")
    print(f"锚点对不上：{got.get('anchor_errors') or '无'}")

    ok = 2 <= sentences <= 6 and "仅供参考" not in answer
    print("句子数在 2–6 且没有免责收尾" if ok else "句子数或收尾不合格，需看提示词")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
