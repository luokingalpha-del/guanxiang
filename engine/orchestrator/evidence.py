"""把锚点翻成"人话依据"（溯源层）。

读者点开一张卡的「盘面依据」时，不该看到 `[占星.行星.月亮.宫位=7]` 这种方括号原文。
要看到的是：「西方本命盘 · 月亮 · 第 7 宫 · 容许度 1.2° 入相」。

**由后端算**，理由：
- 容许度、入相/出相只存在于完整盘面（`chart["aspects"]`），SSE 的卡片 payload 里没有，
  前端算不出来；
- 字段名的中文口径与本产品其它地方（报告、导出、三盘一瞥）必须一致，
  放两处迟早对不上（docs/39 那类静默错）。

缺什么就少显示什么：**不编**一个容许度出来——占星没有外部真值可对，
可追溯性就是读者唯一能抓住的东西。
"""

from __future__ import annotations

import re

ANCHOR_RE = re.compile(r"^\[(?P<prefix>[^.\]]+)\.(?P<path>[^=\]]+)=(?P<value>[^\]]*)\]$")

SYSTEM_LABEL = {"八字": "八字", "紫微": "紫微斗数", "星盘": "西方本命盘",
                "占星": "西方本命盘", "星座": "太阳星座", "塔罗": "塔罗",
                "合盘": "合盘", "KB": "知识库"}

# 只翻译出现频率高的末段，翻不出就原样保留（英文键比乱猜中文安全）
FIELD_LABEL = {
    "日主": "日主", "强弱": "身强弱", "格局": "格局", "喜用": "喜用神",
    "大运": "大运", "流年": "流年", "干支": "干支", "十神": "十神",
    "藏干": "藏干", "纳音": "纳音",
    "月亮": "月亮", "太阳": "太阳", "上升": "上升", "天顶": "天顶",
    "宫位": "宫位", "星座": "星座", "相位": "相位", "元素": "元素",
    "命宫": "命宫", "主星": "主星", "四化": "四化", "五行局": "五行局",
    "夫妻": "夫妻宫", "官禄": "官禄宫", "财帛": "财帛宫", "田宅": "田宅宫",
}

KIND_OF = {"八字": "bazi", "紫微": "ziwei", "星盘": "astro", "占星": "astro"}


def _field(path: str) -> str:
    parts = [part for part in path.split(".") if part]
    if not parts:
        return path
    tail = FIELD_LABEL.get(parts[-1])
    if tail:
        return " · ".join([*(FIELD_LABEL.get(part, part) for part in parts[:-1]), tail]) \
            if len(parts) > 1 else tail
    return " · ".join(FIELD_LABEL.get(part, part) for part in parts)


def _aspect_detail(anchor_path: str, chart: dict) -> str:
    """相位类锚点补上容许度与入相/出相。没有相位表就返回空串。"""
    aspects = chart.get("aspects") or []
    if not isinstance(aspects, list) or not aspects:
        return ""
    keys = [part for part in anchor_path.split(".") if part]
    for aspect in aspects:
        if not isinstance(aspect, dict):
            continue
        names = {aspect.get("a"), aspect.get("b")}
        if not (names & set(keys)):
            continue
        orb = aspect.get("orb")
        if orb is None:
            continue
        applying = aspect.get("applying")
        direction = "" if applying is None else (" · 入相" if applying else " · 出相")
        return f"容许度 {float(orb):.1f}°{direction}"
    return ""


def explain(anchors: list[str], charts: dict | None = None) -> list[dict]:
    """锚点 → `[{system, field, value, detail}]`。解析不了的锚点跳过，不猜。"""
    charts = charts or {}
    rows: list[dict] = []
    for anchor in anchors or []:
        match = ANCHOR_RE.match((anchor or "").strip())
        if not match:
            continue
        prefix, path, value = match.group("prefix"), match.group("path"), match.group("value")
        chart = charts.get(KIND_OF.get(prefix, "")) or {}
        detail = _aspect_detail(path, chart) if chart else ""
        rows.append({"system": SYSTEM_LABEL.get(prefix, prefix),
                     "field": _field(path),
                     "value": value.replace(",", " · "),
                     "detail": detail})
    return rows
