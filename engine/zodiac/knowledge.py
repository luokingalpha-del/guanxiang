"""十二星座的结构化事实（不是"排盘"，是知识库）。

定位必须说清楚：**这里没有星历、没有计算**。太阳星座是按固定日期区间查表，
其余字段是星座的传统属性。所以"星座通用解读"由代码给出事实、由模型组织语言，
不存在"模型心算星盘"的问题。

它和本命盘的区别，页面和提示词里都要显式声明，不能混为一谈：
星座 = 太阳落座（只有 1 个位置，1/12 的精度）；本命盘 = 十大行星 + 十二宫 + 相位。
"""

from __future__ import annotations

# 起始日（含）按公历；太阳换座的真实时刻每年差几小时，这里用通行日期区间，
# 边界日出生的用户会被明确提示「边界日建议按本命盘核对」。
SIGNS: dict[str, dict] = {
    "白羊": {"begin": (3, 21), "end": (4, 19), "element": "火", "modality": "基本",
             "ruler": "火星", "season": "春分—谷雨",
             "traits": ["先做后想", "直接", "恢复快"],
             "blindspot": "把「等一等」当成退缩，容易用冲劲掩盖没想清"},
    "金牛": {"begin": (4, 20), "end": (5, 20), "element": "土", "modality": "固定",
             "ruler": "金星", "season": "谷雨—小满",
             "traits": ["稳得住", "感官敏锐", "说到做到"],
             "blindspot": "确定感攒太久才动，机会窗口关了才发现"},
    "双子": {"begin": (5, 21), "end": (6, 21), "element": "风", "modality": "变动",
             "ruler": "水星", "season": "小满—夏至",
             "traits": ["反应快", "会表达", "兴趣广"],
             "blindspot": "同时开太多口子，每个都只挖了一铲"},
    "巨蟹": {"begin": (6, 22), "end": (7, 22), "element": "水", "modality": "基本",
             "ruler": "月亮", "season": "夏至—大暑",
             "traits": ["记得住细节", "护人", "会营造氛围"],
             "blindspot": "把「没安全感」当成对方的问题，回避直接确认"},
    "狮子": {"begin": (7, 23), "end": (8, 22), "element": "火", "modality": "固定",
             "ruler": "太阳", "season": "大暑—处暑",
             "traits": ["撑得住场面", "有感染力", "愿意担责"],
             "blindspot": "把「被认可」当成推进力，没人看就容易停手"},
    "处女": {"begin": (8, 23), "end": (9, 22), "element": "土", "modality": "变动",
             "ruler": "水星", "season": "处暑—秋分",
             "traits": ["拆得细", "标准高", "改得动"],
             "blindspot": "用「还没准备好」拖住交付，完美成为不开始的理由"},
    "天秤": {"begin": (9, 23), "end": (10, 23), "element": "风", "modality": "基本",
             "ruler": "金星", "season": "秋分—霜降",
             "traits": ["看得见两边", "会协调", "审美准"],
             "blindspot": "为了不让谁难受而拖着不定，最后所有人都难受"},
    "天蝎": {"begin": (10, 24), "end": (11, 22), "element": "水", "modality": "固定",
             "ruler": "火星/冥王星", "season": "霜降—小雪",
             "traits": ["看得穿", "扛得住压力", "一旦决定就到底"],
             "blindspot": "把「不表态」当筹码，信息捂着反而失去主动"},
    "射手": {"begin": (11, 23), "end": (12, 21), "element": "火", "modality": "变动",
             "ruler": "木星", "season": "小雪—冬至",
             "traits": ["看得远", "敢试", "恢复弹性好"],
             "blindspot": "把「还有别的可能」当退路，手上这个就不深耕"},
    "摩羯": {"begin": (12, 22), "end": (1, 19), "element": "土", "modality": "基本",
             "ruler": "土星", "season": "冬至—大寒",
             "traits": ["能熬", "会算账", "认长期"],
             "blindspot": "把「再等等看」当稳妥，回报周期被自己拉长"},
    "水瓶": {"begin": (1, 20), "end": (2, 18), "element": "风", "modality": "固定",
             "ruler": "土星/天王星", "season": "大寒—雨水",
             "traits": ["看得清结构", "不被裹挟", "点子新"],
             "blindspot": "用「我不一样」当护城河，把协作当成妥协"},
    "双鱼": {"begin": (2, 19), "end": (3, 20), "element": "水", "modality": "变动",
             "ruler": "木星/海王星", "season": "雨水—春分",
             "traits": ["共情准", "想象丰富", "能接住情绪"],
             "blindspot": "把「感受」当事实，边界模糊到替别人承担"},
}

ORDER = ("白羊", "金牛", "双子", "巨蟹", "狮子", "处女", "天秤", "天蝎",
         "射手", "摩羯", "水瓶", "双鱼")


def sign_of(month: int, day: int) -> str | None:
    """公历日期 → 太阳星座。纯查表，无天文计算。"""
    for name in ORDER:
        begin, end = SIGNS[name]["begin"], SIGNS[name]["end"]
        if begin <= end:
            if begin <= (month, day) <= end:
                return name
        elif (month, day) >= begin or (month, day) <= end:   # 跨年的摩羯
            return name
    return None


def facts(sign: str, month: int | None = None, day: int | None = None) -> dict | None:
    """星座事实表。给了月/日就带上**交界日**判断。

    为什么要放在这里：交界日的提示原来只在解读流程里以一条 `note` 事件出现，
    用户点开星座面板看到的是"你是金牛"，看不到"这天太阳可能已经换座"。
    数据里对的地方对在卡片上，用户才看得见。
    """
    item = SIGNS.get(sign)
    if item is None:
        return None
    begin, end = item["begin"], item["end"]
    boundary = ""
    if month and day:
        boundary = boundary_warning(int(month), int(day))
    out = {
        "sign": sign,
        "range": f"{begin[0]:02d}-{begin[1]:02d} 至 {end[0]:02d}-{end[1]:02d}",
        "element": item["element"],
        "modality": item["modality"],
        "ruler": item["ruler"],
        "season": item["season"],
        "traits": list(item["traits"]),
        "blindspot": item["blindspot"],
        "disclaimer": ("这是太阳星座的通用解读，只有 1 个位置、1/12 的精度；"
                       "本命盘要按出生年月日时排，结论会不一样。"),
        # 交界日提示：没有就空串（不是 None，省得前端判断两种缺失）
        "boundary": boundary,
        "is_boundary": bool(boundary),
    }
    # 知识库：命中的读法、依据、反例。模型接线，不回忆（P5-37）。
    # 为什么挂在事实表上而不是在 orchestrator 里另拼一张表：谓词读的就是这张表，
    # 表在哪定义，接线就该在哪——拼在别处迟早出现"事实表改了、条目还在看旧字段"。
    out["knowledge"] = entries(out)
    return out


def entries(chart: dict) -> list[dict]:
    """把这张事实表喂给知识库，返回命中的条目（正文里 `[KB.zd.…]` 的可回指 id）。

    只有 11 个字段为什么也能挂条目：谓词只问「这张表是不是白羊」，不问行星、宫位、相位——
    那些在这条入口里**没有输入**（用户只给星座，`ReadingRequest.zodiac_sign` 之外没有出生时刻），
    所以条目也只写太阳星座能承载的那一层（`engine/knowledge/rules_zodiac.py` 的 docstring）。

    延迟导入 `engine.knowledge`：`rules_zodiac` / `match` 在导入期就会构造条目，
    而本模块被 `engine.orchestrator.oneshot` 在模块级导入；顶层 import 会把
    "知识库还没装好就先查表"这一步带进来（`engine/knowledge/direction.py` 记过同类的事）。
    """
    from engine.knowledge import match

    return match("zodiac", chart)


def boundary_warning(month: int, day: int) -> str:
    """换座当天出生的人，通用日期表可能差一天——必须提示。"""
    sign = sign_of(month, day)
    if not sign:
        return ""
    begin, end = SIGNS[sign]["begin"], SIGNS[sign]["end"]
    if (month, day) in (begin, end):
        return (f"{month} 月 {day} 日是{sign}的交界日，太阳换座的时刻每年差几小时，"
                "通用表可能偏一天；要准确得按出生时刻排本命盘。")
    return ""
