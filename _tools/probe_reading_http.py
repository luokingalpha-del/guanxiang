"""通过 HTTP 连跑几次解读，看建议段是否仍然被判不合格（放宽解析器后的实测）。"""
from __future__ import annotations

import json
import time
import urllib.request

BASE = "http://127.0.0.1:8000"
PAYLOAD = {
    "mode": "chart",
    "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
              "gender": "male", "time_precision": "L0", "birthplace": "北京"},
    "focus": "overall",
    "tier": "quick",
}


def run_once() -> dict:
    body = json.dumps(PAYLOAD).encode("utf-8")
    req = urllib.request.Request(f"{BASE}/api/reading", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    started = time.time()
    segs, done, suggest, text = [], {}, [], ""
    with urllib.request.urlopen(req, timeout=300) as resp:
        event = ""
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\r\n")
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                payload = line.split(":", 1)[1].strip()
                try:
                    data = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                if event == "delta":
                    text += data.get("text", "")
                elif event == "segment":
                    segs.append(data)
                elif event == "suggest":
                    suggest = data.get("items") if isinstance(data, dict) else data
                elif event == "done":
                    done = data
    return {"elapsed": round(time.time() - started, 1), "segs": segs, "done": done,
            "suggest": suggest, "len": len(text), "text": text}


for i in range(1, 4):
    out = run_once()
    status = " ".join(f"{s.get('seg')}={s.get('status')}" for s in out["segs"])
    items = out["suggest"] if isinstance(out["suggest"], list) else []
    sources = [it.get("source") for it in items if isinstance(it, dict)]
    print(f"[{i}] {out['elapsed']:>5}s 正文 {out['len']:>3} 字  degraded={out['done'].get('degraded')}")
    print(f"     段: {status}")
    print(f"     建议 {len(items)} 条  来源={sources}")
    warns = [s for s in out["segs"] if s.get("status") != "ok"]
    for w in warns:
        print(f"     warn: {w.get('seg')} — {w.get('why')}")
    # 被 warn 的段，正文的首句最能说明问题（是真空洞，还是格式判死）
    for w in warns:
        seg_name = {"verdict": "结论", "reason": "依据", "advice": "建议"}.get(w.get("seg"))
        if seg_name and out["text"]:
            print(f"     {seg_name}首句: {out['text'].splitlines()[0][:80]}")
    if not items and out["done"].get("degraded"):
        tail = out["text"][-200:].replace("\n", " / ")
        print(f"     正文尾部: {tail}")
