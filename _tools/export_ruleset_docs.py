"""口径卡导出：把三引擎 + 卦的口径字段落成 `docs/57-技法口径总表.md`。

**为什么要有这个脚本**：`ruleset` 是"这张盘按什么口径算的"的唯一真源，但它躺在代码里的
字典里，行家不会去读 `engine/`。人工抄一份到 `docs/` 必然过时，而且是**悄悄过时**——
改口径的人只改代码，读文档的人以为文档说过就算数。所以文档由代码生成，
并由 `tests/test_ruleset_cards.py` 锁住"不多不少"与"重跑不变"。

**两条硬约束**（都写在测试里，不是靠自觉）：

1. 确定性：不写时间戳、不写"生成于"、不遍历无序集合。同样的输入必须逐字节输出同一份文件。
2. 不编：说明列只解释这个键管什么，不引入代码里没有的说法；没有映射的键不许猜，
   一律落到最后一节「待补说明」，由测试断言它为空。
"""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))                     # 嵌入式 python 带 ._pth，不吃 PYTHONPATH

DOC_PATH = ROOT / "docs" / "57-技法口径总表.md"

# 单元格截断阈值（按字符数）。超长值截断并以 `…` 结尾，完整值以代码为准。
# 为什么不整段照抄：`out_of_scope` 一类值是整段清单，原样铺进表格会把表撑到没法读；
# 而口径的真源在代码里，文档的作用是"知道有这一项、它管什么"。
CELL_LIMIT = 80

# 盘面输入：固定一份，改这里等于改文档里的"值"列（测试会红，逼你重跑脚本）
SLOTS_ARGS = {
    "birth_date": "1990-05-20",
    "hour": 14,
    "minute": 30,
    "gender": "male",
    "time_precision": "L1",
    "birthplace": "北京",
    "calendar_type": "solar",
}

# 起卦输入：卦的口径字段（declaration/uncertain/warnings…）随起卦方式变化，所以固定一种。
# 选「时间卦」是因为它是梅花本门，也是产品默认入口。
GUA_REQUEST_ARGS = {"method": "时间卦", "when": "2026-11-30 15:22", "place": "北京"}

# 节的顺序与标题。键的顺序一律取代码里字典的插入顺序，不排序——排序会掩盖"代码改了顺序"这个事实。
SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("bazi", "八字", "`RealEngines.build(\"bazi\", slots)` → `chart[\"ruleset\"]`"),
    ("ziwei", "紫微斗数", "`RealEngines.build(\"ziwei\", slots)` → `chart[\"ruleset\"]`"),
    ("astro", "占星", "`RealEngines.build(\"astro\", slots)` → `chart[\"ruleset\"]`"),
    ("gua", "卦（梅花易数）", "`engine/gua/record.build(GuaRequest(...))` → `to_dict()`"),
)

PENDING_HEADING = "## 待补说明"

# 行运位置层的取数时刻固定：文档必须逐字节可复现，取"今天"会让文档每天变一次。
TRANSIT_WHEN = "2026-03-01"

# 图层节：**默认关**的可选口径（`options.*=True` 才出现的 ruleset 键）。
# 为什么单列而不并进主表：主表描述的是"默认那次构建"，把图层键混进去，读者照表复现
# 会以为飞化是默认输出。节标题用 `ziwei.flying · …`，与主节的 `ziwei · …` 不同，
# 解析时不会互相吞键。
# 第五项 `attached`：
#   True  = 同一个引擎的可选开关，只列"因开关新增/改值"的键（其余与主节逐字相同）
#   False = 另一套独立 ruleset（键名可能撞车但含义不同），整份都要列
LAYER_SECTIONS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("ziwei.flying", "ziwei", "飞星图层（options.flying_sihua=True 时）",
     'build_ziwei_chart({**RealEngines.payload(slots), "options": {"flying_sihua": True}})'
     ' → chart["ruleset"]', True),
    # 行运位置层的 ruleset 不在 chart["ruleset"] 里（它是独立入口），但口径同样要落纸：
    # 不写进本表，等它接界面那天就没人说得清这些数字是按什么算的。
    ("astro.transits", "astro", "行运位置层（独立入口，尚未接界面）",
     f'transits(build_astro_chart(payload), "{TRANSIT_WHEN}") → ["ruleset"]', False),
)

# 键 → 一句人话。按引擎分开写，因为 `engine` / `out_of_scope` / `knowledge_note`
# 这些键名在多个引擎里重名，但说的不是同一件事。
NOTES: dict[str, dict[str, str]] = {
    "bazi": {
        "engine": "引擎标识：本盘的四柱由哪套实现算出。",
        "engine_version": "八字引擎版本号；算法或口径一改就应随之升级，用来判断旧报告是哪一版算的。三个体系与卦现在都叫这个键名，读版本不必再写两套分支。",
        "year_boundary": "换年用哪个界：`lichun` 表示以立春换年。值只有稳定枚举，中文解释在 `year_boundary_note` 里——一个能被程序判等的值，不掺说明句子。",
        "year_boundary_note": "上一条的中文说明（不以正月初一换年）。",
        "month_boundary": "换月用哪个界：`solar_term` 表示按十二节换月。",
        "month_boundary_note": "上一条的中文说明：把十二节逐条列出，并声明精确到分钟。",
        "late_zi_rule": "夜子时（23:00-24:00）算当日还是次日，本盘取哪一派。",
        "late_zi_rule_label": "夜子时规则的中文标签，给报告与界面直接引用。",
        "late_zi_rule_note": "夜子时规则的具体取法：日柱怎么取、时柱的时干按哪天的日干起子。",
        "true_solar_time": "本盘是否做了真太阳时校正（布尔值）。",
        "true_solar_time_source": "真太阳时的开关由谁定：显式指定 / 有经度自动开 / 无经度保持关。",
        "true_solar_time_source_note": "上一条的中文解释，说明这个开关是怎么来的。",
        "tz_offset_note": "为什么这个偏移不是 8 而是 9（或反过来）：含历史夏令时的民用时偏移，出生时刻落在夏令时窗口内就 +1 小时。与卦里同名键的 8.0 不矛盾——那是另一次起卦时刻的偏移。偏移随日期与地点变，所以必须写进盘里，不能写死。",
        "tz_offset_hours": "时区偏移（小时）：真太阳时换算里靠它把经度换成时差（每 15° 一小时），出生日期落在历史夏令时窗口时会不是 8。",
        "wuxing_weighting": "五行力量的权重表 v1：天干、地支藏干本气/中气/余气、月支加成各取多少。",
        "day_pillar_policy": "日柱怎么排：按儒略日连续排 60 甲子，并把索引公式写出来以便复算。",
        "calendar_lib": "农历与节气换算是哪个第三方库做的。",
        "relations_source": "关系层算了什么：天干五合相冲、地支六合三合三会六冲六害相刑，"
                            "加上三合局不齐时的半合与拱合（中神在不在场是分界），以及各自的判定门槛。",
        "relations_out_of_scope": "关系层明确不算的部分，形如「条目=理由」：暗合（各派取法差一个量级、无原文可核）、"
                                  "合化成立与否、天干戊己相冲、刑的单向关系。",
        "shensha_source": "神煞取自哪套口诀、共几颗、每颗在盘上写明了查的是哪个字。",
        "shensha_note": "神煞的使用限制：只作旁证不得单条定论，以及阴干羊刃本盘为何不出。",
        "shensha_out_of_scope": "神煞里明确不排、不判的部分，形如「条目=理由」：理由与 relations_out_of_scope 同一份常量派生，不在两处各写一遍。",
        "knowledge_source": "知识库条目从哪来、条件由谁求值、依据分几档。",
        "knowledge_note": "知识库的可信度声明：citation 未核原书，因此报告不得称典籍原文。",
    },
    "ziwei": {
        "engine": "引擎标识：本盘由哪套紫微实现算出。",
        "engine_version": "紫微引擎版本号；安星规则一改就应随之升级。",
        "year_boundary": "换年用哪个界：`lunar_new_year` 表示农历正月初一换年。与八字同名字段（`lichun`）形状一致，都只给枚举，解释在 `year_boundary_note` 里。",
        "year_boundary_note": "农历正月初一换年（紫微传统），与八字的立春口径不同：立春到春节之间这一段，两套体系会给出不同的年柱。这不是谁算错，融合报告必须把这段差异说出来而不是抹平。",
        "month_basis": "安月用什么月：农历月，不是节气月。",
        "leap_month_rule": "闰月怎么安：前半月作本月、后半月作下月（`as_next_month`）。",
        "hour_system": "时辰制度：十二时辰制，以及 23:00 之后归入哪一时辰（晚子时）的取法。",
        "true_solar_time": "本盘是否做了真太阳时校正（布尔值）。",
        "true_solar_time_source": "真太阳时的开关由谁定：显式指定 / 有经度自动开 / 无经度保持关。",
        "true_solar_time_note": "真太阳时的来源说明：与八字共用同一次换算，不是各算各的。",
        "five_elements_basis": "五行局按什么定：命宫纳音五行。",
        "palace_sequence": "十二宫的排列：从命宫起逆行。",
        "decadal_rule": "大限怎么起：自命宫起，起运岁数=五行局数，阳男阴女顺行。",
        "adjective_stars_source": "杂曜的实现来源，以及拿多少例真实盘逐宫核对过。",
        "adjective_stars_scope": "杂曜与四组十二神的覆盖范围，以及哪几颗本盘不排。",
        "changsheng_12_rule": "长生十二神：五行局定长生起点，阳男阴女顺行。",
        "boshi_12_rule": "博士十二神：禄存起博士，阳男阴女顺行。",
        "jiangqian_12_rule": "将前十二神：按年支三合旺支起将星顺行，与性别时辰无关。",
        "suiqian_12_rule": "岁前十二神：年支起岁建顺行；大耗一体的取法也写在这条。",
        "year12_source": "年系十二神（将前/岁前）的实现来源与逐宫核对样本数。",
        "mutagen_scope": "四化算到哪一层：只算生年四化，杂曜不参与。",
        "knowledge_source": "知识库条目从哪来、条件由谁求值、依据分几档。",
        "knowledge_note": "知识库的可信度声明：citation 未核原书，因此报告不得称典籍原文。",
        "alignment_target": "对齐目标：以哪一版外部实现当测试期 oracle（只在测试期用）。",
        "out_of_scope": "本盘明确不排的部分，形如「条目=理由」：中州派独有杂曜、辅星亮度、流曜、流月流日流时盘、小限童限。做成映射而不是清单，是因为清单能只写「不做」不写为什么。",
        "brightness_scale": "星曜亮度的档位与大小顺序。",
        "brightness_source": "亮度数据取自哪里。",
        "brightness_note": "亮度口径说明：只代表与所取那一套一致、不代表唯一正确，并写明覆盖与不评的星。",
    },
    # 图层节的口径说明（只在开启时出现的键）
    "ziwei.flying": {
        "flying_sihua_layer": "图层名与默认状态：不传 options.flying_sihua=true 时 payload 里"
                              "没有 flying 键，本节口径键也不出现；开启只追加一层，不动三合派任何既有字段。",
        "flying_sihua_table": "四化表与生年四化同源（constants.SIHUA，10 天干 × 4 化，对齐 iztro 2.6.5）："
                              "宫干与年干共用一张表，本图层不引入第二张表。",
        "flying_sihua_sect": "派别声明：飞星派（宫干飞化）。与三合派混排的边界——三合派看生年四化落宫，"
                             "飞星派看宫干把四化飞去哪一宫；两者共用星曜位置，但不得把飞化并进生年四化那一套断语。",
        "flying_sihua_decadal": "大限四化＝该大限所在宫的宫干起四化，落到本命星曜所在宫（星不随限移动）；"
                                "默认取「今日」虚岁所属大限，因此不传 limit 时该键随日期变化，"
                                "复现报告须记下生成日期或改用 limit 指定。",
        "flying_sihua_note": "未核校的部分：①自化只作几何标记（所化之星落回起化本宫），"
                             "未区分离心/向心自化，不据此判吉凶；②只做本命宫干与大限宫干两层，"
                             "流年宫干飞化未做；③落宫按本命十二宫取，不按大限十二宫重排。",
    },
    # 行运位置层（独立入口，不进 chart["ruleset"]）
    "astro.transits": {
        "engine": "引擎标识：行运位置层由哪个实现算出（与本命盘引擎分开，便于各自升版）。",
        "engine_version": "行运位置层版本号；相位集合或落宫口径一改就应升级。",
        "layer": "本层只答位置：某时刻慢行星黄经、与本命成哪些主要相位、落本命第几宫；不含事件。",
        "backend": "星历后端实现名（`swisseph`）：行运与本命共用同一个后端，不另算一套。",
        "ephemeris": "实际吃的星历：`moshier` 表示内置解析星历（未装 .se1 文件）；"
                     "同一日期同一后端一定得到同一个黄经。",
        "zodiac": "黄道口径：回归黄道、不做岁差校正，与本命盘一致，否则相位会整体错位。",
        "transit_bodies": "参与行运的星：只取五颗慢行星（木土天海冥）。内行星日行太快，"
                          "不适合以月/年为尺度的过宫读法。",
        "aspect_targets": "行运相位落在哪些本命点上：十行星 + 北交点 + 上升/天顶，"
                          "与本命盘相位点同一集合（下降/天底恒差 180°，单独列出会重复计数）。",
        "aspects": "行运用哪几组相位：主要五相位，与本命盘同一张表；次要相位不做。",
        "orbs": "每组相位的容许度（度），写出来是为了别人能复现同一组相位。",
        "houses": "落宫用谁的宫头：本命盘的 12 宫头（同一宫制），极圈回退整宫制时沿用回退后的宫头。",
        "time_basis": "行运时刻的时间口径：民用时 + IANA 历史时区规则换算 UT（含夏令时）；"
                      "不做真太阳时校正（那是八字口径）。",
        "phase_basis": "入相/出相怎么判：相邻一天重算相位差，容许度变小=入相、变大=出相；"
                       "变化极小（≤1e-06°）标 unknown 而不是猜。",
        "not_computed": "本层明确不算的：事件预测与吉凶断语、次限/三限/太阳弧/回归盘、"
                        "小行星与凯龙星、次要相位、恒星黄道。",
        "reproduce": "复现方式：同一本命盘 + 同一时刻 → 逐字节相同的输出；本引擎不读当前时间、不用随机数。",
    },
    "astro": {
        "engine": "引擎标识：本盘由哪套占星实现算出。",
        "engine_version": "占星引擎版本号；宫位/相位口径一改就应随之升级。",
        "backend": "星历后端实现名：`swisseph` 表示走 Swiss Ephemeris。",
        "ephemeris": "实际吃的是哪套星历：`moshier` 表示内置解析星历（未装 .se1 文件）。",
        "zodiac": "黄道口径：回归黄道，不做岁差（ayanamsa）校正。",
        "house_system": "实际用的宫制（可能是退化后的那个）。",
        "house_system_requested": "调用方请求的宫制；与实际用的不一致时看下一条。",
        "house_system_fallback": "请求的宫制不可用时退回哪个宫制；`null` 表示没有退化。",
        "nodes": "月亮交点取真交点还是平交点。",
        "aspects": "算了哪几组主要相位，并声明不含次要相位。",
        "orbs": "每组相位的容许度（度），写出来是为了别人能复现同一组相位。",
        "dignity_schema": "尊贵判定覆盖哪些星（本盘三王星不判尊贵）。",
        "time_basis": "时间口径：民用时加时区偏移换算 UT，不做真太阳时校正。",
        "out_of_scope": "本盘明确不算的部分，形如「条目=理由」：小行星与凯龙、次要相位、恒星黄道、阿拉伯点、宫主星飞星、推运盘、三王星尊贵。做成映射而不是清单，是因为清单能只写「不做」不写为什么。",
    },
    "gua": {
        "declaration": "起卦方式与解读体系的声明块：取数依据（method_source）、读法（reading）、来源差异提示（note）。",
        "when": "起卦时刻的事实：钟表时间、时区、偏移分钟数、是否夏令时。",
        "place": "起卦地点的解析结果：经纬度、坐标来源、时区、是否近似；解析不到时写明后果。",
        "true_solar": "真太阳时校正明细：经度差、均时差、总修正分钟数与校正后时刻。",
        "lunar": "农历事实：年支序、农历月日、时支序、是否闰月、最近一次交节差多少分钟。",
        "raw": "取卦用的原始输入：时间卦取农历数，数字卦取用户报数，摇卦取六次结果。",
        "cast": "取卦结果：本卦/互卦/变卦、动爻、体用生克与倾向。",
        "texts": "卦辞爻辞原文，以及原文是否可用、哪几句断句存疑。",
        "anchors": "给报告引用用的扁平锚点值，与 `verify.GUA_ALIASES` 逐字对应。",
        "uncertain": "本次起卦的不确定项清单（时区/真太阳时/交节边界/体用取法）：每条的后果都是"
                     "**这条结论可信度下降**。",
        "textual": "卦辞爻辞的版本问题（断句、异文、来源单一）：与 uncertain 分开——它不表示"
                   "这张卦不可信，只说明我们引的那份文本不够硬。",
        "warnings": "本次起卦的告警清单（六爻皆静、历史夏令时窗口等）；无告警时为空。",
    },
}


# ------------------------------------------------------------------ 取数

def build_slots():
    """固定一份出生信息。改它会改文档"值"列，测试会红。"""
    from engine.orchestrator.slots import Slots

    return Slots(**SLOTS_ARGS)


def gua_dict() -> dict:
    """卦的口径字段：`GuaRecord.to_dict()` 的顶层键。"""
    from engine.gua.record import GuaRequest, build

    return build(GuaRequest(**GUA_REQUEST_ARGS)).to_dict()


def collect_layer_rulesets() -> dict[str, dict[str, Any]]:
    """图层节的 ruleset：输入与主表**同一份** payload，只多一个 options 开关。

    为什么不另写一份输入：换了输入，两份键集就没有可比性，"图层只追加不改动"
    这条承诺也就没法用测试钉住了。
    """
    from engine.orchestrator.replay import RealEngines
    from engine.orchestrator.slots import city_coords
    from engine.ziwei.engine import build_ziwei_chart

    slots = build_slots()
    body = RealEngines.payload(slots)
    out: dict[str, dict[str, Any]] = {}
    for section_key, engine, _title, _source, _attached in LAYER_SECTIONS:
        if section_key == "ziwei.flying":
            out[section_key] = build_ziwei_chart({**body, "options": {"flying_sihua": True}})["ruleset"]
        elif section_key == "astro.transits":
            from engine.astro.engine import build_astro_chart
            from engine.astro.transits import transits

            place = city_coords(slots.birthplace)
            natal = build_astro_chart({**body, "birthplace": place})
            out[section_key] = transits(natal, TRANSIT_WHEN)["ruleset"]
        else:
            raise AssertionError(f"未定义的图层节：{section_key}（{engine}）")
    return out


def collect_rulesets() -> dict[str, dict[str, Any]]:
    """四个体系各自的口径字典（真调引擎，不是抄的）。"""
    from engine.orchestrator.replay import RealEngines

    slots = build_slots()
    engines = RealEngines()
    return {
        "bazi": engines.build("bazi", slots)["ruleset"],
        "ziwei": engines.build("ziwei", slots)["ruleset"],
        "astro": engines.build("astro", slots)["ruleset"],
        "gua": gua_dict(),
    }


def missing_notes(rulesets: dict[str, dict[str, Any]]) -> list[str]:
    """有口径键但没有人话说明的，按 `引擎.键` 列出来（顺序固定：节序 + 键序）。"""
    out: list[str] = []
    for engine, _title, _source in SECTIONS:
        notes = NOTES.get(engine, {})
        for key in rulesets.get(engine, {}):
            if not notes.get(key):
                out.append(f"{engine}.{key}")
    layer = collect_layer_rulesets()
    for section_key, engine, _title, _source, attached in LAYER_SECTIONS:
        notes = {**NOTES.get(engine, {}), **NOTES.get(section_key, {})}
        base = rulesets.get(engine, {})
        for key, value in layer.get(section_key, {}).items():
            if attached and key in base and base[key] == value:
                continue
            if not notes.get(key):
                out.append(f"{section_key}.{key}")
    return out


def stale_notes(rulesets: dict[str, dict[str, Any]]) -> list[str]:
    """映射表里有、但代码里已经删掉的键（说明过期了，也得报）。"""
    out: list[str] = []
    for engine, _title, _source in SECTIONS:
        live = rulesets.get(engine, {})
        for key in NOTES.get(engine, {}):
            if key not in live:
                out.append(f"{engine}.{key}")
    layer = collect_layer_rulesets()
    for section_key, engine, _title, _source, _attached in LAYER_SECTIONS:
        live = layer.get(section_key, {})
        # 图层自己那份说明只登记本层新增的键；这类键在关闭图层时必然不存在，属正常
        for key in NOTES.get(section_key, {}):
            if key not in live:
                out.append(f"{section_key}.{key}")
        # engine 那份说明只对主节生效，不要拿它去判图层节
        _ = engine
    return out


# ------------------------------------------------------------------ 渲染

def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def _scalar(value: Any) -> str:
    # 布尔与 None 用 JSON 写法：`True`/`None` 是 Python 的事，读文档的人看到的是数据
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def format_value(value: Any) -> str:
    """把任意口径值压成一行可读文本（不排序、不改写字符串内容）。"""
    if _is_scalar(value):
        return _scalar(value)
    if isinstance(value, list):
        if not value:
            return "（空）"
        if all(_is_scalar(item) for item in value):
            return "；".join(_scalar(item) for item in value)
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        if not value:
            return "（空）"
        if all(_is_scalar(item) for item in value.values()):
            return "；".join(f"{key}={_scalar(item)}" for key, item in value.items())
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _escape_cell(text: str) -> str:
    # 表格里 `|` 会切断单元格；换行会把一行拆成两行。先把结构字符处理掉，再截断。
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def cell_value(value: Any) -> str:
    """值列的最终形态：转文本 → 截断 → 转义 → 包成行内代码。"""
    text = format_value(value)
    if len(text) > CELL_LIMIT:
        text = text[:CELL_LIMIT] + "…"
    text = _escape_cell(text)
    if not text:
        return "（空字符串）"
    if "`" in text:
        return f"`` {text} ``"                # 值里带反引号时用双反引号，否则行内代码会断
    return f"`{text}`"


def render(rulesets: dict[str, dict[str, Any]] | None = None) -> str:
    """生成整份 markdown。纯函数：同样的 rulesets 一定得到同样的字符串。"""
    rulesets = collect_rulesets() if rulesets is None else rulesets
    slots_text = ", ".join(f"{key}={value!r}" for key, value in SLOTS_ARGS.items())
    gua_text = ", ".join(f"{key}={value!r}" for key, value in GUA_REQUEST_ARGS.items())

    lines: list[str] = [
        "# 57 · 技法口径总表",
        "",
        "> **本文件由 `_tools/export_ruleset_docs.py` 自动生成，改口径请改代码。**",
        "> 手改本文件会被 `tests/test_ruleset_cards.py` 判红：文档里的键集必须与代码里的",
        "> ruleset 键集不多不少，且重跑脚本必须逐字节一致。",
        "",
        f"- 默认盘面输入：`Slots({slots_text})`",
        f"- 默认起卦输入：`GuaRequest({gua_text})`",
        "- 「值」列是本次构建的**真实返回值**（不是人对口径的复述）；"
        f"超过 {CELL_LIMIT} 字截断并以 `…` 结尾，完整值以代码为准。",
        "- 「说明」列只解释这个键**管什么**，不引入代码里没有的说法；"
        "没有映射的键不许猜，统一落到最后一节「待补说明」。",
        "- 覆盖范围是八字、紫微、占星三张本命盘与卦；"
        "紫微流年盘另有独立 ruleset（`engine/ziwei/liunian.py`），不在本表。",
        "",
    ]

    layer_rulesets = collect_layer_rulesets()
    for engine, title, source in SECTIONS:
        ruleset = rulesets.get(engine, {})
        notes = NOTES.get(engine, {})
        lines += [
            f"## {engine} · {title}",
            "",
            f"- 键数：{len(ruleset)}",
            f"- 取数：{source}",
            "",
            "| 键 | 值 | 说明 |",
            "| --- | --- | --- |",
        ]
        for key, value in ruleset.items():
            note = notes.get(key, "")
            lines.append(f"| `{key}` | {cell_value(value)} | {_escape_cell(note)} |")
        lines.append("")

    # 图层节：只列**因这一层而新增、或被这一层改值**的键。
    # 理由：整份 ruleset 再抄一遍（30 多个键里只多 5 个）读者看不出差别，
    # 而"改值"的键必须显出来——否则同一张表里两个 ziwei 节会给出互相矛盾的 `mutagen_scope`。
    for section_key, engine, title, source, attached in LAYER_SECTIONS:
        layer = layer_rulesets.get(section_key, {})
        base = rulesets.get(engine, {})
        notes = {**NOTES.get(engine, {}), **NOTES.get(section_key, {})}
        if attached:
            changed = [(key, value, key in base) for key, value in layer.items()
                       if key not in base or base[key] != value]
            scope = (f"- 键数：{len(changed)}（只列因这一层新增或被改值的键；"
                     f"未列出的与 `{engine}` 主节逐字相同）")
        else:
            changed = [(key, value, False) for key, value in layer.items()]
            scope = f"- 键数：{len(changed)}（独立 ruleset，与本命盘的 ruleset 不是同一份）"
        lines += [
            f"## {section_key} · {title}",
            "",
            scope,
            f"- 取数：{source}",
            "",
            "| 键 | 值 | 说明 |",
            "| --- | --- | --- |",
        ]
        for key, value, existed in changed:
            note = notes.get(key, "")
            if existed:
                note = f"（开启后改值；关闭时的值见 `{engine}` 主节）{note}"
            lines.append(f"| `{key}` | {cell_value(value)} | {_escape_cell(note)} |")
        lines.append("")

    missing = missing_notes(rulesets)
    stale = stale_notes(rulesets)
    lines += [PENDING_HEADING, ""]
    if missing:
        for item in missing:
            lines.append(f"- `{item}`")
    else:
        lines.append("（无：四个体系的每个口径键都有说明。）")
    lines.append("")
    if stale:
        # 说明映射比代码多，同样是文档失真，写出来而不是悄悄挂着
        lines.append("说明映射里已失效（代码里没有这个键）：" + "、".join(f"`{item}`" for item in stale) + "。")
        lines.append("")

    return "\n".join(lines).rstrip("\n") + "\n"


# ------------------------------------------------------------------ 解析（给测试用）

def parse_doc(text: str) -> dict[str, list[str]]:
    """从 markdown 里回读键集合。

    返回 `{"bazi": [...], "ziwei": [...], "astro": [...], "gua": [...], "pending": [...]}`。
    只认「`## 引擎 · 标题`」这种二级标题 + 表格首列的反引号键，
    以及「待补说明」一节里的列表项——别的位置出现的反引号不算键，避免误判。
    """
    out: dict[str, list[str]] = {engine: [] for engine, _title, _source in SECTIONS}
    out.update({section_key: [] for section_key, *_rest in LAYER_SECTIONS})
    out["pending"] = []
    current: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            current = None
            head = stripped[3:]
            # 图层节的标题是 `ziwei.flying · …`，主节是 `ziwei · …`：
            # 先按图层节全名匹配，否则 "ziwei · flying…" 这类会被主节吞掉。
            for section_key, *_rest in LAYER_SECTIONS:
                if head.startswith(f"{section_key} · "):
                    current = section_key
                    break
            else:
                for engine, _title, _source in SECTIONS:
                    if head.startswith(f"{engine} · "):
                        current = engine
                        break
            # 用整行标题比对，不要拿去掉 "## " 之后的文本去比常量（那样永远比不上，
            # 「待补说明」会静默解析成空列表，测试就成了假绿）
            if stripped == PENDING_HEADING:
                current = "pending"
            continue
        if current is None:
            continue
        if current == "pending":
            if stripped.startswith("- "):
                out["pending"].append(stripped[2:].strip().strip("`"))
            continue
        if not stripped.startswith("|"):
            continue
        first = stripped.split("|")[1].strip() if stripped.count("|") >= 2 else ""
        if first.startswith("`") and first.endswith("`") and len(first) > 2:
            out[current].append(first.strip("`"))
    return out


# ------------------------------------------------------------------ 落盘

def write_doc(path: pathlib.Path | None = None) -> pathlib.Path:
    """写文件：固定 utf-8、固定 LF，不写 BOM、不写时间戳。

    `path` 为空时写正式文档；给测试留出一个"写到临时文件再比对"的入口，
    这样幂等性验的是**真实落盘路径**（编码、换行），不是内存里的字符串。
    """
    target = DOC_PATH if path is None else pathlib.Path(path)
    content = render()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    return target


def main(out: pathlib.Path | None = None) -> int:  # noqa: ANN001 - 测试会传 tmp_path
    rulesets = collect_rulesets()
    target = write_doc(out)
    for engine, title, _source in SECTIONS:
        print(f"{engine:6s} {title:8s} 键数 {len(rulesets[engine])}")
    missing = missing_notes(rulesets)
    stale = stale_notes(rulesets)
    print(f"待补说明：{'（无）' if not missing else '、'.join(missing)}")
    if stale:
        print(f"说明映射已失效：{'、'.join(stale)}")
    print(f"已写入 {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
