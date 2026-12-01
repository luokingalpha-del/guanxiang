"""知识库：把"这类结构按通行说法意味着什么"做成可复核的条目。

对外只暴露一个函数 `match(kind, chart)`：返回该盘命中的条目（含依据与反例）。
它属于"计算"这一侧——条件是代码对 chart_json 求值的，模型不参与判断，
所以报告里每一句基于知识库的话都能回指到一个可复算的规则 id（`[KB.<id>]`）。

为什么要有这一层：盘面只给出"红鸾在福德"，说不出"所以怎样"。
此前这些读法全靠模型回忆，等于每次都在赌它的记忆。
现在读法进表、依据分档、反例随行——模型的工作从"回忆"降级成"接线"。

**这不是 RAG，也不查外部语料。** 表就是这些，没有的部分宁可空着：
查不到依据的读法，比一段编出来的解释要好。

## 出站状态

`rules_for()` 与 `match()` 是本层对上层唯一的两个出口，所以"哪些条目可以出站"
在代码里的判据就是本模块导出的 `OUTBOUND_STATUSES`：
本轮 49 条全部落在 `cited`（有书名、有口径，但没核过影印本），
`STATUS_DRAFT` 一条都没有——`tests/test_knowledge_sources.py` 直接对着出口断言，
不另建一套出站管线。
"""

from __future__ import annotations

from engine.knowledge import rules_bazi, rules_ziwei
from engine.knowledge.match import PredicateError, holds, match as _match
from engine.knowledge.schema import (Citation, LEVELS, LEVEL_DERIVED,
                                     LEVEL_MNEMONIC, OUTBOUND_STATUSES, Rule,
                                     STATUSES, STATUS_CITED, STATUS_CORROBORATED,
                                     STATUS_DRAFT, STATUS_RANK, STATUS_VERIFIED,
                                     STRENGTHS, Source)

__all__ = ["match", "rules_for", "stats", "PredicateError", "Rule", "Source",
           "Citation", "LEVELS", "LEVEL_MNEMONIC", "LEVEL_DERIVED", "STRENGTHS",
           "STATUSES", "STATUS_RANK", "OUTBOUND_STATUSES", "STATUS_DRAFT",
           "STATUS_CITED", "STATUS_CORROBORATED", "STATUS_VERIFIED"]


def rules_for(kind: str) -> tuple[Rule, ...]:
    if kind in ("ziwei", "紫微"):
        return rules_ziwei.RULES
    if kind in ("bazi", "八字"):
        return rules_bazi.RULES
    return ()


def match(kind: str, chart: dict) -> list[dict]:
    """返回命中的知识条目。没命中就是空列表——不补、不猜。"""
    return _match(chart, rules_for(kind))


def stats() -> dict:
    """条目统计（文档与测试用它核对覆盖，不要手写数字）。

    `by_status` 与 `by_level` 并列：同理，
    「有多少条是 cited」这种数字必须从表里数出来，不许在文档里手写。
    """
    out = {}
    for kind, rules in (("ziwei", rules_ziwei.RULES), ("bazi", rules_bazi.RULES)):
        by_level: dict[str, int] = {}
        by_status: dict[str, int] = {}
        for rule in rules:
            by_level[rule.citation.level] = by_level.get(rule.citation.level, 0) + 1
            by_status[rule.citation.status] = by_status.get(rule.citation.status, 0) + 1
        out[kind] = {"total": len(rules), "by_level": by_level, "by_status": by_status}
    return out
