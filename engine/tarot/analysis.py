"""塔罗统计派生层。

需求来源：阶段一 §4.4.3 —— 元素分布、大阿卡纳比例、正逆位比例是**纯统计**，
必须由程序算好放进 JSON，禁止让模型自己数牌。

相邻牌的语义标签（因果/对话/递进/转折）属于解释判断，本层只输出**候选依据**
（`hints`），最终标签由解读层决定，且 `required_labels` 会强制它必须给出。
"""

from __future__ import annotations

from engine.tarot.vendor import tarot_draw as draw

MAJOR_NUMBER = {name: i for i, name in enumerate(draw.MAJORS)}
COURT_RANKS = ("侍从", "骑士", "皇后", "国王")
SUIT_LIST = list(draw.SUITS.keys())
RELATION_LABELS = ("因果", "对话", "递进", "转折")


def _suit_of(card: str) -> str | None:
    return card[:2] if card[:2] in draw.SUITS else None


def _rank_of(card: str) -> str | None:
    return card[2:] if card[:2] in draw.SUITS else None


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

    if _element_of(ca) == _element_of(cb):
        hints.append({"code": "ELEM", "label": "同元素叠加",
                      "evidence": f"同为{_element_of(ca)}元素"})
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
    absent_suits = [s for s in SUIT_LIST if suit_count[s] == 0] if n >= 3 else []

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
        "absent_note": (
            f"缺席花色：{'、'.join(absent_suits)}（提示被忽视的能量）" if absent_suits else None
        ),
        "adjacent_pairs": pairs,
        "analysis_policy": "统计项由程序给出；语义标签（因果/对话/递进/转折）由解读层判定，禁止模型自行数牌。",
    }
