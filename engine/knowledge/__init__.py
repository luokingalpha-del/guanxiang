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
在代码里的判据就是本模块导出的 `OUTBOUND_STATUSES`。
P4 之后不再是"全部 cited"：八字的 3 条已升 `verified`（两个独立著作的电子本逐字核过），
其余仍是 `cited`；`STATUS_DRAFT` 一条都没有——`tests/test_knowledge_sources.py`
直接对着出口断言，不另建一套出站管线。

**"现在有几条 verified / 几条挂了段落"这类话一律现算**（`provenance_line()`），
不许在 ruleset、能力账本或文档里手写数字：P4 期间这些手写数字已经因为数据变化
在两处产品文案里变成假话（`engine/common/ruleset.py`、`engine/capability.py`）。
"""

from __future__ import annotations

from engine.knowledge import rules_astro, rules_bazi, rules_ziwei, rules_zodiac
from engine.knowledge.match import (PredicateError, holds, match as _match,
                                     match_with_batch as _match_with_batch)
from engine.knowledge.schema import (Citation, LEVEL_COMMON, LEVELS, LEVEL_DERIVED,
                                     LEVEL_MNEMONIC, OUTBOUND_STATUSES, Rule,
                                     STATUSES, STATUS_CITED, STATUS_CORROBORATED,
                                     STATUS_DRAFT, STATUS_RANK, STATUS_VERIFIED,
                                     STRENGTHS, Source)

__all__ = ["match", "match_with_batch", "rules_for", "stats", "provenance_line", "located_count",
           "PredicateError", "Rule", "Source", "Citation", "LEVELS",
           "LEVEL_COMMON", "LEVEL_MNEMONIC", "LEVEL_DERIVED", "STRENGTHS",
           "STATUSES", "STATUS_RANK", "OUTBOUND_STATUSES", "STATUS_DRAFT",
           "STATUS_CITED", "STATUS_CORROBORATED", "STATUS_VERIFIED"]


def rules_for(kind: str) -> tuple[Rule, ...]:
    if kind in ("ziwei", "紫微"):
        return rules_ziwei.RULES
    if kind in ("bazi", "八字"):
        return rules_bazi.RULES
    if kind in ("astro", "星盘"):
        # 星盘入口（P5-81）。谓词见 `match.py` 的 astro 分支，条目见 `rules_astro`。
        # 与星座那批的差别：星盘**有**出生时刻，行星落宫/落座/相位都在盘上，
        # 所以这批有条件可求值，不是"标注式收录"。
        return rules_astro.RULES
    if kind in ("zodiac", "星座"):
        # 星座入口（P5-37）。谓词只有一个（("太阳星座", 星座名)），条目见 `rules_zodiac`。
        # 这批全部是标注式收录（泛称出处、无段落定位），所以 `located_count("zodiac")` 恒为 0
        # ——那不是缺陷，是"查过、西方占星在本仓没有底本"这件事的如实结果。
        return rules_zodiac.RULES
    return ()


def match(kind: str, chart: dict) -> list[dict]:
    """返回命中的知识条目。没命中就是空列表——不补、不猜。"""
    return _match(chart, rules_for(kind), kind=kind)


def match_with_batch(kind: str, chart: dict, scope):
    """One controlled build/match returning hits and sealed batch."""
    return _match_with_batch(chart, rules_for(kind), kind=kind, scope=scope)


def stats() -> dict:
    """条目统计（文档与测试用它核对覆盖，不要手写数字）。

    `by_status` 与 `by_level` 并列：同理，
    「有多少条是 cited」这种数字必须从表里数出来，不许在文档里手写。

    **星盘（`rules_astro`）在表里**：它已经接上 `/api/knowledge`（`SYSTEM_ORDER`
    增加了 `astro`），所以 `counts.by_system` 两边仍然同源。

    **星座（`rules_zodiac`）不在这里**：本函数的返回值与 `/api/knowledge` 的
    `counts.by_system` 是同一组数（`tests/test_knowledge_api.py` 直接比对两者），
    而那一页的体系清单是 `api/routes/knowledge.py:47` 的
    `SYSTEM_ORDER = ("ziwei", "bazi", "astro")`。
    把星座塞进这里会让两者当场不等；要让星座上那一页，得连体系筛选、页面与前端一起改，
    那是另一批的事。星座的条数由 `len(rules_for("zodiac"))` 现算，
    `tests/test_knowledge_zodiac.py` 用加法式钉住。
    """
    out = {}
    for kind, rules in (("ziwei", rules_ziwei.RULES), ("bazi", rules_bazi.RULES),
                        ("astro", rules_astro.RULES)):
        by_level: dict[str, int] = {}
        by_status: dict[str, int] = {}
        for rule in rules:
            by_level[rule.citation.level] = by_level.get(rule.citation.level, 0) + 1
            by_status[rule.citation.status] = by_status.get(rule.citation.status, 0) + 1
        out[kind] = {"total": len(rules), "by_level": by_level, "by_status": by_status}
    return out


def located_count(kind: str) -> int:
    """已挂**书页级段落定位**的条目数。

    口径与 `/api/knowledge` 的 `page_locator` 缺口、`_tools/knowledge_metrics.py` 的 K1
    完全一致：`paragraph` 非空且不等于 `Citation.text`。为什么要"不等于 text"：
    口诀档把韵文本身当段落定位，那只说明"这段文本在我们手上"，不说明"能指到某书某段"。
    """
    return sum(1 for rule in rules_for(kind)
               if rule.citation.paragraph.strip()
               and rule.citation.paragraph.strip() != rule.citation.text.strip())


def provenance_line(kind: str) -> str:
    """一句**现算**的出处现状，给 ruleset 与能力账本共用。

    为什么不写死："49 条全部 status=cited"这句话在 P4 里被复制进了三处产品文案，
    数据一变三处全假（而且都是发给模型看的，模型会照着说）。数字只有一个来源：条目表。
    """
    total = stats()[kind]["total"]
    rules = rules_for(kind)
    verified = sum(1 for rule in rules if rule.citation.status == STATUS_VERIFIED)
    corroborated = sum(1 for rule in rules if rule.citation.status == STATUS_CORROBORATED)
    located = located_count(kind)
    parts = [f"共 {total} 条"]
    if verified:
        parts.append(f"{verified} 条 verified（两个独立著作的电子本逐字核过，"
                     "均标注電子本、未与影印本对校）")
    if corroborated:
        parts.append(f"{corroborated} 条 corroborated")
    parts.append(f"{located} 条已挂卷次/段落定位")
    rest = total - located
    if rest:
        parts.append(f"其余 {rest} 条只有书名与口径、指不到具体段落")
    return "；".join(parts)


def grade_line(kind: str) -> str:
    """一句**现算**的依据分档，给 ruleset 与导出的口径总表共用。

    为什么要新加一个，而不是继续在 ruleset 里写「依据分三档」：P5-5 起协议就有七档
    （原典直引/原典部分支持/反证入仓/落点不对题/原典有落点/口诀/通行说法/本工具推演），
    而 `knowledge_source` 那句话还停在「口诀、通行说法、本工具推演」——**它已经是假话**
    （`原典直引` 这一档从那时起就存在）。硬写档位名单等于把会变的东西冻进三处文案，
    所以改成现算：档位名单与每档条数都从 `provenance.entries()` 数出来，只列非零档。
    """
    from engine.knowledge import provenance

    counts: dict[str, int] = {}
    for entry in provenance.entries():
        if entry.board != kind:
            continue
        counts[entry.grade] = counts.get(entry.grade, 0) + 1
    if not counts:
        return "依据分档：暂无可计入条目"
    ordered = [grade for grade in provenance.GRADES if counts.get(grade)]
    detail = "、".join(f"{grade} {counts[grade]} 条" for grade in ordered)
    return f"依据分档（现算）：{detail}"
