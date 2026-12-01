"""合盘引擎：两人盘交叉（确定性，不调模型）。

## 为什么没有"匹配度"

用户要的是"合盘"，而市面上绝大多数合盘产品的核心是一个 0–100 的匹配分。
这里不给，理由是硬的：**那个数字没有外部真值**。它既不能被验伪，也不能被复现——
两张相同的盘在不同产品里会得到不同分数，说明它算的是产品口味，不是事实。
本项目的第一条不变量是"计算与解读分离"，第二条是"可追溯优先于权威"；
一个无法核对、无法复现、只能靠算法自证的分数，两条都违背（docs/35 §1）。

所以这里输出的是**可核对的结构**：谁克谁、哪两支相冲、哪两颗星成相位、
两个人的元素分布差在哪。解读层（如果以后要做）只能基于这些行来写话，
而且必须允许用户逐行回到本函数核对。

## 复用而非重写

- 地支六合/冲/害/刑：`engine/bazi/relations.py` 的表（同一份口径，避免两处漂移）
- 五行生克：`engine/common/calendar.py::relation_to_day_master`
- 跨盘相位：`engine/astro/constants.K.ASPECTS`（同一套角与容许度）
- 排盘：直接调用三个既有引擎，**本模块不算任何排盘**
"""

from __future__ import annotations

from typing import Iterable

from engine.astro import constants as A
from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.bazi.relations import (
    SELF_XING,
    ZHI_CHONG,
    ZHI_HAI,
    ZHI_LIUHE,
    ZHI_SANHE,
    ZHI_XING_GROUPS,
)
from engine.common.calendar import relation_to_day_master
from engine.common.errors import ChartInputError, describe
from engine.ziwei.engine import build_ziwei_chart

RULESET = {
    "engine": "synastry-diff",
    # 键名统一为 `engine_version`（P2）。值仍是 1.0.0 且不因改名而升：
    # 交叉口径一字未动，新旧报告的区别由键名即可判定；为了改名而升版会让
    # "版本号跟踪口径变化"这条规则变成"版本号跟踪编辑次数"。
    "engine_version": "1.0.0",
    "upstream": (
        "无外部实现。表与口径全部复用本项目：地支关系取自 engine/bazi/relations.py，"
        "五行生克取自 engine/common/calendar.py，相位角与容许度取自 "
        "engine/astro/constants.py，排盘分别调用三个既有引擎。"
    ),
    "scope": (
        "两人盘交叉：日主生克、日支/年支关系、喜用与忌神的重叠、五行分布差、"
        "跨盘相位、太阳/月亮的元素相性、紫微夫妻宫与命宫的互看。"
    ),
    "not_computed": (
        "匹配度/缘分评分（没有外部真值，见 docs/35 §1）",
        "合婚断语（天作之合、克夫克妻、旺夫、相克）",
        "婚期择日、共同流年/大运的时机合参",
        "子女、家宅、双方父母宫位的互看",
        "同一副塔罗牌给两个人各抽一次当作合盘（两次独立抽牌不构成一张盘）",
    ),
    "reproduce": (
        "同一对出生数据（含时区与时间精度）→ 逐字节相同的输出；"
        "本引擎不读当前时间、不用随机数。"
    ),
}

# 跨盘相位只取这七颗：太阳/月亮/内行星各主"关系里的什么"，加上木土两颗社会行星。
# 三王星与交点不进：跨盘相位本来就多，加进来会让表变成噪声，而噪声里挑不出重点。
CROSS_PLANETS = ("太阳", "月亮", "水星", "金星", "火星", "木星", "土星")
MAX_CROSS_ASPECTS = 24

# 传统四元素相性。这是**读法**不是事实：同一对元素在不同流派里说法不同，
# 所以输出里一律标注 basis 与 disputed=True，让读者知道这是口径而非计算。
ELEMENT_AFFINITY = {
    frozenset(("火", "风")): ("互助", "火借风势：一方点火，一方送出"),
    frozenset(("土", "水")): ("互助", "水土相润：一方成形，一方供给"),
    frozenset(("火", "水")): ("摩擦", "火水相激：热度常被情绪浇灭"),
    frozenset(("风", "土")): ("摩擦", "风土相滞：想法落地慢，或落地后没了想法"),
    frozenset(("火", "土")): ("需落地", "火土：火有热、土有形，中间缺的是把热变成形的那一步"),
    frozenset(("风", "水")): ("需容器", "风水：情绪与言语都多，缺的是一句能收住的话"),
}
ELEMENT_BASIS = "传统四元素相性（火风、水土互助；火水、风土摩擦）"
ELEMENT_DISPUTED = True

# 相位分组：占星通行分类，不是"好坏"。标签必须与 `engine/astro/constants.ASPECTS`
# 里的字面一致（合相/对分/三分/四分/六分）——写成"刑相/冲相"会让分组静默失效，
# 于是每一对相位都被判成"中性"（docs/35 实测踩过）。写成数据而不是评语，
# 是因为同一个合相在恋爱盘与工作盘里的意义完全不同——那是解读层的事。
#
# 名字用 family（硬/软）而不是"紧张/柔和"：合相是 0° 的紧密贴合，
# 把它叫"紧张"会让人以为盘面在报警——真实案例是"自己跟自己合盘"时
# 太阳对自己的太阳是 0° 合相，标成"紧张"就变成了笑话（docs/35 §5）。
HARD_ASPECTS = ("合相", "对分", "四分")
SOFT_ASPECTS = ("三分", "六分")
FAMILY_LABEL = {"hard": "硬相位（合/对/四分）", "soft": "软相位（三分/六分）"}

RELATION_LABEL = {
    "same": "同气（比劫）",
    "sheng_me": "对方生我（印）",
    "wo_sheng": "我生对方（食伤）",
    "wo_ke": "我克对方（财）",
    "ke_me": "对方克我（官杀）",
}


# ---------------------------------------------------------------- 小工具

def angular_diff(a: float, b: float) -> float:
    """两个黄经的角距，0–180。与 `engine/astro/engine.py` 同一约定。"""
    diff = abs(a - b) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


def branch_relations(x: str, y: str) -> list[dict]:
    """两支之间的关系（六合/冲/害/刑/三合/同支）。

    单支对单支：三合只判"同组"（申子辰之类），不判半合——半合要不要算，
    各流派不同，这里只报确定的整组关系，宁可少说（docs/35 §4）。
    """
    out: list[dict] = []
    if not x or not y:
        return out
    pair = frozenset((x, y))
    if x == y:
        out.append({"type": "同支", "pair": x + y, "text": f"{x}与{y}同支"})
    if pair in ZHI_LIUHE:
        hua = ZHI_LIUHE[pair]
        out.append({"type": "六合", "pair": x + y, "hua": hua,
                    "text": f"{x}与{y}六合，化{hua}"})
    if pair in ZHI_CHONG:
        out.append({"type": "冲", "pair": x + y, "text": f"{x}与{y}相冲"})
    if pair in ZHI_HAI:
        out.append({"type": "害", "pair": x + y, "text": f"{x}与{y}相害"})
    for group, name in ZHI_XING_GROUPS:
        if x in group and y in group and x != y:
            out.append({"type": "刑", "pair": x + y, "name": name,
                        "text": f"{x}与{y}相刑（{name}）"})
            break
    if x in SELF_XING and y in SELF_XING and x == y:
        out.append({"type": "自刑", "pair": x + y, "text": f"{x}与{y}自刑"})
    for group, hua in ZHI_SANHE.items():
        if x in group and y in group and x != y:
            out.append({"type": "三合", "pair": x + y, "hua": hua,
                        "group": "".join(group),
                        "text": f"{x}与{y}同属{'、'.join(group)}三合（化{hua}），"
                                f"缺一支不成局"})
            break
    return out


def _party(chart_input: dict, label: str) -> dict:
    """一方的输入摘要。只放**已经在报告里公开**的东西，不放原始凭据。"""
    birth = chart_input.get("birth") or {}
    place = chart_input.get("birthplace") or {}
    return {
        "label": label,
        "gender": chart_input.get("gender"),
        "time_precision": chart_input.get("time_precision"),
        "birth": {k: birth.get(k) for k in ("year", "month", "day", "hour", "minute")
                  if birth.get(k) is not None},
        "place": place.get("name") if isinstance(place, dict) else None,
    }


def _element_relation(x: str, y: str) -> dict:
    if not x or not y:
        return {"code": "unknown", "text": "缺元素信息", "basis": ELEMENT_BASIS,
                "disputed": ELEMENT_DISPUTED}
    if x == y:
        return {"code": "同元素", "text": f"同为{x}象：放大同一面，也放大同一个盲区",
                "basis": ELEMENT_BASIS, "disputed": ELEMENT_DISPUTED}
    code, text = ELEMENT_AFFINITY.get(frozenset((x, y)),
                                      ("中性", f"{x}与{y}：传统口径没有定论"))
    return {"code": code, "text": text, "basis": ELEMENT_BASIS,
            "disputed": ELEMENT_DISPUTED}


# ---------------------------------------------------------------- 八字交叉

def _bazi_section(a: dict, b: dict) -> dict:
    pa, pb = a.get("pillars") or {}, b.get("pillars") or {}
    day_a, day_b = pa.get("day") or {}, pb.get("day") or {}
    year_a, year_b = pa.get("year") or {}, pb.get("year") or {}

    wx_a = day_a.get("gan_wuxing") or ""
    wx_b = day_b.get("gan_wuxing") or ""
    relation = None
    if wx_a and wx_b:
        code = relation_to_day_master(wx_a, wx_b)
        relation = {"code": code, "label": RELATION_LABEL[code],
                    "text": f"{wx_b}对{wx_a}：{RELATION_LABEL[code]}"}

    def side(chart: dict, pillar: dict) -> dict:
        strength = chart.get("day_master_strength") or {}
        return {"day_gan": pillar.get("gan"), "day_zhi": pillar.get("zhi"),
                "day_wuxing": pillar.get("gan_wuxing"),
                "verdict": strength.get("verdict"), "score": strength.get("score")}

    yong_a = a.get("yongshen") or {}
    yong_b = b.get("yongshen") or {}
    fav_a, unfav_a = set(yong_a.get("favorable") or []), set(yong_a.get("unfavorable") or [])
    fav_b, unfav_b = set(yong_b.get("favorable") or []), set(yong_b.get("unfavorable") or [])
    shared_fav = sorted(fav_a & fav_b)
    a_need_b_avoid = sorted(fav_a & unfav_b)      # 甲需要的，恰是乙所忌
    b_need_a_avoid = sorted(fav_b & unfav_a)      # 乙需要的，恰是甲所忌

    yongshen = {
        "a": {"favorable": sorted(fav_a), "unfavorable": sorted(unfav_a),
              "method": yong_a.get("method"), "disputed": yong_a.get("disputed")},
        "b": {"favorable": sorted(fav_b), "unfavorable": sorted(unfav_b),
              "method": yong_b.get("method"), "disputed": yong_b.get("disputed")},
        "shared_favorable": shared_fav,
        # 这两条是合盘里最容易被讲成"相克"的东西，所以只报事实、不作裁决：
        # 一方所需正是另一方所忌，说明两人对"什么该多一点"的判断相反。
        "a_needs_what_b_avoids": a_need_b_avoid,
        "b_needs_what_a_avoids": b_need_a_avoid,
    }

    def balance(chart: dict) -> dict:
        """五行分布：取 `wuxing_balance.weighted`（天干与地支藏干加权后的值）。

        用 weighted 而不是 raw：raw 只数个数，月支（×1.5）与藏干余气（×0.25）
        都不区分，两人一比全是 3 或 4，看不出差别。percent 是同一份数据的归一化，
        delta 用 weighted 才与 percent 同序。
        """
        raw = (chart.get("wuxing_balance") or {}).get("weighted") or {}
        return {k: v for k, v in raw.items()
                if k in ("金", "木", "水", "火", "土") and isinstance(v, (int, float))}

    wa, wb = balance(a), balance(b)
    delta = {k: round((wa.get(k) or 0) - (wb.get(k) or 0), 2) for k in wa.keys() | wb.keys()}

    def dayun(chart: dict) -> dict | None:
        raw = chart.get("dayun") or {}
        return {"direction": raw.get("direction"), "start_age": raw.get("start_age")}

    return {
        "day_master": {"a": side(a, day_a), "b": side(b, day_b), "relation": relation},
        "day_branch": {"a": day_a.get("zhi"), "b": day_b.get("zhi"),
                       "relations": branch_relations(day_a.get("zhi") or "",
                                                     day_b.get("zhi") or "")},
        "year_branch": {"a": year_a.get("zhi"), "b": year_b.get("zhi"),
                        "relations": branch_relations(year_a.get("zhi") or "",
                                                      year_b.get("zhi") or "")},
        "yongshen": yongshen,
        "wuxing": {"a": wa, "b": wb, "delta": delta,
                   "basis": "各自引擎的五行分布（口径见 bazi.ruleset）"},
        "dayun": {"a": dayun(a), "b": dayun(b)},
    }


# ---------------------------------------------------------------- 星盘交叉

def _planets(chart: dict) -> dict[str, dict]:
    return {p["name"]: p for p in chart.get("planets") or [] if p.get("name")}


def _cross_aspects(a: dict, b: dict) -> list[dict]:
    """跨盘相位：A 的行星 × B 的行星。

    与单盘相位的两点差别，都写进输出里：
    1. **没有入相/出相**：两张盘都是静态快照，没有相对速度，
       所以 `applying` 一律 None，而不是抄单盘那套判断；
    2. 相邻体系（容许度）用同一份 `ASPECTS` 表，不另起一套。
    """
    pa = {n: _planets(a)[n] for n in CROSS_PLANETS if n in _planets(a)}
    pb = {n: _planets(b)[n] for n in CROSS_PLANETS if n in _planets(b)}
    rows: list[dict] = []
    for na, xa in pa.items():
        for nb, xb in pb.items():
            sep = angular_diff(xa["lon"], xb["lon"])
            for label, angle, orb in A.ASPECTS:
                delta = abs(sep - angle)
                if delta > orb:
                    continue
                rows.append({
                    "a_planet": na, "b_planet": nb, "type": label,
                    "exact_angle": angle, "separation": round(sep, 3),
                    "orb": round(delta, 3), "applying": None,
                    "a_sign": xa.get("sign"), "b_sign": xb.get("sign"),
                    "family": "hard" if label in HARD_ASPECTS else (
                        "soft" if label in SOFT_ASPECTS else "other"),
                })
                break
    rows.sort(key=lambda r: r["orb"])
    return rows


def _astro_section(a: dict, b: dict) -> dict:
    pa, pb = _planets(a), _planets(b)
    aspects = _cross_aspects(a, b)
    counts: dict[str, int] = {}
    for row in aspects[:MAX_CROSS_ASPECTS]:
        counts[row["type"]] = counts.get(row["type"], 0) + 1

    def luminary(name: str) -> dict:
        xa, xb = pa.get(name) or {}, pb.get(name) or {}
        return {"a": {"sign": xa.get("sign"), "element": xa.get("element"),
                      "modality": xa.get("modality")},
                "b": {"sign": xb.get("sign"), "element": xb.get("element"),
                      "modality": xb.get("modality")},
                "element_relation": _element_relation(xa.get("element", ""),
                                                      xb.get("element", ""))}

    bal_a = a.get("balance") or {}
    bal_b = b.get("balance") or {}
    elements = sorted(set((bal_a.get("elements") or {})) |
                      set((bal_b.get("elements") or {})))
    modalities = sorted(set((bal_a.get("modalities") or {})) |
                        set((bal_b.get("modalities") or {})))

    return {
        "sun": luminary("太阳"),
        "moon": luminary("月亮"),
        "cross_aspects": aspects[:MAX_CROSS_ASPECTS],
        "cross_aspects_total": len(aspects),
        "aspect_counts": counts,
        "aspect_basis": (
            "相位角与容许度取 engine/astro/constants.py 的同一张表；"
            "family 是占星通行分组（合/对/四分＝硬，三/六分＝软），不是吉凶判决："
            "同一个合相在关系盘与工作盘里意义完全不同"
        ),
        "element_delta": {k: (bal_a.get("elements") or {}).get(k, 0)
                          - (bal_b.get("elements") or {}).get(k, 0) for k in elements},
        "modality_delta": {k: (bal_a.get("modalities") or {}).get(k, 0)
                           - (bal_b.get("modalities") or {}).get(k, 0) for k in modalities},
        "applying_note": "跨盘相位没有入相/出相：两张盘都是静态快照，没有相对速度",
    }


# ---------------------------------------------------------------- 紫微交叉

def _palace(chart: dict, name: str) -> dict | None:
    for palace in chart.get("palaces") or []:
        if palace.get("name") == name:
            return palace
    return None


def _stars(palace: dict | None) -> list[dict]:
    return [{"name": s.get("name"), "mutagen": s.get("mutagen") or "",
             "brightness": s.get("brightness") or ""}
            for s in (palace or {}).get("major_stars") or []]


def _ziwei_section(a: dict, b: dict) -> dict:
    soul_a, soul_b = _palace(a, "命宫"), _palace(b, "命宫")
    spouse_a, spouse_b = _palace(a, "夫妻"), _palace(b, "夫妻")

    def side(palace: dict | None) -> dict:
        return {"branch": (palace or {}).get("branch"),
                "stem": (palace or {}).get("heavenly_stem"),
                "major_stars": [s["name"] for s in _stars(palace)]}

    # 夫妻宫与命宫互看：传统上是"看对方的命宫落在我的夫妻宫什么位置"，
    # 这里只输出两支的关系与星曜重叠，不写"是不是正缘"。
    pairs = []
    for label, mine, theirs in (("A 夫妻宫 × B 命宫", spouse_a, soul_b),
                                ("B 夫妻宫 × A 命宫", spouse_b, soul_a)):
        x, y = (mine or {}).get("branch") or "", (theirs or {}).get("branch") or ""
        stars_mine = {s["name"] for s in _stars(mine)}
        stars_theirs = {s["name"] for s in _stars(theirs)}
        pairs.append({
            "pair": label,
            "a_branch": x, "b_branch": y,
            "branch_relations": branch_relations(x, y),
            "shared_major_stars": sorted(stars_mine & stars_theirs),
            "a_major_stars": sorted(stars_mine), "b_major_stars": sorted(stars_theirs),
        })

    # 对方的命宫主星，在我的盘里带什么四化（我这一盘的四化表 × 对方的星）
    mutagens = []
    for star in _stars(soul_b):
        for palace in a.get("palaces") or []:
            for item in palace.get("major_stars") or []:
                if item.get("name") == star["name"] and item.get("mutagen"):
                    mutagens.append({"star": star["name"], "mutagen": item["mutagen"],
                                     "in_palace": palace.get("name"),
                                     "side": "B 命宫主星在 A 盘",
                                     "text": f"B 命宫主星{star['name']}在 A 盘为化"
                                             f"{item['mutagen']}（落 A 的{palace.get('name')}宫）"})
    for star in _stars(soul_a):
        for palace in b.get("palaces") or []:
            for item in palace.get("major_stars") or []:
                if item.get("name") == star["name"] and item.get("mutagen"):
                    mutagens.append({"star": star["name"], "mutagen": item["mutagen"],
                                     "in_palace": palace.get("name"),
                                     "side": "A 命宫主星在 B 盘",
                                     "text": f"A 命宫主星{star['name']}在 B 盘为化"
                                             f"{item['mutagen']}（落 B 的{palace.get('name')}宫）"})

    return {
        "soul": {"a": side(soul_a), "b": side(soul_b)},
        "spouse": {"a": side(spouse_a), "b": side(spouse_b)},
        "spouse_vs_soul": pairs,
        "mutagens": mutagens,
        "basis": "夫妻宫与命宫互看是紫微的通行读法；四化取各自盘的四化表，不跨盘重排",
    }


# ---------------------------------------------------------------- 差异表

def _differences(syn: dict) -> list[dict]:
    rows: list[dict] = []

    def add(dimension: str, a, b, note: str = "") -> None:
        rows.append({"dimension": dimension, "a": a, "b": b, "note": note})

    bazi = syn["bazi"]
    dm = bazi["day_master"]
    add("日主", f"{dm['a']['day_gan']}（{dm['a']['day_wuxing']}，{dm['a']['verdict']}）",
        f"{dm['b']['day_gan']}（{dm['b']['day_wuxing']}，{dm['b']['verdict']}）",
        ("日主关系：" + dm["relation"]["label"]) if dm.get("relation") else "五行缺失，未判")

    for key, label in (("day_branch", "日支"), ("year_branch", "年支")):
        block = bazi[key]
        types = "、".join(r["type"] for r in block["relations"]) or "无关系"
        add(label, block["a"], block["b"], f"两支：{types}")

    yong = bazi["yongshen"]
    add("喜用", "、".join(yong["a"]["favorable"]) or "未定",
        "、".join(yong["b"]["favorable"]) or "未定",
        (f"共同喜用：{'、'.join(yong['shared_favorable'])}"
         if yong["shared_favorable"] else "没有共同喜用") +
        (f"；A 所需正是 B 所忌：{'、'.join(yong['a_needs_what_b_avoids'])}"
         if yong["a_needs_what_b_avoids"] else "") +
        (f"；B 所需正是 A 所忌：{'、'.join(yong['b_needs_what_a_avoids'])}"
         if yong["b_needs_what_a_avoids"] else ""))

    astro = syn.get("astro")
    if astro:
        for key, label in (("sun", "太阳星座"), ("moon", "月亮星座")):
            block = astro[key]
            add(label, f"{block['a']['sign']}（{block['a']['element']}）",
                f"{block['b']['sign']}（{block['b']['element']}）",
                block["element_relation"]["text"])

        counts = astro["aspect_counts"]
        add("跨盘相位", "—", "—",
            "、".join(f"{k} {v}" for k, v in counts.items()) or "无相位落入容许度")
    else:
        add("太阳/月亮/跨盘相位", "未计算", "未计算", "星盘需要出生地，本次缺输入")

    ziwei = syn.get("ziwei")
    if not ziwei:
        add("命宫/夫妻宫", "未计算", "未计算", "紫微盘需要出生时刻，本次缺输入")
        return rows
    add("命宫", f"{ziwei['soul']['a']['branch']}宫 "
               f"{'、'.join(ziwei['soul']['a']['major_stars']) or '空宫'}",
        f"{ziwei['soul']['b']['branch']}宫 "
        f"{'、'.join(ziwei['soul']['b']['major_stars']) or '空宫'}",
        "命宫对命宫：同宫位关系见 ziwei.spouse_vs_soul")

    add("夫妻宫", f"{ziwei['spouse']['a']['branch']}宫 "
                 f"{'、'.join(ziwei['spouse']['a']['major_stars']) or '空宫'}",
        f"{ziwei['spouse']['b']['branch']}宫 "
        f"{'、'.join(ziwei['spouse']['b']['major_stars']) or '空宫'}",
        "夫妻宫对命宫的互看见 ziwei.spouse_vs_soul")
    return rows


# ---------------------------------------------------------------- 主体

def build_synastry(
    a_input: dict,
    b_input: dict,
    *,
    labels: tuple[str, str] = ("甲方", "乙方"),
    kinds: Iterable[str] = ("bazi", "astro", "ziwei"),
) -> dict:
    """两个人 → 交叉计算结果。

    `a_input` / `b_input` 是**同一套排盘入参**（与 `/api/chart` 一致）：
    calendar_type / birth / gender / time_precision / birthplace / query_year。
    这里不做任何补全或猜测——缺什么就让既有引擎照常抛 `ChartInputError`，
    由上层转成 422（"不允许模型自行推算"这条约束同样适用于合盘）。
    """
    kinds = tuple(kinds)
    charts: dict[str, dict] = {}
    warnings: list[str] = []
    unavailable: list[dict] = []

    def build(kind: str, builder) -> dict | None:
        """逐人排盘；某一套体系排不出来就记下原因，**不让整份合盘失败**。

        为什么可以缺一套：合盘的价值在"能对上的那几套"，而不是"必须三套全齐"。
        但缺了就必须说清缺什么——静默少一节会让人以为"没有这一项"等于"这项没问题"。
        注意这里不补默认值、不猜出生地：缺就是缺（与"不允许模型自行推算"同一条约束）。
        """
        try:
            return {"a": builder(dict(a_input)), "b": builder(dict(b_input))}
        except ChartInputError as exc:
            unavailable.append({"system": kind, "reason": describe(exc)})
            return None

    if "bazi" in kinds:
        built = build("bazi", build_bazi_chart)
        if built:
            charts["bazi"] = built
    if "astro" in kinds:
        built = build("astro", build_astro_chart)
        if built:
            charts["astro"] = built
    if "ziwei" in kinds:
        built = build("ziwei", build_ziwei_chart)
        if built:
            charts["ziwei"] = built

    pa = str(a_input.get("time_precision") or "")
    pb = str(b_input.get("time_precision") or "")
    if pa and pb and pa != pb:
        warnings.append(
            f"两人的时间精度不同（{pa} vs {pb}）：宫位与四柱的边界敏感度不一样，"
            "精度低的一方一切换就可能翻盘")

    result: dict = {
        "chart_source": "engine",
        "ruleset": RULESET,
        "parties": {"a": _party(a_input, labels[0]), "b": _party(b_input, labels[1])},
        # 没有分数：字段留着并写明原因，比"没有这个字段"更难被误用
        "score": None,
        "score_absent_reason": RULESET["not_computed"][0],
        # 哪几套体系因为输入不足没算：说清缺什么，而不是少一节了事
        "unavailable": unavailable,
        "systems_computed": sorted(charts),
    }

    if "bazi" in charts:
        result["bazi"] = _bazi_section(charts["bazi"]["a"], charts["bazi"]["b"])
    if "astro" in charts:
        result["astro"] = _astro_section(charts["astro"]["a"], charts["astro"]["b"])
    if "ziwei" in charts:
        result["ziwei"] = _ziwei_section(charts["ziwei"]["a"], charts["ziwei"]["b"])

    result["differences"] = _differences(result)
    result["absent"] = list(RULESET["not_computed"])
    result["warnings"] = warnings
    return result
