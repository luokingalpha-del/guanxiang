"""合盘解读层的数据视图（P5b）。

三条约束决定了这个模块的形状：

1. **模型只看这里裁出来的视图**，不看整份结果。合盘结果里有一堆引擎内部字段
   （ruleset.upstream、differences 的全量、每个 aspect 的 separation…），
   塞给模型只会让它有机会引用一些本不该成为"解读材料"的东西。
2. **键名与锚点别名一一对应**。模型要做的事是"接线"，不是"翻译"：
   视图里叫「日主关系」，白名单里就是 `[合盘.日主关系=…]`。
   两套命名会逼模型做一次脑内映射，那一步就是漂移的来源。
3. **禁止项必须和数据一起给**。`not_computed` 只写在 ruleset 里，
   模型读到的是个数据结构；作为一段显式的「禁止」摆在视图末尾，
   它才会在生成时不写婚期与匹配度（docs/36 §3）。

这里**不做计算**：所有值都是 `engine/synastry/engine.py` 已经算好的，
本模块只重排、裁剪、加中文标签。
"""

from __future__ import annotations

import re

from engine.ziwei.constants import MAJOR_STARS

# 占星的行星名与紫微的主星名重叠（太阳/月亮/金星…）。
# 实体校验要按"星曜"查时先剔掉这些，否则会把占星句里的"金星"当成紫微星曜去查宫位。
_PLANET_NAMES = {"太阳", "月亮", "水星", "金星", "火星", "木星", "土星",
                 "天王星", "海王星", "冥王星", "上升", "天顶", "北交点", "南交点"}
_ZIWEI_STARS = [star for star in MAJOR_STARS if star not in _PLANET_NAMES]

GANZHI_RE = re.compile(r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]")


def _party_view(result: dict, side: str) -> dict:
    raw = ((result.get("parties") or {}).get(side) or {})
    birth = raw.get("birth") or {}
    return {
        "称呼": raw.get("label"),
        "性别": raw.get("gender"),
        "时间精度": raw.get("time_precision"),
        "出生": "-".join(str(birth.get(key, "")).zfill(2) if key != "year"
                         else str(birth.get(key, ""))
                         for key in ("year", "month", "day")),
        "出生地": raw.get("place"),
    }


def _relation_types(block: dict | None) -> list[str]:
    return [row.get("type", "") for row in ((block or {}).get("relations") or [])
            if row.get("type")]


def _bazi_view(result: dict) -> dict:
    bazi = result.get("bazi") or {}
    master = bazi.get("day_master") or {}
    yong = bazi.get("yongshen") or {}

    def side(key: str) -> dict:
        block = master.get(key) or {}
        return {
            "日主": block.get("day_gan"),
            "日主五行": block.get("day_wuxing"),
            "日主强弱": block.get("verdict"),
            "日支": (bazi.get("day_branch") or {}).get(key),
            "年支": (bazi.get("year_branch") or {}).get(key),
            "喜用": (yong.get(key) or {}).get("favorable"),
            "忌神": (yong.get(key) or {}).get("unfavorable"),
        }

    return {
        "甲": side("a"),
        "乙": side("b"),
        "日主关系": (master.get("relation") or {}).get("label"),
        "日支关系": _relation_types(bazi.get("day_branch")),
        "年支关系": _relation_types(bazi.get("year_branch")),
        "共同喜用": yong.get("shared_favorable"),
        "甲所需乙所忌": yong.get("a_needs_what_b_avoids"),
        "乙所需甲所忌": yong.get("b_needs_what_a_avoids"),
        # 甲减乙的加权值：正=甲多，负=乙多。别让模型自己再算一遍差值。
        "五行差": (bazi.get("wuxing") or {}).get("delta"),
    }


def _astro_view(result: dict) -> dict | None:
    astro = result.get("astro")
    if not astro:
        return None

    def luminary(key: str) -> dict:
        block = astro.get(key) or {}
        relation = block.get("element_relation") or {}
        return {
            "甲": f"{(block.get('a') or {}).get('sign')}（{(block.get('a') or {}).get('element')}）",
            "乙": f"{(block.get('b') or {}).get('sign')}（{(block.get('b') or {}).get('element')}）",
            "相性": relation.get("code"),
            "说法": relation.get("text"),
        }

    tightest = [
        {
            "甲星": row.get("a_planet"),
            "关系": row.get("type"),
            "乙星": row.get("b_planet"),
            "容许度": row.get("orb"),
            "硬软": row.get("family"),
        }
        for row in (astro.get("cross_aspects") or [])[:10]
    ]
    return {
        "太阳": luminary("sun"),
        "月亮": luminary("moon"),
        "跨盘相位": {
            "总数": astro.get("cross_aspects_total"),
            "计数": astro.get("aspect_counts"),
            "最紧": tightest,
        },
        "说明": astro.get("applying_note"),
    }


def _ziwei_view(result: dict) -> dict | None:
    ziwei = result.get("ziwei")
    if not ziwei:
        return None

    def side(key: str) -> dict:
        soul = (ziwei.get("soul") or {}).get(key) or {}
        spouse = (ziwei.get("spouse") or {}).get(key) or {}
        return {
            "命宫": {"宫支": soul.get("branch"), "主星": soul.get("major_stars")},
            "夫妻宫": {"宫支": spouse.get("branch"), "主星": spouse.get("major_stars")},
        }

    pairs = ziwei.get("spouse_vs_soul") or []
    return {
        "甲": side("a"),
        "乙": side("b"),
        "夫妻命宫": [
            {"说法": row.get("pair"),
             "两支关系": [r.get("type", "") for r in (row.get("branch_relations") or [])],
             "同主星": row.get("shared_major_stars")}
            for row in pairs
        ],
        "四化": [
            {"星": item.get("star"), "化": item.get("mutagen"),
             "落宫": item.get("in_palace"), "说法": item.get("text")}
            for item in (ziwei.get("mutagens") or [])
        ],
    }


def prompt_view(result: dict) -> dict:
    """合盘结果 → 给模型看的事实表（键名与锚点白名单一一对应）。"""
    ruleset = result.get("ruleset") or {}
    view: dict = {
        "说明": "两个人的盘已各自排好并交叉算完。下表是唯一数据源，只能用这里出现过的值。",
        "双方": {"甲": _party_view(result, "a"), "乙": _party_view(result, "b")},
        "已算体系": result.get("systems_computed") or [],
        "未算体系": [item.get("system") for item in (result.get("unavailable") or [])],
        "八字": _bazi_view(result),
    }
    astro = _astro_view(result)
    if astro:
        view["星盘"] = astro
    ziwei = _ziwei_view(result)
    if ziwei:
        view["紫微"] = ziwei
    view["差异表"] = [
        {"维度": row.get("dimension"), "甲": row.get("a"), "乙": row.get("b"),
         "说明": row.get("note")}
        for row in (result.get("differences") or [])
    ]
    # 禁止项与数据同处一张表：写在别处的禁令，模型读到时已经离生成很远了。
    view["禁止"] = list(ruleset.get("not_computed") or [])
    view["口径"] = {"版本": ruleset.get("engine_version"), "范围": ruleset.get("scope")}
    return view


def summary_line(result: dict) -> str:
    """盘面卡片上的一行摘要（模型开口之前，用户先看见"算出来了什么"）。"""
    bazi = result.get("bazi") or {}
    master = bazi.get("day_master") or {}
    a = master.get("a") or {}
    b = master.get("b") or {}
    parts = [f"甲 {a.get('day_gan', '?')}{a.get('day_wuxing', '')}·{a.get('verdict') or '—'}",
             f"乙 {b.get('day_gan', '?')}{b.get('day_wuxing', '')}·{b.get('verdict') or '—'}"]
    relation = (master.get("relation") or {}).get("label")
    if relation:
        parts.append(f"日主：{relation}")
    astro = result.get("astro")
    if astro:
        parts.append(f"跨盘相位 {astro.get('cross_aspects_total', 0)} 条")
    else:
        parts.append("星盘未算")
    return "　×　".join(parts[:2]) + "｜" + "｜".join(parts[2:])


def entity_vocabulary(result: dict) -> dict[str, set[str]]:
    """两张盘合起来的"盘面专名"词表，供实体校验用。

    为什么不用单盘的 `allowed_ganzhi`：合盘里两个人都可能出现，
    只拿一张盘去核对会把另一方正确的干支判成编造。
    """
    bazi = result.get("bazi") or {}
    ganzhi: set[str] = set()
    for key in ("a", "b"):
        block = bazi.get("day_master") or {}
        day = block.get(key) or {}
        # 日柱干支是唯一能整柱复原的一对（年月时柱没有进合盘结果）
        if day.get("day_gan") and day.get("day_zhi"):
            ganzhi.add(day["day_gan"] + day["day_zhi"])
    stars: set[str] = set()
    ziwei = result.get("ziwei") or {}
    for section in ("soul", "spouse"):
        for key in ("a", "b"):
            for name in ((ziwei.get(section) or {}).get(key) or {}).get("major_stars") or []:
                stars.add(name)
    return {"ganzhi": ganzhi, "stars": stars}


def check_entities(text: str, result: dict) -> list[dict]:
    """合盘的实体校验：只查两件最容易被编出来的事。

    1. 干支组合——两人盘里都没这个日柱，就不许自称"某某日主"；
    2. 紫微星曜——两颗盘的主星里都没有，就不许说"对方夫妻宫坐它"。

    刻意**不查**其它体系的对象（神煞、辅星、宫名…）：合盘视图里根本没发这些，
    查了只会造误报，而误报的代价是整段作废（docs/36 §4）。
    """
    errors: list[dict] = []
    vocab = entity_vocabulary(result)
    for match in GANZHI_RE.finditer(text or ""):
        value = match.group(0)
        if value in vocab["ganzhi"]:
            continue
        # 只在这句话明显在说"某个人的日柱"时才判错（干支也能出现在别处，如年份）
        head = (text or "")[max(0, match.start() - 6):match.start()]
        if any(word in head for word in ("日主", "日柱", "命主")):
            errors.append({"value": value, "detail": "两人的日柱里都没有这一柱"})
    for star in _ZIWEI_STARS:
        if star not in (text or ""):
            continue
        if star in vocab["stars"]:
            continue
        # 只在"确实在说某颗星落宫/坐守"时才判错。
        # 真实跑测里模型写「紫微侧，B 夫妻宫与 A 命宫两支相冲」——
        # 紫微是体系名，却也是主星名，按星名一刀切会把自己的数据源名字判成编造
        # （docs/36 §5，误报的代价是整段作废）。
        if not _star_claim_nearby(text, star):
            continue
        errors.append({"value": star, "detail": "两人的命宫/夫妻宫主星里没有这颗"})
    return errors


# 星曜主张的判定窗口：星名附近出现"宫/坐/入/守/主星"才算在讲某颗星的位置。
_STAR_CLAIM_MARKERS = ("宫", "坐", "入", "守", "主星", "值事")
_STAR_CLAIM_WINDOW = 6
# 星名后面紧跟这些字时，它指的是体系/流派，不是某颗星（"紫微侧"/"紫微斗数"）。
_STAR_NAME_SUFFIX = "侧斗派盘系微"


def _star_claim_nearby(text: str, star: str) -> bool:
    start = 0
    while True:
        idx = text.find(star, start)
        if idx < 0:
            return False
        tail = text[idx + len(star):idx + len(star) + 1]
        if tail and tail in _STAR_NAME_SUFFIX:
            start = idx + len(star)
            continue
        window = text[max(0, idx - _STAR_CLAIM_WINDOW):
                      idx + len(star) + _STAR_CLAIM_WINDOW]
        if any(marker in window for marker in _STAR_CLAIM_MARKERS):
            return True
        start = idx + len(star)

# 关系结论类措辞：合盘一句都不许写。
#
# 为什么单独列一张词表而不是靠锚点校验：锚点能查"值对不对"，查不了
# "这句话是不是在没有依据的情况下对两个人的关系下了判断"。
# 「你们匹配度很高」「这是天作之合」完全可以一个锚点都不挂、也一个锚点都不写错——
# 它的问题不在于引用错了，而在于**视图里没有这一行**。所以按词拦，且判致命（docs/36 §4）。
RELATION_VERDICT_WORDS = (
    # 分数
    "匹配度", "契合度", "合适度", "缘分值", "配对分", "评分为", "打个分",
    # 断语
    "天作之合", "正缘", "命中注定", "注定要在一起", "天生一对", "上等婚", "下等婚",
    "克夫", "克妻", "旺夫", "相克", "谁拖累谁", "八字不合", "命里合",
    # 时机与结局
    "婚期", "择日", "领证", "适合结婚", "什么时候结婚", "会不会离婚",
    "复合", "分手", "能不能走到最后",
)

# 免责/否定语境里出现这些词是在"声明不做"，不是主张（真实模型会主动写这句话）
_VERDICT_EXEMPT = ("不写", "不给", "不做", "不算", "没有算", "未算", "不能", "不许",
                   "不提供", "不预测", "不判断")


def scan_relation_verdicts(text: str) -> list[dict]:
    """找出"对关系下判断"的措辞；命中即应当重写（重写不掉就降级）。"""
    out: list[dict] = []
    for word in RELATION_VERDICT_WORDS:
        start = 0
        while True:
            idx = text.find(word, start)
            if idx < 0:
                break
            start = idx + len(word)
            head = text[max(0, idx - 12):idx]
            if any(exempt in head for exempt in _VERDICT_EXEMPT):
                continue
            out.append({"word": word, "snippet": text[max(0, idx - 10):idx + len(word) + 10]})
    return out
