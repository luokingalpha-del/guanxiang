"""八卦/六十四卦的纯数据表（公有领域）。

只放"不可争议的对应关系"：经卦的三爻、五行、先后天数，六十四卦的上下卦组合，
五行生克。**放不下的东西不放**：卦辞爻辞属于内容层（docs/50 §P3），
这里只保证"算得对、可核对"。

每条数据都写了它凭什么成立，并在 tests/test_gua.py 里有用例护住。
"""

from __future__ import annotations

# --- 经卦（三爻卦） -------------------------------------------------------
# `bits` 是**自下而上**三爻，1 阳 0 阴（与画卦、与爻位编号 1–6 同向）。
# 先天八卦数：乾1 兑2 离3 震4 巽5 坎6 艮7 坤8——时间卦/数字卦取余 8 用的就是这个序。
TRIGRAMS: dict[str, dict] = {
    "乾": {"bits": (1, 1, 1), "element": "金", "image": "天", "number": 1, "symbol": "☰"},
    "兑": {"bits": (1, 1, 0), "element": "金", "image": "泽", "number": 2, "symbol": "☱"},
    "离": {"bits": (1, 0, 1), "element": "火", "image": "火", "number": 3, "symbol": "☲"},
    "震": {"bits": (1, 0, 0), "element": "木", "image": "雷", "number": 4, "symbol": "☳"},
    "巽": {"bits": (0, 1, 1), "element": "木", "image": "风", "number": 5, "symbol": "☴"},
    "坎": {"bits": (0, 1, 0), "element": "水", "image": "水", "number": 6, "symbol": "☵"},
    "艮": {"bits": (0, 0, 1), "element": "土", "image": "山", "number": 7, "symbol": "☶"},
    "坤": {"bits": (0, 0, 0), "element": "土", "image": "地", "number": 8, "symbol": "☷"},
}

TRIGRAM_BY_NUMBER: dict[int, str] = {v["number"]: k for k, v in TRIGRAMS.items()}
TRIGRAM_BY_BITS: dict[tuple[int, int, int], str] = {v["bits"]: k for k, v in TRIGRAMS.items()}

# 地支（子=1 … 亥=12）：时间卦取"年支序 + 农历月 + 农历日 + 时支序"。
BRANCHES: tuple[str, ...] = ("子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥")
BRANCH_SEQ: dict[str, int] = {name: index + 1 for index, name in enumerate(BRANCHES)}

# --- 六十四卦 -------------------------------------------------------------
# 通行本卦序 + 上卦/下卦。**上下卦的顺序不能反**：履是天泽（上乾下兑），
# 小畜是风天（上巽下乾），两者互为综卦，写反了卦名就错，而程序不会报错。
HEXAGRAM_TABLE: tuple[tuple[int, str, str, str], ...] = (
    (1, "乾", "乾", "乾"), (2, "坤", "坤", "坤"), (3, "屯", "坎", "震"), (4, "蒙", "艮", "坎"),
    (5, "需", "坎", "乾"), (6, "讼", "乾", "坎"), (7, "师", "坤", "坎"), (8, "比", "坎", "坤"),
    (9, "小畜", "巽", "乾"), (10, "履", "乾", "兑"), (11, "泰", "坤", "乾"), (12, "否", "乾", "坤"),
    (13, "同人", "乾", "离"), (14, "大有", "离", "乾"), (15, "谦", "坤", "艮"), (16, "豫", "震", "坤"),
    (17, "随", "兑", "震"), (18, "蛊", "艮", "巽"), (19, "临", "坤", "兑"), (20, "观", "巽", "坤"),
    (21, "噬嗑", "离", "震"), (22, "贲", "艮", "离"), (23, "剥", "艮", "坤"), (24, "复", "坤", "震"),
    (25, "无妄", "乾", "震"), (26, "大畜", "艮", "乾"), (27, "颐", "艮", "震"), (28, "大过", "兑", "巽"),
    (29, "坎", "坎", "坎"), (30, "离", "离", "离"), (31, "咸", "兑", "艮"), (32, "恒", "震", "巽"),
    (33, "遁", "乾", "艮"), (34, "大壮", "震", "乾"), (35, "晋", "离", "坤"), (36, "明夷", "坤", "离"),
    (37, "家人", "巽", "离"), (38, "睽", "离", "兑"), (39, "蹇", "坎", "艮"), (40, "解", "震", "坎"),
    (41, "损", "艮", "兑"), (42, "益", "巽", "震"), (43, "夬", "兑", "乾"), (44, "姤", "乾", "巽"),
    (45, "萃", "兑", "坤"), (46, "升", "坤", "巽"), (47, "困", "兑", "坎"), (48, "井", "坎", "巽"),
    (49, "革", "兑", "离"), (50, "鼎", "离", "巽"), (51, "震", "震", "震"), (52, "艮", "艮", "艮"),
    (53, "渐", "巽", "艮"), (54, "归妹", "震", "兑"), (55, "丰", "震", "离"), (56, "旅", "离", "艮"),
    (57, "巽", "巽", "巽"), (58, "兑", "兑", "兑"), (59, "涣", "巽", "坎"), (60, "节", "坎", "兑"),
    (61, "中孚", "巽", "兑"), (62, "小过", "震", "艮"), (63, "既济", "坎", "离"), (64, "未济", "离", "坎"),
)

HEXAGRAM_BY_PAIR: dict[tuple[str, str], dict] = {
    (upper, lower): {"number": number, "name": name, "upper": upper, "lower": lower}
    for number, name, upper, lower in HEXAGRAM_TABLE
}
HEXAGRAM_BY_NUMBER: dict[int, dict] = {
    number: {"number": number, "name": name, "upper": upper, "lower": lower}
    for number, name, upper, lower in HEXAGRAM_TABLE
}
HEXAGRAM_BY_NAME: dict[str, dict] = {name: entry for name, entry in
                                     ((row[1], HEXAGRAM_BY_NUMBER[row[0]]) for row in HEXAGRAM_TABLE)}

# --- 五行生克 -------------------------------------------------------------
GENERATES: dict[str, str] = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
OVERCOMES: dict[str, str] = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}


def generates(source: str, target: str) -> bool:
    return GENERATES.get(source) == target


def overcomes(source: str, target: str) -> bool:
    return OVERCOMES.get(source) == target


def trigram(name: str) -> dict:
    return TRIGRAMS[name]


def hexagram_by_name(name: str) -> dict:
    try:
        return HEXAGRAM_BY_NAME[name]
    except KeyError as error:  # pragma: no cover - 调用方只传表里的名字
        raise KeyError(f"不存在的卦名：{name}") from error


def hexagram_by_pair(upper: str, lower: str) -> dict:
    return HEXAGRAM_BY_PAIR[(upper, lower)]


def line_label(position: int, yang: bool) -> str:
    """爻题：初九/九二/六三…上六。位置 1–6（自下而上）。"""
    names = ("初", "二", "三", "四", "五", "上")
    number = "九" if yang else "六"
    if position == 1:
        return f"初{number}"
    if position == 6:
        return f"上{number}"
    return f"{number}{names[position - 1]}"
