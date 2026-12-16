"""统一发表投影：SSE、存档、报告、回放共用同一份状态。

状态只有三种（term_v1）：
- source：主命题有同条目原文、非反向，且至少一个核验通过的盘面锚点；
- inference：锚点至少一个通过，但主命题无原典支持；正文保留，标「盘面推读」；
- unpublished：没有有效锚点，或锚点与盘面矛盾；不进入正文/反馈/正常计数。

legacy 合同不改变旧行为，status=legacy。
"""
from __future__ import annotations

import re
from typing import Any

BAD_ANCHOR_CODES = frozenset({"value_mismatch", "path_not_found", "namespace_absent"})
STRUCTURAL_FATAL = frozenset({"card:no_anchor"})


def _bad_anchors(findings: list[dict]) -> set[str]:
    return {
        str(f.get("anchor"))
        for f in findings
        if f.get("kind") == "anchor" and f.get("code") in BAD_ANCHOR_CODES and f.get("anchor")
    }


def _valid_anchors(card, charts: dict | None, findings: list[dict]) -> list[str]:
    """正向核验：只有本会话体系、字段可解析、声称值通过的锚点。"""
    if not charts:
        # 离线/单测没有盘面：退回原 findings 过滤（兼容旧测试）。
        bad = _bad_anchors(findings)
        return [anchor for anchor in card.anchors if anchor not in bad]
    from engine.reading.verify import ANCHOR_RE, KIND_BY_PREFIX, anchor_view, check_anchors

    good: list[str] = []
    for anchor in card.anchors:
        hit = ANCHOR_RE.match(anchor)
        kind = KIND_BY_PREFIX.get(hit.group(1)) if hit else None
        chart = (charts or {}).get(kind) if kind else None
        if not isinstance(chart, dict):
            continue
        if not check_anchors(anchor, anchor_view(kind, chart)):
            good.append(anchor)
    return good


def _extract_single_source_claim(basis: str) -> str:
    if basis.count("原文") != 1:
        return ""
    if basis.count("「") != 1 or basis.count("」") != 1:
        return ""
    if "『" in basis or "』" in basis:
        return ""
    match = re.search(r"原文「([^「」『』\r\n]+)」", basis)
    if not match:
        return ""
    return match.group(1).strip()


def project_card(card, findings: list[dict], *, contract: str = "",
                 delivered: dict[str, dict] | None = None,
                 charts: dict | None = None, scope=None,
                 evaluation_queries: dict | None = None) -> dict[str, Any]:
    """返回 {status, data, skip, reason}。data 是使用者可见的卡数据。"""
    if contract != "term_v1":
        return {"status": "legacy", "data": card.to_dict(), "skip": False, "reason": ""}

    valid_anchors = _valid_anchors(card, charts, findings)
    fatal = [f for f in findings if f.get("severity") == "fatal"]
    contradictory = any(f.get("code") == "value_mismatch" for f in fatal)
    structural = contradictory or not valid_anchors or any(
        f.get("kind") in STRUCTURAL_FATAL for f in fatal)

    if structural:
        invalid_codes = sorted({str(f.get("code") or f.get("kind") or "")
                               for f in findings
                               if f.get("kind") == "anchor" or f.get("kind") in STRUCTURAL_FATAL})
        return {
            "status": "unpublished",
            "data": {
                "title": card.title,
                "main_claim": card.main_claim,
                "publication_status": "unpublished",
                "reason_code": "contradictory_anchor" if contradictory else "no_valid_anchor",
                "valid_anchor_count": len(valid_anchors),
                "invalid_anchor_codes": invalid_codes,
                "blocked": [str(f.get("reason") or "") for f in fatal],
            },
            "skip": True,
            "reason": "缺少可核验的盘面锚点" if not contradictory else "盘面锚点与盘面矛盾",
        }

    rule_id = (card.main_claim or "").strip()
    basis = str(getattr(card, "basis", "") or "")
    claim_text = _extract_single_source_claim(basis)
    source = False
    if rule_id and rule_id in (delivered or {}) and claim_text:
        sources: list = []
        system = ""
        for system_name, chart in (charts or {}).items():
            if not isinstance(chart, dict):
                continue
            for hit in chart.get("knowledge") or []:
                if isinstance(hit, dict) and hit.get("id") == rule_id:
                    evidence = hit.get("evidence") or {}
                    if isinstance(evidence, dict) and isinstance(evidence.get("sources"), list):
                        sources = evidence["sources"]
                        system = system_name
                        break
            if sources:
                break
        query = (evaluation_queries or {}).get(system) if system else None
        if sources and query is not None:
            try:
                from engine.knowledge.match_record import _EvaluationQuery
                source = (type(query) is _EvaluationQuery
                          and query.qualify(rule_id, claim_text, sources,
                                            scope=scope, system=system) is True)
            except (TypeError, AttributeError):
                source = False

    data = card.to_dict()
    data["anchors"] = valid_anchors
    data["main_claim"] = card.main_claim
    data["publication_status"] = "source" if source else "inference"
    if source:
        data["judgments"] = [rule_id]
        data["source_claim"] = claim_text
    else:
        # 推读：不发布原文/引用槽，也不展示原典；正文与盘面锚点保留。
        data["unsupported"] = True
        data["judgments"] = []
        data["basis"] = ""
        data.pop("source_claim", None)
        data["blocked"] = [str(f.get("reason") or "") for f in findings
                           if f.get("kind") in ("card:main_claim_unsupported",
                                                "card:missing_main_claim",
                                                "card:unknown_main_claim")]
    return {"status": data["publication_status"], "data": data, "skip": False,
            "reason": ""}
