"""日主强弱 / 五行力量 / 格局候选 / 喜用神：全部为「规则层」，输出必须带依据。

重要：本模块的评分是**简化扶抑法 v1**，不是唯一解。所有输出都带
`disputed: true` 与 `method`，报告层不得把它当作唯一标准答案。
"""

from __future__ import annotations

from engine.bazi.relations import GAN_HE
from engine.common.calendar import (
    BRANCH_CHONG,
    BRANCH_HE,
    BRANCH_WUXING,
    WUXING,
    WUXING_KE,
    WUXING_SHENG,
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

STEM_LABEL = {"year": "年", "month": "月", "time": "时"}
# 中气透干升首选时的权重：高于本气 1.0，低于禄/刃 2.0。
# 用一个能排序的数字而不是"插到列表最前"，是因为 `candidates` 的排序键只有 weight；
# 另加一个 `promoted` 字段会让"谁是首选"出现第二处真源。
TRANSPARENT_MID_WEIGHT = 1.5

# 特殊格的"特征"门槛：只用于 caveats 提示，**不**参与 selected。
# 门槛是选定的保守档，不是命理定论；caveat 文本里把实际数值写出来，读者能自己重算。
CONG_HELP_SHARE = 0.20        # 无根且帮身 ≤20% → 可能是从格
ZHUANWANG_HELP_SHARE = 0.80   # 帮身 ≥80% 且不见官杀、月令同气 → 可能是专旺
ZHUANWANG_NAME = {"木": "曲直", "火": "炎上", "土": "稼穑", "金": "从革", "水": "润下"}


def _transparent_where(positions: dict, gan: str) -> str | None:
    """`gan` 透在哪一柱天干（年/月/时）；日干是日主本身，不算"透"。"""
    for key in ("year", "month", "time"):
        if (positions.get(key) or {}).get("gan") == gan:
            return STEM_LABEL[key]
    return None


def _month_relation_caveats(positions: dict) -> list[str]:
    """月支被年/日/时支六合或六冲时，把"月令被合/冲"写进 caveats。

    **只报，不改 selected**：合冲之后月令还算不算数、要不要改从别支成格，
    是流派主张；能算的只有"这两支构成六合/六冲"这个结构事实。
    合冲只认两支直配的六合/六冲：三合/三会/半合/拱合/暗合是另一层，
    且半合、暗合的取法本身就有分歧（见 `engine/bazi/relations.py`），不在这里判。
    """
    month_zhi = (positions.get("month") or {}).get("zhi")
    if not month_zhi:
        return []
    out: list[str] = []
    for key in ("year", "day", "time"):
        zhi = (positions.get(key) or {}).get("zhi")
        if not zhi:
            continue
        label = {"year": "年", "day": "日", "time": "时"}[key]
        if BRANCH_HE.get(month_zhi) == zhi:
            out.append(
                f"月支{month_zhi}与{label}支{zhi}六合：月令被合，定格仍以月支本气/透干为准，"
                "合后是否化气或改从别支成格存疑（流派主张，本工具不裁决）")
        if BRANCH_CHONG.get(month_zhi) == zhi:
            out.append(
                f"月支{month_zhi}被{label}支{zhi}冲：月令被冲，定格仍以月支本气/透干为准，"
                "冲后月令是否受损、是否改从别支成格存疑（流派主张，本工具不裁决）")
    return out


def _special_pattern_caveats(positions: dict, day_gan: str) -> list[str]:
    """从格/化格/专旺：只识别"可能的特征"，不判定，也不改 selected。

    **为什么不判**：这三格的成立门槛（有无根、印比轻重、合化是否真化、月令是否支持）
    各家给出的线与例外都不一样，而且都要"看气不只看数"。本工具若给结论，
    就是替一个流派裁决。所以这里只报结构特征，句式一律是"可能……本工具不判"。

    帮身占比按 `wuxing_balance` 的加权口径算，但**扣掉日干本身**——日主不是自己的帮身。
    """
    day_wx = wuxing_of_gan(day_gan)
    balance = wuxing_balance(list(positions.values()), day_wx)
    weighted = dict(balance["weighted"])
    weighted[day_wx] = round(weighted.get(day_wx, 0.0) - 1.0, 3)   # 扣掉日干
    total = sum(weighted.values()) or 1.0
    sheng_me = next(k for k, v in WUXING_SHENG.items() if v == day_wx)
    ke_me = next(k for k, v in WUXING_KE.items() if v == day_wx)
    help_share = (weighted.get(day_wx, 0.0) + weighted.get(sheng_me, 0.0)) / total
    same_hidden = sum(1 for pos in positions.values()
                      for hg in (pos.get("hide_gan") or [])
                      if wuxing_of_gan(hg) == day_wx)

    out: list[str] = []
    if same_hidden == 0 and help_share <= CONG_HELP_SHARE:
        out.append(
            f"日主{day_gan}无根（四支藏干不见{day_wx}）且帮身仅{help_share * 100:.0f}%，"
            "可能是从格（从财/从杀/从儿/从势），本工具不判从格是否成立")
    month = positions.get("month") or {}
    he_el = GAN_HE.get(frozenset((day_gan, month.get("gan") or "")))
    if he_el and BRANCH_WUXING.get(month.get("zhi") or "") == he_el:
        out.append(
            f"日干{day_gan}与月干{month.get('gan')}相合（化{he_el}），"
            f"月支{month.get('zhi')}属{he_el}与化神同气：若合化成立可能论化格；"
            "本工具不判合化是否成立，也不据此改定格")
    if (BRANCH_WUXING.get(month.get("zhi") or "") in (day_wx, sheng_me)
            and help_share >= ZHUANWANG_HELP_SHARE and not weighted.get(ke_me)):
        out.append(
            f"月令{month.get('zhi')}与日主{day_gan}同气或相生，帮身占{help_share * 100:.0f}%"
            f"且全局不见官杀，可能论专旺（{ZHUANWANG_NAME[day_wx]}格），本工具不判")
    return out


def pattern_candidates(positions: dict, day_gan: str) -> dict:
    """格局候选：以月支本气十神定格，中气透干可升首选；合冲与特殊格只写 caveats。

    规则（v2，比 v1 多一层，判定口径没换）：

    1. **本气定格**：月支本气十神即格；月支是日主禄/刃时，建禄格/羊刃格权重 2.0 优先
       （比肩/劫财不直接等同于禄/刃，见 `test_pattern_does_not_mislabel_lu_as_bijian`）。
    2. **中气透干升首选**：本气藏干未透（年/月/时干里没有它）而中气藏干透了，
       该中气格的权重由 0.5 提到 1.5（高于本气 1.0、低于禄/刃 2.0），成为首选。
       **例外**：本气之五行克中气之五行时（如巳月丙克庚、丑月己克癸）不升——
       藏干相克，中气受伤；这时在候选项的 `basis` 里写明"虽透但被本气所克"。
       这一条是选定的保守读法：中气透干就一定能越本气取格，本身有流派分歧。
    3. **月令合冲**：只写 `caveats`，不改 `selected`（合冲之后怎么算，是流派主张）。
    4. **特殊格**（从/化/专旺）：只写 `caveats` 的"可能特征"，不判、不选。

    `selected` 仍是字符串或 None，`disputed` 仍是 True；新增的顶层键只有 `caveats`。
    禄/刃例外与中气例外都留在 `candidates` 的 `basis` 里，报告层能看见为什么。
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

    # 中气透干：本气未透 + 中气透 + 中气不被本气克 → 权重提到 1.5
    if len(hidden) >= 2 and len(shishen) >= 2:
        main_gan, mid_gan = hidden[0], hidden[1]
        mid_where = _transparent_where(positions, mid_gan)
        if _transparent_where(positions, main_gan) is None and mid_where is not None:
            mid_name = PATTERN_BY_SHISHEN.get(shishen[1])
            mid_cand = next((c for c in candidates
                             if c["pattern"] == mid_name and c["weight"] == 0.5), None)
            if mid_cand is not None:
                if WUXING_KE.get(wuxing_of_gan(main_gan)) == wuxing_of_gan(mid_gan):
                    mid_cand["basis"] += (
                        f"；虽透于{mid_where}干，但被本气{main_gan}所克，中气受伤，不升首选")
                else:
                    mid_cand["weight"] = TRANSPARENT_MID_WEIGHT
                    mid_cand["basis"] = (
                        f"月支{month_zhi}中气{mid_gan}透于{mid_where}干（{shishen[1]}），"
                        f"本气{main_gan}未透")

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
    caveats = _month_relation_caveats(positions) + _special_pattern_caveats(positions, day_gan)
    return {
        "candidates": candidates,
        "selected": candidates[0]["pattern"] if candidates else None,
        "method": ("月令定格 v2：先取月支本气十神，月令为禄/刃时优先建禄格/羊刃格；"
                   "本气未透而中气透于年/月/时干时，中气格升为首选（权重 1.5）；"
                   "中气被本气所克者不升（藏干相克）。月令合冲与可能的从/化/专旺只写 "
                   "caveats，不改 selected（子平正格简化版）"),
        "disputed": True,
        "note": "特殊格局（从格、化格、专旺等）未判定；流派分歧时报告必须并列展示。",
        "caveats": caveats,
    }


def yongshen(strength: dict, day_master_wuxing: str, *,
             balance: dict | None = None, month_zhi: str = "") -> dict:
    """取用：顶层仍是扶抑法（向后兼容），`candidates` 另给调候与通关。

    **为什么顶层不改成"综合结论"**：三种取法会给出不同答案，谁主谁从是流派主张，
    不是算得出来的东西。把其中一种抬成"综合结论"，等于用界面替用户裁决。
    所以顶层保留扶抑（既有报告、锚点、测试都依赖它），其余并列在 `candidates` 里，
    再用 `agrees` / `agree_on` 告诉调用方"各法的**主用神**是否重合"。

    `agrees` 的语义在 P5-43 变过（集合相等 → 主用神重合），改之前就把
    `agrees` 当"集合一致"用的调用方要重读一遍 `yongshen_variants` 的 docstring。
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
        "agree_on": variants["agree_on"],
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


def primary_of(candidate: dict) -> str:
    """一法的**主用神**：`favorable` 里的第一个五行（没有候选就给空串）。

    **为什么取第一个，而不是另定一套"代表性"规则**：本模块三种取法给出的
    `favorable` 都是**有序**的，而且顺序与同一候选 `basis` 那句话里数出来的先后
    一致——扶抑身弱返回 `["水","木"]`，它的 basis 就是「取印（水）生身、比劫（木）帮身」；
    身强返回 `["火","土","金"]`，basis 是「取食伤（火）泄、财（土）耗、官杀（金）制」。
    这个顺序既不是字母序也不是集合序，是**这一法先手要用的那个**排在前面。
    调候与通关各只给一个，那一个自然就是它的主用神。

    换个说法：主用神不是我挑的代表，是这一法自己在 `favorable` 里声明的先后；
    这里只是把"第一个"读出来，没有第二套权重。

    **代价与它会误导的场合**写在 `yongshen_variants` 的 docstring 里（那里是
    `agrees` 的定义处，读者要连着看）。
    """
    favorable = (candidate or {}).get("favorable") or []
    return str(favorable[0]) if favorable else ""


def yongshen_variants(strength: dict, balance: dict, day_master_wuxing: str,
                      month_zhi: str = "") -> dict:
    """三种取法并列 → `candidates` + `agrees` + `agree_on` + `divergence`。

    ## `agrees` 的语义在 P5-43 变过（这是变更说明的第一处，另一处在提交说明里）

    - 旧：各法候选**集合**是否相等。
    - 新：各法**主用神**（`primary_of`：`favorable[0]`）是否重合；重合在哪个五行
      由 `agree_on` 给出（不重合是 `None`）。

    旧判据为什么必须换：扶抑一般给 2–3 个五行、调候给 1 个、通关给 1 个，两个集合
    **永远不可能相等**，所以旧 `agrees=True` 只等价于"只有扶抑一法出了候选"，什么
    都没说——而界面上那句"已出的取法一致"就是被这条判据逼出来的降级文案。
    换判据之前还漏报了一类真实的一致：`tongguan_candidate` 只在身弱时成立，而
    `_fuyi` 身弱取 `[印, 比劫]`，两法的第一个**恒为同一个印**，旧判据却把它们判成
    "有分歧"，引擎于是往「边界」里补一句不存在的分歧。

    ## 主用神为什么取 `favorable[0]`

    `favorable` 是有序的，顺序就是 `basis` 那句话里的先后（理由见 `primary_of`）。
    调候/通关各只给一个，自成一个主用神。没有第二套权重表，也就没有第二处真源。

    ## 代价

    1. 第二、第三候选（身强时的财与官杀、身弱时的比劫）被压成"次要"，
       所以 `agrees=True` **不等于**"各法给出同一张用神表"，它只说"各法先手取的
       是同一个五行"。次要候选仍然逐法完整躺在 `candidates` 里，界面按行展示。
    2. 只有一法出候选时 `agrees` 也是 `True`——那是**空真**（没有第二个说法可以
       不一致），不是"三法一致"。调用方要自己数 `candidates` 的条数再决定措辞
       （`engine/orchestrator/summary.py` 就把这两档分成两句文案）。

    ## 什么情况下它会给出误导

    1. `verdict == "中和"`：`_fuyi` 自己写着"不显急需之用神"，此时 `favorable[0]`
       只是一个排序结果。拿它跟调候对齐或不对齐都没有实义，`agrees` 只是名义布尔值。
    2. 另一法点名的五行**在**扶抑候选里、但排在第二三位时（例：日主火身弱、冬月
       调候取火，扶抑给 `[木(印), 火(比劫)]`），`agrees=False` 会读成"两法相反"，
       实际是"同向、轻重不同"。所以 `divergence` 逐法写出**完整**候选，读者能自己
       看出这一层，而不是只看到两个孤零零的元素。
    3. 反之，两法主用神相同而候选表相差很大时（例：身强冬月，扶抑给 3 个、调候只给
       火），`agrees=True` 也不代表两法取用表相同——第 1 条代价的具体样子。

    ## `divergence` 的触发条件跟着 `agrees` 走，句子格式一字未改

    它仍是"不一致时逐法写出取法与依据"的那句引擎原文（`answer.py` 往「边界」补的
    那一行就取自它）。判据换了，触发条件必须跟着换，否则会出现 `agrees=True` 却同时
    带着分歧句的矛盾；句子本身、候选的字段都没有动。
    另：能触发分歧的**只可能来自调候**。通关只在身弱成立，而扶抑身弱先取印
    （`_fuyi` 给 `[印, 比劫]`），所以扶抑与通关的第一个五行**恒相同**——旧判据把
    它们也判成"有分歧"，引擎于是往「边界」补了一句不存在的分歧。
    三法同时出候选时 `agrees` 仍可能因调候不同而为 False，那是真分歧，不许一并翻成一致。

    ## 仍然不替用户裁决

    判据换了，态度没换：主用神重合只说"各法先手同向"，谁主谁从仍是流派主张。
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

    primaries = [primary_of(candidate) for candidate in candidates]
    # 主用神重合在哪个五行；有任何一法取不出主用神，就当没判出一致。
    agree_on = primaries[0] if primaries[0] and len(set(primaries)) == 1 else None
    agrees = agree_on is not None
    divergence = ""
    if not agrees:
        divergence = "；".join(
            f"{candidate['method']}取{'/'.join(candidate['favorable'])}（{candidate['basis']}）"
            for candidate in candidates)
    return {"candidates": candidates, "agrees": agrees, "agree_on": agree_on,
            "divergence": divergence, "base": base}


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

