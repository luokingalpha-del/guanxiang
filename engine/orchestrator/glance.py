"""三盘一瞥：把每张盘最吃重的 4–5 条事实抽成 `{k, v}`。

**为什么由后端算，而不是前端去翻盘面**：界面上要"相关联的元素"，
但"关联"必须来自盘面本身。前端自己去 `palaces`/`planets`/`dayun` 里拼摘要，
等于把领域口径复制到渲染层——两处口径一旦漂移，卡片上的「命宫戌」和
解读里的「命宫戌」就会对不上，这正是 docs/39 排查过的那一类静默错。

所以这里只做**取字段**，不做推断：
- 不加权、不合并、不把"身弱"翻译成"抗压差"（那是解读的事）；
- 每个值都能在 `charts` 原始 JSON 里原样找到；
- 抽不出来就跳过这一条，不写占位符。

前端拿到的是 `[{k, v}]`，怎么排版由 UI 决定（`web/components/ReadingOverview.tsx`）。
"""

from __future__ import annotations

# 星座 → 元素（只用于把"月亮落哪"翻译成一句话，不做吉凶判断）
_KIND_LABEL = {"bazi": "八字", "ziwei": "紫微", "astro": "星盘"}


def _pick(source: dict, *path: str) -> object:
    """安全取嵌套字段；任何一层缺失都返回 None（不让界面去想"缺了怎么办"）。"""
    node: object = source
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def bazi_facts(chart: dict) -> list[dict]:
    facts: list[dict] = []

    pillars = _pick(chart, "pillars") or {}
    day = _pick(pillars, "day") or _pick(pillars, "日柱") or {}
    strength = _pick(chart, "day_master_strength") or {}
    pattern = _pick(chart, "pattern") or {}
    yongshen = _pick(chart, "yongshen") or {}
    dayun = _pick(chart, "dayun") or {}
    current = _pick(dayun, "current") or {}

    if day.get("gan"):
        facts.append({"k": "日主", "v": f"{day['gan']}{day.get('gan_wuxing') or ''}"})
    if strength.get("verdict"):
        score = strength.get("score")
        facts.append({"k": "强弱",
                      "v": f"{strength['verdict']}" + (f" {score}" if score is not None else "")})
    selected = pattern.get("selected")
    if not selected:
        candidates = pattern.get("candidates") or []
        selected = candidates[0].get("pattern") if candidates else ""
    if selected:
        facts.append({"k": "格局", "v": selected})
    favorable = yongshen.get("favorable") or []
    if favorable:
        unfavorable = yongshen.get("unfavorable") or []
        text = " ".join(favorable)
        if unfavorable:
            text += f"（忌 {' '.join(unfavorable)}）"
        facts.append({"k": "喜用", "v": text})
    if current.get("ganzhi"):
        span = ""
        if current.get("start_year") and current.get("end_year"):
            span = f"{current['start_year']}–{current['end_year']}"
        elif current.get("start_age") is not None:
            span = f"{current['start_age']}–{current.get('end_age', '')} 岁"
        facts.append({"k": "大运", "v": f"{current['ganzhi']}" + (f" · {span}" if span else "")})
    liunian = _pick(chart, "liunian") or {}
    if liunian.get("ganzhi"):
        facts.append({"k": "流年", "v": f"{liunian.get('year', '')} {liunian['ganzhi']}".strip()})
    return facts


def ziwei_facts(chart: dict) -> list[dict]:
    facts: list[dict] = []
    core = _pick(chart, "core") or {}
    palaces = _pick(chart, "palaces") or []

    branch = core.get("soul_branch")
    soul = next((p for p in palaces if p.get("branch") == branch), {}) if branch else {}
    major = [star.get("name", "") for star in (soul.get("major_stars") or [])]
    if branch:
        text = f"{branch}"
        if major:
            text += f" · {' '.join(name for name in major if name)}"
        facts.append({"k": "命宫", "v": text})
    if core.get("five_elements"):
        facts.append({"k": "五行局", "v": core["five_elements"]})
    sihua = _pick(chart, "sihua") or {}
    natal = sihua.get("natal") if isinstance(sihua.get("natal"), dict) else sihua
    order = [("禄", "禄"), ("权", "权"), ("科", "科"), ("忌", "忌")]
    parts = [f"{label}{natal[key]}" for key, label in order
             if isinstance(natal, dict) and natal.get(key)]
    if parts:
        facts.append({"k": "本命四化", "v": " ".join(parts)})
    liunian = _pick(chart, "liunian") or {}
    target = _pick(liunian, "target") or {}
    tai_sui = _pick(liunian, "tai_sui") or {}
    if target.get("year_ganzhi"):
        text = str(target["year_ganzhi"])
        if tai_sui.get("branch"):
            text += f" · 流年命宫{tai_sui['branch']}"
            if tai_sui.get("natal_palace_name"):
                text += f"（本命{tai_sui['natal_palace_name']}）"
        facts.append({"k": "流年", "v": text})
    daxian = _pick(liunian, "age", "daxian") or {}
    if daxian.get("palace_name"):
        span = daxian.get("range") or []
        text = f"{daxian.get('heavenly_stem', '')}{daxian.get('branch', '')} · {daxian['palace_name']}"
        if len(span) == 2:
            text += f"（{span[0]}–{span[1]} 岁）"
        facts.append({"k": "大限", "v": text})
    return facts


def astro_facts(chart: dict) -> list[dict]:
    facts: list[dict] = []
    angles = _pick(chart, "angles") or {}
    planets = _pick(chart, "planets") or []
    aspects = _pick(chart, "aspects") or []
    balance = _pick(chart, "balance") or {}

    asc = angles.get("上升") or {}
    if asc.get("sign"):
        deg = asc.get("deg_in_sign")
        text = asc["sign"] + (f" {round(float(deg), 1)}°" if isinstance(deg, (int, float)) else "")
        facts.append({"k": "上升", "v": text})

    def planet(name: str) -> dict:
        return next((p for p in planets if p.get("name") == name), {})

    for name, label in (("太阳", "太阳"), ("月亮", "月亮")):
        item = planet(name)
        if item.get("sign"):
            house = item.get("house")
            text = item["sign"] + (f" · {house} 宫" if house else "")
            facts.append({"k": label, "v": text})

    if aspects:
        tight = min(aspects, key=lambda a: abs(float(a.get("orb") or 99)))
        if tight.get("a") and tight.get("b"):
            orb = tight.get("orb")
            text = f"{tight['a']} {tight.get('type', '')} {tight['b']}"
            if isinstance(orb, (int, float)):
                text += f"（{round(float(orb), 1)}°）"
            facts.append({"k": "最紧相位", "v": text})

    elements = (balance.get("elements") or {}) if isinstance(balance, dict) else {}
    if elements:
        top = sorted(((k, v) for k, v in elements.items() if isinstance(v, (int, float))),
                     key=lambda kv: -kv[1])[:2]
        if top:
            facts.append({"k": "元素", "v": " ".join(f"{k}{v}" for k, v in top)})
    return facts


BUILDERS = {"bazi": bazi_facts, "ziwei": ziwei_facts, "astro": astro_facts}


def facts(kind: str, chart: dict) -> list[dict]:
    """盘面一瞥：抽不出就返回空表（界面据此不画这一列，而不是画一排「—」）。

    这里**不在外层兜异常**：字段形状变了就该让测试红，而不是让卡片静默少一行。
    `tests/test_glance.py` 用三张真盘钉住每一条事实。
    """
    builder = BUILDERS.get(kind)
    if builder is None:
        return []
    return builder(chart or {})
