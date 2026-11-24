"""融合层的确定性部分：体系契约、可比白名单、口径差异、议题可用性。

**这里不做任何命理判断。** 融合层只负责三件事：
1. 把四份盘按固定骨架摆在一起（事实层）；
2. 算出**口径差异**与**议题可用性**——这两件事是模型最容易糊过去的地方，必须由程序给出；
3. 给出三态判定的**下限约束**（可用体系不足两个时，只允许判 `incomparable`）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from engine.reading.pipeline import render_chart_only

COMPARABLE_SYSTEMS = ("bazi", "ziwei", "astro")
SYSTEM_LABEL = {"bazi": "八字", "ziwei": "紫微斗数", "astro": "西方占星", "tarot": "塔罗"}

# 锚点前缀 -> 体系（`星盘` 是需求文档里的写法，`占星` 是模块内写法，两者都收）
PREFIX_TO_SYSTEM = {
    "八字": "bazi",
    "紫微": "ziwei",
    "星盘": "astro",
    "占星": "astro",
    "塔罗": "tarot",
}

STATES = ("converge", "diverge", "incomparable")
STATE_LABEL = {"converge": "一致", "diverge": "分歧", "incomparable": "不可比"}

# 需求 §5.2 的可比字段白名单（MVP 只做这四组）
TOPICS = (
    {
        "key": "personality",
        "name": "性格底色",
        "systems": {"bazi": "日主 + 十神格局", "ziwei": "命宫主星 + 三方四正",
                    "astro": "太阳 / 月亮 / 上升"},
        "blocked": {},
        "partial": {},
    },
    {
        "key": "career",
        "name": "事业倾向",
        "systems": {"bazi": "官星 / 食伤 + 财星结构", "ziwei": "官禄宫 + 迁移宫",
                    "astro": "MC + 第 10 宫"},
        "blocked": {},
        "partial": {},
    },
    {
        "key": "relationship",
        "name": "关系模式",
        "systems": {"bazi": "财官 + 日支", "ziwei": "夫妻宫", "astro": "第 7 宫 + 金星 / 月亮"},
        "blocked": {},
        "partial": {},
    },
    {
        "key": "rhythm",
        "name": "当前节奏",
        "systems": {"bazi": "当前大运 + 流年", "ziwei": "当前大限 + 流年",
                    "astro": "当前行运（未实现）"},
        "blocked": {"astro": "本盘不含行运盘（推运属 ruleset.out_of_scope）"},
        "partial": {},
    },
)

TOPIC_NAMES = tuple(t["name"] for t in TOPICS)


@dataclass
class ChartBundle:
    """四个体系的可选组合。至少两个可比体系才能做融合。"""

    bazi: dict | None = None
    ziwei: dict | None = None
    astro: dict | None = None
    tarot: dict | None = None
    question: str = ""
    target_date: date | None = None
    extra: dict = field(default_factory=dict)

    def chart(self, system: str) -> dict | None:
        return getattr(self, system, None)

    def prepare(self) -> "ChartBundle":
        """给紫微盘补上流年（幂等）。融合层的「当前节奏」议题依赖它。"""
        if self.ziwei and not self.ziwei.get("liunian"):
            from engine.ziwei.liunian import build_ziwei_liunian

            self.ziwei = {
                **self.ziwei,
                "liunian": build_ziwei_liunian(self.ziwei, self.target_date),
            }
        return self

    def present(self) -> list[str]:
        return [s for s in ("bazi", "ziwei", "astro", "tarot") if self.chart(s)]

    def comparable(self) -> list[str]:
        return [s for s in COMPARABLE_SYSTEMS if self.chart(s)]

    def validate(self) -> None:
        missing = [s for s in COMPARABLE_SYSTEMS if not self.chart(s)]
        if len(self.comparable()) < 2:
            raise ValueError(
                "融合报告至少需要两个体系的盘（八字 / 紫微 / 西方占星），"
                f"当前只有：{self.comparable() or '无'}；缺失：{missing}"
            )


# ---------------------------------------------------------------- 口径差异

def _bazi_year(bazi: dict) -> str:
    return ((bazi.get("pillars") or {}).get("year") or {}).get("ganzhi", "")


def _ziwei_year(ziwei: dict) -> str:
    return (ziwei.get("calendar") or {}).get("year_ganzhi", "")


def caliber_conflicts(bundle: ChartBundle) -> list[dict]:
    """算出跨体系的口径差异。每一条都是可复现的事实，不是判断。"""
    out: list[dict] = []

    if bundle.bazi and bundle.ziwei:
        b, z = _bazi_year(bundle.bazi), _ziwei_year(bundle.ziwei)
        if b and z and b != z:
            out.append({
                "topic": "换年口径",
                "detail": f"八字年柱 {b}（立春换年），紫微按 {z} 安星（农历正月初一换年）。"
                          f"出生在立春与春节之间时，两个体系落在不同年份。",
                "systems": ["bazi", "ziwei"],
                "severity": "high",
            })

    if bundle.bazi and bundle.astro:
        bazi_tst = bool((bundle.bazi.get("ruleset") or {}).get("true_solar_time"))
        if bazi_tst:
            out.append({
                "topic": "时基口径",
                "detail": "八字用了真太阳时校正，占星用的是民用时换算 UTC —— 同一出生时刻在"
                          "两个体系里对应的天象时刻不同，落座可能差一档。",
                "systems": ["bazi", "astro"],
                "severity": "high",
            })

    if bundle.bazi and bundle.ziwei:
        liunian = bundle.ziwei.get("liunian") or {}
        bazi_ln = bundle.bazi.get("liunian") or {}
        b_gz = bazi_ln.get("ganzhi")
        z_gz = (liunian.get("target") or {}).get("year_ganzhi")
        if b_gz and z_gz and b_gz != z_gz:
            out.append({
                "topic": "流年基准",
                "detail": f"八字流年按立春算作 {b_gz}，紫微流年按农历正月初一算作 {z_gz}。"
                          f"在立春与春节之间，两家的流年不同年。",
                "systems": ["bazi", "ziwei"],
                "severity": "high",
            })

    for system in bundle.comparable():
        chart = bundle.chart(system)
        level = ((chart.get("uncertainty") or {}).get("level") or "L0")
        if level != "L0":
            out.append({
                "topic": "出生时刻精度",
                "detail": f"{SYSTEM_LABEL[system]}的数据完整度是 {level}："
                          f"受时辰决定的结论（时柱 / 命宫 / 上升）可能翻转。",
                "systems": [system],
                "severity": "medium",
            })

    astro = bundle.astro
    if astro:
        rs = astro.get("ruleset") or {}
        if rs.get("house_system_fallback"):
            out.append({
                "topic": "宫制降级",
                "detail": f"占星请求的是 {rs.get('house_system_requested')}，"
                          f"实际用了 {rs.get('house_system_fallback')}（极圈附近 Placidus 无解）。",
                "systems": ["astro"],
                "severity": "medium",
            })
        if rs.get("ephemeris") == "moshier":
            out.append({
                "topic": "星历",
                "detail": "占星用的是内置 Moshier 星历（未装 .se1 文件），精度约角秒级；"
                          "对解读无影响，但不要声称是瑞士星历原始精度。",
                "systems": ["astro"],
                "severity": "low",
            })

    return out


# ---------------------------------------------------------------- 议题可用性

def topic_availability(bundle: ChartBundle) -> list[dict]:
    """每个议题 × 每个体系：available / partial / blocked / absent，以及三态下限。"""
    rows = []
    for topic in TOPICS:
        cells = {}
        usable = []
        for system in COMPARABLE_SYSTEMS:
            if not bundle.chart(system):
                cells[system] = {"state": "absent", "reason": "本次未排此盘"}
                continue
            if system in topic["blocked"]:
                cells[system] = {"state": "blocked", "reason": topic["blocked"][system]}
                continue
            if system == "ziwei" and topic["key"] == "rhythm" and not bundle.ziwei.get("liunian"):
                cells[system] = {"state": "partial",
                                 "reason": "本盘未附流年盘，只有大限"}
                usable.append(system)
                continue
            if system in topic["partial"]:
                cells[system] = {"state": "partial", "reason": topic["partial"][system]}
                usable.append(system)
                continue
            cells[system] = {"state": "available", "reason": ""}
            usable.append(system)

        forced = "incomparable" if len(usable) < 2 else None
        rows.append({
            "key": topic["key"],
            "name": topic["name"],
            "spec": topic["systems"],
            "cells": cells,
            "usable": usable,
            "forced_state": forced,
        })
    return rows


# ---------------------------------------------------------------- 事实层

def _strip_heading(text: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        return "\n".join(lines[1:]).lstrip("\n")
    return text


def facts_markdown(bundle: ChartBundle) -> str:
    """事实层：四盘结构 + 口径差异表 + 议题可用性表。全部确定性生成。"""
    parts: list[str] = ["## 1. 盘面事实", ""]

    for system in ("bazi", "ziwei", "astro", "tarot"):
        chart = bundle.chart(system)
        if not chart:
            continue
        parts.append(f"### 1.{('bazi', 'ziwei', 'astro', 'tarot').index(system) + 1} "
                     f"{SYSTEM_LABEL[system]}")
        parts.append(_strip_heading(render_chart_only(system, chart)))
        parts.append("")

    conflicts = caliber_conflicts(bundle)
    parts.append("### 1.5 口径差异（程序计算，不是解读）")
    if conflicts:
        parts.append("")
        parts.append("| 议题 | 涉及体系 | 说明 | 严重度 |")
        parts.append("|---|---|---|---|")
        for c in conflicts:
            who = "、".join(SYSTEM_LABEL[s] for s in c["systems"])
            parts.append(f"| {c['topic']} | {who} | {c['detail']} | {c['severity']} |")
    else:
        parts.append("")
        parts.append("未发现跨体系口径冲突（换年、时基、宫制、星历均一致或未同时涉及）。")
    parts.append("")

    parts.append("### 1.6 议题可用性（程序计算，决定三态下限）")
    parts.append("")
    parts.append("| 议题 | 八字 | 紫微斗数 | 西方占星 | 可用于比对的体系 | 三态下限 |")
    parts.append("|---|---|---|---|---|---|")
    label = {"available": "可用", "partial": "部分", "blocked": "不可比", "absent": "未排"}
    for row in topic_availability(bundle):
        cells = " | ".join(f"{label[row['cells'][s]['state']]}" for s in COMPARABLE_SYSTEMS)
        floor = row["forced_state"] or "无"
        usable = "、".join(SYSTEM_LABEL[s] for s in row["usable"]) or "无"
        parts.append(f"| {row['name']} | {cells} | {usable} | {floor} |")
    parts.append("")
    return "\n".join(parts)
