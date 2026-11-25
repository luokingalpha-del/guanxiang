"""走产品真实路径：POST /api/reading → SSE 流 → 拼出三段文本。

与 `live_reading.py` 的区别：那个直接调 pipeline，这个经过
FastAPI + `LLMWriter`（分段流式写手）+ 编排器，是用户实际会遇到的那条路。
两条路各有各的失败方式，都要验。
"""

import json
import time
import urllib.request

BODY = {
    "mode": "chart",
    "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
              "time_precision": "L0", "gender": "male", "birthplace": "北京"},
    "kinds": ["bazi"],
    "user_text": "未来三个月该不该换工作",
}

req = urllib.request.Request(
    "http://127.0.0.1:8000/api/reading",
    data=json.dumps(BODY, ensure_ascii=False).encode(),
    headers={"Content-Type": "application/json"},
)

started = time.time()
event_name = None
counts: dict[str, int] = {}
segments: dict[str, list[str]] = {}
raw_sample: list[str] = []

with urllib.request.urlopen(req, timeout=300) as resp:
    for raw in resp:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line.startswith("event:"):
            event_name = line.split(":", 1)[1].strip()
            continue
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data:
            continue
        if len(raw_sample) < 2:
            raw_sample.append(f"{event_name}: {data[:160]}")
        counts[event_name or "?"] = counts.get(event_name or "?", 0) + 1
        try:
            ev = json.loads(data)
        except json.JSONDecodeError:
            continue
        if event_name in ("reply", "delta"):
            seg = ev.get("segment") or "?"
            segments.setdefault(seg, []).append(ev.get("text") or "")
        if event_name == "segment":
            print("段验收:", ev)
        if event_name == "corrected":
            print("段重写:", str(ev)[:120])
        if event_name == "done":
            print("done:", str(ev))
        if event_name == "error":
            print("后端报错:", ev)

print(f"耗时 {time.time()-started:.1f}s")
print("事件计数:", counts)
print("样例:", raw_sample)
for seg, parts in segments.items():
    text = "".join(parts)
    print(f"[{seg}] {len(text)} 字 | {text[:80]}")
print("三段合计:", sum(len("".join(p)) for p in segments.values()), "字")
