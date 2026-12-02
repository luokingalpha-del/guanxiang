"""盘面摘要（一行字说明"盘真的排出来了"）。

原先和状态机一起住在 `machine.py`。选择式流程不追问、不分状态，
但"给我一句话概括这张盘"这件事两边都要用，所以独立出来。
"""

from __future__ import annotations

KIND_LABEL = {"bazi": "八字", "ziwei": "紫微", "astro": "西方星盘", "tarot": "塔罗",
              "zodiac": "太阳星座", "gua": "卦象"}


def _bazi_summary(chart: dict) -> str:
    pills = chart.get("pillars") or {}
    # `get("ganzhi", "")` 在"键在、值是 None"时仍然返回 None：
    # 时辰未知（L3）的时柱就是这种形状，于是 join 直接 TypeError → /api/chart 500。
    # 用户只是点了「时辰未知」，不该拿到一个空指针。
    ganzhi = " ".join((pills.get(k) or {}).get("ganzhi") or ""
                      for k in ("year", "month", "day", "time")).strip()
    verdict = (chart.get("day_master_strength") or {}).get("verdict", "")
    cands = (chart.get("pattern") or {}).get("candidates") or []
    pattern = cands[0].get("pattern", "") if cands else ""
    return " · ".join(x for x in (ganzhi, verdict, pattern) if x) or "八字盘"


def _ziwei_summary(chart: dict) -> str:
    core = chart.get("core") or {}
    branch = core.get("soul_branch", "")
    stars: list[str] = []
    for palace in chart.get("palaces") or []:
        if palace.get("branch") == branch:
            stars = [s.get("name", "") for s in (palace.get("major_stars") or [])]
            break
    # 流年：引擎早能算，但只在解读路径补上之后这里才有值（见 oneshot._charts_of）
    liunian = chart.get("liunian") or {}
    target = liunian.get("target") or {}
    year_ganzhi = target.get("year_ganzhi") or ""
    tai_sui = (liunian.get("tai_sui") or {}).get("branch") or ""
    flow = f"流年{year_ganzhi}" if year_ganzhi else ""
    if flow and tai_sui:
        flow += f"·命宫{tai_sui}"
    parts = [f"命宫{branch}" if branch else "", "".join(stars),
             core.get("five_elements", ""), flow]
    return " · ".join(x for x in parts if x) or "紫微盘"


def _astro_summary(chart: dict) -> str:
    angles = chart.get("angles") or {}
    parts = []
    up = angles.get("上升") or {}
    mc = angles.get("天顶") or {}
    if up:
        parts.append(f"上升{up.get('sign', '')}{round(float(up.get('deg_in_sign', 0)), 2)}°")
    if mc:
        parts.append(f"天顶{mc.get('sign', '')}{round(float(mc.get('deg_in_sign', 0)), 2)}°")
    sun = next((p for p in chart.get("planets") or [] if p.get("name") == "太阳"), None)
    if sun:
        parts.append(f"太阳{sun.get('sign', '')}第{sun.get('house', '')}宫")
    return " · ".join(parts) or "星盘"


def tarot_cards(chart: dict) -> list[dict]:
    """把引擎的牌结构统一成前端能直接画的样子。

    引擎给的是 `{position, card, orientation, is_major}`——不是 `name/reversed`。
    这里做一次显式映射，而不是让前端去猜字段名；猜错的表现就是"牌面空白"。

    `asks` 顺带带上：位置语义是引擎算好的确定知识（`engine/tarot/spreads.py`），
    前端把"这一位在问什么"直接写在牌下面，用户才看得出「交叉」不是"对方的想法"。

    `source` 是这张牌的出处层（`engine/tarot/meanings.py`）：`"waite-1911"` 表示正位牌义
    能在 Waite 1911 的对应条目指到，`"self-authored"` 表示是我们自己写的现代读法。
    界面上要能说出这句话，否则"牌义来自原典"就只是一句宣称（docs/62 §7）。
    真源在 `meanings.source_of`（缺牌抛错）；这里渲染遇到不认识的牌名给空串，
    不让一个手工拼坏了的盘把报告页打成 500——**不认识的牌不能冒充有出处**。

    `reference` 是这张牌的韦特原文块（`engine/tarot/reference.py::card_text`）的**展示
    形状**：逐字引文 + 出处 + 同向性档位。**两个页面都从这里拿**——阅读页的 chart 事件
    （`oneshot._card_payload`）与报告页的 view（`viewmodel.tarot_view`）都调用本函数，
    所以牌上只有一个 `reference` 键、只有一种形状。裁剪放在
    `reference.display_block`（同一个定义），不在这里各写一套：
    同一个字段在两页长得不一样，读者会以为其中一处更权威。
    """
    from engine.tarot import reference as tarot_reference
    from engine.tarot.meanings import MEANINGS

    asks = {p.get("name"): p.get("asks") for p in chart.get("positions") or []}
    # 原文块与 `draw.cards` 同序等长（`reference.texts_for` 按位生成），所以按**位**配；
    # 配上之后再核一次牌名，对不上就不挂（这一张没有原文块，界面整块不渲染），
    # 而不是把 A 牌的引文挂到 B 牌名下——那种错比"没有原文"贵得多，
    # 读者会照着一段不相关的英文去核对结论。
    blocks = (chart.get("texts") or {}).get("cards") or []
    cards = []
    for index, item in enumerate((chart.get("draw") or {}).get("cards") or []):
        orientation = item.get("orientation") or ""
        reversed_ = orientation == "逆位" or item.get("reversed") is True
        position = item.get("position") or ""
        name = item.get("card") or item.get("name") or ""
        card = {
            "position": position,
            "name": name,
            "reversed": reversed_,
            "is_major": bool(item.get("is_major")),
            "asks": asks.get(position) or "",
            "source": (MEANINGS.get(name) or {}).get("source", ""),
        }
        block = blocks[index] if index < len(blocks) else None
        if block and block.get("card") == name:
            card["reference"] = tarot_reference.display_block(block)
        cards.append(card)
    return cards


def _tarot_summary(chart: dict) -> str:
    draw = chart.get("draw") or {}
    shown = "、".join(f"{c['name']}{'逆' if c['reversed'] else '正'}"
                     for c in tarot_cards(chart) if c["name"])
    spread = draw.get("spread_name") or draw.get("spread") or ""
    return " · ".join(x for x in (spread, shown, f"seed {draw.get('seed')}") if x) or "塔罗"


def _zodiac_summary(facts: dict) -> str:
    parts = [facts.get("sign", ""),
             f"{facts.get('element', '')}象" if facts.get("element") else "",
             f"{facts.get('modality', '')}宫" if facts.get("modality") else "",
             f"守护{facts['ruler']}" if facts.get("ruler") else "",
             f"太阳区间 {facts['range']}" if facts.get("range") else ""]
    return " · ".join(x for x in parts if x) or "太阳星座"


def _gua_summary(record: dict) -> str:
    """一行说明"卦真的起出来了"：本卦 / 动爻 / 变卦 / 倾向。

    只拼盘里现成的字段，不做任何推断——这一行会和卦象卡并排显示，
    它要是先"解读"了一句，下面的解读就变成重复。
    """
    cast = record.get("cast") or {}
    body_use = cast.get("body_use") or {}
    leaning = (body_use.get("relation") or {}).get("leaning") or ""
    changed = (cast.get("changed") or {}).get("full") or ""
    parts = [
        cast.get("primary_text") or "卦",
        "、".join(cast.get("moving_labels") or []) or "无动爻",
        f"变{changed}" if changed else "",
        leaning,
    ]
    return " · ".join(x for x in parts if x) or "卦象"


SUMMARY = {"bazi": _bazi_summary, "ziwei": _ziwei_summary,
           "astro": _astro_summary, "tarot": _tarot_summary,
           "zodiac": _zodiac_summary, "gua": _gua_summary}
