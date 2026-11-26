"""术语表：哪些概念**根本没算**（说出口就是编），哪些术语**必须翻成白话**。

为什么不靠 Prompt 祈求：`prompts/*_system.md` 里已经写了"严禁堆砌黑话"，
但那是给模型的自觉，跑十次总会有几次破功，而且无法审计。
把口径做成数据表，才能被 `verify.py` 与 `segment_check.py` 机械检查。

## 三类词，边界必须清楚（tests/test_lexicon_coverage.py 会拿真实盘面逐一核对）

- **FORBIDDEN（事实级）**：引擎没实现的概念。出现即视为编造，要求重写。
  典型：神煞（桃花/天乙贵人/空亡…）、推运（流日/行运/次限）、合盘（比较盘/组合盘）。
- **GLOSSARY（风格级）**：概念本身合法、也在盘里，但普通读者看不懂。
  要求"出现时必须紧跟一句白话"，否则只记一条质量提示——**不触发重写**，
  因为把风格问题混进事实校验会让重写循环永远退不出来。
- **STRUCTURAL（不译）**：**就是盘面本身**的记号——干支、牌名。它们不是黑话，
  是"值"；要求给每个干支都翻译一遍只会制造噪音。刻意留白，并在测试里写清理由。

词汇量以**引擎真实会输出**的为准（十神、格局、主星辅星、宫位、行星、星座、相位、角点、
五行局、四化、纳音、节气），不从教科书里抄词库：表越长越没人维护，
而覆盖率是可测的——测试会真排四张盘，把出现的每个词逐个对表。
"""

from __future__ import annotations

import re

from lunar_python.util import LunarUtil

# ---------------------------------------------------------------- 事实级：未实现

# 每条都带 `kinds`：**同名不同体系的事必须分开判**。
# 踩过的坑：`文昌`/`华盖` 在八字里是神煞、在紫微里是真实辅星；
# 一刀切会把紫微解读里正确的「文昌入命」判成编造。
# 第二个坑（2026-11-25）：八字补了 19 颗神煞之后，原来那张神煞禁令表
# 逐条变成误报源——见下方 FORBIDDEN 里的注释。
BAZI_ONLY = ("bazi",)
ASTRO_ONLY = ("astro",)
ALL_KINDS = ("bazi", "ziwei", "astro", "tarot", "zodiac")

FORBIDDEN: dict[str, dict] = {
    # —— 神煞：八字 v2 起已按通行口诀排了 19 颗（engine/bazi/shensha.py）。
    # **不要再往这里加神煞名**——那会把"模型正确引用本盘神煞"判成编造，
    # 每一份正常报告都会被退回重写。神煞是否真在盘上，由
    # verify.check_entities 拿盘面数据逐颗核对（那里只拦"算出但未命中"的）。
    # 仍留在 FORBIDDEN 的只有八字侧确实没有的：红鸾/天喜是紫微系星曜。
    "红鸾": {"reason": "八字侧不排红鸾（紫微佐星，本盘八字无此字段）",
             "kinds": BAZI_ONLY},
    "天喜": {"reason": "八字侧不排天喜（紫微佐星，本盘八字无此字段）",
             "kinds": BAZI_ONLY},
    # —— 推运：占星侧显式 out_of_scope，八字侧只有按年流年
    "流日": {"reason": "本盘只到流年，没有流日", "kinds": BAZI_ONLY},
    "流月": {"reason": "本盘只到流年，没有流月", "kinds": BAZI_ONLY},
    "行运": {"reason": "本盘不含行运盘（推运属 ruleset.out_of_scope）", "kinds": ASTRO_ONLY},
    "次限": {"reason": "本盘不含推运盘", "kinds": ASTRO_ONLY},
    "三限": {"reason": "本盘不含推运盘", "kinds": ASTRO_ONLY},
    "太阳弧": {"reason": "本盘不含推运盘", "kinds": ASTRO_ONLY},
    "月返": {"reason": "本盘不含推运盘", "kinds": ASTRO_ONLY},
    # —— 合盘：没有实现，双人数据模型都不存在（任何体系下都不许聊）
    "合盘": {"reason": "本盘是单人盘，不含合盘/比较盘", "kinds": ALL_KINDS},
    "比较盘": {"reason": "本盘是单人盘，不含合盘/比较盘", "kinds": ALL_KINDS},
    "组合盘": {"reason": "本盘是单人盘，不含合盘/比较盘", "kinds": ALL_KINDS},
    "双人盘": {"reason": "本盘是单人盘，不含合盘/比较盘", "kinds": ALL_KINDS},
}

# 允许的例外：这些词本身不是神煞主张，而是用户问题里的原话/结构词
# （八字 v2 起神煞已排，这里只剩"未计算旬空"那类历史措辞的容忍，不再影响判定）
FORBIDDEN_EXCEPTIONS: tuple[str, ...] = (
    "无空亡", "不含空亡", "未计算空亡", "未推算空亡",
)

# 引号/括号内是"引用"，不是主张：用户问"我是不是桃花旺"，模型复述问题不算编造
_QUOTE_PAIRS = (("「", "」"), ("『", "』"), ("“", "”"), ("‘", "’"), ("（", "）"), ("(", ")"))
_NEGATIONS = ("没有", "没", "无", "未", "不", "是否", "有没有", "是否算", "问", "无法", "不能", "不算")


def _is_quoted(text: str, idx: int) -> bool:
    for left, right in _QUOTE_PAIRS:
        before = text.rfind(left, 0, idx)
        if before >= 0 and text.find(right, before) > idx:
            return True
    return False


def _is_negated(text: str, idx: int, span: int = 8) -> bool:
    head = text[max(0, idx - span):idx]
    return any(word in head for word in _NEGATIONS)


# 免责声明的标志词。真实模型会写这样一行：
#   「**本盘未计算的项目**：神煞（桃花…）、流日流月、行运盘、合盘，均无数据，不能替你推断。」
# 这里每个"禁词"都是在**声明自己没有**，不是在用它们。
# 8 字的否定窗口覆盖不了（否定词在行首、术语在十几字之后），所以按整行判。
#
# 紫微侧同型：提示词把「天刑、天姚、红鸾…」列为不许提的杂曜，模型就回一句
# 「本盘未复现杂曜（天刑、天姚…）」——每个星名都被判成编造。
DISCLAIMER_CUES = (
    "未计算", "不计算", "未纳入", "未提供", "不含", "不包含", "均无", "无数据",
    "不能替", "无法推断", "不在本盘", "不在本次", "不在解读范围", "范围外", "不谈",
    "未复现", "未做", "未排", "未出现", "不出现", "不作推断",
    # v5（真实跑测补，见 docs/27）：下面这些是模型**照着提示词写缺口声明**时的真实用词，
    # 少了它们，每一份报告都会因为"声明里提到了不排的东西"被判越界，
    # 然后被 drop_unsupported 把整句删掉——实测 6/6 份八字的"神煞"整句被误删。
    "不排", "不算", "不出", "不做", "不讨论", "不涉及", "不评", "不予",
    "只算", "仅算", "未判定", "不作", "未取", "不判", "不解读",
    "未命中", "本盘只", "取法",
    # v6（docs/28）：模型说「本盘算过但**没有命中**的有…」——这是最规范的缺口声明，
    # 以前却因为缺这个词被判成"说了盘上没有的神煞"，白删一句。
    "没有命中", "算过",
)


_ABSENCE_RE = re.compile(r"(?:^|[\s（(【\[])[-*·]?\s*(?:盘上|本盘|盘面)?\s*(?:无|没有|未见|缺)\s*$")
# 分句与并列：中文列举用顿号，句间用逗号/分号。声明"盘上没有 A、B、C"时，
# B 和 C 前面都不会再出现一次"无"，所以要按**并列组**判断，不能只看术语前几个字。
_CLAUSE_SPLIT = re.compile(r"[，。；：！？\n]")
_ITEM_SPLIT = re.compile(r"[、/／]|和|与|及")


def _absence_in_enumeration(text: str, start: int, idx: int) -> bool:
    """术语是否落在「盘上没有 A、B、C」这类并列否定里。

    规则：把术语所在的**分句**按顿号/和/与拆成并列项；只要分句里第一个出现
    「无/没有/未见/缺」的位置在术语之前，且从那里到术语之间只有并列项，
    就认为整组都被否定了。
    反例（必须仍然算主张）：「盘上无天乙贵人，羊刃在月支」——分句被逗号切开，羊刃不在同一组里。
    """
    clause_start = max(
        (m.end() for m in _CLAUSE_SPLIT.finditer(text, start, idx)), default=start)
    clause = text[clause_start:idx]
    return bool(_ABSENCE_RE.search(clause) or re.search(r"(无|没有|未见|缺)\s*[^，。；：]{0,20}$", clause)) \
        and bool(_ITEM_SPLIT.split(clause)[0].strip())


def is_disclaimed(text: str, idx: int) -> bool:
    """术语所在的**同一行**里有没有"本盘没有这项"的说法。

    实体校验（星曜、干支、纳音）也用它：一段"本盘没有这些东西"的说明，
    不该被算成"使用了这些东西"。

    真实模型写缺口声明的三种写法都要认（都来自 live 跑测原文，见 docs/27）：
    ① 显式线索词（未排 / 不排 / 只算 / 不讨论 …）；
    ② 紧邻否定：「无凯龙星与小行星」「无阿拉伯点与宿命点」；
    ③ 并列否定：「盘上没有天乙贵人、禄神、羊刃、驿马、华盖」——后半截每一项前面
       并没有再写一次"无"，只按术语前几个字判断会全部判成"当主张使用"。
    """
    start = text.rfind("\n", 0, idx) + 1
    end = text.find("\n", idx)
    line = text[start:end if end >= 0 else len(text)]
    if any(cue in line for cue in DISCLAIMER_CUES):
        return True
    window = text[max(start, idx - 8):idx]
    if _ABSENCE_RE.search(window):
        return True
    return _absence_in_enumeration(text, start, idx)


def _is_disclaimed(text: str, idx: int) -> bool:
    return is_disclaimed(text, idx)


_NEGATION_CHARS = "不无未非没免勿莫"


def negated_clause(text: str, idx: int) -> bool:
    """这个词所在的**分句**里有没有否定词（不/无/未/非/没…）。

    只给「把某个性质安到某个对象上」这类检查用（三王星的庙旺落陷、次要相位），
    不要用在"这个星曜存不存在"上——「羊刃不弱」是断言，不是声明。
    真实模型的声明长这样（docs/27 原文）：
      「三王星不判尊贵，故天王星、海王星、冥王星无庙旺落陷结论。」
      「无次要相位（30/45/135/150 度），因此不解读半六合、半四分…」
    两句都在**说没有**，但否定词与术语之间隔着顿号与并列项，
    字面匹配会把它们判成"给三王星判了尊贵""用了次要相位"。
    """
    start = text.rfind("\n", 0, idx) + 1
    clause_start = start
    for m in re.finditer(r"[，。；：！？]", text[start:idx]):
        clause_start = start + m.end()
    end = len(text)
    for m in re.finditer(r"[，。；：！？\n]", text[idx:]):
        end = idx + m.start()
        break
    clause = text[clause_start:end]
    return any(ch in clause for ch in _NEGATION_CHARS)


def _assertive(text: str, idx: int) -> bool:
    """只有"当主张说出来"才算编造；引用原文、明确否认、或免责声明都不算。"""
    return (not _is_quoted(text, idx)
            and not _is_negated(text, idx)
            and not _is_disclaimed(text, idx))


# ---------------------------------------------------------------- 风格级：必须翻译

# 成语式命理短语：不解释就完全看不懂，是黑话里最扎眼的一类
_BAZI_PHRASES: dict[str, str] = {
    "伤官见官": "表达欲强、容易和权威或伴侣起口角",
    "枭神夺食": "想得多、行动被自己卡住",
    "比劫夺财": "钱容易被同辈或合伙人分走",
    "七杀攻身": "外部压力直接压在身上，容易紧绷",
    "食神生财": "把兴趣和手艺换成收入",
    "财星坏印": "为了眼前利益牺牲学习或名声",
    "官印相生": "按规矩做事反而得到托举",
    "天克地冲": "干支两头同时相冲，变动剧烈",
    "伏吟": "同一组干支重复出现，事情反复",
    "反吟": "干支对冲式的重复，来回折腾",
    "三刑": "三方互相消耗，容易卡在人际摩擦里",
    "羊刃": "冲劲极大、也容易伤到自己",
    "枭神": "多思多虑的偏印",
    "月令": "出生节气所在的月份，定格局的基准",
    "用神": "对这张盘最有帮助的那个五行",
    "忌神": "对这张盘最容易拖后腿的那个五行",
    "日主": "代表你自己的那个天干",
    "身弱": "自身力量偏弱，扛不住太多消耗",
    "身强": "自身力量偏旺，适合主动出击",
    "中和": "不强不弱，看具体年份再定",
    "藏干": "地支里藏着的天干",
    "纳音": "六十甲子的另一套五行叫法",
    "大运": "八字里每十年一段的运程",
    "流年": "当前这一年的干支与影响",
    "起运": "开始走大运的岁数",
    "交运": "换到下一段大运的时刻",
    "本气": "地支里最主要的那一个藏干",
    "透干": "藏在地支里的字在天干上出现了",
    "通根": "天干在地支里找到同类支撑",
    "得令": "出生月份正好帮扶日主",
    "失令": "出生月份不帮扶日主",
    "刑冲合害": "地支之间的四类关系：刑、冲、合、害",
    "天干": "上面那一排字，共十个",
    "地支": "下面那一排字，共十二个",
    "四柱": "年月日时四组干支",
    "顺行": "大运按天干地支顺序往后排",
    "逆行": "大运按天干地支顺序往前排",
    "节气": "太阳走到固定位置的日子，换月以它为界",
}

# 十神：八字解读里出现频率最高的一层黑话
_BAZI_SHISHEN: dict[str, str] = {
    "比肩": "与你同类的力量，代表同伴与自我",
    "劫财": "同类的竞争面，代表分走与争夺",
    "食神": "创造与享受的输出，温和那一面",
    "伤官": "表达与突破的输出，锋利那一面",
    "偏财": "流动的、非固定的钱与机会",
    "正财": "稳定的、可预期的收入",
    "七杀": "高压与竞争，逼你变强也逼你紧",
    "正官": "规则与责任，代表职位和约束",
    "偏印": "非主流的思考方式，多思多虑",
    "正印": "被照顾、被支持、学习与庇护",
}

_BAZI_PATTERN: dict[str, str] = {
    "正官格": "以规则与责任为骨架的盘",
    "七杀格": "以高压与竞争为骨架的盘",
    "正财格": "以稳定收入为骨架的盘",
    "偏财格": "以流动机会为骨架的盘",
    "正印格": "以学习与庇护为骨架的盘",
    "偏印格": "以非主流思考为骨架的盘",
    "食神格": "以创造与享受为骨架的盘",
    "伤官格": "以表达与突破为骨架的盘",
    "月令比肩格": "以同辈与自主为骨架的盘",
    "月令劫财格": "以竞争与分割为骨架的盘",
    "建禄格": "日主坐禄，自身有底气的盘",
    "羊刃格": "日主过刚，冲劲与风险都大的盘",
}

# 五行：读者能懂字面，但不懂"它在这套系统里代表什么"
_WUXING: dict[str, str] = {
    "木": "生长、扩张、规划的那股力",
    "火": "表达、热度和被看见的那股力",
    "土": "承载、稳定、慢慢累积的那股力",
    "金": "规则、边界、切割清楚的那股力",
    "水": "流动、适应、藏在暗处的那股力",
}

# 纳音：30 个名字全部派生于 lunar_python 的表，不手抄，免得漏
_NAYIN_PLAIN = "纳音名，六十甲子对干支的另一种叫法（只作附注，不单独解读）"
NAYIN_NAMES: tuple[str, ...] = tuple(dict.fromkeys(LunarUtil.NAYIN.values()))

# 节气：换月的界线，出现在口径里
JIEQI_NAMES: tuple[str, ...] = (
    "立春", "雨水", "惊蛰", "春分", "清明", "谷雨", "立夏", "小满", "芒种", "夏至",
    "小暑", "大暑", "立秋", "处暑", "白露", "秋分", "寒露", "霜降", "立冬", "小雪",
    "大雪", "冬至", "小寒", "大寒",
)

# 紫微：14 主星（每颗一句话说清"它像什么样的人/事"）
_ZIWEI_MAJOR: dict[str, str] = {
    "紫微": "当老板的那颗星，讲面子也讲格局",
    "天机": "动脑子的星，善变、会算、容易想太多",
    "太阳": "给出去的那颗星，博爱、爱表现、耗自己",
    "武曲": "跟钱和执行有关的星，硬、直接、认结果",
    "天同": "享受与和气的星，随缘、怕冲突、爱舒服",
    "廉贞": "带棱角的星，讲原则、有脾气、容易极端",
    "天府": "库房之星，稳、守成、讲排场",
    "太阴": "内敛细腻的星，重感受、重家庭、心思深",
    "贪狼": "欲望与才艺的星，会玩、会交际、要得多",
    "巨门": "口舌与思辨的星，能辩、也容易招是非",
    "天相": "辅佐与体面的星，重协调、讲形象",
    "天梁": "庇护与长辈的星，爱照顾人、也爱说教",
    "七杀": "冲锋的星，果断、敢赌、不留退路",
    "破军": "破旧立新的星，折腾、敢拆、从头再来",
}

_ZIWEI_MINOR: dict[str, str] = {
    "左辅": "帮你的贵人，多半是明面上的助力",
    "右弼": "帮你的贵人，多半是暗地里的助力",
    "文昌": "读书与表达的星，主文采、考试、条理",
    "文曲": "才艺与口才的星，主灵感、表演、灵活",
    "天魁": "白天的贵人，关键时刻有人拉你",
    "天钺": "夜里的贵人，困难时有人替你说话",
    "禄存": "守财的星，稳但保守，也带点孤独",
    "天马": "奔波与移动的星，主出行、外派、变动",
    "擎羊": "硬碰硬的刀，主冲撞、开刀、争执",
    "陀罗": "拖磨的磨，主拖延、反复、缠住不放",
    "火星": "突发的火，主急躁、突然、爆发",
    "铃星": "暗处的响，主焦虑、隐忧、惊动",
    "地空": "落空的空，主想法大过落地",
    "地劫": "被拿走的劫，主损耗、意外流失",
}

_ZIWEI_PALACE: dict[str, str] = {
    "命宫": "代表你本人的那一宫",
    "兄弟": "同辈、手足、合作关系",
    "夫妻": "伴侣与亲密关系",
    "子女": "孩子、作品、带出来的人",
    "财帛": "赚钱方式与现金流",
    "疾厄": "身体与压力反应",
    "迁移": "外出、异地、外部环境",
    "仆役": "朋友、下属、部属关系",
    "交友": "朋友、下属、部属关系",
    "事业": "工作方式与职业取向",
    "官禄": "工作方式与职业取向",
    "田宅": "房子、家底、资产",
    "福德": "精神状态、享受、内在满足",
    "父母": "长辈、上级、扶持来源",
    "身宫": "后天着力点，越活越像的那一面",
}

_ZIWEI_MISC: dict[str, str] = {
    "化禄": "能量转成「得到」：钱、机会、舒适",
    "化权": "能量转成「掌控」：权力、主导、扩张",
    "化科": "能量转成「名声」：被认可、体面、口碑",
    "化忌": "能量转成「卡住」：执念、亏欠、反复",
    "四化": "化禄/化权/化科/化忌，四类能量变化",
    "大限": "紫微里每十年一段的运程",
    "三方四正": "一个宫位加它对面的三个宫，一起看",
    "对宫": "隔着圆盘正对面的那一宫",
    "夹宫": "紧挨着某宫左右的两宫",
    "借星": "本宫无主星时，借对宫的星来看",
    "庙旺": "星落在它最有力的位置",
    "落陷": "星落在它最无力的位置",
    "亮度": "星曜在某宫的力量强弱，分庙、旺、得、利、平、不、陷七档",
    "得地": "亮度中上，星的力量还使得上",
    "利益": "亮度中下，星的力量勉强",
    "五行局": "命宫纳音定出的局，决定起运岁数",
    "水二局": "两岁起运，节奏偏慢",
    "木三局": "三岁起运，节奏中等",
    "金四局": "四岁起运，节奏中偏快",
    "土五局": "五岁起运，节奏偏稳",
    "火六局": "六岁起运，节奏偏快",
    "生年四化": "按出生年天干定下的那组四化",
}

_ASTRO_PLANET: dict[str, str] = {
    "太阳": "你想成为的样子与被看见的方式",
    "月亮": "你的情绪反应与安全感来源",
    "水星": "你怎么想、怎么说",
    "金星": "你怎么喜欢、怎么审美、怎么给",
    "火星": "你怎么行动、怎么发火",
    "木星": "你在哪里容易扩张与走运",
    "土星": "你在哪里被要求负责、也最容易怕",
    "天王星": "你在哪里突变、反叛、不走寻常路",
    "海王星": "你在哪里模糊、共情、容易自欺",
    "冥王星": "你在哪里被彻底改写、掌控与被掌控",
    "北交点": "这一世要往哪边长",
    "南交点": "你太熟、容易退回的老习惯",
}

_ASTRO_SIGN: dict[str, str] = {
    "白羊": "先冲再说，直接、要赢",
    "金牛": "要稳、要实感、认钱与身体",
    "双子": "好奇、话多、信息成瘾",
    "巨蟹": "护家、重感受、记得久",
    "狮子": "要被看见、讲尊严、爱给",
    "处女": "挑细节、讲方法、怕出错",
    "天秤": "要平衡、看关系、会权衡",
    "天蝎": "要深、要真、不肯轻放",
    "射手": "要远、要意义、坐不住",
    "摩羯": "要结果、能熬、认责任",
    "水瓶": "要独立、反常理、看群体",
    "双鱼": "要融、心软、边界模糊",
}

_ASTRO_HOUSE: dict[str, str] = {
    "第1宫": "你自己、外表、给人的第一印象",
    "第2宫": "钱、价值感、你拥有什么",
    "第3宫": "沟通、学习、身边的日常",
    "第4宫": "家、根、内在安全感",
    "第5宫": "恋爱、创作、玩乐与孩子",
    "第6宫": "工作日常、身体、习惯",
    "第7宫": "一对一关系、伴侣、合作方",
    "第8宫": "共有的钱、深层关系、生死议题",
    "第9宫": "远方、信念、高等教育",
    "第10宫": "事业、社会身份、被评价的位置",
    "第11宫": "朋友、圈子、长期愿望",
    "第12宫": "潜意识、退隐、说不清的部分",
}

_ASTRO_ASPECT: dict[str, str] = {
    "合相": "两颗星叠在一起，力量叠加",
    "对分": "两头拉扯，逼你在中间找平衡",
    "三分": "顺畅互助的角度，省力",
    "四分": "互相卡住的角度，出张力",
    "六分": "轻轻使上劲就有的机会",
}

_ASTRO_ANGLE: dict[str, str] = {
    "上升": "你给人的样子与开局方式",
    "下降": "你容易被什么样的人吸引",
    "天顶": "你在社会上的位置与目标",
    "天底": "你的根、家庭底色与退路",
}

_ASTRO_MISC: dict[str, str] = {
    "逆行": "这颗星看起来在倒着走，主题转为内省",
    "宫头": "一个宫位的起点度数",
    "容许度": "两个相位最多能差几度还算成立",
    "入庙": "星落在自己管的地盘，发挥顺畅",
    "旺相": "星落在被抬举的位置，力量好使",
    "失势": "星落在别人地盘，发挥别扭",
    "落陷": "星落在被压制的位置，力量难用",
    "合相入相位": "两颗星正在靠近，影响在加强",
    "出相位": "影响正在减弱",
    "空相": "这颗星没有接到其他星的角度",
    "基本宫": "白羊/巨蟹/天秤/摩羯：起头型",
    "固定宫": "金牛/狮子/天蝎/水瓶：撑住型",
    "变动宫": "双子/处女/射手/双鱼：调整型",
    "阳面": "外向、主动的那一面",
    "阴面": "内向、接收的那一面",
}

# 庙旺利陷：紫微与占星都用这套"星落得好不好"的分级。
# **只收两字以上**：单个"庙/旺/落/平"在中文里到处都是（"落第9宫""旺起来"），
# 单字匹配会把每一句都判成黑话——这类词只能按词形收，不能按字收。
_DIGNITY: dict[str, str] = {
    "得地": "星落在还不错的位置，发挥稳定",
    "入庙": "星落在自己最有力的位置，力量充足",
    "庙旺": "星落在有力或得力的位置",
    "旺相": "星落在得力的位置，发挥顺畅",
    "落陷": "星落在受制的位置，力量难用",
    "失势": "星落在别人地盘，发挥别扭",
    "平宫": "星落在中性位置，无功无过",
}

_TAROT: dict[str, str] = {
    "大阿卡纳": "22 张讲人生大主题的牌",
    "小阿卡纳": "56 张讲日常细节的牌",
    "权杖": "火：行动、意志、推进",
    "圣杯": "水：情感、关系、直觉",
    "宝剑": "风：思维、言语、冲突",
    "星币": "土：现实、资源、身体",
    "正位": "牌面朝上，按常态读",
    "逆位": "牌面倒置，按内化/阻滞/过头读",
    "牌阵": "牌的位置安排，位置本身有意义",
}

GLOSSARY: dict[str, dict] = {}

# 同名不同体系，第二例：`太阳`/`火星` 既是紫微的主星/辅星，也是占星的行星。
# 作为占星行星它们是日常词（不查）；作为紫微星曜它们是黑话（要翻译）。按体系分开判。
_SYSTEM_BOUND_TERMS = ("太阳", "火星", "文昌")


def _add(group: str, table: dict[str, str], *, plain_same: str | None = None) -> None:
    for term, plain in table.items():
        GLOSSARY[term] = {"plain": plain_same or plain, "group": group}


_add("八字", _BAZI_PHRASES)
_add("八字", _BAZI_SHISHEN)
_add("八字", _BAZI_PATTERN)

_add("八字", {name: _NAYIN_PLAIN for name in NAYIN_NAMES})
_add("八字", {name: "节气名，换月以它为界" for name in JIEQI_NAMES})
_add("紫微", _ZIWEI_MAJOR)
_add("紫微", _ZIWEI_MINOR)
_add("紫微", _ZIWEI_PALACE)
_add("紫微", _ZIWEI_MISC)

_add("占星", _ASTRO_HOUSE)
_add("占星", _ASTRO_ASPECT)
_add("占星", _ASTRO_ANGLE)
_add("占星", _ASTRO_MISC)
_add("紫微", _DIGNITY)
_add("塔罗", _TAROT)

for _term in _SYSTEM_BOUND_TERMS:
    if _term in GLOSSARY:
        GLOSSARY[_term]["kinds"] = ("ziwei",)

# ---------------------------------------------------------------- 不译：盘面记号

# 这些词不是黑话，是"值"：要求给每个干支/牌名都补一句白话，只会把解读写成一堆废话。
# 测试里会单独核对它们：必须**不在** GLOSSARY 里，也必须出现在这里的某个集合里。
STRUCTURAL: dict[str, str] = {
    "天干十字": "甲乙丙丁戊己庚辛壬癸——加减法式的记号，不是术语",
    "地支十二字": "子丑寅卯辰巳午未申酉戌亥——同上",
    "塔罗牌名": "78 张牌的名字本身；每张牌的关键词已在 meanings 字段里给出",
    "牌位名": "过去/现在/未来等位置名，位置含义在牌阵说明里",
}

# 降级理由与上面同源：这些是日常词而非黑话。
STRUCTURAL_TERMS: dict[str, str] = {
    **{name: "天干十字" for name in LunarUtil.GAN if name},
    **{name: "地支十二字" for name in LunarUtil.ZHI if name},
    **{name: "五行单字：日常词，字面即义" for name in ("木", "火", "土", "金", "水")},
    **{name: "行星名：日常词" for name in ("太阳", "月亮", "水星", "金星", "火星",
                                          "木星", "土星", "天王星", "海王星", "冥王星")},
    **{name: "星座名：日常词" for name in ("白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
                                          "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼")},
}

STEMS: tuple[str, ...] = tuple(s for s in LunarUtil.GAN if s)
BRANCHES: tuple[str, ...] = tuple(s for s in LunarUtil.ZHI if s)

# 白话的判定窗口：术语之后 40 字内出现白话关键词，或紧跟括号/破折号解释，视为已翻译
WINDOW = 40
_EXPLAIN_SHAPE = re.compile(r"^\s*(（|\(|——|—|:|：|即|也就是|说白了)")


def _explained(text: str, start: int, end: int, plain: str) -> bool:
    """白话在术语后面（括号/破折号解释）或前面（先说人话再点术语）都算翻译。"""
    tail = text[end:end + WINDOW]
    if _EXPLAIN_SHAPE.match(tail):
        return True
    window = text[max(0, start - WINDOW):end + WINDOW]
    keys = [k for k in re.split(r"[、，,；;]", plain) if k]
    return any(k[:4] in window or k[:3] in window for k in keys if len(k) >= 3)


_KIND_ALIAS = {"八字": "bazi", "塔罗": "tarot", "紫微": "ziwei", "星盘": "astro", "占星": "astro",
               "星座": "zodiac"}


def _kinds_of(kind: str | None) -> set[str] | None:
    """kind=None 时不过滤（审计用）；给了就只保留该体系适用的词条。"""
    if not kind:
        return None
    return {_KIND_ALIAS.get(kind, kind)}


def scan(text: str, kind: str | None = None) -> dict:
    """扫一段文本，返回 {'forbidden': [...], 'untranslated': [...]}。

    两个列表都是 `{term, reason, snippet}`，供 verify / segment_check 分别消费。
    `kind` 决定哪些"未实现概念"词条生效（同名不同体系必须分开判）。
    """
    text = text or ""
    scope = _kinds_of(kind)
    forbidden: list[dict] = []
    untranslated: list[dict] = []

    masked = text
    for phrase in FORBIDDEN_EXCEPTIONS:
        masked = masked.replace(phrase, "＿" * len(phrase))

    for term, item in FORBIDDEN.items():
        if scope is not None and scope.isdisjoint(item["kinds"]):
            continue
        idx = masked.find(term)
        while idx >= 0:
            if _assertive(text, idx):
                forbidden.append({
                    "term": term,
                    "reason": item["reason"],
                    "snippet": text[max(0, idx - 12): idx + len(term) + 12],
                })
                break
            idx = masked.find(term, idx + len(term))

    # 长词优先：`伤官见官` 命中后不再把其中的 `伤官` 再报一次，
    # 否则一条黑话会变成三条噪音，审计日志就没人看了。
    hits: list[tuple[int, int, str, str]] = []
    covered: list[tuple[int, int]] = []
    for term in sorted(GLOSSARY, key=len, reverse=True):
        item = GLOSSARY[term]
        kinds = item.get("kinds")
        if kinds and scope is not None and scope.isdisjoint(kinds):
            continue
        for m in re.finditer(re.escape(term), text):
            if any(a <= m.start() and m.end() <= b for a, b in covered):
                continue
            covered.append((m.start(), m.end()))
            hits.append((m.start(), m.end(), term, item["plain"]))

    seen: set[str] = set()
    for start, end, term, plain in sorted(hits):
        if term in seen or _explained(text, start, end, plain):
            continue  # 同一术语一段里只报一次，避免刷屏
        seen.add(term)
        untranslated.append({
            "term": term,
            "reason": f"「{term}」要用白话讲：{plain}",
            "snippet": text[start: end + WINDOW],
        })
    return {"forbidden": forbidden, "untranslated": untranslated}


def coverage() -> dict:
    """术语表自己报账：多少条、分几组、哪些是结构性记号。"""
    groups: dict[str, int] = {}
    for item in GLOSSARY.values():
        groups[item["group"]] = groups.get(item["group"], 0) + 1
    return {
        "glossary": len(GLOSSARY),
        "forbidden": len(FORBIDDEN),
        "structural": len(STRUCTURAL_TERMS),
        "groups": groups,
    }
