"""线上验证：走真实 HTTP 接口跑一局凯尔特十字，检查四项改动在落库结果里。

前置：后端在 127.0.0.1:8000 运行（replay 模式即可，不需要 key）。

注意接口形状（踩过一次）：`POST /api/reading` 自己**新建会话**并把 id 放在
响应头 `X-Session-Id`，请求体里没有 session_id；流必须被消费完才会落库。
"""

from __future__ import annotations

import json
import sys

import httpx

BASE = "http://127.0.0.1:8000"


def main() -> int:
    problems: list[str] = []
    events: list[str] = []
    with httpx.Client(base_url=BASE, timeout=180) as c:
        health = c.get("/api/health").json()
        print(f"health: {json.dumps(health, ensure_ascii=False)}")
        if not health.get("ok"):
            print("后端不可用")
            return 2

        payload = {
            "mode": "tarot",
            "slots": {"question": "要不要换工作", "spread": "celtic", "seed": 20260720},
            "question": "要不要换工作",
            "spread": "celtic",
        }
        chart_payload: dict | None = None
        kind_now = ""
        with c.stream("POST", "/api/reading", json=payload) as r:
            print(f"POST /api/reading → {r.status_code}")
            sid = r.headers.get("x-session-id")
            print(f"X-Session-Id: {sid}")
            for line in r.iter_lines():
                if line.startswith("event:"):
                    kind_now = line.split(":", 1)[1].strip()
                    events.append(kind_now)
                elif line.startswith("data:") and kind_now == "chart":
                    raw = line.split(":", 1)[1].strip()
                    try:
                        chart_payload = json.loads(raw)
                    except json.JSONDecodeError:
                        chart_payload = {"_raw": raw[:200]}
        event_kinds = [e for e in events if e]
        print(f"SSE 事件 {len(event_kinds)} 个：{sorted(set(event_kinds))}")
        if "error" in event_kinds:
            print("流里出现 error 事件")
            return 2
        if not sid:
            print("没拿到会话 id")
            return 2

        detail = c.get(f"/api/session/{sid}").json()
        print(f"落库会话：state={detail.get('state')} 消息 "
              f"{[(m.get('role'), len(m.get('text') or '')) for m in detail.get('messages') or []]}")

        # 这一层是前端真正拿到的东西。**注意**：chart 事件只带展示字段
        # （cards/seed/spread/spread_name/time_factor），完整 chart JSON 只在服务端
        # 用于拼提示词与落库，不出接口——模型侧字段由 verify_tarot_engine.py 核。
        if not chart_payload:
            problems.append("SSE 里没有 chart 事件")
            chart_payload = {}
        print(f"chart 事件顶层键：{sorted(chart_payload)}")
        kp = chart_payload.get("kind")
        body = chart_payload.get("payload") or {}
        cards = body.get("cards") or []
        spread = body.get("spread") or "three"
        seed = body.get("seed")
        want_n = {"single": 1, "three": 3, "diamond": 5, "moon": 4,
                  "horseshoe": 7, "celtic": 10}[spread]
        print(f"  kind={kp} spread={spread} seed={seed}")
        print(f"  cards {len(cards)} 张：{[c.get('position') for c in cards]}")
        if len(cards) != want_n:
            problems.append(f"{spread} 应给 {want_n} 张牌，实际 {len(cards)}")
        if not chart_payload.get("anchors"):
            problems.append("chart 事件没有 anchors（前端高亮要用）")

        # 复现：同一个 seed + 同牌阵必须拿回同一手牌。编号/缺席改动不该动到抽牌本身。
        if seed:
            again = c.get(f"/api/draw/{seed}", params={
                "spread": spread, "question": (body.get("question") or "复现核对"),
                "time_factor": body.get("time_factor") or "morning"})
            same = again.json() if again.status_code == 200 else {}
            got = [x.get("card") for x in (same.get("cards") or [])]
            want = [x.get("name") for x in cards]
            print(f"  /api/draw/{seed} 复现 → {'一致' if got == want else '不一致'}")
            if got != want:
                problems.append(f"复现失败：{got} != {want}")

        art = c.get(f"/api/session/{sid}/report", params={"format": "json"}).json()
        meta = art.get("meta") or {}
        print(f"report.json meta: {json.dumps(meta, ensure_ascii=False)}")
        if not meta.get("has_reading"):
            problems.append("落库结果里没有解读")
        print(f"report.json sections: {[s.get('id') for s in art.get('sections') or []]}")

    print()
    if problems:
        print(f"判定：失败（{len(problems)} 项）")
        for p in problems:
            print(f"  ✗ {p}")
        return 1
    print("判定：通过（接口层：事件/会话/复现三件事成立；模型侧字段由 verify_tarot_engine.py 核）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
