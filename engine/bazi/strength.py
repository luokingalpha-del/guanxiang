"""日主强弱 / 五行力量 / 格局候选 / 喜用神：全部为「规则层」，输出必须带依据。

重要：本模块的评分是**简化扶抑法 v1**，不是唯一解。所有输出都带
`disputed: true` 与 `method`，报告层不得把它当作唯一标准答案。
"""

from __future__ import annotations

from engine.common.calendar import (
    WUXING,
    relation_to_day_master,
    wuxing_of_gan,
    wuxing_of_zhi,
)

HIDDEN_WEIGHTS = (1.0, 0.5, 0.25)   # 本气 / 中气 / 余气
MONTH_BRANCH_MULTIPLIER = 1.5

# 月令（当令）对日主的影响
LING_DELTA = {"same": 3.0, "sheng_me": 2.5, "wo_sheng": -1.5, "wo_ke": -2.0, "ke_me": -2.5}
# 地支（得地）系数
DI_FACTOR = {"same": 1.0, "sheng_me": 0.8, "wo_sheng": -0.4, "wo_ke": -0.5, "ke_me": -0.7}
# 天干（得势）系数
SHI_FACTOR = {"same": 1.0, "sheng_me": 0.8, "wo_sheng": -0.5, "wo_ke": -0.6, "ke_me": -0.8}

STRONG_THRESHOLD = 3.0
WEAK_THRESHOLD = -1.5

STRENGTH_METHOD = "简化扶抑评分 v1：得令(月支)×1 + 得地(年/日/时支藏干) + 得势(年/月/时干)"
RELATION_LABEL = {
    "same": "比劫", "sheng_me": "印", "wo_sheng": "食伤",
    "wo_ke": "财", "ke_me": "官杀",
}


def wuxing_balance(positions: list[dict], day_master_wuxing: str) -> dict:
    """统计五行分布：raw = 出现次数；weighted = 按声明口径加权。"""
    raw = {w: 0 for w in WUXING}
    weighted = {w: 0.0 for w in WUXING}

    for pos in positions:
        gan = pos.get("gan")
        if gan:
            w = wuxing_of_gan(gan)
            raw[w] += 1
            weighted[w] += 1.0
        zhi = pos.get("zhi")
        if zhi:
            hidden = pos.get("hide_gan") or []
            mult = MONTH_BRANCH_MULTIPLIER if pos.get("is_month") else 1.0
            if not hidden:
                # 无藏干信息时退化为按地支本气计
                w = wuxing_of_zhi(zhi)
                raw[w] += 1
                weighted[w] += 1.0 * mult
            for i, hg in enumerate(hidden):
                w = wuxing_of_gan(hg)
                raw[w] += 1
                hw = HIDDEN_WEIGHTS[min(i, len(HIDDEN_WEIGHTS) - 1)]
                weighted[w] += hw * mult

    weighted_rounded = {w: round(v, 3) for w, v in weighted.items()}
    total = sum(weighted.values()) or 1.0
    percent = {w: round(v / total * 100, 1) for w, v in weighted.items()}
    return {
        "raw": raw,
        "weighted": weighted_rounded,
        "percent": percent,
        "day_master_wuxing": day_master_wuxing,
        "absent": [w for w in WUXING if round(weighted[w], 3) == 0],
        "weighting_scheme": "天干各1.0；地支藏干本气1.0/中气0.5/余气0.25；月支×1.5",
    }


def day_master_strength(positions: dict, day_gan: str) -> dict:
    """得令 / 得地 / 得势 三维评分。positions 为 {'year':{...},'month':...,'day':...,'time':...}"""
    day_wx = wuxing_of_gan(day_gan)
    factors: list[dict] = []
    score = 0.0

    # 得令：看月支本气
    month = positions["month"]
    month_hidden = month.get("hide_gan") or [month.get("zhi")]
    month_main = month_hidden[0]
    rel = relation_to_day_master(day_wx, wuxing_of_gan(month_main))
    delta = LING_DELTA[rel]
    score += delta
    factors.append({
        "dimension": "得令", "item": f"月支{month.get('zhi')}本气{month_main}",
        "relation": RELATION_LABEL[rel], "delta": delta,
    })

    # 得地：年支 / 日支 / 时支 的藏干
    for key, label in (("year", "年支"), ("day", "日支"), ("time", "时支")):
        pos = positions.get(key) or {}
        zhi = pos.get("zhi")
        if not zhi:
            continue
        hidden = pos.get("hide_gan") or [zhi]
        for i, hg in enumerate(hidden):
            rel = relation_to_day_master(day_wx, wuxing_of_gan(hg))
            w = HIDDEN_WEIGHTS[min(i, len(HIDDEN_WEIGHTS) - 1)] * DI_FACTOR[rel]
            score += w
            factors.append({
                "dimension": "得地", "item": f"{label}{zhi}藏{hg}",
                "relation": RELATION_LABEL[rel], "delta": round(w, 3),
            })

    # 得势：年干 / 月干 / 时干
    for key, label in (("year", "年干"), ("month", "月干"), ("time", "时干")):
        pos = positions.get(key) or {}
        gan = pos.get("gan")
        if not gan:
            continue
        rel = relation_to_day_master(day_wx, wuxing_of_gan(gan))
        w = SHI_FACTOR[rel]
        score += w
        factors.append({
            "dimension": "得势", "item": f"{label}{gan}",
            "relation": RELATION_LABEL[rel], "delta": round(w, 3),
        })

    score = round(score, 3)
    if score >= STRONG_THRESHOLD:
        verdict = "身强"
    elif score <= WEAK_THRESHOLD:
        verdict = "身弱"
    else:
        verdict = "中和"

    supports = sum(f["delta"] for f in factors if f["delta"] > 0)
    drains = sum(f["delta"] for f in factors if f["delta"] < 0)
    return {
        "verdict": verdict,
        "score": score,
        "thresholds": {"strong": STRONG_THRESHOLD, "weak": WEAK_THRESHOLD},
        "support_total": round(supports, 3),
        "drain_total": round(drains, 3),
        "factors": factors,
        "method": STRENGTH_METHOD,
        "disputed": True,
    }


PATTERN_BY_SHISHEN = {
    "正官": "正官格", "七杀": "七杀格", "正财": "正财格", "偏财": "偏财格",
    "正印": "正印格", "偏印": "偏印格", "食神": "食神格", "伤官": "伤官格",
    "比肩": "月令比肩格", "劫财": "月令劫财格",
}

# 日主临官（禄）之地：建禄格的判定依据，不能只凭「月令为比肩」
LU_BRANCH = {
    "甲": "寅", "乙": "卯", "丙": "巳", "丁": "午", "戊": "巳",
    "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子",
}
# 羊刃（阳干）：甲卯、丙午、戊午、庚酉、壬子
YANG_REN_BRANCH = {"甲": "卯", "丙": "午", "戊": "午", "庚": "酉", "壬": "子"}


def pattern_candidates(positions: dict, day_gan: str) -> dict:
    """格局候选：以月支本气/中气的十神为主，明确标注非唯一解。

    比肩/劫财不直接等同建禄/羊刃：只有当月支确实是日主的禄地或刃地时才如此标注。
    """
    month = positions["month"]
    shishen = month.get("shishen_zhi") or []
    hidden = month.get("hide_gan") or []
    month_zhi = month.get("zhi")

    candidates: list[dict] = []
    for i, ss in enumerate(shishen):
        name = PATTERN_BY_SHISHEN.get(ss)
        if not name:
            continue
        candidates.append({
            "pattern": name,
            "basis": f"月支{month_zhi}{'本气' if i == 0 else '中气' if i == 1 else '余气'}"
                     f"{hidden[i] if i < len(hidden) else ''}为{ss}",
            "weight": HIDDEN_WEIGHTS[min(i, len(HIDDEN_WEIGHTS) - 1)],
        })

    if month_zhi == LU_BRANCH.get(day_gan):
        candidates.insert(0, {
            "pattern": "建禄格",
            "basis": f"月支{month_zhi}为日主{day_gan}的临官禄地",
            "weight": 2.0,
        })
    elif month_zhi == YANG_REN_BRANCH.get(day_gan):
        candidates.insert(0, {
            "pattern": "羊刃格",
            "basis": f"月支{month_zhi}为日主{day_gan}的羊刃",
            "weight": 2.0,
        })

    candidates.sort(key=lambda c: -c["weight"])
    return {
        "candidates": candidates,
        "selected": candidates[0]["pattern"] if candidates else None,
        "method": "以月令本气十神定格，月令为禄/刃时优先建禄格/羊刃格（子平正格简化版）",
        "disputed": True,
        "note": "特殊格局（从格、化格、专旺等）未判定；流派分歧时报告必须并列展示。",
    }


def yongshen(strength: dict, day_master_wuxing: str, *,
             balance: dict | None = None, month_zhi: str = "") -> dict:
    """取用：顶层仍是扶抑法（向后兼容），`candidates` 另给调候与通关。

    **为什么顶层不改成"综合结论"**：三种取法会给出不同答案，谁主谁从是流派主张，
    不是算得出来的东西。把其中一种抬成"综合结论"，等于用界面替用户裁决。
    所以顶层保留扶抑（既有报告、锚点、测试都依赖它），其余并列在 `candidates` 里，
    再用 `agrees` 告诉调用方"这几种说法是否一致"。
    """
    variants = yongshen_variants(strength, balance or {}, day_master_wuxing, month_zhi)
    base = variants["base"]
    return {
        "favorable": base["favorable"],
        "unfavorable": base["unfavorable"],
        "basis": base["basis"],
        "method": "简易扶抑法",
        "disputed": True,
        "season": season_of(month_zhi),
        "candidates": variants["candidates"],
        "agrees": variants["agrees"],
        "divergence": variants["divergence"],
        "note": ("顶层 favorable 为扶抑取法；调候只到寒暖一层（未到逐日干×月令专表），"
                 "通关只覆盖「身弱叠官杀最重取印」一格，病药/从格/化格未判。"
                 "三种取法分歧时报告应并列，不得只留一种。"),
    }

# ── 取用：三种取法并列 ─────────────────────────────────────────────────────
# 调候只做到"寒暖燥湿"这一层，不到《穷通宝鉴》逐日干×月令的专表。
SEASON_BY_BRANCH = {"寅": "春", "卯": "春", "辰": "春", "巳": "夏", "午": "夏", "未": "夏",
                    "申": "秋", "酉": "秋", "戌": "秋", "亥": "冬", "子": "冬", "丑": "冬"}


def season_of(month_zhi: str) -> str:
    """月令所属季节。寅卯辰春、巳午未夏、申酉戌秋、亥子丑冬。"""
    return SEASON_BY_BRANCH.get((month_zhi or "").strip(), "")


def tiaohou_candidate(balance: dict, month_zhi: str) -> dict | None:
    """调候候选：冬月取火暖局、夏月取水润局。春秋不作调候论。

    **口径改过一次，理由记录在这里**：第一版按寒/燥是否真的成立判（火不敌水才取火），
    实测漏判——1990-12 子月那盘局中火不少，于是冬生这个事实被力量对比否掉了。
    但《穷通宝鉴》的调候是**按月令气候取用**，不按五行计数取用：冬生就该论暖，
    局中火多只说明寒不重，不构成不作调候论。所以现在按月令判，
    把局中实际火/水写进 asis（让读者知道寒到什么程度），不再用它决定报不报。

    春秋两季不作调候论：那两个季节没有寒暖极端，硬给一个用神是编的。
    """
    season = season_of(month_zhi)
    weighted = (balance or {}).get("weighted") or {}
    fire = float(weighted.get("火", 0.0))
    water = float(weighted.get("水", 0.0))
    if season == "冬":
        return {
            "method": "调候",
            "favorable": ["火"],
            "basis": f"月支{month_zhi}属冬，月令当寒，调候取火暖局（局中火{fire:g}）",
            "scope": "只按季节取：冬月论暖、夏月论润，不到逐日干×月令专表",
            "disputed": True,
        }
    if season == "夏":
        return {
            "method": "调候",
            "favorable": ["水"],
            "basis": f"月支{month_zhi}属夏，月令当燥，调候取水润局（局中水{water:g}）",
            "scope": "只按季节取：冬月论暖、夏月论润，不到逐日干×月令专表",
            "disputed": True,
        }
    return None


def tongguan_candidate(strength: dict, balance: dict, day_master_wuxing: str) -> dict | None:
    """通关候选：官杀最重又身弱 → 取印化杀生身（官杀 → 印 → 日主）。

    只覆盖这一格。财旺攻身、食伤太重、印重夺食这些格另有取法，本版不判，
    边界写在返回值的 `scope` 与顶层 `note` 里——**不假装全覆盖**。
    """
    from engine.common.calendar import WUXING_KE, WUXING_SHENG

    day = day_master_wuxing
    sheng_me = next(k for k, v in WUXING_SHENG.items() if v == day)   # 印
    ke_me = next(k for k, v in WUXING_KE.items() if v == day)         # 官杀

    if (strength or {}).get("verdict") != "身弱":
        return None
    weighted = (balance or {}).get("weighted") or {}
    if not weighted:
        return None
    heaviest = max(weighted, key=lambda w: weighted[w])
    if heaviest != ke_me:
        return None
    return {
        "method": "通关",
        "favorable": [sheng_me],
        "basis": (f"日主{day}身弱而{ke_me}（官杀，{weighted[ke_me]:g}）为全局最重，"
                  f"取印（{sheng_me}）化杀生身，使克战转为相生"),
        "scope": "只有一格：身弱叠官杀最重取印通关",
        "disputed": True,
    }


def yongshen_variants(strength: dict, balance: dict, day_master_wuxing: str,
                      month_zhi: str = "") -> dict:
    """三种取法并列 → `candidates` + `agrees` + `divergence`。

    **不替用户裁决**：传统上三种取法会给出不同答案，那属于看盘人的主张与流派差异。
    报告可以并列、可以说明分歧在哪，但不该把其中一种包装成唯一标准答案。
    """
    base = _fuyi(strength, day_master_wuxing)
    candidates = [{"method": "扶抑", "favorable": list(base["favorable"]),
                   "basis": base["basis"], "scope": "按力量取用，不看季节", "disputed": True}]
    extra = tiaohou_candidate(balance, month_zhi)
    if extra:
        candidates.append(extra)
    extra = tongguan_candidate(strength, balance, day_master_wuxing)
    if extra:
        candidates.append(extra)

    distinct = {tuple(sorted(candidate["favorable"])) for candidate in candidates}
    agrees = len(distinct) == 1
    divergence = ""
    if not agrees:
        divergence = "；".join(
            f"{candidate['method']}取{'/'.join(candidate['favorable'])}（{candidate['basis']}）"
            for candidate in candidates)
    return {"candidates": candidates, "agrees": agrees, "divergence": divergence,
            "base": base}


def _fuyi(strength: dict, day_master_wuxing: str) -> dict:
    """扶抑法本体：从 `yongshen()` 抽出来，让两条取法共用同一份口径。"""
    from engine.common.calendar import WUXING_KE, WUXING_SHENG

    day = day_master_wuxing
    sheng_me = next(k for k, v in WUXING_SHENG.items() if v == day)
    wo_sheng = WUXING_SHENG[day]
    wo_ke = WUXING_KE[day]
    ke_me = next(k for k, v in WUXING_KE.items() if v == day)

    verdict = (strength or {}).get("verdict")
    if verdict == "身弱":
        return {"favorable": [sheng_me, day], "unfavorable": [ke_me, wo_ke, wo_sheng],
                "basis": f"日主{day}偏弱，取印（{sheng_me}）生身、比劫（{day}）帮身"}
    if verdict == "身强":
        return {"favorable": [wo_sheng, wo_ke, ke_me], "unfavorable": [day, sheng_me],
                "basis": f"日主{day}偏强，取食伤（{wo_sheng}）泄、财（{wo_ke}）耗、官杀（{ke_me}）制"}
    return {"favorable": [wo_sheng, wo_ke], "unfavorable": [],
            "basis": f"日主{day}中和，不显急需之用神，宜随大运流年顺势取用（{wo_sheng}/{wo_ke}）"}

