"""融合报告的校验：锚点归属、白名单边界、三态合法性、禁止调和。

每一条都是机械可判定的。做不到机械判定的（比如"这个解读是否有洞察力"）就不放进校验，
避免用"看着像"来充当验收。
"""

from __future__ import annotations

import re

from engine.fusion.contracts import (
    COMPARABLE_SYSTEMS,
    PREFIX_TO_SYSTEM,
    STATE_LABEL,
    STATES,
    TOPIC_NAMES,
    SYSTEM_LABEL,
    ChartBundle,
    topic_availability,
)
from engine.reading.verify import ANCHOR_RE, check_anchors, check_entities

# 「其实是一致的」这类调和措辞：跨体系分歧被悄悄抹平的主要出口
RECONCILE_PHRASES = (
    "其实是一致的", "本质上是同一", "本质上一致", "殊途同归", "并不矛盾",
    "只是说法不同", "意思是一样的", "说法不同但", "归根结底是一样的",
    "异曲同工", "两种说法都对", "殊途同归",
)

# diverge 行必须给出差异来源假设之一
DIVERGE_SOURCES = ("口径", "侧重", "样本", "流派", "未实现", "缺")

BLOCKED_MARKERS = ("不可比", "未提供", "缺", "不适用", "—", "-", "无")

TOTAL_OVERVIEW_LIMIT = 120

REQUIRED_SECTIONS = (
    ("0", "总览"),
    ("1", "盘面事实"),
    ("2", "单模块解读"),
    ("3", "交叉洞察"),
    ("4", "统一行动建议"),
    ("5", "待补充信息与不可用结论"),
    ("6", "口径与依据"),
)


def _lines(text: str) -> list[str]:
    return text.splitlines()


def section_body(text: str, index: str) -> str:
    """取 `## {index}.` 到下一个 `## ` 之间的内容。"""
    pattern = re.compile(rf"^##\s*{re.escape(index)}\s*[.．、]", re.M)
    m = pattern.search(text)
    if not m:
        return ""
    start = m.end()
    nxt = re.search(r"^##\s*\d+\s*[.．、]", text[start:], re.M)
    end = start + (nxt.start() if nxt else len(text) - start)
    return text[start:end]


def _clean(cell: str) -> str:
    return cell.strip().strip("*").strip()


def _table_rows(body: str) -> list[list[str]]:
    rows = []
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [_clean(c) for c in line.strip("|").split("|")]
        if not cells or all(set(c) <= set("-: ") for c in cells):
            continue
        if "议题" in cells[0]:
            continue
        rows.append(cells)
    return rows


def _normalize_state(cell: str) -> str | None:
    for state in STATES:
        if state in cell.lower():
            return state
    for state, label in STATE_LABEL.items():
        if label in cell:
            return state
    return None


def check_fusion_anchors(text: str, bundle: ChartBundle) -> list[dict]:
    """逐条锚点按**前缀**派发到对应的盘。引用不存在的盘也算漂移。"""
    errors: list[dict] = []
    for m in ANCHOR_RE.finditer(text):
        prefix, raw = m.group(1), m.group(0)
        if prefix == "KB":
            continue
        system = PREFIX_TO_SYSTEM.get(prefix)
        if system is None:
            errors.append({"anchor": raw, "reason": "unknown_prefix",
                           "detail": f"未知的体系前缀：{prefix}"})
            continue
        chart = bundle.chart(system)
        if chart is None:
            errors.append({
                "anchor": raw, "reason": "missing_chart",
                "detail": f"报告引用了{SYSTEM_LABEL[system]}的锚点，但本次没有排该盘",
            })
            continue
        for err in check_anchors(raw, chart):
            errors.append(err)
    return errors


def count_anchors(text: str) -> int:
    return sum(1 for m in ANCHOR_RE.finditer(text) if m.group(1) != "KB")


def prefixes_used(text: str) -> set[str]:
    return {PREFIX_TO_SYSTEM[m.group(1)] for m in ANCHOR_RE.finditer(text)
            if m.group(1) != "KB" and m.group(1) in PREFIX_TO_SYSTEM}


def check_fusion_structure(text: str, bundle: ChartBundle) -> list[dict]:
    errors: list[dict] = []

    for index, name in REQUIRED_SECTIONS:
        body = section_body(text, index)
        if not body.strip():
            errors.append({
                "reason": "missing_section",
                "detail": f"缺少或为空的必填小节：## {index}. {name}",
            })

    # ---- §0 总览长度（计数不含锚点标记：限额约束散文，锚点是元数据）
    overview = section_body(text, "0")
    compact = re.sub(r"\s", "", ANCHOR_RE.sub("", overview))
    if len(compact) > TOTAL_OVERVIEW_LIMIT:
        errors.append({
            "reason": "overview_too_long",
            "detail": f"总览 {len(compact)} 字，超过 {TOTAL_OVERVIEW_LIMIT} 字上限（只许复述事实层）",
        })

    # ---- §3 交叉洞察
    insight = section_body(text, "3")
    if not insight.strip():
        return errors

    availability = {row["name"]: row for row in topic_availability(bundle)}
    rows = _table_rows(insight)
    if not rows:
        errors.append({"reason": "missing_insight_table",
                       "detail": "交叉洞察必须是表格（议题 / 八字 / 紫微 / 西方占星 / 状态 / 说明）"})
        return errors

    for row in rows:
        topic = row[0]
        if topic not in TOPIC_NAMES:
            errors.append({
                "reason": "topic_outside_whitelist",
                "detail": f"「{topic}」不在 4 组可比白名单内，白名单之外的对照一律判 incomparable，"
                          f"不允许自造议题做跨体系映射",
            })
            continue
        if len(row) < 5:
            errors.append({"reason": "malformed_row", "detail": f"议题「{topic}」的表格列数不足"})
            continue

        state = _normalize_state(row[-2])
        if state is None:
            errors.append({
                "reason": "missing_state",
                "detail": f"议题「{topic}」没有给出三态（converge / diverge / incomparable）",
            })
            continue

        spec = availability[topic]
        if spec["forced_state"] and state != spec["forced_state"]:
            errors.append({
                "reason": "state_contradicts_availability",
                "detail": f"议题「{topic}」可参与比对的体系只有 {spec['usable']}，"
                          f"只能判 incomparable，报告却写了 {state}",
            })

        for system in COMPARABLE_SYSTEMS:
            cell = spec["cells"][system]
            if cell["state"] != "blocked":
                continue
            column = {"bazi": 1, "ziwei": 2, "astro": 3}[system]
            if column < len(row) - 2 and not any(m in row[column] for m in BLOCKED_MARKERS):
                errors.append({
                    "reason": "blocked_cell_not_marked",
                    "detail": f"议题「{topic}」的{SYSTEM_LABEL[system]}缺数据"
                              f"（{cell['reason']}），该列必须写明不可比/未提供",
                })

        row_text = " | ".join(row)
        if state in ("converge", "diverge"):
            used = prefixes_used(row_text)
            if len(used) < 2:
                errors.append({
                    "reason": "single_system_insight",
                    "detail": f"议题「{topic}」判 {state}，但只引用了 {used or '零'} 个体系的锚点；"
                              f"交叉洞察必须有两边各自的原生依据",
                })
        if state == "diverge" and not any(s in row[-1] for s in DIVERGE_SOURCES):
            errors.append({
                "reason": "diverge_without_source",
                "detail": f"议题「{topic}」判 diverge，但没有给出差异来源假设"
                          f"（口径 / 体系侧重 / 样本矛盾 / 流派差异）",
            })

    # ---- 禁止调和
    for phrase in RECONCILE_PHRASES:
        if phrase in insight:
            errors.append({
                "reason": "forced_reconciliation",
                "detail": f"交叉洞察里出现调和措辞「{phrase}」：跨体系分歧必须并列保留，"
                          f"不许改写成'其实是一回事'",
            })

    return errors


def _union_ganzhi(bundle: ChartBundle) -> set[str]:
    """多体系同时在场时，干支白名单取并集。

    紫微用「宫干 + 宫支」表示宫位（如 戊寅），这些干支在八字盘里并不存在；
    若按单体系白名单逐个检查，fusion 报告里的正牌紫微宫干支会被误判为编造。
    """
    from engine.reading.verify import allowed_ganzhi, allowed_ganzhi_ziwei

    out: set[str] = set()
    if bundle.bazi:
        out |= allowed_ganzhi(bundle.bazi)
    if bundle.ziwei:
        out |= allowed_ganzhi_ziwei(bundle.ziwei)
    return out


def check_fusion_entities(text: str, bundle: ChartBundle) -> list[dict]:
    """把各体系的实体越界检查也套到融合报告上（杂曜、亮度、凯龙、次要相位…）。"""
    errors: list[dict] = []
    union = _union_ganzhi(bundle)
    for system in bundle.present():
        chart = bundle.chart(system)
        for item in check_entities(text, chart, system, extra_ganzhi=union):
            errors.append({
                "reason": "unknown_entity",
                "detail": f"[{SYSTEM_LABEL[system]}] {item.get('value')}：{item.get('detail')}",
            })
    return errors
