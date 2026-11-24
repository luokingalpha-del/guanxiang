"""段级校验：一段话刚生成完就判它合不合格。

与报告时代的三道闸门是同一套判据，只是粒度从"整篇"变成"这一段"：

| 段 | 判什么 | 用到的现成组件 |
|---|---|---|
| verdict | 锚点值有没有真的被用到；是否巴纳姆空话 | `barnum.scan_barnum` |
| reason | 锚点对不对（值错、字段不存在、提到盘外对象） | `verify.check_anchors` / `check_entities` |
| advice | 时间窗 + 动作 + 可验证结果，三者缺一 | 本文件的 `parse_suggestions` |

**多体系锚点要路由到各自的盘**：`[八字.…]` 只能对八字盘校验，拿紫微盘去核对
会把正确锚点判成 `path_not_found`。这是报告时代踩过的坑，这里按前缀分流。
"""

from __future__ import annotations

import re

from engine.reading.barnum import TIME_WINDOW_RE, scan_barnum
from engine.reading.verify import ANCHOR_RE, check_anchors, check_entities

PREFIX_TO_KIND = {"八字": "bazi", "紫微": "ziwei", "星盘": "astro", "占星": "astro",
                  "塔罗": "tarot"}
# 只抓前缀，不管值——用来判断"这段在讲哪个体系"
ANCHOR_PREFIX_RE = re.compile(r"\[(八字|紫微|星盘|占星|塔罗)\.")

SUGGESTION_RE = re.compile(
    r"^\s*(?:\d+[.、)）]|[-*])?\s*"
    r"[\[【](?P<when>[^\]】]{2,40})[\]】]\s*"
    r"(?P<do>.{4,200}?)"
    # 句末的 `。`／`；` 不是格式错误，但会让 `\s*$` 直接匹配失败——
    # 真实模型就因为多写了一个句号，被判定"建议不合格式"，整份解读降级。
    r"(?:[（(]\s*自检\s*[:：]\s*(?P<verify>[^）)]{2,120})[）)])?[。．.；;]?\s*$"
)


def parse_suggestions(text: str) -> list[dict]:
    """把建议段解析成 [{when, do, verify}]；不合格式的行直接丢弃（不猜）。"""
    items: list[dict] = []
    for line in (text or "").split("\n"):
        m = SUGGESTION_RE.match(line.strip())
        if not m:
            continue
        verify = (m.group("verify") or "").strip()
        if not verify:
            continue                      # 三要素缺"可验证"就不算合格建议
        items.append({"when": m.group("when").strip(),
                      "do": m.group("do").strip(),
                      "verify": verify})
    return items


def _anchors_of(text: str, charts: dict) -> list[dict]:
    """把每个锚点路由到它所属体系的盘上校验。"""
    errors: list[dict] = []
    for match in ANCHOR_RE.finditer(text or ""):
        kind = PREFIX_TO_KIND.get(match.group(1))
        chart = (charts or {}).get(kind) if kind else None
        if chart is None:
            continue                       # 该体系的盘不在上下文里（比如没排星盘）
        errors.extend(check_anchors(match.group(0), chart))
    return errors


def _entities_of(text: str, charts: dict) -> list[dict]:
    """只拿**这段文字真正在讲的体系**的盘去核对。

    之前是把文本挨个喂给每张盘：八字段落里写"2026 丙午"，
    拿去紫微盘比，紫微盘没有丙午这个宫位干支，于是报"盘面没有这个对象"——
    模型写对了字，却因为跨体系比对被判编造。哪个体系在场由锚点前缀决定。
    """
    mentioned = {PREFIX_TO_KIND[p] for p in re.findall(ANCHOR_PREFIX_RE, text or "")}
    targets = {k: c for k, c in (charts or {}).items() if k in mentioned} or dict(charts or {})
    errors: list[dict] = []
    for kind, chart in targets.items():
        if kind == "tarot":
            continue
        try:
            errors.extend(check_entities(text, chart, kind))
        except Exception:                   # noqa: BLE001 — 实体校验不该阻断生成
            continue
    return errors


def _has_substance(text: str) -> bool:
    """有没有"具体内容"：数字、时间窗、或锚点。

    这是针对**结论段**的判据。"你是一个有潜力的人"之所以是失败输出，
    不是因为命中了几个泛词，而是因为它不含任何可核对的东西——
    把整句换成一个具体时间窗/数字，它就立刻有了信息量。
    """
    return bool(re.search(r"\d", text) or TIME_WINDOW_RE.search(text)
                or ANCHOR_RE.search(text))


def check_segment(seg: str, text: str, charts: dict | None = None,
                  *, advice_required: bool = True) -> list[dict]:
    """返回 findings：[{kind, reason, detail}]；空列表 = 通过。"""
    text = text or ""
    charts = charts or {}
    findings: list[dict] = []

    if seg == "verdict" and text.strip() and not _has_substance(text):
        findings.append({
            "kind": "quality:hollow_verdict",
            "reason": "结论没有具体内容：至少要带一个时间窗或数字，否则等于没说",
            "detail": text[:80],
        })

    anchor_errors = _anchors_of(text, charts)
    for err in anchor_errors:
        findings.append({
            "kind": "anchor",
            # code 保留机器可判的原因：`path_not_found`（字段名写错）与
            # `value_mismatch`（值错）严重性不同，前者不该判死整段。
            "code": err.get("reason"),
            "reason": f"锚点校验失败：{err.get('reason')}",
            "detail": err.get("detail") or err.get("anchor") or "",
        })
    entity_errors = _entities_of(text, charts)
    for err in entity_errors:
        findings.append({
            "kind": "entity",
            "reason": f"盘面没有这个对象：{err.get('value')}",
            "detail": str(err.get("detail") or ""),
        })

    for finding in scan_barnum(text):
        findings.append({"kind": f"quality:{finding.kind}", "reason": finding.reason,
                         "detail": finding.text[:80]})

    if seg == "advice" and advice_required:
        if not parse_suggestions(text):
            findings.append({
                "kind": "quality:vague_advice",
                "reason": "建议必须写成「[时间窗] 动作（自检：可验证结果）」的形式",
                "detail": (text or "")[:80],
            })
    return findings


def summarize(findings: list[dict]) -> str:
    if not findings:
        return ""
    return "；".join(f["reason"] for f in findings[:3])
