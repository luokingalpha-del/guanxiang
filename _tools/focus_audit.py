# -*- coding: utf-8 -*-
"""六方向同盘审计（方案 R 验收，docs/80 §8）。

做什么：同一张盘、六个方向各跑一次真模型解读，量三件事——
  1. 卡片标题两两重合率（15 个方向对，严格相等；分母取两方向卡数较小者）；
  2. 每张卡能不能对上本方向的必答问题（离线 `match_question` 复算，与产线判据同源）；
  3. 标题里有没有「伤官格/七杀/天机」这类性格词（十神 + 十四主星字面命中）。

为什么固定 client：`api/routes/reading.py:121` 用请求体里的 `client` 串同一个人的多次
解读，`recent_titles` 只在同一个 client 上累计。脚本每次用新 client 的话，
`focus:cross_repeat` 永远测不到——P5-127 那次「未触发」就是这个原因（Fact）。

产出：`_tools/_scratch/focus_audit_<时间戳>.json` + 终端表。
不改任何产品代码；失败只记录，不重写、不降阈值。

跑法：
  $env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'
  .\_tools\python311\python.exe _tools\focus_audit.py
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.reading.directions import DIRECTIONS, match_question  # noqa: E402

SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
         "time_precision": "L0", "gender": "male",
         "birthplace": "北京", "calendar_type": "solar"}
FOCUSES = ("overall", "career", "love", "money", "academic", "study")

# docs/80 §8 的原话是「伤官格/七杀/天机」这类性格词。这里取十神与紫微十四主星的名字，
# 字面命中即计数（不做词义判断）——审计要的是可复核的名单，不是再判一次好坏。
PERSONALITY = ("正官", "七杀", "正印", "偏印", "食神", "伤官", "比肩", "劫财",
               "正财", "偏财", "紫微", "天机", "太阳", "武曲", "天同", "廉贞",
               "天府", "太阴", "贪狼", "巨门", "天相", "天梁", "破军")


def _question_text(focus: str, qid: str | None) -> str:
    if not qid:
        return ""
    for item in DIRECTIONS.get(focus, []):
        if item["id"] == qid:
            return item["question"]
    return ""


def ask(base: str, focus: str, client: str, timeout: float) -> dict:
    """一次流式解读：按 docs/70 坑 4 的读法，事件类型在 `event:` 行，JSON 只在 `data:` 行。"""
    body = {"mode": "chart", "focus": focus, "systems": ["bazi", "ziwei"],
            "slots": SLOTS, "client": client}
    request = urllib.request.Request(
        base + "/api/reading",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        method="POST")
    verdict, cards, form, errors, name = "", [], [], [], ""
    with urllib.request.urlopen(request, timeout=timeout) as response:
        for raw in response:
            line = raw.decode("utf-8").rstrip("\r\n")
            if line.startswith("event: "):
                name = line[7:].strip()
                continue
            if not line.startswith("data: "):
                continue
            try:
                payload = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if name == "delta" and payload.get("seg") == "verdict":
                verdict += payload.get("text", "")
            elif name == "card":
                cards.append(payload)
            elif name == "segment" and payload.get("seg") == "form":
                form.append(payload)
            elif name == "error":
                errors.append(payload)
            elif name == "done":
                break
    return {"verdict": verdict.strip(), "cards": cards, "form": form, "errors": errors}


def audit_one(base: str, focus: str, client: str, timeout: float, retries: int = 1) -> dict:
    attempt = 0
    while True:
        started = time.time()
        try:
            result = ask(base, focus, client, timeout)
            result["seconds"] = round(time.time() - started, 1)
            result["attempts"] = attempt + 1
            return result
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            attempt += 1
            if attempt > retries:
                return {"verdict": "", "cards": [], "form": [], "errors": [str(exc)],
                        "seconds": round(time.time() - started, 1), "attempts": attempt}
            print(f"  [{focus}] 第 {attempt} 次失败：{exc}；重试", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    client = f"audit-{stamp}"
    print(f"client={client} base={args.base}", flush=True)

    results: dict[str, dict] = {}
    for focus in FOCUSES:
        print(f"[{focus}] 请求中…", flush=True)
        data = audit_one(args.base, focus, client, args.timeout)
        for card in data["cards"]:
            qid = match_question(card.get("title") or "", focus)
            card["question_id"] = qid
            card["question"] = _question_text(focus, qid)
            card["focus_kinds"] = sorted({
                item.get("kind") for item in (card.get("style") or [])
                + (card.get("quality") or []) if str(item.get("kind", "")).startswith("focus:")})
        results[focus] = data
        print(f"[{focus}] cards={len(data['cards'])} {data['seconds']}s "
              f"attempts={data['attempts']} errors={len(data['errors'])}", flush=True)

    pairs = []
    for left, right in itertools.combinations(FOCUSES, 2):
        a = {card["title"] for card in results[left]["cards"] if card.get("title")}
        b = {card["title"] for card in results[right]["cards"] if card.get("title")}
        ha = {title.split("：")[0].strip() for title in a if title.split("：")[0].strip()}
        hb = {title.split("：")[0].strip() for title in b if title.split("：")[0].strip()}
        shared = sorted(a & b)
        shared_heads = sorted(ha & hb)
        pairs.append({
            "pair": f"{left}/{right}",
            "left_cards": len(a), "right_cards": len(b),
            "shared": shared, "shared_heads": shared_heads,
            "rate": round(len(shared) / (min(len(a), len(b)) or 1), 3),
            "jaccard": round(len(shared) / (len(a | b) or 1), 3),
            # 验收口径（用户 2026-12-07 拍板）：按标题冒号前的主语算，≤20%
            "head_rate": round(len(shared_heads) / (min(len(ha), len(hb)) or 1), 3),
            "head_jaccard": round(len(shared_heads) / (len(ha | hb) or 1), 3),
        })

    per_focus = {}
    for focus in FOCUSES:
        cards = results[focus]["cards"]
        missing = [card["title"] for card in cards
                   if card.get("title") and not card.get("question_id")]
        personal = [card["title"] for card in cards
                    if card.get("title") and any(term in card["title"] for term in PERSONALITY)]
        # 2026-12-07 拍板的口径：标题主干是问题，证据位可以带一个十神/主星名；
        # 只有"带了性格词却对不上任何问题"才算违规（整卡只讲性格）。
        personal_no_q = [card["title"] for card in cards
                         if card.get("title") and any(term in card["title"] for term in PERSONALITY)
                         and not card.get("question_id")]
        no_q = [card["title"] for card in cards
                if "focus:no_question" in (card.get("focus_kinds") or [])]
        per_focus[focus] = {
            "cards": len(cards),
            "with_question": len(cards) - len(missing),
            "missing_question": missing,
            "personality_titles": personal,
            "personality_without_question": personal_no_q,
            "no_question_findings": no_q,
            "form_kinds": [item.get("kind") for payload in results[focus]["form"]
                           for item in (payload.get("detail") or [])],
            "form_findings": [item.get("detail") for item in results[focus]["form"]],
            "errors": results[focus]["errors"],
            "seconds": results[focus]["seconds"],
        }

    worst = max(pairs, key=lambda row: row["head_rate"]) if pairs else None
    report = {
        "at": stamp, "client": client, "slots": SLOTS,
        "per_focus": per_focus, "pairs": pairs,
        "check": {
            "overlap_ok": bool(worst and worst["head_rate"] <= 0.20),
            "worst_pair": worst,
            "question_ok": all(row["with_question"] == row["cards"] for row in per_focus.values()),
            "personality_ok": all(not row["personality_without_question"]
                                  for row in per_focus.values()),
        },
        "cards": {focus: [
            {key: card.get(key) for key in
             ("title", "question_id", "question", "focus_kinds", "observe", "tension", "attempt")}
            for card in results[focus]["cards"]] for focus in FOCUSES},
    }

    print("\n=== 每方向 ===")
    for focus in FOCUSES:
        row = per_focus[focus]
        print(f"{focus:<9} cards={row['cards']} 有编号={row['with_question']} "
              f"无编号={len(row['missing_question'])} "
              f"性格词标题={len(row['personality_titles'])}"
              f"（其中无问题主语={len(row['personality_without_question'])}）")
        for card in report["cards"][focus]:
            print(f"  - [{card['question_id'] or '--'}] {card['title']}")
        for title in row["personality_without_question"]:
            print(f"    ! 只有性格、没有问题：{title}")

    print("\n=== 两两重合（主语口径；括号内为整标题口径；15 对）===")
    for row in sorted(pairs, key=lambda item: -item["head_rate"]):
        mark = " <= 20%" if row["head_rate"] <= 0.20 else "  ** 超 20% **"
        print(f"{row['pair']:<18} 主语 {row['head_rate']:.0%}（整标题 {row['rate']:.0%}）"
              f" {row['left_cards']}v{row['right_cards']}{mark}")
        if row["shared_heads"]:
            print("    同一主语：" + "；".join(row["shared_heads"]))

    check = report["check"]
    print("\n=== 验收（docs/80 §8，口径见 P5-128）===")
    print(f"1. 主语重合率 ≤20%：{'PASS' if check['overlap_ok'] else 'FAIL'}"
          f"（最差 {check['worst_pair']['pair']} {check['worst_pair']['head_rate']:.0%}）")
    print(f"2. 每卡有方向问题编号：{'PASS' if check['question_ok'] else 'FAIL'}")
    print(f"3. 标题无性格词：{'PASS' if check['personality_ok'] else 'FAIL'}")
    cross = [focus for focus, row in per_focus.items()
             if "focus:cross_repeat" in (row["form_kinds"] or [])]
    print(f"4. focus:cross_repeat 触发：{cross or '无'}")

    out_dir = os.path.join(ROOT, "_tools", "_scratch")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"focus_audit_{stamp}.json")
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(f"\n写出：{out_path}")

    failed = [focus for focus in FOCUSES if results[focus]["errors"]]
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
