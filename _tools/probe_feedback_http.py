"""P4 端到端：真解读 → 标反馈 → 承接上次 → 报告不受影响。

不需要人工点按钮，但每一步都走真 HTTP（真 LLM、真 SQLite）。
关键是最后一段：标记前后，报告的盘面与正文必须逐字节相同。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
CLIENT = "probeclient0001"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
         "time_precision": "L0", "birthplace": "北京"}


def request(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else raw), resp.headers
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8")), exc.headers


def main() -> int:
    body = {"mode": "chart", "slots": SLOTS, "focus": "career",
            "tier": "quick", "client": CLIENT}
    req = urllib.request.Request(f"{BASE}/api/reading", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        session_id = resp.headers.get("X-Session-Id")
        for _ in resp:
            pass
    print("会话:", session_id)

    _, report_before, _ = request("GET", f"/api/session/{session_id}/report?format=json")
    advice = next(s for s in report_before["sections"] if s["id"] == "advice")["items"]
    print(f"建议 {len(advice)} 条，index={[a.get('index') for a in advice]}")
    if not advice:
        print("没有可标记的建议，跳过")
        return 1

    for index, verdict in ((advice[0]["index"], "not_done"),
                           (advice[-1]["index"], "done")):
        status, payload, _ = request("POST", "/api/feedback", {
            "session_id": session_id, "item_index": index,
            "verdict": verdict, "client": CLIENT})
        print(f"  记 {index} → {verdict}：HTTP {status} {payload.get('verdict') or payload}")

    _, marks, _ = request("GET", f"/api/session/{session_id}/feedback")
    print("标记回读:", marks.get("marks"))

    _, carry, _ = request("GET", f"/api/carryover?client={CLIENT}")
    print(f"承接：has_data={carry['has_data']} 上次={carry['last_session']['focus']} "
          f"prior={carry['next_focus']} 落地率={carry['summary']['by_focus']}")
    print("排序:", [(r['focus'], r['stats'].get('done_rate')) for r in carry['ranking']])
    print("上次建议回显:", [(a['index'], a['verdict']) for a in carry['advice']])

    _, report_after, _ = request("GET", f"/api/session/{session_id}/report?format=json")
    same_charts = report_before["appendix"]["charts"] == report_after["appendix"]["charts"]
    same_sections = report_before["sections"] == report_after["sections"]
    print(f"报告不受反馈影响：盘面={same_charts} 四段={same_sections}")
    return 0 if (same_charts and same_sections) else 1


if __name__ == "__main__":
    raise SystemExit(main())
