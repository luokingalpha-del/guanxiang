"""塔罗统计派生层。

需求来源：阶段一 §4.4.3 —— 元素分布、大阿卡纳比例、正逆位比例是**纯统计**，
必须由程序算好放进 JSON，禁止让模型自己数牌。

相邻牌的语义标签（因果/对话/递进/转折）属于解释判断，本层只输出**候选依据**
（`hints`），最终标签由解读层决定，且 `required_labels` 会强制它必须给出。
"""

from __future__ import annotations

from engine.tarot.taxonomy import COURT_RANKS, MAJOR_NUMBER, rank_of, suit_of
from engine.tarot.vendor import tarot_draw as draw

SUIT_LIST = list(draw.SUITS.keys())
RELATION_LABELS = ("因果", "对话", "递进", "转折")

# A3 元素相性：两张牌的元素**之间**的关系（同元素走 ELEM，不在这里重复）。
# 口径来源：daman-ovo-0404/tarot-skill `references/card-relations.md` 的 A3 一行
# （MIT，本项目已逐字节 vendor 其 draw.py，见 THIRD_PARTY.md）。
# 这是通行元素观（火风助、水土助、火水克、风土滞），不是韦特原书条文——
# 所以 ruleset 里必须声明它是"读取口径"，不是"塔罗公理"。
ELEMENT_AFFINITY: dict[frozenset[str], tuple[str, str, str]] = {
    frozenset({"火", "风"}): ("A3-助", "互助：同向推进", "火借风势，两张牌在催同一件事"),
    frozenset({"水", "土"}): ("A3-助", "互助：沉淀成形", "水润土、土蓄水，情绪能落到实地"),
    frozenset({"火", "水"}): ("A3-克", "相克：蒸发内耗", "火遇水，热度变成蒸汽：想动又被情绪浇灭"),
    frozenset({"风", "土"}): ("A3-克", "相克：僵化卡壳", "想法撞现实，说得通却推不动"),
    frozenset({"火", "土"}): ("A3-落", "需落地：务实承接", "火要有土接着，否则是空转的冲动"),
    frozenset({"水", "风"}): ("A3-混", "混合：情绪化思考", "水随风起，容易把感受当成结论"),
}


def _suit_of(card: str) -> str | None:
    return suit_of(card)


def _rank_of(card: str) -> str | None:
    return rank_of(card)


def _element_of(card: str) -> str:
    return draw.ELEMENTS[card]


def _major_verdict(ratio: float) -> dict:
    pct = round(ratio * 100, 1)
    if ratio > 0.5:
        return {"level": "high", "text": f"大阿卡纳 {pct}%（>50%）：重大转折主题", "percent": pct}
    if ratio >= 0.3:
        return {"level": "mid", "text": f"大阿卡纳 {pct}%（30-50%）：命运与选择并存", "percent": pct}
    return {"level": "low", "text": f"大阿卡纳 {pct}%（<30%）：日常选择主导，强调主动权", "percent": pct}


def _adjacent_hints(a: dict, b: dict) -> list[dict]:
    ca, cb = a["card"], b["card"]
    hints: list[dict] = []
    na, nb = MAJOR_NUMBER.get(ca), MAJOR_NUMBER.get(cb)

    if na is not None and nb is not None:
        if abs(na - nb) == 1:
            hints.append({"code": "A1", "label": "愚人之旅·顺序递进",
                          "evidence": f"大阿卡纳 {na}→{nb} 相邻编号"})
        if na + nb == 21:
            hints.append({"code": "B1", "label": "对位牌（镜像轴）",
                          "evidence": f"编号 {na}+{nb}=21 构成对位"})
    sa, sb = _suit_of(ca), _suit_of(cb)
    if sa and sb:
        ra, rb = _rank_of(ca), _rank_of(cb)
        if sa == sb:
            hints.append({"code": "A2", "label": "同花·数字旅程",
                          "evidence": f"同属{sa}，{ra}→{rb}"})
            if ra in draw.RANKS and rb in draw.RANKS and abs(draw.RANKS.index(ra) - draw.RANKS.index(rb)) == 1:
                hints.append({"code": "A2+", "label": "数字连续递进",
                              "evidence": f"{ra}→{rb} 相邻点数"})
        if ra == rb:
            hints.append({"code": "B3", "label": "数字共振",
                          "evidence": f"同为 {ra}，跨花色数字共振"})
        if ra in COURT_RANKS and rb in COURT_RANKS:
            hints.append({"code": "B2", "label": "宫廷牌对位",
                          "evidence": f"{ra}→{rb}"})

    ea, eb = _element_of(ca), _element_of(cb)
    affinity = ELEMENT_AFFINITY.get(frozenset({ea, eb}))
    if affinity:
        code, label, why = affinity
        hints.append({"code": code, "label": label,
                      "evidence": f"{ca}({ea}) 与 {cb}({eb})：{why}"})
    if ea == eb:
        hints.append({"code": "ELEM", "label": "同元素叠加",
                      "evidence": f"同为{ea}元素"})
    if a.get("orientation") != b.get("orientation"):
        hints.append({"code": "ORI", "label": "正逆位转折",
                      "evidence": f"{a['orientation']}→{b['orientation']}"})
    return hints


def analyze(draw_result: dict) -> dict:
    cards = draw_result["cards"]
    n = len(cards)
    majors = [c for c in cards if c["is_major"]]
    minors = [c for c in cards if not c["is_major"]]

    suit_count = {s: 0 for s in SUIT_LIST}
    element_count: dict[str, int] = {}
    for c in cards:
        s = _suit_of(c["card"])
        if s:
            suit_count[s] += 1
        e = _element_of(c["card"])
        element_count[e] = element_count.get(e, 0) + 1

    majors_ratio = len(majors) / n if n else 0.0
    reversed_count = sum(1 for c in cards if c["orientation"] == "逆位")

    dominant_suits = [s for s, v in suit_count.items() if v >= 3]
    # 缺席花色是个**需要样本支撑**的结论，不是一个纯计数。
    # 三张全大牌时四色"全缺席"、两张小牌时"三色缺席"，都是空话，
    # 而模型会照抄这个字段。所以按小阿卡纳张数分档，把"能不能谈"写进数据。
    unseen_suits = [s for s in SUIT_LIST if suit_count[s] == 0]
    if not minors:
        absent_confidence, absent_suits = "不适用", []
        absent_note = "本阵没有小阿卡纳，花色缺席无从谈起（未出现四色是小牌为 0，不是能量被忽视）"
    elif len(minors) < 3:
        absent_confidence, absent_suits = "样本不足", []
        absent_note = (f"仅 {len(minors)} 张小阿卡纳，不足以判断被忽视的能量；"
                       f"未出现：{'、'.join(unseen_suits) or '无'}（只可陈述，不可解读）")
    else:
        absent_confidence, absent_suits = "可用", unseen_suits
        absent_note = (
            f"缺席花色：{'、'.join(absent_suits)}（提示被忽视的能量）" if absent_suits else None
        )

    pairs = []
    for i in range(n - 1):
        hints = _adjacent_hints(cards[i], cards[i + 1])
        pairs.append({
            "from": {"position": cards[i]["position"], "card": cards[i]["card"],
                     "orientation": cards[i]["orientation"]},
            "to": {"position": cards[i + 1]["position"], "card": cards[i + 1]["card"],
                   "orientation": cards[i + 1]["orientation"]},
            "hints": hints,
            "required_labels": list(RELATION_LABELS),
            "decided": None,   # 由解读层填写：因果/对话/递进/转折 + 依据
        })

    return {
        "card_count": n,
        "major_count": len(majors),
        "minor_count": len(minors),
        "major_ratio": round(majors_ratio, 4),
        "major_verdict": _major_verdict(majors_ratio),
        "reversed_count": reversed_count,
        "reversed_ratio": round(reversed_count / n, 4) if n else 0.0,
        "reversed_verdict": (
            {"flag": True, "text": f"逆位 {reversed_count}/{n}（≥60%）：内化/阻滞主题需单列"}
            if n and reversed_count / n >= 0.6 else
            {"flag": False, "text": f"逆位 {reversed_count}/{n}"}
        ),
        "suit_count": suit_count,
        "element_count": element_count,
        "dominant_suits": dominant_suits,
        "absent_suits": absent_suits,
        "absent_confidence": absent_confidence,
        "unseen_suits": unseen_suits,
        "absent_note": absent_note,
        "adjacent_pairs": pairs,
        "analysis_policy": "统计项由程序给出；语义标签（因果/对话/递进/转折）由解读层判定，禁止模型自行数牌。",
    }
