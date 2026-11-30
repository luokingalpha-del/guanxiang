"""端到端：真解读（拿响应头 X-Session-Id）→ 报告 JSON 是否带核对依据。"""
import json, urllib.request

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
         "time_precision": "L0", "birthplace": "北京"}
body = {"mode": "chart", "slots": SLOTS, "focus": "overall", "tier": "quick"}
req = urllib.request.Request(f"{BASE}/api/reading", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json; charset=utf-8"})
with urllib.request.urlopen(req, timeout=300) as resp:
    session_id = resp.headers.get("X-Session-Id")
    for _ in resp:
        pass
print("会话 id:", session_id)

report = json.loads(urllib.request.urlopen(
    f"{BASE}/api/session/{session_id}/report?format=json", timeout=120).read().decode("utf-8"))
blocks = next(s for s in report["sections"] if s["id"] == "base")["blocks"]
for block in blocks:
    if block.get("type") != "qa":
        continue
    ev = block.get("evidence") or []
    print(f"问答块：证据 {len(ev)} 条")
    for row in ev[:8]:
        print(f"   {row['key']:<14} 盘面={row['actual']}  声称={row['claimed']}  "
              f"ok={row['ok']}  {row['reason'] or ''}")
advice = next(s for s in report["sections"] if s["id"] == "advice")["items"]
print(f"建议 {len(advice)} 条")