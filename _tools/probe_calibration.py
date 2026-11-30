"""校准闭环实测：一次"不太像"真的会改变下一次生成吗？

流程（全部走 HTTP，和界面同一条路径）：
1. 起一次解读（chart 模式），拿 client 与 session；
2. 给第 1 张卡打 `off`（不太像）、第 2 张卡打 `think`（想深入）；
3. 用同一个 client 再起一次解读；
4. 打印第二次的提示词里是否出现反馈块，以及**盘面是否一字未变**。

第 4 步是这条线最难的地方：反馈能改措辞，不能改盘。所以两轮的
`/api/chart` 输出必须逐字节相同——脚本会直接断言这一点。

用法：
    .\\_tools\\python311\\python.exe _tools\\probe_calibration.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}
# 每次跑用新的 client：历史会累积，复用同一个 id 会把上一轮的标记带进来，
# 测出来的"避开了没有"就不是这一轮反馈的效果
CLIENT = f"probe-cal-{int(time.time())}"


def post(path: str, body: dict) -> dict:
    request = urllib.request.Request(f"{BASE}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:      # 把服务端的契约错误原样打出来
        print(f"  ！{path} → HTTP {error.code}: {error.read().decode('utf-8')[:300]}")
        raise


def read_stream(path: str, body: dict) -> tuple[dict, list[dict], str]:
    request = urllib.request.Request(f"{BASE}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    event, cards, session = "", [], ""
    with urllib.request.urlopen(request, timeout=900) as response:
        session = response.headers.get("x-session-id", "")
        for raw in response:
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:].strip()
            elif line.startswith("data: ") and event == "card":
                # 收尾会补发内容变过的卡（同 index 覆盖），这里按 index 去重
                payload = json.loads(line[6:])
                cards = [card for card in cards if card.get("index") != payload["index"]]
                cards.append(payload)
                cards.sort(key=lambda card: card["index"])
    return {"session_id": session}, cards, ""


def charts_of() -> str:
    request = urllib.request.Request(f"{BASE}/api/chart",
                                     data=json.dumps({"slots": SLOTS}).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.dumps(json.loads(response.read().decode("utf-8")),
                          ensure_ascii=False, sort_keys=True)


def main() -> int:
    first, cards, _ = read_stream("/api/reading", {"mode": "chart", "focus": "overall",
                                                   "tier": "deep", "slots": SLOTS,
                                                   "client": CLIENT})
    print(f"第一轮：{first['session_id']} · {len(cards)} 张卡")
    if len(cards) < 2:
        print("！卡太少，无法测校准")
        return 1
    for index in range(min(3, len(cards))):
        print(f"  [{index}] {cards[index]['title']}")

    for index, verdict in ((0, "off"), (1, "think")):
        saved = post("/api/feedback", {"session_id": first["session_id"],
                                       "item_index": index, "verdict": verdict,
                                       "target": "card", "client": CLIENT})
        print(f"反馈 → 卡{index} {verdict}：{saved.get('verdict')}")

    carry = json.loads(urllib.request.urlopen(
        f"{BASE}/api/carryover?client={CLIENT}", timeout=60).read().decode("utf-8"))
    cards_doc = carry.get("last_cards") or []
    print("carryover 里的卡：", [card.get("title") for card in cards_doc][:5])
    print("下次要避开的主题：", carry.get("avoid_themes"))
    print("下次要写深的主题：", carry.get("deeper_themes"))
    # 提示词里到底有没有这段——这是"反馈真的进了下一次生成"的确定证据（不靠观感）
    from engine.orchestrator.llm_writer import _cards_prompt
    prompt = _cards_prompt(("bazi", "ziwei", "astro"),
                           avoid=carry.get("avoid_themes"),
                           deeper=carry.get("deeper_themes"))
    block = "【已知反馈】" in prompt
    print("下一次的系统提示词含反馈块：", "是" if block else "否（校准没接上）")

    before = charts_of()
    second, tuned_cards, _ = read_stream("/api/reading",
                                        {"mode": "chart", "focus": "overall",
                                         "tier": "deep", "slots": SLOTS, "client": CLIENT})
    after = charts_of()
    print(f"第二轮：{second['session_id']} · {len(tuned_cards)} 张卡")
    print("盘面两轮是否一致：", "一致" if before == after else "不一致（严重）")

    before_by_title = {card["title"]: (card.get("observe") or "") for card in cards}
    after_by_title = {card["title"]: (card.get("observe") or "") for card in tuned_cards}
    shared = sorted(set(before_by_title) & set(after_by_title))
    print(f"标题交集：{shared}")
    print("不再出现的主题：", sorted(set(before_by_title) - set(after_by_title)) or "（没有变化）")
    print("新出现的主题：", sorted(set(after_by_title) - set(before_by_title)) or "（没有变化）")
    # 校准要改的是**说法**：同名主题若逐字相同，说明反馈没有生效
    for title in shared:
        same = before_by_title[title].strip() == after_by_title[title].strip()
        mark = "逐字相同（反馈未生效）" if same else "说法变了"
        print(f"  「{title}」{mark}")
        if not same:
            print(f"    前：{before_by_title[title][:60]}")
            print(f"    后：{after_by_title[title][:60]}")
    return 0 if before == after else 1


if __name__ == "__main__":
    sys.exit(main())
