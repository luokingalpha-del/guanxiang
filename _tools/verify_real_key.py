"""真 key 验证：模型会不会真的用上新锚点（三方四正 / 亮度），以及解读有没有变具体。

为什么单独写一个脚本：`_tools/verify_*.py` 那些都在 replay 下跑，
只能证明"契约通"，证明不了"模型采纳"。这两件事差得很远——
提示词里摆了字段、校验器认了别名，模型仍然可以整篇不提。

预检（不通过就不往下走）：
1. `/api/health` 必须报 `writer == "llm"`——否则说明密钥没进进程，跑的是回放；
2. 先发一次 8 token 的探针，确认通道与模型名真的可用（避免几万字跑一半才 404）。

度量（对**真实产出**做，不信服务端自述）：
- 锚点普查：按体系统计，重点数 `三方/四正/对宫/亮度` 这几类新锚点出现几次；
- 亮度合规：文本里每处「星 + 档位」，与盘面该星的亮度逐条对照；
- 段落状态：服务端 segment 事件的 status / why / detail（这是它自己的体检结果）；
- 交付物：三段式标记、建议契约（when/do/verify）、字数、锚点密度；
- 成本：首字延迟、总耗时、usage tokens。

输出：控制台摘要 + `_tools/real_run/<时间戳>/report.md`、`events.json`。

用法（先在 .env 里放好密钥，再用 run_server.py 起后端）：
    .\\_tools\\python311\\python.exe _tools\\verify_real_key.py [--runs 1] [--focus overall]
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
         "gender": "male", "birthplace": "北京", "calendar_type": "solar"}
ZHI = "子丑寅卯辰巳午未申酉戌亥"

# 三类新锚点（本轮要验证"模型会不会主动写"）
NEW_ANCHOR_KINDS = ("三方", "四正", "对宫", "亮度")

ANCHOR_RE = re.compile(r"\[(八字|紫微|星盘|占星|塔罗)\.([^\]]+)\]")


def health() -> dict:
    with urllib.request.urlopen(BASE + "/api/health", timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def preflight_provider() -> tuple[bool, str]:
    """直接打一次最小请求：通道/模型名/密钥三者有一个不对就当场失败。"""
    sys.path.insert(0, ".")
    from engine.llm.base import DeepSeekProvider
    from engine.llm.types import Message

    provider = DeepSeekProvider()
    try:
        chunks = list(provider.stream([Message("user", "只回复两个字：收到")], max_tokens=8))
    except Exception as exc:                      # noqa: BLE001 - 预检就是要抓所有异常
        return False, f"{type(exc).__name__}: {str(exc)[:160]}"
    text = "".join(chunks).strip()
    if not text:
        return False, (f"连上了但正文为空（思考 {provider.last_thinking_chars} 字）；"
                       f"多半是 max_tokens 被思考吃光，检查 DEEPSEEK_THINKING=off")
    return True, f"{provider.model} @ {provider.base_url} 回「{text[:12]}」"


def run_reading(focus: str) -> dict:
    body = json.dumps({"mode": "chart", "focus": focus, "slots": SLOTS},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + "/api/reading", data=body,
                                 headers={"Content-Type": "application/json"})
    started = time.monotonic()
    first_delta_at = None
    events: list[tuple[str, str, float]] = []
    text = ""
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\n")
            if not line.startswith(("event: ", "data: ")):
                continue
            if line.startswith("event: "):
                current = line[7:]
                continue
            payload = line[6:]
            at = time.monotonic() - started
            events.append((current, payload, at))
            if current == "delta":
                if first_delta_at is None:
                    first_delta_at = at
                try:
                    text += json.loads(payload).get("text", "")
                except json.JSONDecodeError:
                    pass
    return {"events": events, "text": text, "elapsed": time.monotonic() - started,
            "first_delta": first_delta_at}


# ---------------------------------------------------------------- 分析


def local_charts() -> dict:
    sys.path.insert(0, ".")
    from api.deps import get_engines
    from engine.orchestrator.slots import Slots
    from engine.ziwei.liunian import attach_liunian

    engines = get_engines()
    slots = Slots(**SLOTS)
    ziwei = engines.build("ziwei", slots)
    ziwei = attach_liunian(ziwei, __import__("datetime").date.today())
    return {
        "紫微": ziwei,
        "八字": engines.build("bazi", slots),
        "星盘": engines.build("astro", slots),
    }


def anchor_census(text: str) -> dict:
    """按体系统计锚点，并单独点出新锚点出现的位置。"""
    by_system: dict[str, int] = {}
    new_hits: list[str] = []
    bad_shape: list[str] = []
    for m in ANCHOR_RE.finditer(text):
        system, body = m.group(1), m.group(2)
        by_system[system] = by_system.get(system, 0) + 1
        field = body.split("=")[0]
        if any(kind in field for kind in NEW_ANCHOR_KINDS):
            new_hits.append(m.group(0))
        if "=" not in body:
            bad_shape.append(m.group(0))
    return {"total": sum(by_system.values()), "by_system": by_system,
            "new_anchors": new_hits, "missing_value": bad_shape}


def brightness_compliance(text: str, chart: dict) -> list[dict]:
    """文本里每处「星 + 档位」，与盘面逐条对照。

    **这是诊断，不是判决**：它把可疑处挑出来给人看，不直接判模型错。
    因为命理文本常写"太阳在午则旺"这类**星性通说**，那不是对本盘的断言，
    机器判它"错"就是误报——所以单列 `该星不在所提宫位` 一类，交给人看。

    判定分类：
    | verdict | 含义 |
    |---|---|
    | 一致 / 不一致 | 该星在本盘的位置与文本所指一致，档位对得上/对不上 |
    | 该星不在所提宫位 | 文本点名了宫位，但本盘这颗星不落在那儿（可能是通说，也可能是记错盘） |
    | 本盘不评亮度 | 八颗辅星，本盘没有数据 |
    | 该宫无值（不评） | 擎羊/陀罗落在无值的四宫 |
    | 星不在本盘 | 十四主星十四辅星之外，属于编造 |
    """
    levels = "庙旺得利平不陷"
    placed: dict[str, list[tuple[str, str, str]]] = {}
    for palace in chart["palaces"]:
        for star in palace["major_stars"] + palace["minor_stars"]:
            placed.setdefault(star["name"], []).append(
                (palace["name"], palace["branch"], star.get("brightness") or ""))

    from engine.ziwei.constants import MAJOR_STARS, MINOR_STARS, BRIGHTNESS_MISSING_AUX

    names = sorted(set(MAJOR_STARS) | set(MINOR_STARS), key=len, reverse=True)
    mentioned = re.compile(
        rf"({'|'.join(names)})"
        rf"(?:[^\n。；]{{0,4}}?在([{ZHI}]|[\u4e00-\u9fa5]{{1,3}}宫)[^\n。；]{{0,4}}?)?"
        rf"[^\n。；]{{0,4}}?([{levels}]|得地|利益|平陷|落陷|入庙)"
    )
    normal = {"落陷": "陷", "得地": "得", "利益": "利", "入庙": "庙"}
    findings: list[dict] = []
    for m in mentioned.finditer(text):
        star, position, claim = m.group(1), m.group(2), m.group(3)
        occurrences = placed.get(star) or []
        item = {"star": star, "claim": claim, "snippet": m.group(0)}
        if position:
            item["claimed_position"] = position

        if not occurrences:
            item["verdict"] = "星不在本盘"
            findings.append(item)
            continue
        if star in BRIGHTNESS_MISSING_AUX:
            item["verdict"] = "本盘不评亮度"
            findings.append(item)
            continue

        actual = "、".join(f"{p}({b})" for p, _, b in occurrences)
        item["actual"] = actual
        if all(bright == "" for _, _, bright in occurrences):
            item["verdict"] = "该宫无值（不评）"
            findings.append(item)
            continue

        # 点了宫位就只认那一宫：本盘星不落在那儿 → 不是档位错，是位置对不上
        if position:
            wanted = position[:-1] if position.endswith("宫") else position
            hit = [o for o in occurrences
                   if wanted in (o[0], o[1]) or o[0] == f"{wanted}宫"]
            if not hit:
                item["verdict"] = "该星不在所提宫位"
                findings.append(item)
                continue
            values = {bright for _, _, bright in hit}
        else:
            values = {bright for _, _, bright in occurrences}

        item["verdict"] = "一致" if normal.get(claim, claim) in values else "不一致"
        findings.append(item)
    return findings


def advice_contract(text: str) -> dict:
    blocks = re.findall(r"```([\s\S]*?)```", text)
    lines = [ln.strip() for b in blocks for ln in b.splitlines() if ln.strip().startswith(("-", "·", "*"))]
    with_window = [ln for ln in lines if re.search(r"(今天|本周|本月|未来|前|之前|\d+\s*(天|周|月|日))", ln)]
    with_check = [ln for ln in lines if "自检" in ln or "核对" in ln or "记录" in ln]
    return {"items": len(lines), "with_window": len(with_window), "with_check": len(with_check)}


def report_markers(text: str) -> dict:
    """分段是否真的到位。

    模型输出被切成 verdict/reason/advice 三段（`events.SEGMENTS`），
    但**段落不是靠模型写的标题分出来的**，是 orchestrator 按标记切的；
    所以这里能查的是"报告里有没有对应的可见结构"：
    有 `<<<结论>>>` 这类显式标记就记标记，否则退一步看 `## 标题`。
    两种都没有 → 报告可能被截断了。
    """
    explicit = {name: f"<<<{name}>>>" in text for name in ("结论", "依据", "建议")}
    headings = {name: bool(re.search(rf"^#{{1,3}}\s*.*{name}", text, re.M))
                for name in ("结论", "依据", "建议")}
    return {
        "explicit_markers": explicit,
        "headings": headings,
        "style": "标记" if any(explicit.values()) else ("标题" if any(headings.values()) else "无"),
        "complete": all(explicit.values()) or all(headings.values()),
    }


def main(argv: list[str]) -> int:
    runs = 1
    focus = "overall"
    if "--runs" in argv:
        runs = max(1, int(argv[argv.index("--runs") + 1]))
    if "--focus" in argv:
        focus = argv[argv.index("--focus") + 1]

    print("=" * 68)
    info = health()
    print(f"后端：{info}")
    if info.get("writer") != "llm":
        print("\n❌ 后端仍处于回放模式（writer=replay），现在跑什么都证明不了模型采纳。")
        print("   原因通常是 DEEPSEEK_API_KEY 没进进程。做法：")
        print("     1) 把新密钥写进 .env（已被 .gitignore 忽略，不会被提交）")
        print("     2) 用 _tools/run_server.py 起后端，它会读 .env 且不打印值")
        print("     3) 再跑本脚本")
        return 3

    ok, note = preflight_provider()
    print(f"预检：{'✅' if ok else '❌'} {note}")
    if not ok:
        print("\n通道/模型名不通过，先修这个再看解读——否则后面全是假象。")
        return 4

    stamp = time.strftime("%Y%m%d-%H%M%S")
    outdir = Path("_tools/real_run") / stamp
    outdir.mkdir(parents=True, exist_ok=True)

    charts = local_charts()
    ziwei = charts["紫微"]

    for i in range(runs):
        print(f"\n{'─' * 68}\n第 {i + 1}/{runs} 次：mode=chart focus={focus}")
        result = run_reading(focus)
        text = result["text"]
        events = result["events"]
        kinds = [k for k, _, _ in events]

        errors = [p for k, p, _ in events if k == "error"]
        if errors:
            print("❌ 流里报错：", errors[0][:300])
            return 5

        done = next((json.loads(p) for k, p, _ in events if k == "done"), {})
        segments = [(json.loads(p)) for k, p, _ in events if k == "segment"]
        suggests = next((json.loads(p) for k, p, _ in events if k == "suggest"), [])

        print(f"事件：{' → '.join(dict.fromkeys(kinds))}")
        print(f"耗时：总 {result['elapsed']:.1f}s，首字 {result['first_delta'] or -1:.1f}s"
              f"；writer={done.get('writer')}；usage={done.get('usage')}；"
              f"degraded={done.get('degraded')}")
        print(f"正文：{len(text)} 字")

        census = anchor_census(text)
        print(f"锚点：共 {census['total']} 个 {census['by_system']}")
        if census["new_anchors"]:
            print(f"  新锚点 {len(census['new_anchors'])} 处：{census['new_anchors'][:6]}")
        else:
            print("  新锚点 0 处 —— 模型没有引用三方四正/亮度（这是本轮要回答的问题之一）")
        if census["missing_value"]:
            print(f"  ⚠️ 缺值锚点 {len(census['missing_value'])} 处：{census['missing_value'][:4]}")

        findings = brightness_compliance(text, ziwei)
        tally: dict[str, int] = {}
        for f in findings:
            tally[f["verdict"]] = tally.get(f["verdict"], 0) + 1
        print(f"亮度提法：{len(findings)} 处 {tally}")
        for f in findings:
            if f["verdict"] != "一致":
                print(f"  ⚠️ {f['verdict']}：{f['snippet']}"
                      + (f"（盘面：{f.get('actual')}）" if f.get("actual") else ""))

        for seg in segments:
            flag = "" if seg.get("status") == "ok" else f"  ← {seg.get('status')} {seg.get('why')}"
            print(f"  段落 {seg.get('seg')}: {seg.get('status')}{flag}")
            for d in seg.get("detail") or []:
                print(f"      detail: {json.dumps(d, ensure_ascii=False)[:160]}")

        contract = advice_contract(text)
        print(f"建议：suggest 事件 {len(suggests)} 条；正文清单项 {contract['items']}，"
              f"带时间窗 {contract['with_window']}，带自检 {contract['with_check']}")

        markers = report_markers(text)
        print(f"分段：{markers['style']}结构，完整={markers['complete']}"
              + ("" if markers["complete"] else "  ← 可能被 max_tokens 截断"))

        (outdir / f"report-{i + 1}.md").write_text(text, encoding="utf-8")
        (outdir / f"events-{i + 1}.json").write_text(
            json.dumps([{"event": k, "data": _maybe_json(p), "at": round(t, 3)}
                        for k, p, t in events], ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"已保存：{outdir}/report-{i + 1}.md")

    print(f"\n产物目录：{outdir}")
    print("接下来该人眼看的：报告是否真的用了亮度与三方四正来讲具体差异，而不是罗列字段。")
    return 0


def _maybe_json(payload: str):
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return payload


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))