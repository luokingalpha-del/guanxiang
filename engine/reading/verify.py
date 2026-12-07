"""事实一致性校验器（需求 §8.3）。

作用：在报告返回给用户**之前**，用程序确认报告里的盘面数据没有漂移。

三件事：
1. 锚点可解析：[八字.日主.强弱=身弱] 必须能在 chart_json 里找到对应字段且取值一致。
2. 实体不越界：报告里出现的每个干支/纳音/牌名，都必须在 chart_json 里出现过。
3. 命中率统计：锚点命中率 <100% 视为事实漂移，触发重写。
   **分母为 0 时不报百分比**：`hit_rate is None` 且 `no_samples is True`。
   0 条锚点既不是"全对"也不是"全错"，是"没量到"——见 `ratio_or_none`。

v1 已知范围限制（诚实声明，不做假承诺）：
- 只校验 60 甲子、纳音、牌名、锚点取值；**不**校验十神词频（模型可合法讨论大运十神，
  而 JSON 未展开该层，强制校验会产生大量误报）。留待 MVP-3 与紫薇金样本一起做。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

GANZHI_RE = re.compile(r"([甲乙丙丁戊己庚辛壬癸])([子丑寅卯辰巳午未申酉戌亥])")
ZHI_CHARS = frozenset("子丑寅卯辰巳午未申酉戌亥")

# 引用外壳：真实样本里模型给**每个**引用都套一层 `citation:`：
# `[citation:八字.日柱.干支=乙酉]`、`[citation:KB.zw.qisha.ming]`、`[citation:zd.baiyang.work]`。
# 以前只认裸锚点，于是带外壳的报告 `ANCHOR_RE.findall()` 是 **0 条**：
# anchor_total=0 → hit_rate 假性 100% → 事实漂移检测对整份报告失效（docs/68 §2）。
# 外壳是**包装**不是证据：认它，但壳里的东西仍然要过下面这套别名表/实体校验才作数，
# `[citation:胡说八道]` 不是锚点、也不算知识库引用。
CITATION_WRAP = r"(?:citation:)?"
_ANCHOR_PREFIX = "八字|紫微|星盘|占星|星座|塔罗|合盘|卦"
# 允许值里带一层方括号（模型常写成 `=['水', '木']`），否则锚点会被截断成假锚点
ANCHOR_RE = re.compile(
    rf"\[{CITATION_WRAP}({_ANCHOR_PREFIX}|KB)\."
    r"([^\]\n]*(?:\[[^\]\n]*\][^\]\n]*)*)\]"
)
# 锚点前缀 → 盘面模块名。段级校验与"为什么这么说"面板共用一份，避免两处各写一套。
KIND_BY_PREFIX = {"八字": "bazi", "紫微": "ziwei", "星盘": "astro", "占星": "astro",
                  "星座": "zodiac", "塔罗": "tarot", "合盘": "synastry", "卦": "gua"}

# 知识库引用的**长形态**：`[citation:zd.baiyang.work]`。
#
# 写手侧只有一个形态（`prompt_builder` 教的就是这个）：`[citation:<knowledge[].id>]`，
# id 从 `knowledge[].id` 逐字复制——**不写 `KB.` 前缀**。真实样本里模型一直这么写
# （离线复算 `_tools/_scratch/p539_recompute.py`：`_tools/live_out*/` 43 份报告里
# 55 条知识库引用，27 条 `[citation:KB.<id>]` + 28 条 `[citation:<id>]`，改前一条都认不出），
# 而旧 `ANCHOR_RE` 只认 `[KB.<id>]`，于是"用了知识条目"在出站核验里一次都看不见。
#
# 形状门槛（宽一格就会自造红灯）：
# - id 必须是**点分的 ascii 段**，与 `[KB.<id>]` 走同一张 `knowledge_ids()` 闸门；
# - 必须带 `citation:` 外壳或 `KB.` 标记。裸方括号（`[1.2.3]`、`[example.com]`）
#   一律不认——报告正文里的方括号不是引用。
KB_ID_PATTERN = r"[A-Za-z0-9_\-]+(?:\.[A-Za-z0-9_\-]+)+"
KB_REF_RE = re.compile(rf"\[(?:KB\.|citation:(?:KB\.)?)({KB_ID_PATTERN})\]")


def iter_citations(text: str) -> list[tuple[int, str, str, str]]:
    """**统一引用入口**：一段正文里所有引用，按出现顺序给出 `(位置, 原文, 前缀, 主体)`。

    两个读者、一种证据分两栏：
    - 盘面锚点（`八字|紫微|星盘|占星|星座|塔罗|合盘|卦`）→ 前缀是体系名，主体是 `字段=值`；
    - 知识库引用（`[KB.<id>]` / `[citation:KB.<id>]` / `[citation:<id>]`）→ 前缀恒为 `"KB"`，
      主体是条目 id。

    **为什么要一个统一入口**：两种证据是两套制度（一个核盘面字段、一个核命中的条目），
    混进一个分母就等于"把两套证据制度塞进一个数"（本仓纪律，见
    `tests/test_knowledge_zodiac.py` 里"星座是第三个 board、不进那个分母"的注释）。
    这里只负责**认出来并分栏**，判定分别走 `check_anchors` 的 KB 分支与别名表分支。

    返回列表而不是生成器：调用方基本都要 `len()`（命中率分母），而正文长度有限。
    """
    text = text or ""
    rows: list[tuple[int, str, str, str]] = []
    spans: set[tuple[int, int]] = set()
    for m in ANCHOR_RE.finditer(text):
        rows.append((m.start(), m.group(0), m.group(1), m.group(2)))
        spans.add((m.start(), m.end()))
    # `[citation:KB.<id>]` 会被上面那趟先认走（同一段文字），这里只补裸 id 那些
    for m in KB_REF_RE.finditer(text):
        if (m.start(), m.end()) in spans:
            continue
        rows.append((m.start(), m.group(0), "KB", m.group(1)))
    rows.sort(key=lambda row: row[0])
    return rows


def anchor_view(kind: str, chart: dict) -> dict:
    """给锚点路径准备"根"：卦要包一层，别的板块不用。

    为什么只有卦特殊：`GUA_ALIASES` 的路径是 `["gua", "anchors", 名]`，而
    `GuaRecord.to_dict()` 的顶层是 `cast / texts / anchors / …`，**没有 `gua` 这个键**。
    所以拿 record 本体去 `check_anchors`，连正确锚点都会被判 `path_not_found`
    （实测：正确值报 path_not_found 并建议"你可能想用的是：本卦"）。
    八字/紫微/占星的盘顶层就是自己的字段，不需要包。

    这个函数存在的意义是：让"要不要包"只有一处判断。两处各判一次，
    迟早出现"卡片路径包了、段级路径没包"，而那种错只会表现为"锚点莫名其妙全错"。
    """
    return {kind: chart} if kind == "gua" else chart
# 盘面模块名 → 该体系可用的锚点前缀（提示词白名单按"本会话有哪几张盘"过滤用）。
PREFIX_BY_KIND = {"bazi": "八字", "ziwei": "紫微", "astro": "占星",
                  "zodiac": "星座", "tarot": "塔罗", "synastry": "合盘", "gua": "卦"}

NAYIN_NAMES = (
    "海中金", "炉中火", "大林木", "路旁土", "剑锋金", "山头火", "涧下水", "城头土",
    "白蜡金", "杨柳木", "泉中水", "屋上土", "霹雳火", "松柏木", "长流水", "沙中金",
    "山下火", "平地木", "壁上土", "金箔金", "覆灯火", "天河水", "大驿土", "钗钏金",
    "桑柘木", "大溪水", "沙中土", "天上火", "石榴木", "大海水",
)

BAZI_ALIASES = {
    "日主.天干": ["pillars", "day", "gan"],
    "日主.五行": ["pillars", "day", "day_master_wuxing"],
    "日主.强弱": ["day_master_strength", "verdict"],
    "日主.评分": ["day_master_strength", "score"],
    # 扶抑的两条合计值真实模型天天引用（"帮扶 1.05、耗泄 -5.15"），
    # 盘里本来就有，只是别名表漏了——漏了就等于判它编造。
    "日主.支持合计": ["day_master_strength", "support_total"],
    "日主.耗泄合计": ["day_master_strength", "drain_total"],
    "年柱.干支": ["pillars", "year", "ganzhi"],
    "月柱.干支": ["pillars", "month", "ganzhi"],
    "日柱.干支": ["pillars", "day", "ganzhi"],
    # 「日支」是「日柱地支」的口语写法：模型与读者都这么叫（实测出现过
    # `[八字.日支.藏干=辛]` 被判 path_not_found）。这里认作同一条路径。
    "日支": ["pillars", "day", "zhi"],
    "日支.藏干": ["pillars", "day", "hide_gan"],
    "日支.地支": ["pillars", "day", "zhi"],
    "月支": ["pillars", "month", "zhi"],
    "月支.藏干": ["pillars", "month", "hide_gan"],
    "时柱.干支": ["pillars", "time", "ganzhi"],
    "月令.地支": ["pillars", "month", "zhi"],
    "月令.藏干": ["pillars", "month", "hide_gan"],
    "格局.选定": ["pattern", "selected"],
    "格局.分歧": ["pattern", "disputed"],
    "格局.disputed": ["pattern", "disputed"],
    "喜用.喜": ["yongshen", "favorable"],
    "喜用.忌": ["yongshen", "unfavorable"],
    "喜用.分歧": ["yongshen", "disputed"],
    "喜用.disputed": ["yongshen", "disputed"],
    "五行.权重": ["wuxing_balance", "weighted"],
    # 逐元素的别名。整块 `五行.权重` 是 dict，不能当锚点值（无法核对），
    # 但提示词曾让人这么写——模型照着写就被判编造。逐元素才是可核对的。
    "五行.金": ["wuxing_balance", "weighted", "金"],
    "五行.木": ["wuxing_balance", "weighted", "木"],
    "五行.水": ["wuxing_balance", "weighted", "水"],
    "五行.火": ["wuxing_balance", "weighted", "火"],
    "五行.土": ["wuxing_balance", "weighted", "土"],
    "大运.方向": ["dayun", "direction"],
    "大运.起运": ["dayun", "start_solar"],
    "大运.当前": ["dayun", "current", "ganzhi"],
    # 模型会自然写成语义完整的 `大运.当前.干支`；同一个字段收两个写法，
    # 免得它"写对了数据、写错了键"被判 path_not_found。
    "大运.当前.干支": ["dayun", "current", "ganzhi"],
    "大运.当前.年龄": ["dayun", "current", "start_age"],
    "流年.干支": ["liunian", "ganzhi"],
    "流年.关系": ["liunian", "relation_types"],
    "流年.关系.类型": ["liunian", "relation_types"],
    "胎元": ["extra", "taiyuan"],
    "命宫": ["extra", "minggong"],
    "身宫": ["extra", "shengong"],
}

# 神煞严格名单：这些名字几乎只出现在命理语境里，写出"算出但未命中"的就是编造。
# 故意不含 `桃花`——它在日常中文里是"感情运"的口语说法，拦它会造成大量误报；
# 也不含 `空亡`——旬空由 pillars[*].xunkong 提供，不走神煞表。
SHENSHA_STRICT = (
    "天乙贵人", "天德贵人", "月德贵人", "文昌贵人", "太极贵人", "禄神", "羊刃",
    "魁罡", "金舆", "天医", "劫煞", "灾煞", "亡神", "孤辰", "寡宿", "将星",
    "华盖", "驿马",
)

# 卦：全部指向 record 的 `anchors` 扁平块。
# 为什么不直接指 cast 里的嵌套字段：变了卦在静卦时是 None，模型写
# `[卦.变卦=无]` 会因路径取不到而被判编造；扁平块把它写成"无变卦"，
# 既能核对，也逼模型把话说全。
GUA_ALIASES = {name: ["gua", "anchors", name] for name in (
    "体系", "起卦方式", "起卦时间", "起卦地点", "真太阳时", "农历", "时支",
    "本卦", "动爻", "互卦", "变卦", "体", "用", "体用", "倾向")}

TAROT_ALIASES = {
    "SEED": ["draw", "seed"],
    "TIME_FACTOR": ["draw", "time_factor"],
    "牌阵": ["draw", "spread_name"],
    "问题": ["draw", "question"],
    "大阿卡纳.比例": ["analysis", "major_ratio"],
    "大阿卡纳.判定": ["analysis", "major_verdict", "text"],
    "逆位.比例": ["analysis", "reversed_ratio"],
    "元素.分布": ["analysis", "element_count"],
    "花色.分布": ["analysis", "suit_count"],
    "缺席花色": ["analysis", "absent_suits"],
}

ZIWEI_ALIASES = {
    "命宫.地支": ["core", "soul_branch"],
    "身宫.地支": ["core", "body_branch"],
    "五行局": ["core", "five_elements"],
    "命主": ["core", "soul_star"],
    "身主": ["core", "body_star"],
    "紫微.落宫": ["core", "ziwei_branch"],
    "天府.落宫": ["core", "tianfu_branch"],
    "四化.禄": ["sihua", "禄"],
    "四化.权": ["sihua", "权"],
    "四化.科": ["sihua", "科"],
    "四化.忌": ["sihua", "忌"],
    "大限.方向": ["dayun", "direction"],
    "大限.起运": ["dayun", "start_age"],
    # 流年盘（chart 附带 liunian 时可用）
    "流年.干支": ["liunian", "target", "year_ganzhi"],
    "流年.命宫.地支": ["liunian", "tai_sui", "branch"],
    "流年.命宫.本命宫位": ["liunian", "tai_sui", "natal_palace_name"],
    "流年.命宫.主星": ["liunian", "tai_sui", "major_stars"],
    "流年.虚岁": ["liunian", "age", "nominal"],
    "流年.大限.宫位": ["liunian", "age", "daxian", "palace_name"],
    "流年.大限.区间": ["liunian", "age", "daxian", "range"],
    "流年.斗君.地支": ["liunian", "doujun", "branch"],
    "流年.四化.禄": ["liunian", "sihua", "禄", "star"],
    "流年.四化.权": ["liunian", "sihua", "权", "star"],
    "流年.四化.科": ["liunian", "sihua", "科", "star"],
    "流年.四化.忌": ["liunian", "sihua", "忌", "star"],
    "流年.四化.禄宫": ["liunian", "sihua", "禄", "palace_name"],
    "流年.四化.权宫": ["liunian", "sihua", "权", "palace_name"],
    "流年.四化.科宫": ["liunian", "sihua", "科", "palace_name"],
    "流年.四化.忌宫": ["liunian", "sihua", "忌", "palace_name"],
}

# 流曜：11 颗，两颗锚点各一种（地支 / 所在本命宫名）。
# 星名在此重列一遍而不是从 extras 导入——verify 不该反向依赖排盘模块；
# 两份名字是否一致由 tests/test_ziwei_flow.py 钉住（漂移会直接红）。
FLOW_STAR_NAMES = ("流昌", "流曲", "流魁", "流钺", "流禄",
                   "流羊", "流陀", "流马", "流鸾", "流喜", "年解")
for _star in FLOW_STAR_NAMES:
    ZIWEI_ALIASES[f"流年.{_star}.地支"] = ["liunian", "flow_stars", _star, "branch"]
    ZIWEI_ALIASES[f"流年.{_star}.所在宫"] = ["liunian", "flow_stars", _star, "natal_palace_name"]

# 十二宫里可锚定的字段
ZIWEI_PALACE_FIELDS = {
    "主星": "major_stars",
    "辅星": "minor_stars",
    "宫干": "heavenly_stem",
    "地支": "branch",
    "大限": "decadal",
    # 38 杂曜（engine/ziwei/extras.py）与每宫一颗的长生/博士/将前/岁前十二神
    "杂曜": "adjective_stars",
    "长生": "changsheng",
    "博士": "boshi",
    "将前": "jiangqian",
    "岁前": "suiqian",
    # 三方四正（engine/ziwei/engine.py:_attach_surrounded 算出来的，不是模型推的）
    "三方": "surrounded",
    "四正": "surrounded",
    "对宫": "surrounded",
}

# 紫微杂曜：v2 起全部复现（38 颗，见 engine/ziwei/extras.py），报告里可以用，
# 位置由锚点 `[紫微.宫.<宫名>.杂曜=<星名>]` 逐格核对。
#
# v3 起将前/岁前十二神也复现了，所以这份"出现即编造"的名单只剩中州派独有的两颗：
# 截空、劫杀。**注意别按字面把 龙德/大耗/将星/攀鞍/岁驿/息神/指背 加回来**——
# 那几颗现在是真实字段（龙德与大耗属岁前十二神，其余属将前十二神）。
ZA_YAO_NOT_IN_SCOPE = ("截空", "劫杀")

ASTRO_ALIASES = {
    "上升.星座": ["angles", "上升", "sign"],
    "上升.度数": ["angles", "上升", "deg_in_sign"],
    "天顶.星座": ["angles", "天顶", "sign"],
    "天顶.度数": ["angles", "天顶", "deg_in_sign"],
    "平衡.元素.火": ["balance", "elements", "火"],
    "平衡.元素.土": ["balance", "elements", "土"],
    "平衡.元素.风": ["balance", "elements", "风"],
    "平衡.元素.水": ["balance", "elements", "水"],
    "平衡.形态.本位": ["balance", "modalities", "本位"],
    "平衡.形态.固定": ["balance", "modalities", "固定"],
    "平衡.形态.变动": ["balance", "modalities", "变动"],
}

# 太阳星座模式（`zodiac`）的锚点表。
#
# 为什么必须单独有一张：这个模式的"盘"只有一条事实表（`engine/zodiac/knowledge.py`
# 的 facts：sign/range/element/modality/ruler/season/traits/blindspot），
# 没有上升点、没有行星、没有宫位。在此之前它**没有任何合法锚点前缀**，
# 而提示词给的是占星白名单，于是模型只能写 `[占星.上升.星座=处女]`——
# 值是对的（处女），路径在本会话里不存在，闸门按"该体系盘不在场"直接跳过，
# 报告里那一条永远显示"无法核对"。这不是模型的错，是白名单少了这一套（docs/34）。
ZODIAC_ALIASES = {
    "太阳.星座": ["sign"],
    "星座": ["sign"],
    "太阳.元素": ["element"],
    "元素": ["element"],
    "太阳.形态": ["modality"],
    "形态": ["modality"],
    "守护星": ["ruler"],
    "区间": ["range"],
    "节气": ["season"],
    "盲点": ["blindspot"],
    "特质": ["traits"],
}

# 合盘模式（`synastry`）的锚点表。
#
# 与其它六张表的关键差别：**它描述的是"两个人"，所以每条别名都要指明是谁**。
# 甲/乙是固定的锚点词汇，与界面上用户填的称呼无关（称呼可以是"他/她/小王"，
# 锚点里不能——否则同一份报告换个称呼，锚点就全废了）。
#
# 另一半差别：这里没有"人"的盘面，只有"两盘之间"的关系。
# 所以别名多是成对的值（甲/乙各一条）加一类关系项（日支关系、太阳相性、跨盘相位…）。
# 凡是要写"你们合不合适"就必然落到这些行上——写不出来就是不许说（docs/36 §3）。
SYNASTRY_ALIASES = {
    # —— 八字：两边的日主、日支、年支与五行
    "甲.日主": ["bazi", "day_master", "a", "day_gan"],
    "乙.日主": ["bazi", "day_master", "b", "day_gan"],
    "甲.日主五行": ["bazi", "day_master", "a", "day_wuxing"],
    "乙.日主五行": ["bazi", "day_master", "b", "day_wuxing"],
    "甲.日主强弱": ["bazi", "day_master", "a", "verdict"],
    "乙.日主强弱": ["bazi", "day_master", "b", "verdict"],
    "日主关系": ["bazi", "day_master", "relation", "label"],
    "甲.日支": ["bazi", "day_branch", "a"],
    "乙.日支": ["bazi", "day_branch", "b"],
    "甲.年支": ["bazi", "year_branch", "a"],
    "乙.年支": ["bazi", "year_branch", "b"],
    "甲.喜用": ["bazi", "yongshen", "a", "favorable"],
    "乙.喜用": ["bazi", "yongshen", "b", "favorable"],
    "甲.忌神": ["bazi", "yongshen", "a", "unfavorable"],
    "乙.忌神": ["bazi", "yongshen", "b", "unfavorable"],
    "共同喜用": ["bazi", "yongshen", "shared_favorable"],
    "甲所需乙所忌": ["bazi", "yongshen", "a_needs_what_b_avoids"],
    "乙所需甲所忌": ["bazi", "yongshen", "b_needs_what_a_avoids"],
    # —— 星盘：日/月的星座与元素相性、跨盘相位
    "甲.太阳": ["astro", "sun", "a", "sign"],
    "乙.太阳": ["astro", "sun", "b", "sign"],
    "甲.太阳元素": ["astro", "sun", "a", "element"],
    "乙.太阳元素": ["astro", "sun", "b", "element"],
    "太阳相性": ["astro", "sun", "element_relation", "code"],
    "甲.月亮": ["astro", "moon", "a", "sign"],
    "乙.月亮": ["astro", "moon", "b", "sign"],
    "甲.月亮元素": ["astro", "moon", "a", "element"],
    "乙.月亮元素": ["astro", "moon", "b", "element"],
    "月亮相性": ["astro", "moon", "element_relation", "code"],
    "跨盘相位总数": ["astro", "cross_aspects_total"],
    # —— 紫微：命宫与夫妻宫（互看要在动态别名里取）
    "甲.命宫": ["ziwei", "soul", "a", "branch"],
    "乙.命宫": ["ziwei", "soul", "b", "branch"],
    "甲.命宫主星": ["ziwei", "soul", "a", "major_stars"],
    "乙.命宫主星": ["ziwei", "soul", "b", "major_stars"],
    "甲.夫妻宫": ["ziwei", "spouse", "a", "branch"],
    "乙.夫妻宫": ["ziwei", "spouse", "b", "branch"],
    "甲.夫妻宫主星": ["ziwei", "spouse", "a", "major_stars"],
    "乙.夫妻宫主星": ["ziwei", "spouse", "b", "major_stars"],
    # 口径本身也是可核对的事实（哪套算了、哪套没算、版本号）。
    # 版本号键名全仓统一为 `engine_version`（P2）：这里是一条给模型的通用取值路径，
    # 若各体系各叫一套，模型每次引用都要先问"这是哪个体系"。
    "已算体系": ["systems_computed"],
    "口径版本": ["ruleset", "engine_version"],
}

ASTRO_PLANET_FIELDS = {
    "星座": "sign",
    "度数": "deg_in_sign",
    "宫位": "house",
    "尊贵": "dignity",
    # v5：真实跑测里模型写「土星、天王星、海王星、冥王星四颗逆行[占星.行星.土星.逆行=true]」，
    # 盘里**本来就有** retrograde（engine/astro/engine.py 由 swe 的 speed<0 算出），
    # 但白名单没有这个字段，于是正确答案被判成 path_not_found，整份报告降级。
    # 数据有、白名单没有 —— 这类误报只能靠真实跑测发现（docs/27）。
    "逆行": "retrograde",
}

ASTRO_HOUSE_FIELDS = {
    "宫头星座": "sign",
    "宫头度数": "deg_in_sign",
    "宫主星": "ruler",
    "行星": "planets",
}

# 占星 v1 未复现对象：出现即视为编造
ASTRO_UNSUPPORTED = (
    "凯龙", "谷神星", "智神星", "灶神星", "婚神星",
    "福点", "精神点", "宿命点",
)

# 次要相位：本盘只算 0/60/90/120/180
ASTRO_MINOR_ASPECTS = (
    "半六合", "半四分", "补十二分", "十二分相", "五分相", "七分相", "九分相",
)

# 三王星不判尊贵。注意「落在」「落土象星座」不是尊贵判定——尊贵字后面必须断句。
# 「独落」也不是：真实模型写「第 2 宫：冥王星独落[占星.行星.冥王星.宫位=2]」，
# 意思是"这一宫只有它"，`落` 后面紧跟锚点方括号，字面规则会把它读成"落陷"，
# 于是整份占星报告降级重写（docs/27 实测 1/6）。独/各/分/同 都不是尊贵判定。
OUTER_DIGNITY_RE = re.compile(
    # 复合词优先：`落陷`/`庙旺` 后面跟"于…""在…"是正常说法，不该因为后接汉字就放过
    r"(?:天王星|海王星|冥王星)[^\n。；，]{0,4}?(?<![独各分同])(?:落陷|庙旺)"
    r"|"
    # 单字：后面不许紧接汉字，否则「落在第 9 宫」「旺盛」都会被误读成尊贵判定
    r"(?:天王星|海王星|冥王星)[^\n。；，]{0,4}?(?<![独各分同])(?:庙|旺|陷)(?![一-鿿])"
)

HOUSE_NUMBER_RE = re.compile(r"第\s*(\d{1,2})\s*宫")

# 出处定位：本盘从不提供卷次页码（未核校原文），所以这类精确定位只能是编的。
# 「卷」后面必须跟中文数字或阿拉伯数字，避免误伤「卷起来」「卷面」这类词。
BOOK_VOLUME_RE = re.compile(
    r"《[^》\n]{1,24}》\s*[卷篇]\s*[一二三四五六七八九十百零〇\d]"
    r"|[卷篇]\s*[一二三四五六七八九十百零〇\d]+\s*[·、]?\s*[^\n。；，]{0,6}(?:云|曰|载|所载)"
)
PAGE_RE = re.compile(r"第\s*\d{1,4}\s*页|p\.\s?\d{1,4}")

_POSITION_FIELD = {"牌": "card", "牌名": "card", "位": "orientation", "正逆": "orientation", "位置": "position"}

MISSING = object()


def ratio_or_none(ok_count: int, total: int) -> float | None:
    """**唯一口径**：分母为 0 就是"没有样本"，返回 `None`，**不返回 1.0**。

    为什么单独抽出来：这个倍数在本仓有四个读者（读取侧 `fact_check`、融合侧
    `build_fusion_report`、审计 `_audit`、会话 `checks["facts"]`），口径散在各处
    就会漂。旧写法 `1.0 if total == 0 else ok / total` 造成的是**统计污染**而不只是
    好看不好看：一份 0 锚点的报告与一份锚点全中的报告算出同一个 100%，于是
    `hit_rate < 1.0` 这个漂移判据对前者永远不触发，"事实层干净"这个结论就没有样本支撑
    （docs/68 §2；`tests/test_citation_form_unified.py` 记录的外壳漏检就是这样被藏住的）。

    `None` 与 `1.0` 的区别不是程度而是**语义**：前者是"没量"，后者是"量了且全对"。
    下游要显示时请走 `no_samples`（显示"无样本"/"—"），不要再把 `None` 当 1.0 用。
    """
    return None if total == 0 else ok_count / total


@dataclass
class FactResult:
    ok: bool
    # —— 第一本账：盘面锚点（能指回 chart_json 的字段）
    anchor_total: int = 0
    anchor_ok: int = 0
    # 0 条锚点 → `None`（见 `ratio_or_none`）。类型因此是"可空"，凡是拿它比大小的
    # 地方都要先判 None——这是刻意的：让"没样本"在下游无法被误当成 100%。
    hit_rate: float | None = None
    anchor_errors: list[dict] = field(default_factory=list)
    # —— 第二本账：知识库引用（指向本盘命中的 `knowledge[].id`）
    #
    # 为什么必须分成两栏而不是一个分母：盘面锚点核的是"这个值在盘里"，知识库引用核的是
    # "这条读法在本盘命中的条目里"——**两套证据制度**。混进一个分母，等于让引用种读法
    # 去抬高/拉低字段核对的命中率（本仓纪律：星座那个 board 不进紫微/八字的分母，
    # 见 `tests/test_knowledge_zodiac.py`）。以前 KB 引用连认都没认出来，这一栏恒为 0。
    kb_total: int = 0
    kb_ok: int = 0
    kb_errors: list[dict] = field(default_factory=list)
    unknown_entities: list[dict] = field(default_factory=list)
    # 术语没翻成白话。**只记录、不改 ok、不触发重写**：
    # 把风格问题塞进事实校验会让重写循环退不出来，而它本身值得被审计。
    jargon: list[dict] = field(default_factory=list)

    @property
    def no_samples(self) -> bool:
        """**样本不足**的显式标记：一条盘面锚点都没有，`hit_rate` 因此是 `None`。

        为什么要有这个布尔而不是"下游自己看 `hit_rate is None`"：`None` 在 Python 里
        太容易被 `or 1.0` / `x or 0` 顺手吃掉，一个显式的正向标记让"无样本"这条
        支路在审计、报告页、统计脚本里都必须被**显式**处理，而不是静默退化成 0% 或 100%。
        与 `hit_rate is None` **等价且总是相等**（都由 `anchor_total == 0` 决定），
        这样两者不可能互相漂移。
        """
        return self.anchor_total == 0

    @property
    def kb_hit_rate(self) -> float | None:
        # 同一口径的第二本账：一条知识条目都没引时"引用命中率 100%"是同一句谎。
        # 无引用 → None（+ `kb_total == 0`），不返回 1.0。
        return ratio_or_none(self.kb_ok, self.kb_total)

    @property
    def requires_rewrite(self) -> bool:
        # 无样本不算漂移（0 条锚点由抽检与 Prompt 约束治理，见
        # `tests/test_verify.py::test_no_anchor_means_no_anchor_error`），
        # 所以 `hit_rate is None` 时这一项为假——`ok` 语义没有因此改变。
        if not self.ok:
            return True
        return self.hit_rate is not None and self.hit_rate < 1.0

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "anchor_total": self.anchor_total,
            "anchor_ok": self.anchor_ok,
            # 无样本 → null：宁可让下游拿到"没有数"，也不给它一个假的 100%。
            "hit_rate": None if self.hit_rate is None else round(self.hit_rate, 4),
            "no_samples": self.no_samples,
            "anchor_errors": self.anchor_errors,
            "kb_total": self.kb_total,
            "kb_ok": self.kb_ok,
            "kb_hit_rate": None if self.kb_hit_rate is None else round(self.kb_hit_rate, 4),
            "kb_errors": self.kb_errors,
            "unknown_entities": self.unknown_entities,
            "jargon": self.jargon,
            "requires_rewrite": self.requires_rewrite,
        }


# ---------------------------------------------------------------- 取值与比对

def resolve_path(obj, path: list[str]):
    """按路径取值；**取不到时返回 `MISSING` 哨兵**——不是 `None`，也不是 `[]`。

    `MISSING` 是本模块的 `object()` 常量，因此它在布尔语境里**恒为真**：
    `resolve_path(...) or []`、`if not value:`、`value == None` 这三种写法对它
    **全部失效**，哨兵会一路传下去，最终以 `TypeError` 的形式炸在某个迭代/拼接处——
    报的是"代码 bug"，而不是"这条锚点解析不到"（P5-42：塔罗 `位置.<名>.牌` 配非塔罗盘
    就是这样崩的）。判断一律用 `is`：

        value = resolve_path(chart, path)
        if value is MISSING:
            return None, MISSING        # 走 check_anchors 的 path_not_found 通道

    "解析不到"是一条**判据结果**，不是异常；能解析但值为 `None` / `""` / `[]` /
    `False` 的情况照原样返回，由 `_value_matches` 区分"空值"与"不存在"。
    """
    cur = obj
    for seg in path:
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return MISSING
    return cur


def _rotation_variants(chars: str) -> list[str]:
    """天干关系的等价写法：`甲己` 与 `己甲` 是同一件事，两种都收。

    地支关系不走这里——它们用单字列表，由集合比较天然解决顺序问题
    （见 `_bazi_relation` 的说明）。收等价写法不会放进任何盘上没有的东西，
    而**误报的代价是整份报告**，所以宁可宽一点。
    """
    if len(chars) <= 2:
        return [chars, chars[::-1]] if len(chars) == 2 else [chars]
    out = []
    for seq in (chars, chars[::-1]):
        for i in range(len(seq)):
            out.append(seq[i:] + seq[:i])
    seen: list[str] = []
    for item in out:
        if item not in seen:
            seen.append(item)
    return seen


def _bazi_relation(key: str, chart: dict):
    """把 `关系.<类型>` 解析成可核对的值。

    值的形状是踩出来的：`_split_expected` 会把"整串地支"拆成单字
    （`午未` → {午, 未}，本来是为紫微三合设的），所以地支关系的值**必须是单字列表**，
    否则 `[八字.关系.六合=午未]` 这种完全正确的写法会被判 value_mismatch。
    天干关系不受这条影响（甲/己 不是地支字），按两字原样给，并给出两种顺序。

    代价：同一类关系出现两对时，四支会并进一个集合，模型写"跨对"的组合（如子卯）
    也可能通过。这是**故意选的那一边**——误报要退整份报告，漏报只丢一句话。
    """
    rel = chart.get("relations") or {}
    gan = rel.get("gan") or {}
    zhi = rel.get("zhi") or {}

    def pair_variants(items) -> list[str]:
        out: list[str] = []
        for item in items or []:
            for variant in _rotation_variants(str(item.get("pair") or "")):
                if variant and variant not in out:
                    out.append(variant)
        return out

    def branch_chars(items, want_hua: str | None = None,
                     want_type: str | None = None) -> list[str]:
        out: list[str] = []
        for item in items or []:
            if want_hua and item.get("hua") != want_hua:
                continue
            if want_type and item.get("type") != want_type:
                continue
            for char in str(item.get("group") or item.get("pair") or ""):
                if char not in out:
                    out.append(char)
        return out

    name, _, tail = key.partition(".")
    if name in ("五合", "天干五合"):
        return ["relations", "gan", "he"], pair_variants(gan.get("he"))
    if name in ("相冲", "天干相冲"):
        return ["relations", "gan", "chong"], pair_variants(gan.get("chong"))
    if name == "六合":
        return ["relations", "zhi", "liuhe"], branch_chars(zhi.get("liuhe"))
    if name == "六冲":
        return ["relations", "zhi", "chong"], branch_chars(zhi.get("chong"))
    if name == "六害":
        return ["relations", "zhi", "hai"], branch_chars(zhi.get("hai"))
    if name == "三合":
        return ["relations", "zhi", "sanhe"], branch_chars(zhi.get("sanhe"), want_hua=tail or None)
    if name == "三会":
        return ["relations", "zhi", "sanhui"], branch_chars(zhi.get("sanhui"), want_hua=tail or None)
    # 半合/拱合：盘里真有这两类（relations.zhi.banhe / gonghe），
    # 不放开锚点，模型照实写一句「申子半合」就会被判 path_not_found，
    # 整份报告的锚点核对会跟着烂掉——这属于自己造的红灯。
    if name in ("半合",):
        return ["relations", "zhi", "banhe"], branch_chars(zhi.get("banhe"), want_hua=tail or None)
    if name in ("拱合",):
        return ["relations", "zhi", "gonghe"], branch_chars(zhi.get("gonghe"), want_hua=tail or None)
    if name in ("刑", "相刑"):
        if tail in ("无恩之刑", "恃势之刑", "无礼之刑", "自刑"):
            return ["relations", "zhi", "xing"], branch_chars(zhi.get("xing"), want_type=tail)
        return ["relations", "zhi", "xing"], branch_chars(zhi.get("xing"))
    return None, MISSING


def _synastry_alias(body: str, chart: dict):
    """合盘的动态别名：关系型字段没法用静态路径表达，只能现取。

    返回值语义与其它体系一致：`(路径, 值)`；值可以是列表（多值）、数字（计数）、
    空列表（"这支/这一项没有"——`=无` 与 `=空` 都收，见 `_value_matches`）。
    """
    if body in SYNASTRY_ALIASES:
        path = SYNASTRY_ALIASES[body]
        return path, resolve_path(chart, path)

    def relation_types(block: dict | None) -> list[str]:
        rows = (block or {}).get("relations") or []
        return [row.get("type", "") for row in rows if row.get("type")]

    if body in ("日支关系", "年支关系"):
        key = "day_branch" if body == "日支关系" else "year_branch"
        return ["bazi", key, "relations"], relation_types(chart.get("bazi", {}).get(key))

    if body.startswith("五行差."):
        element = body[len("五行差."):]
        path = ["bazi", "wuxing", "delta", element]
        return path, resolve_path(chart, path)

    if body.startswith("跨盘相位."):
        kind_name = body[len("跨盘相位."):]
        counts = ((chart.get("astro") or {}).get("aspect_counts") or {})
        # 某种相位一条都没有是**事实**（"没有四分相"），返回 0 而不是 MISSING：
        # 返回 MISSING 会把正确的话判成"字段不存在"。
        if kind_name in ("合相", "对分", "三分", "四分", "六分"):
            return ["astro", "aspect_counts", kind_name], counts.get(kind_name, 0)
        return None, MISSING

    # 夫妻宫 × 命宫互看：**关系与同主星必须分成两条**。
    # 真实跑测（docs/36 §5）里模型想挂"同主星天机、天梁"，白名单里只有一条
    # `夫妻命宫.甲`（值是两支关系），于是它拿关系锚点去挂主星值 ——
    # 值是错的（value_mismatch），但根因是白名单少了一条，不是模型编造。
    if body.startswith("夫妻命宫."):
        parts = body.split(".")
        if len(parts) not in (2, 3):
            return None, MISSING
        who = parts[1]
        field = parts[2] if len(parts) == 3 else "关系"
        pairs = (chart.get("ziwei") or {}).get("spouse_vs_soul") or []
        index = {"甲": 0, "乙": 1}.get(who)
        if index is None or index >= len(pairs):
            return None, MISSING
        pair = pairs[index]
        base = ["ziwei", "spouse_vs_soul", str(index)]
        if field == "关系":
            rows = pair.get("branch_relations") or []
            return (base + ["branch_relations"],
                    [row.get("type", "") for row in rows if row.get("type")])
        if field == "同主星":
            return base + ["shared_major_stars"], list(pair.get("shared_major_stars") or [])
        return None, MISSING

    if body.startswith("四化."):
        star = body[len("四化."):]
        for item in (chart.get("ziwei") or {}).get("mutagens") or []:
            if item.get("star") == star:
                return ["ziwei", "mutagens"], item.get("mutagen")
        # 那颗星在对方盘里没有四化 → 空值（"没有化禄"是允许说的）
        return ["ziwei", "mutagens"], ""

    if body == "未算体系":
        names = [PREFIX_BY_KIND.get(item.get("system"), item.get("system") or "")
                 for item in chart.get("unavailable") or []]
        return ["unavailable"], [name for name in names if name]

    return None, MISSING


def _resolve_alias(body: str, chart: dict, kind: str):
    """把中文别名解析成 (path, value)。"""
    if kind == "合盘":
        return _synastry_alias(body, chart)
    if kind == "八字":
        table = BAZI_ALIASES
    elif kind == "塔罗":
        table = TAROT_ALIASES
    elif kind == "紫微":
        table = ZIWEI_ALIASES
    elif kind == "卦":
        table = GUA_ALIASES
    elif kind == "星座":
        table = ZODIAC_ALIASES
    elif kind in ("占星", "星盘"):
        kind = "占星"
        table = ASTRO_ALIASES
    else:
        return None, MISSING

    if body in table:
        return table[body], resolve_path(chart, table[body])

    # 动态别名：神煞.<星名> —— 该神煞落在哪几柱（`年支午`、`日柱庚辰` 之类）
    # 用列表而不是拼串：一颗星可能同时被年支与日支两条查法命中，
    # 拼串后模型少写一个就判不一致（误报的代价是整份报告）。
    if kind == "八字" and body.startswith("神煞."):
        raw = body[len("神煞."):]
        # 同物异名：咸池就是桃花，文昌就是文昌贵人。名字不同不该判编造。
        name = {"咸池": "桃花", "文昌": "文昌贵人"}.get(raw, raw)
        # `神煞.absent` = 本盘算过但没命中的神煞清单（引擎给的是 shensha.absent）
        if name == "absent":
            return ["shensha", "absent"], list((chart.get("shensha") or {}).get("absent") or [])
        for idx, item in enumerate((chart.get("shensha") or {}).get("list") or []):
            if item.get("name") == name:
                return ["shensha", "list", str(idx), "positions"], list(item.get("positions") or [])
        # 算过但没命中：这不是"字段不存在"，而是"本盘没有"。以前这里返回 MISSING，
        # 于是模型唯一合法的写法（也是提示词要求它写的缺口声明）反被判 path_not_found，
        # 只能重写或删句。返回空值后 `=无` / `=空` / `=absent` 都收（docs/28）。
        if name in ((chart.get("shensha") or {}).get("absent") or []):
            return ["shensha", "absent"], ""
        return ["shensha", "list"], MISSING

    # 动态别名：关系.<类型> —— 四柱间的关系。
    # 双支关系（六合/六冲/六害/五合/相冲）值取两种书写顺序，
    # 「子丑」「丑子」都算对；三支成局（三合/三会/相刑）取 JSON 里的固定顺序。
    if kind == "八字" and body.startswith("关系."):
        return _bazi_relation(body[len("关系."):], chart)

    # 动态别名：宫.<宫名>.<字段>
    if kind == "紫微" and body.startswith("宫."):
        parts = body.split(".")
        if len(parts) == 3 and parts[2] in ZIWEI_PALACE_FIELDS:
            name, field = parts[1], parts[2]
            for idx, palace in enumerate(chart.get("palaces", [])):
                if palace.get("name") != name:
                    continue
                key = ZIWEI_PALACE_FIELDS[field]
                path = ["palaces", str(idx), key]
                value = resolve_path(chart, path)
                if value is MISSING:
                    return path, MISSING
                if field in ("主星", "辅星", "杂曜"):
                    # 本命盘里星曜是 dict（带 brightness/mutagen），流年盘里是纯字符串；
                    # 只看 dict 会在流年盘上崩（`'str' object has no attribute 'get'`，
                    # 真样本里整条追问直接 500）。两种形状都要认。
                    value = [s.get("name") if isinstance(s, dict) else s
                             for s in (value or [])]
                elif field == "大限":
                    value = (value or {}).get("range") if isinstance(value, dict) else value
                elif field == "三方":
                    # 返列表而非拼串：三合顺序写成 `寅午戌` 或 `戌寅午` 都对，
                    # 拼串比对会把其中一种判成错（误报的代价是整份报告）
                    value = list((value or {}).get("trine_branches", "")) if isinstance(value, dict) else value
                elif field == "四正":
                    value = list((value or {}).get("four_branches", "")) if isinstance(value, dict) else value
                elif field == "对宫":
                    # 带宫名也带地支：「迁移（辰）」——两种写法都算对，
                    # 免得模型写地支就被误判成编造（误报的代价是整份报告）
                    if isinstance(value, dict):
                        name = value.get("opposite_name", "")
                        branch = value.get("opposite_branch", "")
                        value = f"{name}（{branch}）" if name else branch
                return path, value

        # 动态别名：宫.<宫名>.亮度.<星名> —— 该星在该宫的亮度
        if len(parts) == 4 and parts[2] == "亮度":
            palace_name, star_name = parts[1], parts[3]
            for idx, palace in enumerate(chart.get("palaces", [])):
                if palace.get("name") != palace_name:
                    continue
                stars = (palace.get("major_stars") or []) + (palace.get("minor_stars") or [])
                for star in stars:
                    if star.get("name") != star_name:
                        continue
                    path = ["palaces", str(idx), "brightness", star_name]
                    # 没有值就返回「不评」而不是编一个档位：
                    # 模型写 `=不评` 是对的，写 `=庙` 会被判不一致
                    return path, (star.get("brightness") or "不评")
                return ["palaces", str(idx)], MISSING
        return None, MISSING

    # 动态别名：行星.<星名>.<字段>
    if kind == "占星" and body.startswith("行星."):
        parts = body.split(".")
        if len(parts) == 3 and parts[2] in ASTRO_PLANET_FIELDS:
            field = ASTRO_PLANET_FIELDS[parts[2]]
            for coll in ("planets", "nodes"):
                for idx, item in enumerate(chart.get(coll) or []):
                    if item.get("name") == parts[1]:
                        path = [coll, str(idx), field]
                        return path, resolve_path(chart, path)
        return None, MISSING

    # 动态别名：宫.<序号>.<字段>
    if kind == "占星" and body.startswith("宫."):
        parts = body.split(".")
        if len(parts) == 3 and parts[1].isdigit():
            idx = int(parts[1]) - 1
            houses = chart.get("houses") or []
            if 0 <= idx < len(houses) and parts[2] in ASTRO_HOUSE_FIELDS:
                path = ["houses", str(idx), ASTRO_HOUSE_FIELDS[parts[2]]]
                return path, resolve_path(chart, path)
        return None, MISSING

    # 动态别名：<柱>.纳音 / <柱>.十神 / <柱>.藏干（模型会按柱逐个引用，是正确写法）
    if kind == "八字" and body.count(".") == 1:
        head, sub = body.split(".", 1)
        pillar_key = {"年柱": "year", "月柱": "month", "日柱": "day", "时柱": "time"}.get(head)
        sub_map = {"纳音": "nayin", "地支": "zhi", "天干": "gan",
                   "天干十神": "shishen_gan", "地支十神": "shishen_zhi",
                   "藏干": "hide_gan", "空亡": "xunkong", "地势": "dishi"}
        if pillar_key and sub in sub_map:
            path = ["pillars", pillar_key, sub_map[sub]]
            return path, resolve_path(chart, path)

    # 动态别名：大运.list.<序号>.<字段>（模型按序号引用某一步大运）
    # 序号按**人话**数：`list.1` = 第 1 步大运，而 JSON 的 `dayun.list` 数组是 0 基。
    # 这个错位曾让校验器把模型**正确**的引用判成编造（r1/r3/r4 三份八字报告因此降级）：
    # 报告写「起步运壬午[八字.大运.list.1.干支=壬午]」，校验器拿 list[1]（癸未）去比，
    # 于是"实际为癸未"。真实跑测抓到的，见 docs/27。
    if kind == "八字" and body.startswith("大运.list."):
        parts = body.split(".")
        if len(parts) == 4 and parts[2].isdigit():
            # `年龄` 指这一步**起运的虚岁**（JSON 里是 start_age；早期这里写成不存在的
            # age_range，于是模型照提示词写 `.年龄` 一定 path_not_found —— 又一个
            # "提示词承诺了别名、代码没实现"的坑，见 docs/28）。
            sub = {"干支": "ganzhi", "ganzhi": "ganzhi", "起始年": "start_year",
                   "start_year": "start_year", "结束年": "end_year",
                   "end_year": "end_year", "年龄": "start_age", "起始年龄": "start_age",
                   "结束年龄": "end_age"}.get(parts[3])
            if sub:
                step = int(parts[2])
                if step < 1:
                    return MISSING, MISSING
                path = ["dayun", "list", str(step - 1), sub]
                return path, resolve_path(chart, path)
        return MISSING, MISSING

    # 动态别名：五行.权重.<元素>（模型会按元素逐个锚定，这是正确写法）
    if kind == "八字" and body.startswith("五行.权重."):
        elem = body.split(".", 2)[2]
        weights = resolve_path(chart, BAZI_ALIASES["五行.权重"])
        if isinstance(weights, dict) and elem in weights:
            return f"五行.权重.{elem}", weights[elem]
        return MISSING, MISSING

    # 动态别名：元素.分布.<元素> / 花色.分布.<花色>（分布是 dict，不能整块锚）
    if kind == "塔罗":
        for head, key in (("元素.分布.", "element_count"), ("花色.分布.", "suit_count")):
            if body.startswith(head):
                item = body[len(head):]
                dist = resolve_path(chart, ["analysis", key])
                if isinstance(dist, dict) and item in dist:
                    return f"{head}{item}", dist[item]
                return MISSING, MISSING

    # 动态别名：位置.<位置名>.牌 / .位（提示词承诺的写法，塔罗每一张牌都要能锚）
    if kind == "塔罗" and body.startswith("位置."):
        parts = body.split(".")
        sub = {"牌": "card", "位": "orientation", "正逆位": "orientation",
               "意义": "meaning"}.get(parts[-1]) if len(parts) == 3 else None
        if sub:
            name = parts[1]
            cards = resolve_path(chart, ["draw", "cards"])
            # 这张盘里没有抽牌块（跨体系误用：塔罗锚点配八字/紫微盘，或盘本身不完整）。
            # 旧写法是 `resolve_path(...) or []`——`MISSING` 是 truthy 的 `object()`，
            # `or []` 是**空操作**，于是拿哨兵去 `enumerate()`：
            # `TypeError: 'object' object is not iterable`。判据崩成了"代码 bug"，
            # 而正确的说法是"这条锚点核对不到，因为盘里没有塔罗抽牌数据"（P5-42）。
            # 现在返回"试过的盘面路径 + MISSING"，由 `check_anchors` 走既有的
            # `path_not_found` 通道，并由 `_missing_block` 把那句话说出来。
            if not isinstance(cards, list):
                return ["draw", "cards"], MISSING
            for idx, item in enumerate(cards):
                if item.get("position") != name:
                    continue
                path = ["draw", "cards", str(idx), sub]
                return path, resolve_path(chart, path)
        # 没找到这个位置：区分"位置不存在"与"字段名写错"，都要能报出来
        return MISSING, MISSING

    # 动态别名：相位.<星A>.<星B> / .类型 / .容许度（模型引用相位必须有锚点可用）
    if kind == "占星" and body.startswith("相位."):
        parts = body.split(".")
        if len(parts) in (3, 4):
            pair = {parts[1], parts[2]}
            sub = {"类型": "type", "容许度": "orb", "相位": "type"}.get(
                parts[3]) if len(parts) == 4 else None
            for idx, asp in enumerate(chart.get("aspects") or []):
                if {asp.get("a"), asp.get("b")} != pair:
                    continue
                if sub is None:
                    return (["aspects", str(idx)],
                            f"{asp.get('type')} {asp.get('orb')}°")
                return ["aspects", str(idx), sub], asp.get(sub)
        return MISSING, MISSING

    # 动态别名：位置.<位置名>.牌 / .位
    if kind == "塔罗" and body.startswith("位置."):
        parts = body.split(".")
        if len(parts) == 3 and parts[2] in _POSITION_FIELD:
            field_name = _POSITION_FIELD[parts[2]]
            for idx, card in enumerate(chart.get("draw", {}).get("cards", [])):
                if card.get("position") == parts[1]:
                    path = ["draw", "cards", str(idx), field_name]
                    return path, resolve_path(chart, path)
        return None, MISSING

    # 兜底：允许直接写 JSON 路径（如 八字.pillars.day.ganzhi）
    #
    # 解析不到时**不返回那条字面路径**：它只是模型自己写下的键，解析不到只说明
    # "没有这个字段"，不说明"盘里缺了哪一块"。两者混为一谈会让错误说明把
    # "字段名写错"讲成"缺数据"——`_missing_block` 靠"有没有路径"来分这两句话。
    path = body.split(".")
    value = resolve_path(chart, path)
    return (path, value) if value is not MISSING else (None, MISSING)


def _split_expected(expected: str) -> set[str]:
    """把 `水,木`、`['水', '木']`、`水、木` 归一成集合。

    全角括号里的中文解释单独成词——模型常写 `枚举（中文解释）`，
    正文引用的通常是中文那一半。

    特例：**整串地支**拆成单字。三合写作 `寅午戌` 是常规写法，
    而盘里存的是 `戌寅午`（自本宫起）。不拆就会把正确写法判成错误——
    误报的代价是整份报告，漏报只是一句话。
    """
    text = expected.strip()
    inner = re.findall(r"[（(]([^）)]*)[）)]", text)
    text = re.sub(r"[（(][^）)]*[）)]", ",", text)
    for ch in "[]（）()'\"":
        text = text.replace(ch, "")
    parts = [*inner, *re.split(r"[,，、/；;]", text)]
    tokens: list[str] = []
    for part in parts:
        token = part.strip()
        if len(token) > 1 and all(ch in ZHI_CHARS for ch in token):
            tokens.extend(token)
        elif token:
            tokens.append(token)
    return set(tokens)


# 「没有东西」的合法表述：空列表就是空宫/无主星
EMPTY_TOKENS = {"空", "无", "空宫", "无主星", "没有", "—", "-", "none", "null", "[]",
                # 模型真用过 `=absent`（八字的 shensha.absent 是引擎自己的键名），
                # 写 absent 就是在说"本盘没有这一项"，收它（docs/28）。
                "absent", "无此项", "未命中"}


def _value_matches(actual, expected: str) -> bool:
    expected = expected.strip()
    if actual is MISSING:
        return False
    # 空值必须能"合法地写出空"：占星的 `尊贵` 在没有庙旺落陷时就是空字符串，
    # 模型要断言"太阳无尊贵标记"只能写 `[占星.行星.太阳.尊贵=无]`，
    # 而以前这里落到 `str("")` 分支，`无` 不在 `""` 里 → 判成值不符 →
    # 报告显示"写了锚点但值不对"，其实盘面就是空的（docs/28）。
    if actual is None or (isinstance(actual, str) and not actual.strip()):
        return expected.lower() in EMPTY_TOKENS or not expected
    if isinstance(actual, bool):
        return expected.lower() in (str(actual).lower(), "是" if actual else "否")
    if isinstance(actual, (int, float)):
        try:
            return abs(float(actual) - float(expected)) < 1e-6
        except ValueError:
            return expected in str(actual)
    if isinstance(actual, list):
        if not actual:
            return expected.lower() in EMPTY_TOKENS or not _split_expected(expected)
        items = {str(x) for x in actual}
        wanted = _split_expected(expected)
        return wanted <= items if wanted else (not actual)
    dumped = json.dumps(actual, ensure_ascii=False) if isinstance(actual, dict) else str(actual)
    return expected in dumped


# 动态别名族（用于"你写的字段不存在"时给出可用替代）
ALIAS_PATTERNS = {
    "astro": [
        "行星.<星名>.星座", "行星.<星名>.度数", "行星.<星名>.宫位", "行星.<星名>.尊贵",
        "宫.<1-12>.宫头星座", "宫.<1-12>.宫头度数", "宫.<1-12>.宫主星", "宫.<1-12>.行星",
        "上升.星座", "天顶.星座", "平衡.元素.火", "平衡.形态.本位",
    ],
    "ziwei": [
        "宫.<宫名>.主星", "宫.<宫名>.辅星", "宫.<宫名>.杂曜", "宫.<宫名>.宫干",
        "宫.<宫名>.地支", "宫.<宫名>.大限", "宫.<宫名>.长生", "宫.<宫名>.博士",
        "宫.<宫名>.三方", "宫.<宫名>.四正", "宫.<宫名>.对宫",
        "宫.<宫名>.亮度.<星名>",
        "流年.干支", "流年.命宫.地支", "流年.四化.禄",
    ],
    "tarot": ["位置.<位置名>.牌", "位置.<位置名>.位", "牌阵", "大阿卡纳.比例"],
    "八字": ["月柱.干支", "年柱.干支", "日柱.干支", "时柱.干支", "月令.地支",
             "大运.方向", "大运.起运", "喜用.喜", "喜用.忌"],
}

# 体系名 → ALIAS_PATTERNS 的键（西学用英文键）
_PATTERN_KEY = {"紫微": "ziwei", "占星": "astro", "星盘": "astro",
                "塔罗": "tarot", "八字": "八字"}


def _alias_universe(kind: str) -> list[str]:
    """某体系下所有可用别名（静态别名表 + 动态字段模式）。"""
    tables = {"八字": BAZI_ALIASES, "塔罗": TAROT_ALIASES,
              "紫微": ZIWEI_ALIASES, "占星": ASTRO_ALIASES,
              "星座": ZODIAC_ALIASES, "合盘": SYNASTRY_ALIASES,
          "卦": GUA_ALIASES}
    table = tables.get(kind, {})
    # ALIAS_PATTERNS 的键与体系名不一致（西学用英文键），必须归一：
    # 不归一时紫微/占星的"替代建议"只从静态表取，动态字段
    # （宫.<宫名>.主星 之类）永远建议不出来——写错字段名就修不回去。
    patterns = ALIAS_PATTERNS.get(_PATTERN_KEY.get(kind, kind), [])
    return list(table) + list(patterns)


def _suggest_alias(kind: str, key: str, chart: dict | None = None,
                   limit: int = 4) -> list[str]:
    """把"字段不存在"变成"你大概想用这个"——重写一次就能改对。

    `chart` 给了就按"这张盘里真的解析得出来"过滤：真实跑测里模型写
    `[占星.上升.星座=处女]`（星座模式下没有本命盘），建议里回它一句
    「你可能想用的是：上升.星座」——同一个死胡同再说一遍，模型只会原样重写，
    白烧一轮 token 之后还可能被判降级（docs/34）。
    """
    universe = _alias_universe(kind)
    if chart is not None:
        # 分两类：静态别名可以按图判定（路径解析得出来才算可选）；
        # 动态模式（`行星.<星名>.星座`）没有字面路径，静态上判断不了，
        # 一律保留——错杀它们等于把"写错宫名"的模型再也修不回来。
        static, dynamic = [], []
        for alias in universe:
            path = _alias_path(alias, kind)
            if not path:
                dynamic.append(alias)
            elif resolve_path(chart, path) is not MISSING:
                static.append(alias)
        # 静态别名解析不出来、又没有动态模式可选时，才退回原全集：
        # 否则等于在"这套体系根本不在盘里"的情况下，还建议模型去写它（docs/34）。
        universe = static + dynamic if (static or dynamic) else universe
    head = key.split(".")[0]
    hits = [a for a in universe if a.startswith(key + ".")]
    if not hits:
        hits = [a for a in universe if a.split(".")[0] == head]
    if not hits:
        hits = [a for a in universe if key in a or a in key]
    if hits:
        # 同一前缀下候选很多（宫.<宫名>.主星/辅星/…），按与末段的重合度排序：
        # 写 `宫.命宫.三方四正` 时应当先建议 `宫.<宫名>.三方` / `.四正`，而不是 `.主星`
        tail = set(key.rsplit(".", 1)[-1])
        hits = sorted(hits, key=lambda a: -len(tail & set(a)))
    # 静态表与动态模式会给出同一条（`上升.星座` 出现两次），去重后再截断
    seen: list[str] = []
    for hit in hits:
        if hit not in seen:
            seen.append(hit)
    return seen[:limit]


def _alias_path(alias: str, kind: str) -> list[str]:
    """别名 → 盘面路径（静态表直查；动态模式退回空路径，由调用方过滤掉）。"""
    tables = {"八字": BAZI_ALIASES, "塔罗": TAROT_ALIASES,
              "紫微": ZIWEI_ALIASES, "占星": ASTRO_ALIASES,
              "星座": ZODIAC_ALIASES, "合盘": SYNASTRY_ALIASES,
          "卦": GUA_ALIASES}
    return tables.get(kind, {}).get(alias) or []


def _missing_block(kind: str, path, chart: dict) -> str:
    """解析不到时，说清"盘里缺的是哪一块"——只说**能证明整块不在**的那种。

    为什么需要它：`_resolve_alias` 解析不到时返回 `(试过的盘面路径, MISSING)`
    （见各分支的 `return ["palaces", str(idx)], MISSING`）。`check_anchors` 原先把
    这条路径丢掉了，于是"塔罗锚点配了一张非塔罗盘"只能报成"字段不存在"——
    模型照着改写三遍也改不对，因为它该改的是**引用哪张盘**（P5-42）。

    为什么必须再核一遍这块数据：路径有时指向"这一条"，不是"这一整块"。
    `神煞.<星名>` 找不到时路径是 `["shensha", "list"]`，而那块在盘里好好的——
    缺的是里面那颗星。把这种情况说成"缺数据"是另一种误报，所以这里用
    `resolve_path` 复核：整块解析得到就闭嘴，把措辞留给调用方的"你可能想用的是"。

    `path` 为 `None`（兜底直译 JSON 路径的分支）时也闭嘴：那说明模型写的是字面键，
    解析不到就是字段名不对，不是盘里缺一块。
    """
    if not isinstance(path, list) or not path:
        return ""
    if resolve_path(chart, path) is not MISSING:
        return ""
    where = ".".join(str(seg) for seg in path)
    return f"这张盘的{kind}部分没有 {where} 这块数据"


# 锚点前缀 → "这套数据在盘里长什么样"。跨模式引用时用来说明缺的是什么。
_NAMESPACE_DATA = {
    "八字": "四柱干支（年月日时、十神、大运、流年）",
    "紫微": "十二宫与星曜（主星、辅星、四化、大限、流年）",
    "占星": "本命盘的上升/天顶、十颗行星、十二宫、相位",
    "星盘": "本命盘的上升/天顶、十颗行星、十二宫、相位",
    "星座": "太阳星座事实表（星座/区间/元素/形态/守护星/特质/盲点）",
    "塔罗": "抽牌结果（牌位、正逆、牌阵、seed）",
    "合盘": "两人盘交叉结果（日主关系、日支/年支关系、喜用重叠、跨盘相位、"
            "命宫与夫妻宫互看、差异表）",
}

# 缺了某个体系时，告诉模型该改写成什么。
_NAMESPACE_ALTERNATIVE = {
    "占星": "太阳星座请写 [星座.太阳.星座=处女]、[星座.元素=土]，"
            "并列明「这不是本命盘」",
    "星盘": "太阳星座请写 [星座.太阳.星座=处女]、[星座.元素=土]，"
            "并列明「这不是本命盘」",
}


def namespace_hint(prefix: str, charts: dict | None) -> str:
    """某个前缀在本会话里没有对应盘时，说清"缺的是什么、能改用哪个"。

    这段文字有两个去处：段级校验的 finding detail（喂给重写指令）与
    报告的「可核对清单」（给用户看）。两处共用一份，避免措辞漂移。
    """
    present = "、".join(PREFIX_BY_KIND.get(k, k) for k in (charts or {})) or "无"
    parts = [f"本会话没有「{prefix}」这套数据：{_NAMESPACE_DATA.get(prefix, '该体系')}不在盘里。"
             f"可用的体系：{present}。"]
    alternative = _NAMESPACE_ALTERNATIVE.get(prefix)
    if alternative:
        parts.append(alternative + "。")
    return "".join(parts)


def missing_namespaces(text: str, charts: dict | None) -> list[dict]:
    """锚点引用了本会话**没排**的体系：逐条列出（不是静默放过）。

    为什么必须报出来：段级校验以前遇到"该体系的盘不在上下文里"就 `continue`，
    于是 `[占星.上升.星座=处女]` 在太阳星座模式下既不算错也不算对——它一路
    通过闸门写进报告，用户点开「可核对」只看到"无法核对"。可追溯性就成了装饰：
    引用指向一个本会话根本不存在的数据源（docs/34）。
    """
    out: list[dict] = []
    for _pos, raw, prefix, _body in iter_citations(text):
        if prefix == "KB":
            continue
        kind = KIND_BY_PREFIX.get(prefix)
        if not kind or (charts or {}).get(kind) is not None:
            continue
        out.append({"anchor": raw, "prefix": prefix, "kind": kind,
                    "reason": "namespace_absent",
                    "detail": namespace_hint(prefix, charts)})
    return out


# ---------------------------------------------------------------- 主体

def knowledge_ids(chart: dict) -> dict[str, dict]:
    """本盘命中的知识库条目：id → 条目。报告只能引用这里面的 id。"""
    return {item.get("id"): item for item in chart.get("knowledge") or []
            if isinstance(item, dict) and item.get("id")}


def knowledge_ids_of_charts(charts: dict | None) -> dict[str, dict]:
    """把**多张盘**命中的知识条目并成一张表（id → 条目）。

    为什么需要它：`anchor_evidence` 的入参是 `{kind: chart}` 这种会话级映射，
    而旧代码在上面直接调 `knowledge_ids(charts)`——那等于拿"顶层没有 knowledge 键的
    字典"去查知识条目，结果恒为空，于是「可核对」面板把**每一条合法的 KB 引用**
    都标成核对失败。这与"知识条目在出站核验里不可见"是同一个病的另一面。
    """
    out: dict[str, dict] = {}
    for chart in (charts or {}).values():
        if isinstance(chart, dict):
            out.update(knowledge_ids(chart))
    return out


def check_anchors(text: str, chart: dict) -> list[dict]:
    """校验所有锚点；返回错误项列表（空 = 全部命中）。

    两种证据都在这里判，但**错因分得开**：盘面锚点用 `path_not_found` /
    `value_mismatch` 这类原因，知识库引用一律 `kb_not_matched`——调用方
    （`fact_check`）据此把它们记进两本账，而不是塞进同一个分母。
    """
    errors: list[dict] = []
    for _pos, raw, kind, body in iter_citations(text):
        if kind == "KB":
            # 知识库引用必须指向本盘真实命中的条目。
            # 这一条以前是空着的（注释写着"由 KBClient 校验"），等于没有闸门：
            # 模型写 `[KB.随便什么]` 也会被当成合法引用，锚点总数还会把它扣掉不算错。
            known = knowledge_ids(chart)
            if body.strip() not in known:
                errors.append({
                    "anchor": raw,
                    "reason": "kb_not_matched",
                    "detail": (f"知识库条目 {body.strip()!r} 未在本盘命中；"
                               "可用条目见 prompt_view 的 knowledge[].id"),
                })
            continue

        if "=" in body:
            key, expected = body.split("=", 1)
        else:
            key, expected = body, None
        key = key.strip()

        path, actual = _resolve_alias(key, chart, kind)
        if actual is MISSING:
            suggestions = _suggest_alias(kind, key, chart)
            hint = (f"你可能想用的是：{'、'.join(suggestions)}" if suggestions
                    else "白名单里没有这个字段，只能用 Prompt 表格里逐字列出的别名")
            # 能证明"整块数据不在"时先说这句：那时缺的不是字段名，是这张盘不具备
            # 该体系的数据（跨体系误用就是这一例）。证不出来就只报字段不存在。
            block = _missing_block(kind, path, chart)
            detail = (f"{block}，{key} 无从核对。{hint}" if block
                      else f"字段 {key} 不存在。{hint}")
            errors.append({
                "anchor": raw, "reason": "path_not_found",
                "detail": detail,
                "suggest": suggestions,
            })
            continue

        if expected is not None:
            exp = expected.strip()
            if len(exp) > 40 or "\n" in exp:
                errors.append({
                    "anchor": raw, "reason": "value_too_long",
                    "detail": f"{key} 的锚点值过长（{len(exp)} 字）。锚点值只能是短标量，"
                              f"判断性文字要写进正文而不是锚点里",
                })
                continue
            if isinstance(actual, dict):
                errors.append({
                    "anchor": raw, "reason": "value_shape_unsupported",
                    "detail": f"{key} 是结构化字段，不能整体当锚点值。"
                              f"请改为锚定单个子字段，或用逗号分隔引用其中一项",
                })
                continue
            if not _value_matches(actual, expected):
                errors.append({
                    "anchor": raw, "reason": "value_mismatch",
                    "detail": f"{key} 实际为 {actual!r}，报告声称 {exp!r}",
                })
    return errors


def anchor_evidence(text: str, charts: dict | None) -> list[dict]:
    """把一段解读里的锚点解析成**用户自己能核对**的证据行。

    这是"为什么是这样说的？"的数据源：每条锚点给出「盘面字段 → 实际值 → 与正文声称是否一致」。
    只做事后查看，不参与判定——判定在 `check_anchors`，这里不重复实现闸门逻辑，
    免得两处判据漂移。所以：
    - 该体系的盘不在上下文里 → `ok=None`（未核实），不是 False；
    - 字段名写错 → `ok=False` + `actual=None`，因为确实无法核对。
    """
    rows: list[dict] = []
    charts = charts or {}
    for _pos, raw, prefix, body in iter_citations(text):
        if prefix == "KB":
            kb = body.strip()
            # 多张盘的知识条目并成一张表再查：旧代码对 `{kind: chart}` 直接调
            # `knowledge_ids()`，那恒为空，于是面板把每条合法 KB 引用都标成失败。
            hit = knowledge_ids_of_charts(charts)
            known = kb in hit
            rows.append({"anchor": raw, "kind": "kb", "key": kb, "claimed": None,
                         "actual": hit.get(kb, {}).get("claim") if known else None,
                         "ok": known if charts else None, "reason": None})
            continue

        kind = KIND_BY_PREFIX.get(prefix)
        chart = charts.get(kind) if kind else None
        key, claimed = (body.split("=", 1) + [None])[:2] if "=" in body else (body, None)
        key = key.strip()
        row = {"anchor": raw, "kind": kind, "key": key,
               "claimed": claimed.strip() if isinstance(claimed, str) else None,
               "actual": None, "ok": None, "reason": None}
        if chart is None:
            row["reason"] = "chart_absent"
            # 说清缺的是哪套数据：只说"无法核对"等于把问题推给用户
            row["hint"] = namespace_hint(prefix, charts)
            rows.append(row)
            continue
        actual = _resolve_alias(key, chart, prefix)[1]
        if actual is MISSING:
            row["ok"] = False
            row["reason"] = "path_not_found"
            rows.append(row)
            continue
        if isinstance(actual, dict):
            row["ok"] = None                       # 结构化字段无法一眼核对
            row["reason"] = "value_shape_unsupported"
            rows.append(row)
            continue
        if isinstance(actual, list):
            # 列表值正文里写成「水,木」，闸门也允许这种写法（见 _value_matches），
            # 面板要跟闸门一致，不能因为它是 list 就判"未核实"。
            row["actual"] = ",".join(str(x) for x in actual)
            row["ok"] = (_value_matches(actual, row["claimed"])
                         if row["claimed"] is not None else True)
            if row["ok"] is False:
                row["reason"] = "value_mismatch"
            rows.append(row)
            continue
        row["actual"] = actual
        row["ok"] = (_value_matches(actual, row["claimed"])
                     if row["claimed"] is not None else True)
        if row["ok"] is False:
            row["reason"] = "value_mismatch"
        rows.append(row)
    return rows


def allowed_ganzhi(chart: dict) -> set[str]:
    out: set[str] = set()
    for key in ("year", "month", "day", "time"):
        gz = (chart.get("pillars", {}).get(key) or {}).get("ganzhi")
        if gz:
            out.add(gz)
    for d in chart.get("dayun", {}).get("list", []) or []:
        gz = d.get("ganzhi")
        if gz:
            out.add(gz)
    gz = (chart.get("liunian") or {}).get("ganzhi")
    if gz:
        out.add(gz)
    for k in ("taiyuan", "minggong", "shengong"):
        gz = (chart.get("extra") or {}).get(k)
        if gz:
            out.add(gz)
    return out


def allowed_nayin(chart: dict) -> set[str]:
    return {
        (chart.get("pillars", {}).get(k) or {}).get("nayin", "")
        for k in ("year", "month", "day", "time")
    } - {""}


def allowed_ganzhi_ziwei(chart: dict) -> set[str]:
    """紫微盘里合法的干支：年干支 + 十二宫干支 + 命宫干支 + 流年干支。"""
    out: set[str] = {(chart.get("calendar") or {}).get("year_ganzhi") or ""}
    for p in chart.get("palaces", []) or []:
        out.add(f"{p.get('heavenly_stem')}{p.get('branch')}")
    core = chart.get("core") or {}
    if core.get("soul_palace_ganzhi"):
        out.add(core["soul_palace_ganzhi"])
    # 流年干支是程序算出来的字段，模型引用它属于合法引用
    liunian = chart.get("liunian") or {}
    out.add((liunian.get("target") or {}).get("year_ganzhi") or "")
    out.add((liunian.get("tai_sui") or {}).get("year_ganzhi") or "")
    return {g for g in out if isinstance(g, str) and len(g) == 2}


def _star_alternation() -> str:
    from engine.ziwei.constants import MAJOR_STARS, MINOR_STARS
    names = sorted(set(MAJOR_STARS) | set(MINOR_STARS), key=len, reverse=True)
    return "|".join(names)


# 星曜亮度：2026-07-20 起本盘**部分**星曜有亮度（14 主星 + 文昌文曲火星铃星擎羊陀罗，
# 见 engine/ziwei/constants.py:BRIGHTNESS）。所以这里不再是"一律视为编造"，
# 而是"本盘没给这颗星亮度时视为编造"——见 check_entities 里的数据驱动判定。
BRIGHTNESS_RE = re.compile(
    rf"({_star_alternation()})[^\n。；，]{{0,3}}?(庙|旺|得地|利益|平陷|落陷|入庙|陷)"
)


def _brightness_by_star(chart: dict) -> dict[str, list[str]]:
    """本盘每颗星能查到的亮度值（可能全为空串）。"""
    out: dict[str, list[str]] = {}
    for palace in chart.get("palaces") or []:
        stars = (palace.get("major_stars") or []) + (palace.get("minor_stars") or [])
        for star in stars:
            if isinstance(star, dict) and star.get("name"):
                out.setdefault(star["name"], []).append(star.get("brightness") or "")
    return out


def _nearest_star(span: str, known: dict[str, list[str]]) -> str:
    """一段文本里最后出现的那颗已知星——亮度词归属给离它最近的那颗。

    `天马、火星陷` 的正则匹配覆盖了两颗星：天马（本盘不评亮度）+ 火星（陷）。
    按最后出现的那颗判，才不会把一句正确的话判成编造。
    """
    best, best_pos = "", -1
    for name in known:
        pos = span.rfind(name)
        if pos > best_pos:
            best, best_pos = name, pos
    return best


def _tarot_vocabulary() -> set[str]:
    try:
        from engine.tarot.vendor import tarot_draw as draw
        return set(draw.CARDS)
    except Exception:  # pragma: no cover
        return set()


def _negated_clause(text: str, idx: int) -> bool:
    """分句里有否定词吗（只用于"把某性质安到某对象上"的检查）。"""
    from engine.reading.lexicon import negated_clause

    return negated_clause(text, idx)


def _at_disclaimer(text: str, term: str) -> bool:
    """这个词的每一次出现，是否都落在"本盘没有这项"的说明里。

    紫微提示词自己列出「天刑、天姚、红鸾…」作为不许提的杂曜，模型于是写
    「本盘未复现杂曜（天刑、天姚…）」——它**在声明没有**，却被判成使用了它们。
    声明不该被当成主张；但只要有一处是当主张写的，就仍然要拦。
    """
    from engine.reading.lexicon import is_disclaimed

    idx = text.find(term)
    if idx < 0:
        return False
    while idx >= 0:
        if not is_disclaimed(text, idx):
            return False
        idx = text.find(term, idx + len(term))
    return True


def _is_calendar_idiom(text: str, idx: int) -> bool:
    """`六十甲子` / `60 甲子` 是描述历法口径的惯用语，不是"盘面上的某个干支"。

    真实模型会在盘面说明里写「日柱：儒略日连续 60 甲子」——这句话在讲日柱怎么算，
    并没有断言本次盘面里存在甲子。按字面匹配会把它判成编造干支，
    然后整份报告被降级成裸盘面。
    """
    window = text[max(0, idx - 6):idx]
    return bool(re.search(r"(六十|60)\s*$", window))


CITATION_RE = re.compile(r"\[citation:[^\]\n]*\]")
"""`citation:` 外壳的清洗用正则（**不是** 认证器）。

它只做一件事：把"模型包在引用外面的壳"整段摘掉，好让下游去看散文。
认不认这个引用，一律看 `iter_citations()`——它先剥壳再按前缀分栏，
壳里的东西还得过别名表/知识条目闸门。别把这条正则当当引用计数器：
它对壳里的内容一无所知，`[citation:胡说八道]` 也会被它摘掉并被算成"一条引用"。
"""


def strip_anchors(text: str) -> str:
    """把锚点与引用标记换成空白，只留散文。

    为什么实体校验必须看"去掉锚点后的散文"：模型会**在自己的锚点里重复这个词**——
    「盘上没有天乙贵人…等[citation:八字.神煞.天乙贵人=无]」，锚点里那句
    `神煞.天乙贵人=无` 又出现了一次"天乙贵人"，于是这一处被判成"当主张使用"。
    锚点是机器可读的引用，不是主张；判主张只看散文。

    两道替换是有顺序原因的：`ANCHOR_RE` 现在也吃 `citation:` 外壳，
    先让它把带壳的真锚点整段吃掉，剩下那些"壳里根本不是锚点"的内容由
    `CITATION_RE` 兜掉——壳不该在散文里留半截。
    """
    return CITATION_RE.sub(" ", ANCHOR_RE.sub(" ", text))


def check_entities(text: str, chart: dict, kind: str,
                   *, extra_ganzhi: set[str] | None = None) -> list[dict]:
    """报告中的盘面实体必须存在于 chart_json。

    `extra_ganzhi`：融合报告里会同时出现多个体系的干支（例如紫微的宫位干支），
    对八字/紫微的干支白名单做并集，避免把兄弟体系的正牌干支误判为编造。
    """
    unknown: list[dict] = []
    extra = extra_ganzhi or set()
    # 判主张只看散文：锚点/引用里的同名串不是主张（见 strip_anchors）
    text = strip_anchors(text)
    # kind 允许中英文两种写法：流水线传 bazi/tarot/ziwei，锚点前缀是中文
    kind = {"bazi": "bazi", "八字": "bazi", "tarot": "tarot", "塔罗": "tarot",
            "ziwei": "ziwei", "紫微": "ziwei", "astro": "astro", "星盘": "astro",
            "占星": "astro"}.get(kind, kind)

    if kind == "bazi":
        allowed_gz = allowed_ganzhi(chart) | extra
        for m in GANZHI_RE.finditer(text):
            gz = m.group(0)
            if gz in allowed_gz or _is_calendar_idiom(text, m.start()):
                continue
            unknown.append({
                "type": "ganzhi", "value": gz,
                "detail": "该干支未出现在本命盘/大运/流年中",
            })
        allowed_ny = allowed_nayin(chart)
        for name in NAYIN_NAMES:
            if name in text and name not in allowed_ny and not _at_disclaimer(text, name):
                unknown.append({
                    "type": "nayin", "value": name,
                    "detail": "该纳音不属于本命盘任何一柱",
                })
        # 神煞是算出来的，所以"提到一颗算出但没命中"的星名＝编造。
        # 只拦技术性写法、不拦日常词：`桃花` 在中文里是"感情运"的口语说法，
        # 模型写"你的桃花偏弱"不该被判编造（误报的代价是整份报告）。
        present = {item.get("name") for item in (chart.get("shensha") or {}).get("list") or []}
        for name in SHENSHA_STRICT:
            if name in text and name not in present and not _at_disclaimer(text, name):
                unknown.append({
                    "type": "shensha", "value": name,
                    "detail": ("该神煞本盘算出但未命中（engine/bazi/shensha.py 的口诀表）；"
                               "`shensha.absent` 里列着未命中的全部神煞"),
                })

    elif kind == "tarot":
        vocab = _tarot_vocabulary()
        allowed_cards = {c["card"] for c in chart.get("draw", {}).get("cards", [])}
        if vocab:
            for name in sorted(vocab, key=len, reverse=True):
                if name in text and name not in allowed_cards and not _at_disclaimer(text, name):
                    unknown.append({
                        "type": "card", "value": name,
                        "detail": "该牌未被抽出",
                    })

    elif kind == "ziwei":
        # 1) 本盘确实没排的星曜（中州派杂曜、将前/岁前十二神）：出现即越界。
        #    38 杂曜已由 engine/ziwei/extras.py 排定，位置改用锚点逐格核对，
        #    不再一刀切拒绝——否则模型只要提到红鸾/天喜，整份报告就被判编造。
        for name in ZA_YAO_NOT_IN_SCOPE:
            if name in text and not _at_disclaimer(text, name):
                unknown.append({
                    "type": "za_yao", "value": name,
                    "detail": "该星曜本盘不排（ruleset.out_of_scope）",
                })
        # 2) 亮度：本盘只对部分星曜算出亮度，没算的不许给
        known = _brightness_by_star(chart)
        for m in BRIGHTNESS_RE.finditer(text):
            # 正则可能跨过一颗星：「天马、火星陷」里 天马 没有亮度、火星有。
            # 按"句子里离亮度词最近的那颗星"归属，否则会冤枉一句正确的话（docs/28）。
            matched = m.group(0)
            star = _nearest_star(matched, known) or m.group(1)
            if any(known.get(star) or []):
                continue                 # 该星本盘有亮度值，具体宫位由锚点逐格核对
            unknown.append({
                "type": "brightness", "value": m.group(0),
                "detail": ("该星在本盘没有亮度数据（ruleset.brightness_note："
                           "八颗辅星，以及擎羊在寅巳申亥/陀罗在卯午酉子，本盘不评）"),
            })
        # 3) 干支越界
        allowed = allowed_ganzhi_ziwei(chart) | extra
        for m in GANZHI_RE.finditer(text):
            gz = m.group(0)
            if gz not in allowed and not _at_disclaimer(text, gz):
                unknown.append({
                    "type": "ganzhi", "value": gz,
                    "detail": "该干支不对应本盘的年干支或任何宫位",
                })

    elif kind == "astro":
        # 1) 未复现对象：凯龙、小行星、阿拉伯点、宿命点
        for name in ASTRO_UNSUPPORTED:
            if name in text and not _at_disclaimer(text, name):
                unknown.append({
                    "type": "unsupported_object", "value": name,
                    "detail": "该对象不在本盘数据中（ruleset.out_of_scope）",
                })
        # 2) 次要相位：本盘只算主要五相位
        for name in ASTRO_MINOR_ASPECTS:
            if name in text and not _at_disclaimer(text, name) \
                    and not _negated_clause(text, text.find(name)):
                unknown.append({
                    "type": "minor_aspect", "value": name,
                    "detail": "本盘只计算 0/60/90/120/180 主要相位",
                })
        # 3) 三王星不判尊贵
        for m in OUTER_DIGNITY_RE.finditer(text):
            if _negated_clause(text, m.start()):
                continue
            unknown.append({
                "type": "outer_dignity", "value": m.group(0),
                "detail": "三王星不参与传统尊贵判定，本盘未提供",
            })
        # 4) 宫位编号越界
        for m in HOUSE_NUMBER_RE.finditer(text):
            n = int(m.group(1))
            if not 1 <= n <= 12:
                unknown.append({
                    "type": "house_number", "value": m.group(0),
                    "detail": "本命盘只有 1-12 宫",
                })

    return unknown


def check_citation_locality(text: str) -> list[dict]:
    """拦"某书某卷"式的出处造假。

    本项目的知识库只给到书名与依据档，**从不给卷次页码**——因为卷次一条都没核过
    （见 docs/22）。所以报告里一旦出现 `《…》卷三` `第 128 页` 这种定位信息，
    它只可能来自模型的想象，而不可能来自本盘数据。

    这条闸门很窄：只管"精确定位"，不禁书名，也不禁"传统上认为"这类措辞。
    窄是故意的——宽一层的禁法会把正常表述一起判死，那等于让检查器替模型写报告。
    """
    out: list[dict] = []
    for pattern in (BOOK_VOLUME_RE, PAGE_RE):
        for m in pattern.finditer(text):
            out.append({
                "type": "fabricated_citation",
                "value": m.group(0),
                "detail": ("本盘知识库不提供卷次页码（未核校原文），"
                           "这个定位信息是编造的；请删掉定位，只保留书名或改用「传统读法」措辞"),
            })
    return out


def fact_check(text: str, chart: dict, kind: str) -> FactResult:
    from engine.reading.lexicon import scan as scan_lexicon

    rows = iter_citations(text)
    # 两本账分开算，先分账再判错：`[citation:…]` 外壳两种引用都会包，
    # 用**前缀**分栏（KB / 体系名），不靠"哪几个 reason 像 KB"去猜。
    board = [row for row in rows if row[2] != "KB"]
    kb_rows = [row for row in rows if row[2] == "KB"]

    all_errors = check_anchors(text, chart)
    kb_errors = [err for err in all_errors if err.get("reason") == "kb_not_matched"]
    anchor_errors = [err for err in all_errors if err.get("reason") != "kb_not_matched"]

    unknown = check_entities(text, chart, kind)
    # 引用外壳里的机器语法同样不是散文，先摘掉再判出处造假/术语。
    unknown.extend(check_citation_locality(ANCHOR_RE.sub("", CITATION_RE.sub("", text))))

    # 术语表两级：FORBIDDEN（引擎没算的概念）算编造，并入 unknown_entities 强制重写；
    # GLOSSARY（合法但看不懂的黑话）只记在 jargon 里，不改变 ok。
    # 扫之前先去掉锚点：`[八字.日主.强弱=身弱]` 是机器语法、不是给人读的散文，
    # 把它算成"术语没翻译"只会制造噪音。
    lex = scan_lexicon(ANCHOR_RE.sub("", CITATION_RE.sub("", text)), kind)
    for hit in lex["forbidden"]:
        unknown.append({
            "type": "unsupported_concept",
            "value": hit["term"],
            "detail": f"{hit['reason']}——请删除，或改成本盘真实存在的字段",
        })

    total = len(board)
    ok_count = total - len(anchor_errors)
    # 0 条锚点 → None（`no_samples`），不是 1.0：见 `ratio_or_none`。
    rate = ratio_or_none(ok_count, total)
    kb_total = len(kb_rows)
    kb_ok = kb_total - len(kb_errors)

    # 知识库引用核不上 = 编造引用，照样算失败（ok=False），
    # 但**不进**盘面锚点的分母：那是两套证据制度。
    # `rate is None`（无样本）在这里等价于旧的 `rate >= 1.0` 恒真分支，ok 语义不变。
    return FactResult(
        ok=(not anchor_errors and not kb_errors and not unknown
            and (rate is None or rate >= 1.0)),
        anchor_total=total,
        anchor_ok=max(ok_count, 0),
        hit_rate=rate,
        anchor_errors=anchor_errors,
        kb_total=kb_total,
        kb_ok=max(kb_ok, 0),
        kb_errors=kb_errors,
        unknown_entities=unknown,
        jargon=lex["untranslated"],
    )


def build_rewrite_instruction(result: FactResult) -> str:
    parts = ["上一条输出存在**盘面事实漂移**，请只修正数据，不要改动结论方向："]
    for err in result.anchor_errors:
        parts.append(f"- {err['anchor']}：{err['detail']}")
    # 知识库引用的错单独一组：修法不同（改 id / 删引用），不该混在字段漂移里。
    for err in result.kb_errors:
        parts.append(f"- {err['anchor']}：{err['detail']}")
    for item in result.unknown_entities:
        parts.append(f"- 「{item['value']}」{item['detail']}，请删除或替换为 JSON 中存在的值")
    if result.hit_rate is None:
        # 无样本时**不报百分比**：把"没有锚点"说成"命中率 0%/100%"都是在编数字。
        # 但错误条数照说——那是确凿的事实，而且重写需要它。
        if result.anchor_errors:
            parts.append(f"- 有 {len(result.anchor_errors)} 条锚点核不上，"
                         "但报告里没有可统计的盘面锚点，命中率无法计算（按条修正上面几条）")
    elif result.hit_rate < 1.0:
        parts.append(f"- 锚点命中率 {result.hit_rate:.0%}，必须做到 100%：每个论断都要能指回字段")
    if result.kb_total and result.kb_hit_rate is not None and result.kb_hit_rate < 1.0:
        parts.append(f"- 知识库引用命中 {result.kb_ok}/{result.kb_total}：id 必须逐字复制 "
                     f"`knowledge[].id`，写不出来的条目就不许引")
    parts.append("输出结构与安全边界保持不变。")
    return "\n".join(parts)
