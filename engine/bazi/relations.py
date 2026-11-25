"""八字的关系层：天干五合/相冲，地支六合/三合/三会/六冲/六害/相刑。

只回答"四柱之间发生了哪些关系"，不回答"这关系意味着什么"。
四柱固定四个位置（年/月/日/时），所以这里是 4 选 2 的穷举——没有近似。

口径声明（写进 `ruleset.relations_source`）：
- 天干五合：甲己合土、乙庚合金、丙辛合水、丁壬合木、戊癸合火
- 天干相冲：甲庚、乙辛、丙壬、丁癸（戊己居中不冲；通行口径，另有一派算戊己冲，本盘不用）
- 地支六合：子丑土、寅亥木、卯戌火、辰酉金、巳申水、午未土
- 地支三合：申子辰水、亥卯未木、寅午戌火、巳酉丑金
- 地支三会：寅卯辰木、巳午未火、申酉戌金、亥子丑水
- 地支六冲：子午、丑未、寅申、卯酉、辰戌、巳亥
- 地支六害：子未、丑午、寅巳、卯辰、申亥、酉戌
- 地支相刑：寅巳申（无恩之刑）、丑戌未（恃势之刑）、子卯（无礼之刑）、
  辰午酉亥自刑。刑的口径各派有出入：本盘只判"同组出现两个以上即构成"，
  不细到"谁刑谁"的单向关系——单向刑各家不一，硬判会变成编造。

半合、拱合、暗合、合化成立与否，本盘**不算**（见 OUT_OF_SCOPE）。
"""

from __future__ import annotations

PILLAR_ORDER = ("year", "month", "day", "time")
PILLAR_LABEL = {"year": "年", "month": "月", "day": "日", "time": "时"}

GAN_HE = {frozenset("甲己"): "土", frozenset("乙庚"): "金",
          frozenset("丙辛"): "水", frozenset("丁壬"): "木",
          frozenset("戊癸"): "火"}
GAN_CHONG = (frozenset("甲庚"), frozenset("乙辛"),
             frozenset("丙壬"), frozenset("丁癸"))

ZHI_LIUHE = {frozenset("子丑"): "土", frozenset("寅亥"): "木",
             frozenset("卯戌"): "火", frozenset("辰酉"): "金",
             frozenset("巳申"): "水", frozenset("午未"): "土"}
ZHI_SANHE = {("申", "子", "辰"): "水", ("亥", "卯", "未"): "木",
             ("寅", "午", "戌"): "火", ("巳", "酉", "丑"): "金"}
ZHI_SANHUI = {("寅", "卯", "辰"): "木", ("巳", "午", "未"): "火",
              ("申", "酉", "戌"): "金", ("亥", "子", "丑"): "水"}
ZHI_CHONG = (frozenset("子午"), frozenset("丑未"), frozenset("寅申"),
             frozenset("卯酉"), frozenset("辰戌"), frozenset("巳亥"))
ZHI_HAI = (frozenset("子未"), frozenset("丑午"), frozenset("寅巳"),
           frozenset("卯辰"), frozenset("申亥"), frozenset("酉戌"))

# 三刑：组内出现两个以上即成立
ZHI_XING_GROUPS = (
    (("寅", "巳", "申"), "无恩之刑"),
    (("丑", "戌", "未"), "恃势之刑"),
    (("子", "卯"), "无礼之刑"),
)
SELF_XING = ("辰", "午", "酉", "亥")

OUT_OF_SCOPE = (
    "半合（如申子、子辰）、拱合、暗合（如子巳）",
    "合化成立与否（化气需月令与时序条件，本盘只报'有合'，不报'化成了'）",
    "天干戊己相冲（另一派口径，本盘不用）",
    "刑的单向关系（如'寅刑巳'），各派不一，本盘只判'同组出现'",
)


def _item(pillar: str, char: str) -> dict:
    return {"pillar": pillar, "label": PILLAR_LABEL[pillar], "char": char}


def _join(items: list[dict], kind: str) -> str:
    """把「年干甲、日干己」这种连接写成可读文本（避开嵌套 f-string）。"""
    parts = []
    for item in items:
        parts.append(item["label"] + kind + item["char"])
    return "、".join(parts)


def _present(pillars: dict, field: str) -> list[tuple[str, str]]:
    out = []
    for key in PILLAR_ORDER:
        value = (pillars.get(key) or {}).get(field)
        if value:
            out.append((key, value))
    return out


def _pairs(pillars: dict, field: str, table, kind: str,
           *, with_hua: bool) -> list[dict]:
    """两支/两干之间的关系（六合/六冲/六害/天干五合/相冲）。"""
    out = []
    present = _present(pillars, field)
    unit = "支" if field == "zhi" else "干"
    for i in range(len(present)):
        for j in range(i + 1, len(present)):
            (k1, c1), (k2, c2) = present[i], present[j]
            key = frozenset((c1, c2))
            if key not in table:
                continue
            hua = table[key] if with_hua else None
            items = [_item(k1, c1), _item(k2, c2)]
            tail = f"，化{hua}" if hua else ""
            out.append({
                "type": kind,
                "pair": c1 + c2,
                "hua": hua,
                "at": items,
                "text": _join(items, unit) + kind + tail,
            })
    return out


def _groups(pillars: dict, table, kind: str) -> list[dict]:
    """三支成局（三合/三会）：三支齐了才算，缺一不成局。"""
    present = _present(pillars, "zhi")
    by_char: dict[str, list[str]] = {}
    for key, char in present:
        by_char.setdefault(char, []).append(key)
    out = []
    for group, hua in table.items():
        if not all(char in by_char for char in group):
            continue
        members = [(key, char) for char in group for key in by_char[char]]
        members.sort(key=lambda kv: PILLAR_ORDER.index(kv[0]))
        items = [_item(k, c) for k, c in members]
        out.append({
            "type": kind,
            "group": "".join(group),
            "hua": hua,
            "at": items,
            "text": _join(items, "支") + kind + "成局，化" + hua,
        })
    return out


def _xing(pillars: dict) -> list[dict]:
    present = _present(pillars, "zhi")
    by_char: dict[str, list[str]] = {}
    for key, char in present:
        by_char.setdefault(char, []).append(key)
    out = []
    for group, name in ZHI_XING_GROUPS:
        hits = [char for char in group if char in by_char]
        if len(hits) < 2:
            continue
        members = [(key, char) for char in hits for key in by_char[char]]
        members.sort(key=lambda kv: PILLAR_ORDER.index(kv[0]))
        items = [_item(k, c) for k, c in members]
        out.append({
            "type": name,
            "group": "".join(group),
            "at": items,
            "text": _join(items, "支") + "构成" + name,
        })
    for char in SELF_XING:
        keys = by_char.get(char, [])
        if len(keys) < 2:
            continue
        items = [_item(k, char) for k in keys]
        out.append({
            "type": "自刑",
            "group": char * 2,
            "at": items,
            "text": _join(items, "支") + "自刑",
        })
    return out


def relations(pillars: dict) -> dict:
    """四柱之间的关系全集。`pillars` 为 engine 的支柱结构（含 `gan`/`zhi`）。"""
    none_table = {k: None for k in ZHI_CHONG}
    hai_table = {k: None for k in ZHI_HAI}
    return {
        "gan": {
            "he": _pairs(pillars, "gan", GAN_HE, "五合", with_hua=True),
            "chong": _pairs(pillars, "gan", {k: None for k in GAN_CHONG},
                            "相冲", with_hua=False),
        },
        "zhi": {
            "liuhe": _pairs(pillars, "zhi", ZHI_LIUHE, "六合", with_hua=True),
            "sanhe": _groups(pillars, ZHI_SANHE, "三合"),
            "sanhui": _groups(pillars, ZHI_SANHUI, "三会"),
            "chong": _pairs(pillars, "zhi", none_table, "六冲", with_hua=False),
            "hai": _pairs(pillars, "zhi", hai_table, "六害", with_hua=False),
            "xing": _xing(pillars),
        },
    }