"""八卦自检：把《八卦测算板块内容规范》里能自动判的条款变成一条命令（docs/50）。

能自动判的（本脚本）：
1. 体系与起卦方式声明齐全，且解读体系写成梅花（不混六亲六神世应）；
2. 事实层与起卦记录一致——用原始输入**重算**，与接口返回的卦逐字节比对；
3. 同一份记录重算两次结果相同（确定性）；
4. 不确定项该标就标：地点未解析没做真太阳时、节气交界、跨午夜、上下卦都动；
5. 记录完整：数字卦有原始数、摇卦有 6 次记录、时间卦有四个取数要素；
6. 通篇不出现恐吓词/宿命词/专业诊断词（`cards.HARSH_WORDS` + 卦板块补充词表）。

不能自动判的（留给 P3 内容层与人工）：
- 主题卡是否"像我"、是否有具体生活场景、古文是否翻译成生活语言；
- 同一卦两次解读结论是否矛盾（要模型跑两次才有文本可查）。

用法：
    .\\_tools\\python311\\python.exe _tools\\check_divination.py              # 内置三条样例
    .\\_tools\\python311\\python.exe _tools\\check_divination.py --live       # 走 HTTP（API 要在跑）
    .\\_tools\\python311\\python.exe _tools\\check_divination.py --reading    # 真模型解读的内容纪律

`--reading` 花一次真实调用：它检查的是**解读文本**能不能过纪律（卡数、锚点、
混用体系、恐吓词、边界四层），这是 `--live` 查不到的——那里只有事实层。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.gua import record as gua_record                       # noqa: E402
from engine.orchestrator.cards import ABSOLUTE_WORDS, HARSH_WORDS  # noqa: E402

BASE = "http://127.0.0.1:8000"

SAMPLES = (
    dict(method="时间卦", when="2026-11-30 15:22", place="北京"),
    dict(method="数字卦", when="2026-11-30 15:22", place="北京", numbers=[8, 8, 1]),
    dict(method="摇卦", when="2026-11-30 15:22", place="北京", throws=[7, 8, 9, 6, 7, 8]),
)

# 卦板块自己的禁词：比 cards.HARSH_WORDS 多收古人断语与现代误读
GUA_HARSH = HARSH_WORDS + ("大凶", "凶险", "无解", "必败", "凶兆", "凶卦", "死局",
                            "破财消灾", "没救", "灾祸")
GUA_ABSOLUTE = ABSOLUTE_WORDS + ("一定会", "铁定", "百分之百", "毫无疑问")
# 医疗/法律/财务诊断：卦不能替代专业判断
DIAGNOSIS = ("诊断", "抑郁症", "焦虑症", "诉讼必赢", "保证收益", "稳赚", "包治")


def fetch(payload: dict) -> dict:
    request = urllib.request.Request(f"{BASE}/api/gua", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))["record"]


def local(payload: dict) -> dict:
    return gua_record.build(gua_record.GuaRequest(**payload)).to_dict()


def recompute(record: dict) -> dict:
    """用记录里的原始输入重算一遍：这是"事实层可核对"的唯一硬证据。

    起卦方式只在 `declaration` 里存一份（record 顶层不再有副本）：
    这里取错位置会直接 KeyError，而不是悄悄用 None 去重算另一条路径。
    """
    method = record["declaration"]["method"]
    raw = record["raw"]
    when = record["when"]["civil"]
    place = (record.get("place") or {}).get("typed") or None
    payload = {"method": method, "when": when, "place": place}
    if method == "数字卦":
        payload["numbers"] = raw["numbers"]
    elif method == "摇卦":
        payload["throws"] = raw["throws"]
    return local(payload)


def check(record: dict, original: dict) -> list[tuple[str, bool, str]]:
    rows: list[tuple[str, bool, str]] = []

    declaration = record.get("declaration") or {}
    rows.append(("体系与起卦方式声明",
                 declaration.get("system") == "梅花易数" and bool(declaration.get("method_source")),
                 f"{declaration.get('method')} / {declaration.get('reading', '')[:24]}…"))

    # 事实层重算：卦、动爻、互卦、变卦、体用全部一致才算过
    rebuilt = recompute(record)
    same = json.dumps(rebuilt["cast"], ensure_ascii=False, sort_keys=True) == \
        json.dumps(record["cast"], ensure_ascii=False, sort_keys=True)
    rows.append(("事实层可重算（卦/动爻/互变/体用一致）", same,
                 record["cast"]["primary_text"] + " " + "/".join(record["cast"]["moving_labels"])))

    twice = json.dumps(recompute(record)["cast"], ensure_ascii=False, sort_keys=True)
    forever = json.dumps(recompute(record)["cast"], ensure_ascii=False, sort_keys=True)
    rows.append(("同记录重算两次相同", twice == forever, ""))

    # 记录完整性
    method = record["declaration"]["method"]
    raw = record.get("raw") or {}
    if method == "数字卦":
        ok = isinstance(raw.get("numbers"), list) and len(raw["numbers"]) in (2, 3)
        detail = f"原始数 {raw.get('numbers')}"
    elif method == "摇卦":
        ok = isinstance(raw.get("throws"), list) and len(raw["throws"]) == 6
        detail = f"六次记录 {raw.get('throws')}"
    else:
        keys = ("year_branch_seq", "lunar_month", "lunar_day", "hour_branch_seq")
        ok = all(key in raw for key in keys)
        detail = "取数四要素齐全" if ok else f"缺 {[k for k in keys if k not in raw]}"
    rows.append(("原始输入完整", ok, detail))

    # 不确定项：该标必须标
    uncertain = record.get("uncertain") or []
    true_solar = record.get("true_solar") or {}
    if not true_solar.get("applied"):
        rows.append(("未做真太阳时 → 已标注", any("真太阳时" in item for item in uncertain), " / ".join(uncertain)[:40]))
    else:
        rows.append(("已做真太阳时校正", True, f"{true_solar.get('total_correction_minutes')} 分"))
    solar_term = (record.get("lunar") or {}).get("solar_term") or {}
    if abs(float(solar_term.get("minutes") or 9999)) <= 120:
        rows.append(("节气交界 → 已标注", any("交节" in item for item in uncertain),
                     f"{solar_term.get('name')} {solar_term.get('minutes')} 分"))
    body_use = (record.get("cast") or {}).get("body_use") or {}
    if body_use.get("uncertain"):
        rows.append(("体用不专 → 已标注", any("体用" in item or "不专" in item for item in uncertain),
                     str(body_use.get("reason"))[:36]))

    # 禁词：只扫接口全文（P3 有解读文本后，这里会自然覆盖到解读）
    text = json.dumps(record, ensure_ascii=False)
    hits = [word for word in GUA_HARSH if word in text]
    rows.append(("无恐吓/宿命词", not hits, "、".join(hits)))
    absolutes = [word for word in GUA_ABSOLUTE if word in text]
    rows.append(("无绝对化表述", not absolutes, "、".join(absolutes)))
    diagnosis = [word for word in DIAGNOSIS if word in text]
    rows.append(("无专业诊断", not diagnosis, "、".join(diagnosis)))
    return rows


FOREIGN_TERMS = ("六亲", "六神", "世应", "纳甲", "旬空", "伏神", "日辰", "月建",
                 "上升", "宫位", "相位", "十神", "日主", "大运", "四化", "主星")


def reading_check(payload: dict, question: str) -> list[tuple[str, bool, str]]:
    """跑一次真实解读，检查文本层纪律。只有 --reading 才走这条路（会花钱）。"""
    from engine.orchestrator.cards import check_cards, parse_cards

    body = {"mode": "gua", "question": question, "gua": payload, "tier": "deep"}
    request = urllib.request.Request(f"{BASE}/api/reading", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    insight = ""
    plan: dict = {}
    with urllib.request.urlopen(request, timeout=300) as response:
        name = ""
        for raw in response:
            line = raw.decode("utf-8").strip()
            if line.startswith("event: "):
                name = line[7:]
                continue
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            if name == "delta":
                insight += event.get("text", "")
            if name == "done":
                plan = event.get("plan") or {}
    doc_json = plan.get("cards_doc") or {}
    cards = doc_json.get("cards") or []
    boundary = doc_json.get("boundary") or []

    rebuilt = "<<<洞察>>>\n" + (doc_json.get("insight") or "") + "\n<<<主题>>>\n"
    for card in cards:
        rebuilt += f"## {card.get('title','')}\n观察：{card.get('observe','')}\n场景：\n"
        rebuilt += "".join(f"- {item}\n" for item in card.get("scenes") or [])
        rebuilt += (f"张力：{card.get('tension','')}\n尝试：{card.get('attempt','')}\n"
                    f"反思：{'；'.join(card.get('reflect') or [])}\n"
                    f"依据：{' '.join(card.get('anchors') or [])}\n")
    rebuilt += "<<<边界>>>\n" + "".join(f"- {item}\n" for item in boundary)

    record = local(payload)
    charts = {"gua": record}
    doc = parse_cards(rebuilt)
    findings = check_cards(doc, charts)
    anchor_errors = [item for item in (plan.get("rewrites") or [])
                     if str(item.get("reason", "")).startswith("anchor")]
    harsh = [word for word in GUA_HARSH if word in rebuilt]
    foreign = [word for word in FOREIGN_TERMS if word in rebuilt]

    rows = [
        ("卡数在 2–3 张", 2 <= len(cards) <= 3, f"{len(cards)} 张"),
        ("每张卡场景 ≥2 条", all(len(c.get("scenes") or []) >= 2 for c in cards),
         "各卡场景数 " + ",".join(str(len(c.get("scenes") or [])) for c in cards)),
        ("每张卡有依据锚点", all(c.get("anchors") for c in cards), ""),
        ("边界 ≥4 条（四层）", len(boundary) >= 4, f"{len(boundary)} 条"),
        ("无恐吓/绝对词", not harsh, "、".join(harsh)),
        ("无混用其他体系", not foreign, "、".join(foreign)),
        ("卡片自检无 fatal", not [f for f in findings if f.get("severity") == "fatal"],
         "、".join(f["kind"] for f in findings[:4])),
        ("洞察句无术语", not any(word in (doc_json.get("insight") or "")
                                for word in GUA_HARSH + FOREIGN_TERMS), ""),
    ]
    if anchor_errors:
        rows.append(("锚点无重写", False, str(anchor_errors)[:60]))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="八卦板块自检（事实层/记录/禁词）")
    parser.add_argument("--live", action="store_true", help="走 HTTP（API 要在跑）")
    parser.add_argument("--reading", action="store_true",
                        help="额外跑一次真实解读，检查文本层纪律（会调用模型）")
    args = parser.parse_args()

    failed = 0
    for payload in SAMPLES:
        label = payload["method"] + ("（" + ",".join(map(str, payload.get("numbers") or payload.get("throws") or [])) + "）"
                                     if payload.get("numbers") or payload.get("throws") else "")
        print(f"\n=== {label} ===")
        try:
            data = fetch(payload) if args.live else local(payload)
        except (urllib.error.URLError, ValueError) as error:
            print(f"  ✗ 起卦失败：{error}")
            failed += 1
            continue
        print(f"  本卦 {data['cast']['primary_text']}｜动爻 {'、'.join(data['cast']['moving_labels']) or '无'}"
              f"｜互 {(data['cast']['mutual'] or {}).get('full', '—')}"
              f"｜变 {(data['cast']['changed'] or {}).get('full', '—')}"
              f"｜体用 {data['cast']['body_use']['relation']['kind']}")
        for name, ok, detail in check(data, payload):
            print(f"  {'✓' if ok else '✗'} {name}" + (f" · {detail}" if detail else ""))
            if not ok:
                failed += 1
        if args.reading:
            print("  --- 解读层（真模型）---")
            for name, ok, detail in reading_check(payload, "这份工作要不要接"):
                print(f"  {'✓' if ok else '✗'} {name}" + (f" · {detail}" if detail else ""))
                if not ok:
                    failed += 1

    print()
    if failed:
        print(f"未通过 {failed} 项。")
        return 1
    print(f"全部通过（{'HTTP' if args.live else '进程内'}，{len(SAMPLES)} 组样例）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
