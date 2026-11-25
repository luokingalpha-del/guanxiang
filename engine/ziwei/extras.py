"""紫微杂曜与十二神：安星规则。

本模块只做"把星安到哪一宫"，不做解读。三组星：

1. **杂曜 38 颗**（年系 21 / 月系 5 / 日系 4 / 时系 2 / 年系附 6）——口诀见下；
2. **长生十二神**：按五行局起长生，阳男阴女顺行；
3. **博士十二神**：从禄存起，阳男阴女顺行。

口径声明：本实现对齐 iztro 2.6.5 的 `default` 算法（不是 `zhongzhou`），
差异只有一处显式的：中州派独有的龙德/截空/劫杀/大耗本盘**不排**，
对应地保留通行派的截路/空亡。这一条写进 `ruleset.adjective_stars_source`，
乘除不清楚时宁可少排一颗，不猜。

对齐校验：`_tools/crosscheck_baziqa_ziwei.py` 用 116 张真实盘逐宫比对
（BaziQA, MIT，其盘由 iztro 2.5.8 排出）。
"""

from __future__ import annotations

from engine.ziwei import constants as K

ZHI = K.ZHI
_IX = K.branch_index


def _gi(gan: str) -> int:
    """天干索引（`K.branch_index` 只管地支，天干另走 `K.STEMS`）。"""
    return K.STEMS.index(gan)

# 三合组：申子辰 / 巳酉丑 / 寅午戌 / 亥卯未
_SANHE = {
    "申": ("辰", "酉"),   # (华盖, 咸池)
    "子": ("辰", "酉"),
    "辰": ("辰", "酉"),
    "巳": ("丑", "午"),
    "酉": ("丑", "午"),
    "丑": ("丑", "午"),
    "寅": ("戌", "卯"),
    "午": ("戌", "卯"),
    "戌": ("戌", "卯"),
    "亥": ("未", "子"),
    "卯": ("未", "子"),
    "未": ("未", "子"),
}

# 孤辰 / 寡宿（寅卯辰年安巳丑，巳午未年安申辰，申酉戌年安亥未，亥子丑年安寅戌）
_GUGUA = {
    "寅": ("巳", "丑"), "卯": ("巳", "丑"), "辰": ("巳", "丑"),
    "巳": ("申", "辰"), "午": ("申", "辰"), "未": ("申", "辰"),
    "申": ("亥", "未"), "酉": ("亥", "未"), "戌": ("亥", "未"),
    "亥": ("寅", "戌"), "子": ("寅", "戌"), "丑": ("寅", "戌"),
}

# 年干 → 天厨（甲丁食蛇口，乙戊辛马方，丙从鼠口得，己食于猴房，
#                  庚食虎头上，壬鸡癸猪堂）
_TIANCHU = ("巳", "午", "子", "巳", "午", "申", "寅", "午", "酉", "亥")
# 年干 → 天官（甲喜羊鸡乙龙猴，丙年蛇鼠一窝谋，丁虎擒猪戊玉兔，
#                己鸡居然与虎俦，庚猪马辛鸡蛇走，壬犬马癸马蛇游）
_TIANGUAN = ("未", "辰", "巳", "寅", "卯", "酉", "亥", "酉", "戌", "午")
# 年干 → 天福（同一天官口诀的后半句）
_TIANFU = ("酉", "申", "子", "亥", "卯", "寅", "午", "巳", "午", "巳")

# 年支 → 蜚廉（子丑寅年在申酉戌，卯辰巳年在巳午未，
#                午未申年在寅卯辰，酉戌亥年在亥子丑）
_FEILIAN = ("申", "酉", "戌", "巳", "午", "未", "寅", "卯", "辰", "亥", "子", "丑")
# 年支 → 年解（解神从戌上起子，逆数至当生年太岁上是也）
_NIANJIE = ("戌", "酉", "申", "未", "午", "巳", "辰", "卯", "寅", "丑", "子", "亥")

# 月 → 天月（一犬二蛇三在龙，四虎五羊六兔宫，七猪八羊九在虎，十马冬犬腊寅中）
_TIANYUE = ("戌", "巳", "辰", "寅", "未", "卯", "亥", "未", "寅", "午", "戌", "寅")
# 月 → 天巫（正五九月在巳，二六十月在申，三七十一在寅，四八十二在亥）
_TIANWU = ("巳", "申", "寅", "亥")
# 月 → 阴煞（正七月在寅，二八月在子，三九月在戌，四十月在申，五十一在午，六十二在辰）
_YINSHA = ("寅", "子", "戌", "申", "午", "辰")
# 月 → 月解（正二在申，三四在戌，五六在子，七八在寅，九十在辰，十一十二在午）
_YUEJIE = ("申", "戌", "子", "寅", "辰", "午")

# 五行局 → 长生起点（水二局、土五局长生在申；木三局在亥；金四局在巳；火六局在寅）
_CHANGSHENG_START = {2: "申", 3: "亥", 4: "巳", 5: "申", 6: "寅"}
CHANGSHENG_12 = ("长生", "沐浴", "冠带", "临官", "帝旺", "衰",
                 "病", "死", "墓", "绝", "胎", "养")
BOSHI_12 = ("博士", "力士", "青龙", "小耗", "将军", "奏书",
            "飞廉", "喜神", "病符", "大耗", "伏兵", "官府")

# 将前十二神：按年支三合局起「将星」，顺行。
# 口诀（iztro 2.6.5 default 口径，与本盘一致）：
#   寅午戌年将星午，申子辰年子将星，巳酉丑将酉上驻，亥卯未将卯上停。
#   攀鞍岁驿并息神，华盖劫煞灾煞轻，天煞指背咸池续，月煞亡神次第行。
JIANGQIAN_12 = ("将星", "攀鞍", "岁驿", "息神", "华盖", "劫煞",
                "灾煞", "天煞", "指背", "咸池", "月煞", "亡神")

# 岁前十二神：从年支起「岁建」，顺行。
# 口诀：流年地支起岁建，岁前首先是晦气，丧门贯索及官符，小耗大耗龙德继，
#       白虎天德连吊客，病符居后须当记。
# 注意「大耗」：中州派叫「岁破」。本盘走 iztro default 口径，用「大耗」。
SUIQIAN_12 = ("岁建", "晦气", "丧门", "贯索", "官符", "小耗",
              "大耗", "龙德", "白虎", "天德", "吊客", "病符")

ADJECTIVE_NAMES = (
    "红鸾", "天喜", "天姚", "咸池", "解神", "三台", "八座", "恩光", "天贵",
    "龙池", "凤阁", "天才", "天寿", "台辅", "封诰", "天巫", "华盖", "天官",
    "天福", "天厨", "天月", "天德", "月德", "天空", "旬空", "截路", "空亡",
    "孤辰", "寡宿", "蜚廉", "破碎", "天刑", "阴煞", "天哭", "天虚",
    "天伤", "天使", "年解",
)


def _zhi(idx: int) -> str:
    return ZHI[idx % 12]


def adjective_stars(
    *,
    year_gan: str,
    year_zhi: str,
    month_for_palace: int,
    lunar_day: int,
    hour_idx: int,
    soul_idx: int,
    body_idx: int,
    zuo_idx: int,
    you_idx: int,
    chang_idx: int,
    qu_idx: int,
) -> dict[str, int]:
    """38 杂曜 → {星名: 宫位地支索引}。

    所有口诀都写成"起某宫、顺/逆数 N 位"，因此统一用 (起点 + 位移) % 12。
    """
    gj = _gi(year_gan)
    zj = _IX(year_zhi)
    month_index = (month_for_palace - 1) % 12
    # 日系三星用"初一起辅弼"：位移是农历日 - 1。
    # 晚子时的"日"已由 engine 侧推进到次日（palace_date），此处不再重复处理。
    day_offset = lunar_day - 1

    out: dict[str, int] = {}

    # ---- 年系（按年支） ----
    hongluan = (_IX("卯") - zj) % 12
    out["红鸾"] = hongluan
    out["天喜"] = (hongluan + 6) % 12
    out["华盖"] = _IX(_SANHE[year_zhi][0])
    out["咸池"] = _IX(_SANHE[year_zhi][1])
    out["孤辰"] = _IX(_GUGUA[year_zhi][0])
    out["寡宿"] = _IX(_GUGUA[year_zhi][1])
    out["蜚廉"] = _IX(_FEILIAN[zj])
    out["破碎"] = _IX(("巳", "丑", "酉")[zj % 3])
    out["年解"] = _IX(_NIANJIE[zj])
    out["天才"] = (soul_idx + zj) % 12      # 命宫起子，顺至生年支
    out["天寿"] = (body_idx + zj) % 12      # 身宫起子，顺至生年支
    out["龙池"] = (_IX("辰") + zj) % 12
    out["凤阁"] = (_IX("戌") - zj) % 12
    out["天哭"] = (_IX("午") - zj) % 12
    out["天虚"] = (_IX("午") + zj) % 12
    out["天德"] = (_IX("酉") + zj) % 12
    out["月德"] = (_IX("巳") + zj) % 12
    out["天空"] = (_IX(year_zhi) + 1) % 12  # 生年支顺数一位

    # ---- 年系（按年干） ----
    out["天厨"] = _IX(_TIANCHU[gj])
    out["天官"] = _IX(_TIANGUAN[gj])
    out["天福"] = _IX(_TIANFU[gj])
    # 截路空亡：甲己申酉、乙庚午未、丙辛辰巳、丁壬寅卯、戊癸子丑
    out["截路"] = _IX(("申", "午", "辰", "寅", "子")[gj % 5])
    out["空亡"] = _IX(("酉", "未", "巳", "卯", "丑")[gj % 5])
    # 旬空：年支 + (癸 - 年干) + 1；再按年支阴阳调整（阳支落阳宫、阴支落阴宫）
    xunkong = (_IX(year_zhi) + (9 - gj) + 1) % 12
    if zj % 2 != xunkong % 2:
        xunkong = (xunkong + 1) % 12
    out["旬空"] = xunkong

    # ---- 月系 ----
    out["天姚"] = (_IX("丑") + month_index) % 12   # 丑宫起正月，顺至生月
    out["天刑"] = (_IX("酉") + month_index) % 12   # 酉宫起正月，顺至生月
    out["阴煞"] = _IX(_YINSHA[month_index % 6])
    out["天月"] = _IX(_TIANYUE[month_index])
    out["天巫"] = _IX(_TIANWU[month_index % 4])
    out["解神"] = _IX(_YUEJIE[month_index // 2])   # 月解，作用比年解直接

    # ---- 日系（初一在某星宫起，顺/逆数至生日） ----
    out["三台"] = (zuo_idx + day_offset) % 12
    out["八座"] = (you_idx - day_offset) % 12
    out["恩光"] = (chang_idx + day_offset - 1) % 12   # 数到生日再退一步
    out["天贵"] = (qu_idx + day_offset - 1) % 12

    # ---- 时系 ----
    out["台辅"] = (_IX("午") + hour_idx) % 12
    out["封诰"] = (_IX("寅") + hour_idx) % 12

    # ---- 天伤天使：天伤居仆役、天使居疾厄（通行派；中州派阴男阳女互换，本盘不用） ----
    out["天伤"] = (soul_idx - 7) % 12   # 仆役 = 命宫逆七位
    out["天使"] = (soul_idx - 5) % 12   # 疾厄 = 命宫逆五位

    assert set(out) == set(ADJECTIVE_NAMES), (
        f"杂曜数量不符：多出 {set(out) - set(ADJECTIVE_NAMES)}，"
        f"缺少 {set(ADJECTIVE_NAMES) - set(out)}"
    )
    return out


def changsheng12(*, ju: int, year_yang: bool, is_male: bool) -> dict[int, str]:
    """长生十二神 → {宫位地支索引: 神名}。阳男阴女顺行，阴男阳女逆行。"""
    start = _IX(_CHANGSHENG_START[ju])
    forward = (year_yang and is_male) or (not year_yang and not is_male)
    return {
        (start + step) % 12 if forward else (start - step) % 12: name
        for step, name in enumerate(CHANGSHENG_12)
    }


def boshi12(*, lu_idx: int, year_yang: bool, is_male: bool) -> dict[int, str]:
    """博士十二神 → {宫位地支索引: 神名}。从禄存起，阳男阴女顺行。"""
    forward = (year_yang and is_male) or (not year_yang and not is_male)
    return {
        (lu_idx + step) % 12 if forward else (lu_idx - step) % 12: name
        for step, name in enumerate(BOSHI_12)
    }


# 将星起点 = 年支三合局的「旺支」（子午卯酉四位）
_JIANGQIAN_START = {"寅": "午", "午": "午", "戌": "午",
                    "申": "子", "子": "子", "辰": "子",
                    "巳": "酉", "酉": "酉", "丑": "酉",
                    "亥": "卯", "卯": "卯", "未": "卯"}


def jiangqian12(year_zhi: str) -> dict[int, str]:
    """将前十二神 → {宫位地支索引: 神名}。年支三合局旺支起将星，顺行。

    这组神**只按年支定**（性别、时辰不影响），所以它描述的是"出生年带来的
    一套固定标签"，读的时候别和命宫四化混在一起谈。
    """
    start = _IX(_JIANGQIAN_START[year_zhi])
    return {(start + step) % 12: name for step, name in enumerate(JIANGQIAN_12)}


def suiqian12(year_zhi: str) -> dict[int, str]:
    """岁前十二神 → {宫位地支索引: 神名}。年支起岁建，顺行。

    名为"岁前"是因为它排在岁建之前（流年神煞的排头），但它按**生年支**安，
    在本命盘里是一组静态标签；真正的流年十二神要按流年支另算（本盘未做）。
    """
    start = _IX(year_zhi)
    return {(start + step) % 12: name for step, name in enumerate(SUIQIAN_12)}


# 流曜（流年盘用）：十颗由流年干支安，加一颗年解。
FLOW_STARS = ("流昌", "流曲", "流魁", "流钺", "流禄",
              "流羊", "流陀", "流马", "流鸾", "流喜", "年解")

# 流昌/流曲：按**流年天干**（不是时辰！），且「不用四墓宫」——四墓（辰戌丑未）
# 上不安昌曲，所以甲乙等干的落宫全在四生四正位。
# 口诀：流昌起巳位，甲乙顺流去；流曲起酉位，甲乙逆行踪；亦不用四墓，年日月相同。
_CHANGQU_BY_STEM = {
    "甲": ("巳", "酉"), "乙": ("午", "申"),
    "丙": ("申", "午"), "戊": ("申", "午"),
    "丁": ("酉", "巳"), "己": ("酉", "巳"),
    "庚": ("亥", "卯"), "辛": ("子", "寅"),
    "壬": ("寅", "子"), "癸": ("卯", "亥"),
}


def flow_stars(year_gan: str, year_zhi: str) -> dict[str, int]:
    """流曜 → {星名: 宫位地支索引}。**只看流年干支**，与生年、性别、时辰无关。

    每颗都复用本命那套安星表，只是把「生年干支」换成「流年干支」：
    流禄/流羊/流陀 = 禄存（流年干）及其前后一位，
    流魁/流钺 = 天魁天钺（流年干），流昌/流曲 = 昌曲（流年干，另一张表，见上），
    流马 = 天马（流年支三合），流鸾/流喜 = 红鸾天喜（流年支），年解（流年支）。

    口径与 iztro 2.6.5 `default` 一致，已用 60 甲子 × 11 颗 = 660 个落宫逐宫核对。
    """
    gj = _gi(year_gan)
    zj = _IX(year_zhi)
    lucun = _IX(K.LUCUN[year_gan])
    kui, yue = K.KUI_YUE[year_gan]
    chang, qu = _CHANGQU_BY_STEM[year_gan]
    hongluan = (_IX("卯") - zj) % 12
    return {
        "流昌": _IX(chang),
        "流曲": _IX(qu),
        "流魁": _IX(kui),
        "流钺": _IX(yue),
        "流禄": lucun,
        "流羊": (lucun + 1) % 12,
        "流陀": (lucun - 1) % 12,
        "流马": _IX(K.TIANMA[K.group_of(year_zhi)]),
        "流鸾": hongluan,
        "流喜": (hongluan + 6) % 12,
        "年解": _IX(_NIANJIE[zj]),
    }