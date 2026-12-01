"""八字神煞：按通行口诀表查，每颗都带"依据哪个字"与"出处"。

设计立场（写在每一条的依据里，不是免责声明）：
1. **神煞是旁证，不是主证。** 它只能说明"盘上有这个标记"，不能单独支撑一个结论。
   提示词里把这条写成硬约束：神煞不得作为某段结论的**唯一**依据。
2. **查法不同就分开写。** 同一颗星，有派系查年干、有派系查日干；本盘统一按
   `basis` 字段写明用哪个字，不合并、不猜。
3. **流派有异的，宁可不排。** 阴干羊刃各派不一（有取帝旺、有取临官、有另立口诀），
   本盘只对阳干出羊刃；其余留空并在 `ruleset.shensha_note` 写明。

出处说明：以下口诀属通行本（《渊海子平》《三命通会》系统），**未逐版校对原书页码**，
因此每条的 `source` 写成"通行口诀"，不写成具体卷次——写具体卷次而没核过，就是编造。
"""

from __future__ import annotations

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"

# ---- 查日干 ----
# 天乙贵人：甲戊庚牛羊，乙己鼠猴乡，丙丁猪鸡位，壬癸兔蛇藏，六辛逢马虎
TIANYI = {"甲": "丑未", "乙": "子申", "丙": "亥酉", "丁": "亥酉", "戊": "丑未",
          "己": "子申", "庚": "丑未", "辛": "午寅", "壬": "卯巳", "癸": "卯巳"}
# 文昌贵人：甲巳乙午报君知，丙戊申宫丁己酉，庚猪辛鼠壬逢虎，癸人见卯入云梯
WENCHANG = {"甲": "巳", "乙": "午", "丙": "申", "丁": "酉", "戊": "申",
            "己": "酉", "庚": "亥", "辛": "子", "壬": "寅", "癸": "卯"}
# 太极贵人：甲乙生人子午中，丙丁鸡兔定亨通，戊己两干临四季，庚辛寅亥禄丰隆，
#           壬癸巳申偏喜美
TAIJI = {"甲": "子午", "乙": "子午", "丙": "卯酉", "丁": "卯酉",
         "戊": "辰戌丑未", "己": "辰戌丑未", "庚": "寅亥", "辛": "寅亥",
         "壬": "巳申", "癸": "巳申"}
# 禄神：甲禄在寅，乙禄在卯，丙戊禄在巳，丁己禄在午，庚禄在申，辛禄在酉，
#      壬禄在亥，癸禄在子
LUSHEN = {"甲": "寅", "乙": "卯", "丙": "巳", "丁": "午", "戊": "巳",
          "己": "午", "庚": "申", "辛": "酉", "壬": "亥", "癸": "子"}
# 羊刃：阳干取帝旺位（甲卯、丙午、戊午、庚酉、壬子）。阴干各派不一，本盘不排。
YANGREN = {"甲": "卯", "丙": "午", "戊": "午", "庚": "酉", "壬": "子"}

# ---- 查月支 ----
# 天德贵人：正丁二申三壬四辛五亥六甲七癸八寅九丙十乙冬巳腊庚（月支顺序：寅月为正月）
TIANDE = {"寅": "丁", "卯": "申", "辰": "壬", "巳": "辛", "午": "亥", "未": "甲",
          "申": "癸", "酉": "寅", "戌": "丙", "亥": "乙", "子": "巳", "丑": "庚"}
# 月德贵人：寅午戌月在丙，申子辰月在壬，亥卯未月在甲，巳酉丑月在庚
YUEDE = {"寅": "丙", "午": "丙", "戌": "丙", "申": "壬", "子": "壬", "辰": "壬",
         "亥": "甲", "卯": "甲", "未": "甲", "巳": "庚", "酉": "庚", "丑": "庚"}

# ---- 三合组查法：查年支与日支 ----
# 三合系的神煞口诀都按"组"给（申子辰见酉），表里只写组头（四生支）。
# 查的时候必须先落到组头，否则年支是"子"时 TAOHUA["子"] 会 KeyError/漏判——
# 第一版就是这样漏掉的，被 _tools/probe_relations.py 的结构断言撞出来。
SANHE_GROUPS = (("申", "子", "辰"), ("亥", "卯", "未"),
                ("寅", "午", "戌"), ("巳", "酉", "丑"))
GROUP_OF = {branch: group for group in SANHE_GROUPS for branch in group}
# 桃花（咸池）：申子辰在酉，寅午戌在卯，巳酉丑在午，亥卯未在子
TAOHUA = {"申": "酉", "亥": "子", "寅": "卯", "巳": "午"}
# 驿马：申子辰马在寅，寅午戌马在申，巳酉丑马在亥，亥卯未马在巳
YIMA = {"申": "寅", "寅": "申", "巳": "亥", "亥": "巳"}
# 华盖：申子辰见辰，寅午戌见戌，巳酉丑见丑，亥卯未见未
HUAGAI = {"申": "辰", "寅": "戌", "巳": "丑", "亥": "未"}
# 将星：申子辰见子，寅午戌见午，巳酉丑见酉，亥卯未见卯
JIANGXING = {"申": "子", "寅": "午", "巳": "酉", "亥": "卯"}
# 劫煞：申子辰见巳，寅午戌见亥，巳酉丑见寅，亥卯未见申
JIESHA = {"申": "巳", "寅": "亥", "巳": "寅", "亥": "申"}
# 灾煞：申子辰见午，寅午戌见子，巳酉丑见卯，亥卯未见酉
ZAISHA = {"申": "午", "寅": "子", "巳": "卯", "亥": "酉"}
# 亡神：申子辰见亥，寅午戌见巳，巳酉丑见申，亥卯未见寅
WANGSHEN = {"申": "亥", "寅": "巳", "巳": "申", "亥": "寅"}

# ---- 查年支 ----
# 孤辰寡宿：寅卯辰年孤巳寡丑，巳午未年孤申寡辰，申酉戌年孤亥寡未，亥子丑年孤寅寡戌
GUCHEN = {"寅": "巳", "卯": "巳", "辰": "巳", "巳": "申", "午": "申", "未": "申",
          "申": "亥", "酉": "亥", "戌": "亥", "亥": "寅", "子": "寅", "丑": "寅"}
GUASU = {"寅": "丑", "卯": "丑", "辰": "丑", "巳": "辰", "午": "辰", "未": "辰",
         "申": "未", "酉": "未", "戌": "未", "亥": "戌", "子": "戌", "丑": "戌"}

# ---- 查日柱 ----
KUIGANG = ("庚辰", "庚戌", "壬辰", "戊戌")

# 神煞名 → 出处（"通行口诀"= 属《渊海子平》《三命通会》系统的通行口诀，未逐版校对）
SOURCE = {
    "天乙贵人": "通行口诀：《渊海子平》系统", "文昌贵人": "通行口诀",
    "太极贵人": "通行口诀", "禄神": "通行口诀", "羊刃": "通行口诀（仅阳干）",
    "天德贵人": "通行口诀", "月德贵人": "通行口诀", "桃花": "通行口诀",
    "驿马": "通行口诀", "华盖": "通行口诀", "将星": "通行口诀",
    "劫煞": "通行口诀", "灾煞": "通行口诀", "亡神": "通行口诀",
    "孤辰": "通行口诀", "寡宿": "通行口诀", "魁罡": "通行口诀",
    "金舆": "通行口诀（禄前二位）", "天医": "通行口诀（月支退一位）",
}

SHENSHA_NAMES = tuple(SOURCE)

# 「不做清单」：只写"不排什么"等于没说——下一个人会以为随手能补上。
# 每条必须给出**为什么不做**，理由落到具体的取法分歧或体系归属，不许用一句空话顶替
# （空话黑名单见 engine/capability.py 的 VAGUE_REASONS，两处共用一份）。
#
# 这份常量是唯一真源：`ruleset.shensha_out_of_scope` 由它派生
# （`engine/common/ruleset.py` 直接导入本常量再拼成一句），
# 曾经是这里一份、ruleset 里手抄一份，两份措辞各改各的，改一处就漂移。
#
# 条目内部不许出现「；」：它被 ruleset 拿来当条目分隔符，
# 里面再嵌一个，外部就切不回原文了（`tests/test_ruleset_consistency.py` 钉住这一条）。
OUT_OF_SCOPE = (
    "阴干羊刃：取法各派不一——有取帝旺位（乙见寅）、有取临官位（乙见卯，即乙禄）、"
    "有另立口诀只论阳干。同一个阴干能得出两个不同的支，本仓库没有可核的原文影印，"
    "判不出该以哪一派为准，所以本盘只对阳干出羊刃",
    "十恶大败、阴阳差错、童子煞、血刃、流霞、红艳煞：前两者通行用法是直接给吉凶断语"
    "（破败、婚姻不顺），与本盘「只报在不在盘上」的立场冲突。后四者的起法在年干、日干、"
    "月支之间各家互异，同一张盘能排出不同的支——列了就等于替读者选了一派却不声明",
    "神煞的吉凶判词：同一颗星在不同系统里判词的宽严并不一致（见 `shensha_note`："
    "神煞只作旁证），本盘只答「在盘上/不在盘上」，吉凶属解读层——"
    "写进结构化字段就成了一口咬定的定论",
)


def _hits(pillars: dict, wanted: str) -> list[dict]:
    """某个字（可能是两三个字的集合）出现在哪几柱。"""
    out = []
    labels = {"year": "年", "month": "月", "day": "日", "time": "时"}
    for key in ("year", "month", "day", "time"):
        pillar = pillars.get(key) or {}
        for field, unit in (("zhi", "支"), ("gan", "干")):
            value = pillar.get(field)
            if value and value in wanted:
                out.append({"pillar": key, "label": labels[key],
                            "unit": unit, "char": value})
    return out


def _record(name: str, basis: str, hits: list[dict]) -> dict:
    positions = []
    for hit in hits:
        positions.append(hit["label"] + hit["unit"] + hit["char"])
    return {
        "name": name,
        "basis": basis,
        "at": hits,
        "positions": positions,
        "source": SOURCE[name],
        "confidence": "口诀明确" if name != "羊刃" else "仅阳干口径",
    }


def shensha(pillars: dict) -> dict:
    """按通行口诀查神煞。返回 `{list: 命中, absent: 算出但未命中}`。"""
    day_gan = (pillars.get("day") or {}).get("gan")
    day_zhi = (pillars.get("day") or {}).get("zhi")
    month_zhi = (pillars.get("month") or {}).get("zhi")
    year_zhi = (pillars.get("year") or {}).get("zhi")
    day_ganzhi = (pillars.get("day") or {}).get("ganzhi")
    year_gan = (pillars.get("year") or {}).get("gan")

    found: list[dict] = []

    def add(name: str, basis: str, wanted: str) -> None:
        if not wanted:
            return
        hits = _hits(pillars, wanted)
        if hits:
            found.append(_record(name, basis, hits))

    if day_gan:
        add("天乙贵人", f"日干{day_gan}", TIANYI.get(day_gan, ""))
        add("文昌贵人", f"日干{day_gan}", WENCHANG.get(day_gan, ""))
        add("太极贵人", f"日干{day_gan}", TAIJI.get(day_gan, ""))
        add("禄神", f"日干{day_gan}", LUSHEN.get(day_gan, ""))
        add("羊刃", f"日干{day_gan}（阳干口径）", YANGREN.get(day_gan, ""))
        lu = LUSHEN.get(day_gan, "")
        if lu:
            add("金舆", f"日干{day_gan}禄{lu}前二位", ZHI[(ZHI.index(lu) + 2) % 12])
    if month_zhi:
        add("天德贵人", f"月支{month_zhi}", TIANDE.get(month_zhi, ""))
        add("月德贵人", f"月支{month_zhi}", YUEDE.get(month_zhi, ""))
        add("天医", f"月支{month_zhi}退一位",
            ZHI[(ZHI.index(month_zhi) - 1) % 12])

    for basis_label, base_zhi in (("年支", year_zhi), ("日支", day_zhi)):
        if not base_zhi:
            continue
        head = GROUP_OF[base_zhi][0]        # 落到三合组头再查表
        add("桃花", f"{basis_label}{base_zhi}三合组", TAOHUA.get(head, ""))
        add("驿马", f"{basis_label}{base_zhi}三合组", YIMA.get(head, ""))
        add("华盖", f"{basis_label}{base_zhi}三合组", HUAGAI.get(head, ""))
        add("将星", f"{basis_label}{base_zhi}三合组", JIANGXING.get(head, ""))
        add("劫煞", f"{basis_label}{base_zhi}三合组", JIESHA.get(head, ""))
        add("灾煞", f"{basis_label}{base_zhi}三合组", ZAISHA.get(head, ""))
        add("亡神", f"{basis_label}{base_zhi}三合组", WANGSHEN.get(head, ""))

    if year_zhi:
        add("孤辰", f"年支{year_zhi}", GUCHEN.get(year_zhi, ""))
        add("寡宿", f"年支{year_zhi}", GUASU.get(year_zhi, ""))
    if day_ganzhi and day_ganzhi in KUIGANG:
        # 魁罡是日柱本身的属性，不是"某个字出现在某柱"——所以直接锚在日柱上
        found.append(_record("魁罡", f"日柱{day_ganzhi}", [
            {"pillar": "day", "label": "日", "unit": "柱", "char": day_ganzhi},
        ]))

    # 同一颗星可能被年支与日支两条查法各命中一次，按 (名, 位置集合) 去重
    merged: dict[str, dict] = {}
    for item in found:
        key = item["name"]
        if key not in merged:
            merged[key] = item
            continue
        exist = merged[key]
        have = {(h["pillar"], h["char"]) for h in exist["at"]}
        for hit in item["at"]:
            if (hit["pillar"], hit["char"]) not in have:
                exist["at"].append(hit)
        exist["positions"] = [h["label"] + h["unit"] + h["char"] for h in exist["at"]]
        if item["basis"] not in exist["basis"]:
            exist["basis"] = exist["basis"] + "；" + item["basis"]

    ordered = [merged[name] for name in SHENSHA_NAMES if name in merged]
    absent = [name for name in SHENSHA_NAMES if name not in merged]
    return {
        "list": ordered,
        "absent": absent,
        "note": ("神煞按通行口诀查，`basis` 写明查的是哪个字；"
                 "不同派系查法不同，本盘不合并口径。神煞只作旁证。"),
    }