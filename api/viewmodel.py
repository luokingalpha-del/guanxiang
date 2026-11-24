"""盘面视图模型：把引擎产出的 JSON 映射成"能直接画"的结构。

为什么放在后端而不是前端：**十二宫落在 4×4 哪一格、三方四正是哪几个宫**，
这些是紫微的排布知识，不是样式问题。放前端等于让 UI 定义命理规则，
而且没法用 pytest 钉住。前端只做"按 row/col 摆格子"。

这一层是纯映射：不改数值、不做推算、不调模型。
"""

from __future__ import annotations

# 紫微十二宫的传统 4×4 环形排布：巳午未申 在上，寅丑子亥 在下
BRANCH_GRID: dict[str, tuple[int, int]] = {
    "巳": (0, 0), "午": (0, 1), "未": (0, 2), "申": (0, 3),
    "酉": (1, 3), "戌": (2, 3), "亥": (3, 3),
    "子": (3, 2), "丑": (3, 1), "寅": (3, 0),
    "卯": (2, 0), "辰": (1, 0),
}

BRANCH_ORDER = ("子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥")
SANFANG_OFFSETS = (0, 4, 8, 6)     # 本宫、官禄、财帛、迁移（对宫）


def _stars(palace: dict, key: str) -> list[dict]:
    out = []
    for star in palace.get(key) or []:
        if isinstance(star, str):
            out.append({"name": star, "mutagen": ""})
        else:
            out.append({"name": star.get("name", ""), "mutagen": star.get("mutagen", "")})
    return [s for s in out if s["name"]]


def sanfang(branch: str) -> list[str]:
    """三方四正的地支（本宫 / 官禄 / 财帛 / 对宫）。"""
    if branch not in BRANCH_ORDER:
        return []
    start = BRANCH_ORDER.index(branch)
    return [BRANCH_ORDER[(start + off) % 12] for off in SANFANG_OFFSETS]


def ziwei_view(chart: dict) -> dict:
    core = chart.get("core") or {}
    sihua = chart.get("sihua") or {}
    star_mutagen = {star: kind for kind, star in sihua.items() if star}
    ming = next((p for p in chart.get("palaces") or [] if p.get("name") == "命宫"), None)

    cells = []
    for palace in chart.get("palaces") or []:
        branch = palace.get("branch")
        pos = BRANCH_GRID.get(branch)
        if pos is None:
            continue
        major = _stars(palace, "major_stars")
        minor = _stars(palace, "minor_stars")
        for star in major + minor:
            star["mutagen"] = star["mutagen"] or star_mutagen.get(star["name"], "")
        cells.append({
            "row": pos[0], "col": pos[1],
            "palace": palace.get("name", ""),
            "stem": palace.get("heavenly_stem", ""),
            "branch": branch,
            "major": major,
            "minor": minor,
            "decadal": (palace.get("decadal") or {}).get("range") or [],
            "is_body": bool(palace.get("is_body_palace")),
            "is_soul": palace.get("name") == "命宫",
            "sanfang": branch in sanfang(ming.get("branch", "")) if ming else False,
        })
    cells.sort(key=lambda c: (c["row"], c["col"]))
    return {
        "cells": cells,
        "center": {
            "soul_branch": core.get("soul_branch", ""),
            "body_branch": core.get("body_branch", ""),
            "five_elements": core.get("five_elements", ""),
            "soul_palace_ganzhi": core.get("soul_palace_ganzhi", ""),
            "ziwei_branch": core.get("ziwei_branch", ""),
            "tianfu_branch": core.get("tianfu_branch", ""),
            "sihua": sihua,
        },
    }


def astro_view(chart: dict) -> dict:
    angles = chart.get("angles") or {}
    return {
        "angles": {name: {"sign": v.get("sign"), "deg": round(v.get("deg_in_sign", 0), 2),
                          "lon": v.get("lon", 0)}
                   for name, v in angles.items() if isinstance(v, dict)},
        "cusps": [{"house": h.get("index"), "lon": h.get("cusp_lon", 0),
                   "sign": h.get("sign", "")}
                  for h in chart.get("houses") or []],
        "planets": [{"name": p.get("name"), "lon": p.get("lon", 0),
                     "sign": p.get("sign", ""),
                     "deg": round(p.get("deg_in_sign", 0), 2),
                     "house": p.get("house"),
                     "retrograde": bool(p.get("retrograde"))}
                    for p in chart.get("planets") or []],
        "aspects": [{"a": a.get("a"), "b": a.get("b"), "type": a.get("type"),
                     "angle": a.get("exact_angle"), "orb": a.get("orb")}
                    for a in chart.get("aspects") or []],
    }


PILLAR_LABELS = (("year", "年柱"), ("month", "月柱"), ("day", "日柱"), ("time", "时柱"))


def bazi_view(chart: dict) -> dict:
    pillars = chart.get("pillars") or {}
    rows = []
    for key, label in PILLAR_LABELS:
        pillar = pillars.get(key)
        # 不知时辰时引擎会给一根 ganzhi 为 None 的占位柱——
        # 画出来就是"空白时柱"，会让人以为时辰是空值而不是没提供。
        if not pillar or not pillar.get("ganzhi"):
            continue
        rows.append({
            "label": label,
            "ganzhi": pillar.get("ganzhi", ""),
            "gan": pillar.get("gan", ""),
            "zhi": pillar.get("zhi", ""),
            "gan_wuxing": pillar.get("gan_wuxing", ""),
            "zhi_wuxing": pillar.get("zhi_wuxing", ""),
            "shishen": pillar.get("shishen_gan", ""),
            "hide": pillar.get("hide_gan") or [],
            "nayin": pillar.get("nayin", ""),
        })
    dayun = chart.get("dayun") or {}
    if isinstance(dayun, list):          # 兼容旧结构，别让视图层崩
        dayun = {"list": dayun}
    return {
        "pillars": rows,
        "missing_hour": not (pillars.get("time") or {}).get("ganzhi"),
        "strength": (chart.get("day_master_strength") or {}).get("level", ""),
        "pattern": (chart.get("pattern") or {}).get("name", ""),
        "yongshen": chart.get("yongshen") or {},
        "dayun": [{"ganzhi": d.get("ganzhi", ""),
                   "start_age": d.get("start_age"),
                   "range": d.get("range") or []}
                  for d in (dayun.get("list") or [])][:8],
        "dayun_direction": dayun.get("direction", ""),
    }


VIEWS = {"bazi": bazi_view, "ziwei": ziwei_view, "astro": astro_view,
         "tarot": lambda chart: (chart.get("draw") or {})}


def view_for(kind: str, chart: dict) -> dict | None:
    builder = VIEWS.get(kind)
    return builder(chart) if builder and chart else None
