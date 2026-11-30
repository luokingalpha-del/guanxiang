"""校准 A/B：把"反馈到底有没有让模型换角度"变成一个数（docs/48）。

为什么不能只看一次：模型每次都不一样。第一轮的结论只有两条是确定的——
反馈进了提示词、盘面没变。要回答"有没有换角度"，必须**同时跑对照组**：

    对照组：同一份生辰，连起两次解读，不给任何反馈（量出模型自身的波动）
    实验组：同一份生辰，第一次标「不太像」，第二次带反馈再起（量出校准后的变化）

对比三个数：
1. **主题保留率**：被标「不太像」的那张卡，第二次还在不在（还在不算失败，说明是盘面结构）；
2. **说法差异度**：同名主题的「观察」句，1 − 字符二元组 Jaccard（越大越不同）；
3. **跑偏率**：第二次出现自检 fatal / 卡数为空的比例。

若实验组的说法差异度**不高于**对照组，就说明反馈没有带来额外变化——
那时候该说"校准没生效"，而不是挑一次好看的输出。

用法（API 要在跑，且配了 key）：
    .\\_tools\\python311\\python.exe _tools\\probe_calibration_ab.py --rounds 2
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male", "birthplace": "北京"}


def reading(client: str, focus: str = "overall") -> tuple[str, list[dict]]:
    """起一次解读，返回 (session_id, 卡片列表)。卡片按 index 去重（收尾会补发）。"""
    body = {"mode": "chart", "focus": focus, "tier": "deep", "slots": SLOTS,
            "client": client}
    request = urllib.request.Request(f"{BASE}/api/reading", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    cards: list[dict] = []
    session = ""
    event = ""
    with urllib.request.urlopen(request, timeout=900) as response:
        session = response.headers.get("x-session-id", "")
        for raw in response:
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:].strip()
            elif line.startswith("data: ") and event == "card":
                payload = json.loads(line[6:])
                cards = [card for card in cards if card["index"] != payload["index"]]
                cards.append(payload)
                cards.sort(key=lambda card: card["index"])
    return session, cards


def feedback(session: str, index: int, verdict: str, client: str) -> None:
    body = {"session_id": session, "item_index": index, "verdict": verdict,
            "target": "card", "client": client}
    request = urllib.request.Request(f"{BASE}/api/feedback", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=60).read()
    except urllib.error.HTTPError as error:
        print(f"  ！反馈失败 HTTP {error.code}: {error.read().decode('utf-8')[:200]}")


def bigrams(text: str) -> set[str]:
    cleaned = "".join(ch for ch in text if not ch.isspace())
    return {cleaned[i:i + 2] for i in range(len(cleaned) - 1)}


def similarity(left: str, right: str) -> float:
    """1 − Jaccard：0 = 说法完全一样，1 = 毫无共同之处。"""
    a, b = bigrams(left), bigrams(right)
    if not a or not b:
        return 0.0
    return round(1 - len(a & b) / len(a | b), 3)


def observe_of(cards: list[dict], title: str) -> str:
    for card in cards:
        if card.get("title") == title:
            return card.get("observe") or ""
    return ""


def compare(control: list[dict], treatment: list[dict], title: str) -> dict:
    kept = any(card.get("title") == title for card in treatment)
    before, after = observe_of(control, title), observe_of(treatment, title)
    return {"title": title, "kept": kept,
            "distance": similarity(before, after) if kept and before and after else None}


def main() -> int:
    parser = argparse.ArgumentParser(description="校准 A/B：量出反馈有没有带来额外变化")
    parser.add_argument("--rounds", type=int, default=2, help="每组跑几次（默认 2）")
    parser.add_argument("--focus", default="overall")
    args = parser.parse_args()
    rounds = max(1, args.rounds)
    stamp = int(time.time())

    def group(name: str, calibrate: bool) -> list[dict]:
        rows = []
        for index in range(rounds):
            client = f"ab-{name}-{stamp}-{index}"
            session, first = reading(client, args.focus)
            if not first:
                rows.append({"error": "第一轮没有卡"})
                continue
            title = first[0].get("title") or ""
            if calibrate:
                feedback(session, 0, "off", client)
            _session2, second = reading(client, args.focus)
            row = compare(first, second, title) if calibrate else {
                "title": title,
                "kept": any(card.get("title") == title for card in second),
                "distance": similarity(observe_of(first, title), observe_of(second, title))
                if observe_of(second, title) else None,
            }
            row["second_cards"] = len(second)
            row["fatal"] = sum(len(card.get("blocked") or []) for card in second)
            rows.append(row)
            print(f"  {name}#{index + 1} 「{title}」保留={row['kept']} "
                  f"差异度={row['distance']} 第二轮 {len(second)} 张卡 fatal={row['fatal']}")
        return rows

    print("对照组（不给反馈，连起两次）：")
    control = group("control", calibrate=False)
    print("实验组（第一张标「不太像」后再起）：")
    treatment = group("treatment", calibrate=True)

    def mean(rows: list[dict], key: str) -> float | None:
        values = [row[key] for row in rows if isinstance(row.get(key), (int, float))]
        return round(sum(values) / len(values), 3) if values else None

    summary = {
        "control_distance": mean(control, "distance"),
        "treatment_distance": mean(treatment, "distance"),
        "control_kept": sum(1 for row in control if row.get("kept")),
        "treatment_kept": sum(1 for row in treatment if row.get("kept")),
        "treatment_fatal": sum(row.get("fatal") or 0 for row in treatment),
        "samples": len(control) + len(treatment),
    }
    print("\n汇总：", json.dumps(summary, ensure_ascii=False))
    # 两条可能的信号，分开说：
    # (a) 被否掉的主题**少出现了**（保留率下降）；
    # (b) 主题还在，但说法差异度高于对照组。
    # 第一次实测走的是 (a)：实验组 0/2 保留、对照组 2/2 保留，所以 A/B 脚本
    # 不能把"没保留"当成"样本不足"——那恰恰是反馈起作用的一种形态。
    if summary["treatment_kept"] < summary["control_kept"]:
        print(f"→ 信号(a)：被标「不太像」的主题保留 {summary['treatment_kept']}/{rounds}，"
              f"对照组 {summary['control_kept']}/{rounds}——"
              "下一轮倾向于不再写这个主题（与「换角度、别再这么说」一致）")
    elif (summary["control_distance"] is not None
          and summary["treatment_distance"] is not None
          and summary["treatment_distance"] > summary["control_distance"]):
        print(f"→ 信号(b)：同名主题的说法差异度 {summary['treatment_distance']} > "
              f"对照组 {summary['control_distance']}")
    elif summary["control_distance"] is None and summary["treatment_distance"] is None:
        print("→ 两组都没保住该主题，样本不足，结论不下")
    else:
        print("→ 没有证据表明反馈改变了输出：不能说校准生效")
    if summary["treatment_fatal"]:
        print("→ 实验组出现 fatal 卡，先修内容纪律再谈校准")
    return 0


if __name__ == "__main__":
    sys.exit(main())
