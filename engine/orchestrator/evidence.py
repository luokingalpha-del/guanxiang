"""把锚点翻成"人话依据"（溯源层）。

读者点开一张卡的「盘面依据」时，不该看到 `[占星.行星.月亮.宫位=7]` 这种方括号原文。
要看到的是：「西方本命盘 · 月亮 · 第 7 宫 · 容许度 1.2° 入相」。

**由后端算**，理由：
- 容许度、入相/出相只存在于完整盘面（`chart["aspects"]`），SSE 的卡片 payload 里没有，
  前端算不出来；
- 字段名的中文口径与本产品其它地方（报告、导出、三盘一瞥）必须一致，
  放两处迟早对不上（docs/39 那类静默错）。

缺什么就少显示什么：**不编**一个容许度出来——占星没有外部真值可对，
可追溯性就是读者唯一能抓住的东西。
"""

from __future__ import annotations

import re

ANCHOR_RE = re.compile(r"^\[(?P<prefix>[^.\]]+)\.(?P<path>[^=\]]+)=(?P<value>[^\]]*)\]$")

SYSTEM_LABEL = {"八字": "八字", "紫微": "紫微斗数", "星盘": "西方本命盘",
                "占星": "西方本命盘", "星座": "太阳星座", "塔罗": "塔罗",
                "合盘": "合盘", "KB": "知识库"}

# 只翻译出现频率高的末段，翻不出就原样保留（英文键比乱猜中文安全）
FIELD_LABEL = {
    "日主": "日主", "强弱": "身强弱", "格局": "格局", "喜用": "喜用神",
    "大运": "大运", "流年": "流年", "干支": "干支", "十神": "十神",
    "藏干": "藏干", "纳音": "纳音",
    "月亮": "月亮", "太阳": "太阳", "上升": "上升", "天顶": "天顶",
    "宫位": "宫位", "星座": "星座", "相位": "相位", "元素": "元素",
    "命宫": "命宫", "主星": "主星", "四化": "四化", "五行局": "五行局",
    "夫妻": "夫妻宫", "官禄": "官禄宫", "财帛": "财帛宫", "田宅": "田宅宫",
}

KIND_OF = {"八字": "bazi", "紫微": "ziwei", "星盘": "astro", "占星": "astro"}

# 人话翻译：读者点开「盘面依据」，看到的不能只是「水星 · 土星 · 四分」。
# 这里只解释**术语本身**（确定性事实），不解释"这对你意味着什么"——
# 后者是解读，归模型；两者混在一起就成了"公式套出你的性格"（docs/55 §6）。
PLAIN_FIELD = {
    "太阳": "太阳＝你想成为什么样的人",
    "月亮": "月亮＝你想要什么、怎么被安抚",
    "水星": "水星＝你怎么想、怎么说",
    "金星": "金星＝你觉得什么好看、什么值得",
    "火星": "火星＝你怎么起手、怎么生气",
    "木星": "木星＝你在哪里敢放大",
    "土星": "土星＝你在哪里设限、哪里慢熟",
    "上升": "上升＝你进门时的样子",
    "天顶": "天顶＝你希望被看见的位置",
    "日主": "日主＝你自己的底色",
    "主星": "命宫主星＝你在别人眼里的样子",
    "命宫": "命宫＝你的性格底子与身位",
    "夫妻": "夫妻宫＝你怎么看亲密关系",
    "官禄": "官禄宫＝你怎么看事业位置",
    "财帛": "财帛宫＝你怎么看钱",
    "田宅": "田宅宫＝你怎么安顿自己的窝",
}
PLAIN_ASPECT = {
    "合相": "合相（0°）＝两件事绑在一起，分不开",
    "四分": "刑（90°）＝两股力气互相顶，需要有人先让一步",
    "对分": "冲（180°）＝两头拉你，容易同时答应又反悔",
    "三分": "拱（120°）＝顺手，几乎不费力",
    "六分": "六分（60°）＝机会型配合，要主动才用得上",
}
# 宫位：只给"这一宫管什么"，不给吉凶（吉凶是解读，不归这张表）
PLAIN_HOUSE = {
    "1": "第 1 宫＝你给人的第一印象", "2": "第 2 宫＝你怎么看待自己的东西",
    "3": "第 3 宫＝你日常怎么说、怎么学", "4": "第 4 宫＝你回到家的样子",
    "5": "第 5 宫＝你怎么玩、怎么表达喜欢", "6": "第 6 宫＝你怎么做事、怎么照顾人",
    "7": "第 7 宫＝一对一的关系", "8": "第 8 宫＝你怎么面对共享与失去",
    "9": "第 9 宫＝你在哪里想得更远", "10": "第 10 宫＝你要被看见的位置",
    "11": "第 11 宫＝你在什么人群里自在", "12": "第 12 宫＝你独自消化什么",
}
PLAIN_GUA = {
    "体用": "体用＝你（体）与这件事（用）谁在推谁",
    "本卦": "本卦＝这件事现在的样子",
    "互卦": "互卦＝它内部正在发生什么",
    "变卦": "变卦＝它往下走会变成什么",
    "动爻": "动爻＝这件事的着力点",
}


def _plain(path: str, value: str, prefix: str = "") -> str:
    """短句人话。只翻译术语，不替读者下结论；翻不出就返回空串（不猜）。

    相位类锚点要**三样都翻**：两颗星各自管什么 + 这个相位是什么关系。
    只翻一颗星就成了"你以为的依据"——读者点开看见「水星 · 相位 · 土星」却不知道
    这三段合起来在说什么，比不展开更伤信任（docs/55 §6）。
    """
    parts = [part for part in path.split(".") if part]
    pieces: list[str] = []
    for part in parts:
        text = PLAIN_FIELD.get(part)
        if text and text not in pieces:
            pieces.append(text)
        if part == "宫位" and value in PLAIN_HOUSE:
            pieces.append(PLAIN_HOUSE[value])
    aspect = PLAIN_ASPECT.get(value)
    if aspect:
        pieces.append(aspect)
    if prefix == "卦" and parts:
        gua = PLAIN_GUA.get(parts[-1], "")
        if gua and gua not in pieces:
            pieces.append(gua)
    return "；".join(pieces)


def _field(path: str) -> str:
    parts = [part for part in path.split(".") if part]
    if not parts:
        return path
    tail = FIELD_LABEL.get(parts[-1])
    if tail:
        return " · ".join([*(FIELD_LABEL.get(part, part) for part in parts[:-1]), tail]) \
            if len(parts) > 1 else tail
    return " · ".join(FIELD_LABEL.get(part, part) for part in parts)


def _aspect_detail(anchor_path: str, chart: dict) -> str:
    """相位类锚点补上容许度与入相/出相。没有相位表就返回空串。"""
    aspects = chart.get("aspects") or []
    if not isinstance(aspects, list) or not aspects:
        return ""
    keys = [part for part in anchor_path.split(".") if part]
    for aspect in aspects:
        if not isinstance(aspect, dict):
            continue
        names = {aspect.get("a"), aspect.get("b")}
        if not (names & set(keys)):
            continue
        orb = aspect.get("orb")
        if orb is None:
            continue
        applying = aspect.get("applying")
        direction = "" if applying is None else (" · 入相" if applying else " · 出相")
        return f"容许度 {float(orb):.1f}°{direction}"
    return ""


def explain(anchors: list[str], charts: dict | None = None) -> list[dict]:
    """锚点 → `[{system, field, value, detail}]`。解析不了的锚点跳过，不猜。"""
    charts = charts or {}
    rows: list[dict] = []
    for anchor in anchors or []:
        match = ANCHOR_RE.match((anchor or "").strip())
        if not match:
            continue
        prefix, path, value = match.group("prefix"), match.group("path"), match.group("value")
        chart = charts.get(KIND_OF.get(prefix, "")) or {}
        pieces = [_plain(path, value, prefix), _aspect_detail(path, chart) if chart else ""]
        detail = "；".join(piece for piece in pieces if piece)
        rows.append({"system": SYSTEM_LABEL.get(prefix, prefix),
                     "field": _field(path),
                     "value": value.replace(",", " · "),
                     "detail": detail})
    return rows
