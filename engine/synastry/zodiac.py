"""星座合盘：两个太阳星座的交叉事实。

和 `engine/synastry/engine.py`（生辰合盘）分开写，理由和那里一致、但更硬：
**这里没有任何"盘"可排**。星座模式只取太阳落座一个位置，十二分之一的精度；
两个人各给一个星座，能算的只有星座距离、元素、形态、阴阳四件事。
如果把它塞进生辰合盘的分支里，`_astro_section`、跨盘相位、夫妻宫这些字段
全都要挂 null，然后下游还得处处判空——那不是复用，是把两套精度混成一套。

所以这个模块的第一责任是**声明自己算不了什么**（`RULESET["not_computed"]`），
第二责任才是把能算的四件事算准。
"""

from __future__ import annotations

from engine.zodiac.knowledge import SIGNS

RULESET = {
    "engine": "zodiac-diff",
    # 同 engine/synastry/engine.py：键名统一为 `engine_version`，值不因改名而升。
    "engine_version": "1.0.0",
    "upstream": "无外部实现。星座属性复用 engine/zodiac/knowledge.py 的 SIGNS 表。",
    "scope": "两个太阳星座的交叉：星座距离与相位角、四元素关系、三形态、阴阳",
    "not_computed": [
        "月亮与上升（需要出生时刻，太阳星座不含）",
        "宫位与宫主星（需要出生地与精确时点）",
        "跨盘相位的容许度（星座只有 1/12 精度，30° 一格，没有度数可容差）",
        "行运与时机（本模块不读时钟）",
    ],
    "reproduce": "build_zodiac_synastry('白羊', '天秤') —— 纯查表，读数与日期无关",
}

# 顺序即黄道顺序，星座距离直接由下标差算。
ORDER = ("白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
         "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼")

# 元素关系：与生辰合盘同一张表（engine/synastry/engine.py:ELEMENT_AFFINITY），
# 同元素单独一条——那张表只覆盖异元素对，自己与自己不在里面。
ELEMENT_AFFINITY = {
    frozenset(("火", "风")): ("互助", "火借风势：一方点火，一方把火送出去"),
    frozenset(("土", "水")): ("互助", "水土相润：一方成形，一方供住"),
    frozenset(("火", "水")): ("摩擦", "火水相激：热度常被情绪浇灭"),
    frozenset(("风", "土")): ("摩擦", "风土相滞：想法落地慢，或落地后没了想法"),
    frozenset(("火", "土")): ("需落地", "火土：火有热、土有形，缺的是把热变成形的那一步"),
    frozenset(("风", "水")): ("需容器", "风水：情绪与言语都多，缺的是一句能收住的话"),
}
SAME_ELEMENT = ("同元素", "同元素：语言相近，容易一拍即合，也容易一起忽略同一件事")
ELEMENT_BASIS = "传统四元素相性（火风、水土互助；火水、风土摩擦）"

# 角度 → 相位名。星座只有 30° 一格，所以相位是**整格**的，没有容许度。
ANGLE_TO_ASPECT = {
    0: "合相", 30: "无", 60: "六分", 90: "四分", 120: "三分",
    150: "无", 180: "对分",
}

ASPECT_FAMILY = {"合相": "hard", "对分": "hard", "四分": "hard",
                 "三分": "soft", "六分": "soft", "无": "none"}

POLARITY = {"火": "阳", "风": "阳", "土": "阴", "水": "阴"}

MODALITY_NOTE = {
    ("基本", "基本"): "两个都发起：不缺开端，缺收尾",
    ("固定", "固定"): "两个都坚持：不缺立场，缺让步",
    ("变动", "变动"): "两个都调整：不缺适应，缺定下来",
    ("基本", "固定"): "一个发起、一个撑住：推进节奏容易一快一慢",
    ("基本", "变动"): "一个发起、一个转向：想法多，落点漂",
    ("固定", "变动"): "一个撑住、一个转向：稳的嫌变的不定，变的嫌稳的不动",
}


def _sign(name: str) -> dict:
    facts = SIGNS.get(name)
    if facts is None:
        raise ValueError(f"没有这个星座：{name}")
    return facts


def _element_relation(a: str, b: str) -> tuple[str, str]:
    if a == b:
        return SAME_ELEMENT
    return ELEMENT_AFFINITY[frozenset((a, b))]


def _modality_relation(a: str, b: str) -> tuple[str, str]:
    label = "同形态" if a == b else "异形态"
    note = MODALITY_NOTE.get((a, b)) or MODALITY_NOTE[(b, a)]
    return label, note


def _polarity_relation(a: str, b: str) -> tuple[str, str]:
    if a == b:
        return "同极性", (f"同属{a}：对「怎样才算回应」的默认期待一致，"
                          "偏差小，也容易一起漏看另一面")
    return "异极性", f"{a}对{b}：一方先要推动，一方先要接住，节奏本身就不同"


def build_zodiac_synastry(a: str, b: str, *, labels: tuple[str, str] = ("甲方", "乙方")) -> dict:
    """两个人的太阳星座交叉。确定性的：同样的输入永远同样的输出，不读时钟。"""
    facts_a, facts_b = _sign(a), _sign(b)
    steps = (ORDER.index(b) - ORDER.index(a)) % 12
    angle = steps * 30
    # 相位看的是**较短的那段弧**：甲在乙前面 7 格，与乙在甲前面 5 格是同一段 150°。
    # 不取短弧的话角度会到 210°/330°，任何一个相位表都不认（实测 KeyError: 210）。
    separation = min(angle, 360 - angle)
    aspect = ANGLE_TO_ASPECT[separation]
    element_label, element_note = _element_relation(facts_a["element"], facts_b["element"])
    modality_label, modality_note = _modality_relation(facts_a["modality"], facts_b["modality"])
    polarity_label, polarity_note = _polarity_relation(
        POLARITY[facts_a["element"]], POLARITY[facts_b["element"]])

    parties = []
    for label, sign_name, facts in ((labels[0], a, facts_a), (labels[1], b, facts_b)):
        parties.append({
            "label": label,
            "sign": sign_name,
            "element": facts["element"],
            "modality": facts["modality"],
            "polarity": POLARITY[facts["element"]],
            "ruler": facts["ruler"],
            "season": facts["season"],
        })

    differences = [
        {"item": "星座距离", "a_value": a, "b_value": b,
         "relation": f"{steps} 格 / 相距 {separation}°",
         "note": f"逆时针从甲数到乙是 {angle}°，相位按较短那段弧算（{separation}°）"},
        {"item": "相位", "a_value": "—", "b_value": aspect,
         "relation": ASPECT_FAMILY[aspect], "note": "整格相位，没有容许度"},
        {"item": "元素", "a_value": facts_a["element"], "b_value": facts_b["element"],
         "relation": element_label, "note": element_note},
        {"item": "形态", "a_value": facts_a["modality"], "b_value": facts_b["modality"],
         "relation": modality_label, "note": modality_note},
        {"item": "阴阳", "a_value": POLARITY[facts_a["element"]],
         "b_value": POLARITY[facts_b["element"]],
         "relation": polarity_label, "note": polarity_note},
        {"item": "守护星", "a_value": facts_a["ruler"], "b_value": facts_b["ruler"],
         "relation": "同主" if facts_a["ruler"] == facts_b["ruler"] else "异主",
         "note": "同主星的星座关注点相近，但解释方式仍看个人盘"},
    ]

    warnings = []
    edge = []
    for sign_name, facts in ((a, facts_a), (b, facts_b)):
        begin, end = facts["begin"], facts["end"]
        edge.append(f"{sign_name}：{begin[0]:02d}-{begin[1]:02d}—{end[0]:02d}-{end[1]:02d}")
    warnings.append("星座由日期区间查表得到，边界日（换座当天）出生需按本命盘核对；"
                    "区间：" + "，".join(edge))

    return {
        "chart_source": "zodiac-table",
        "ruleset": RULESET,
        # 与生辰合盘同一条承诺：不给分数。差别在于这里的理由更硬——
        # 只有 1/12 精度的两格数据，任何"匹配度"都只是把四件事压成一个数。
        "score": None,
        "score_absent_reason": (
            "星座模式只有太阳落座一个位置（1/12 精度），两个人各一格。"
            "把星座距离、元素、形态、阴阳压成一个分数，等于用一个自己编的权重"
            "去盖住四项各自都能核对的事实；而且这个分数没有外部真值、无法证伪。"
        ),
        "parties": parties,
        "distance": {"steps": steps, "angle": angle, "separation": separation,
                     "aspect": aspect, "family": ASPECT_FAMILY[aspect]},
        "element": {"a": facts_a["element"], "b": facts_b["element"],
                    "relation": element_label, "note": element_note,
                    "basis": ELEMENT_BASIS},
        "modality": {"a": facts_a["modality"], "b": facts_b["modality"],
                     "relation": modality_label, "note": modality_note},
        "polarity": {"a": POLARITY[facts_a["element"]],
                     "b": POLARITY[facts_b["element"]],
                     "relation": polarity_label, "note": polarity_note},
        "differences": differences,
        "absent": ["月亮", "上升", "宫位", "跨盘度数"],
        "warnings": warnings,
    }


def summary_line(result: dict) -> str:
    """一句话摘要：给卡片用，不带任何判断词。"""
    parties = result["parties"]
    distance = result["distance"]
    return (f"{parties[0]['label']} {parties[0]['sign']}　×　"
            f"{parties[1]['label']} {parties[1]['sign']}｜"
            f"{distance['steps']} 格 {distance['angle']}°（{distance['aspect']}）｜"
            f"元素 {result['element']['relation']}")
