"""八字的关系层：天干五合/相冲，地支六合/三合/三会/半合/拱合/六冲/六害/相刑。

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

- 半合：**三合局只出现两支、且缺的不是中神**（中神即旺支，子午卯酉）才叫半合。
  这是**选定的一派**，通行读法，未核校原文。被排除的两种取法：
  ① "缺一支就一律叫半合"——那样寅戌（两头空、中间无神）与申子（旺支在场）同权，
     恰好把行家最在意的强弱差别抹平，本盘不取；
  ② "半合两支必须紧贴相邻柱"——四柱只有四个位置，隔一柱、隔两柱算不算近，
     各派说法不一，本盘不判贴不贴，只报"两支同见"。
- 拱合：**三合局缺的正是中神、另两支俱在**（如寅戌拱午）。这时两支本身不构成半合，
  只说明"两块拼得上、中间空着"，结构强度弱于半合。两类分开报，不合并成一条：
  合并就再也看不出"有没有中神"。
  强弱只用 `rank` 排序（半合 2 > 拱合 1），只描述结构强弱，不写吉凶断语。

暗合、合化成立与否，本盘**不算**（见 OUT_OF_SCOPE；暗合一条必须具体到取法分歧）。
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

# 三合局的「旺支」＝中神：子午卯酉。`ZHI_SANHE` 每条都把中神写在中间（`group[1]`），
# 半合与拱合只据此一条判断——表若被改乱，两类会整体颠倒，
# tests/test_bazi_relations_ext.py 有用不变量钉住这一点。
#
# 结构强度序：只用于两类补合之间的比较，不是打分，也不是吉凶。
# 三支齐的三合在 `sanhe` 里单独报，不参与这里的比较，所以只给 1 和 2，不设 3。
RANK_BANHE = 2   # 含中神
RANK_GONGHE = 1  # 缺中神

# 暗合为什么不做的完整理由。写在这个常量里而不是散在注释里：
# 它要同时进 `relations()["zhi"]["out_of_scope"]`（给模型/报告看）与人的复核，
# 也被 `engine/common/ruleset.py` 拼成 `relations_out_of_scope` 引用。
# 条目内部不写「；」——ruleset 拿它当条目分隔符，嵌进去外部就切不回原文了。
ANHE_NOTE = (
    "暗合：取法各派差异极大，本盘不列（通行读法，未核校原文）。"
    "一种按「藏干相合」穷推：只要两支的藏干之间存在天干五合就算暗合——拿引擎那份藏干表"
    "与十干的五合对穷推，66 对地支里有 30 对成立：寅丑、卯申、午亥、子巳之外，"
    "子寅、子戌、丑亥、寅午这些在合会表里毫无关系的组合也会被算进去，"
    "其中不少同时还落进半合或六合，同一对支要重复报。"
    "另一种只认固定四对（子巳、寅丑、卯申、午亥），其余一律不算。"
    "两套取法在同一张盘上出的对数差一个量级，结论自然不同。"
    "本仓库没有可核的原文影印，判不出该以哪一套为准，"
    "所以本盘不列暗合——列了就等于替用户选了一派而不声明。"
)

OUT_OF_SCOPE = (
    ANHE_NOTE,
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


def _sanhe_partial(pillars: dict) -> tuple[list[dict], list[dict]]:
    """三合局缺一支的两类弱合：含中神＝半合，缺中神＝拱合。

    为什么门槛卡在"缺一支"而不是"三支以外都算"：三合局三支齐了由 `_groups` 报三合
    （同一组关系不许报两遍）；只剩一支时连"缺"都谈不上，两支互不相干。

    为什么按中神分两类而不是都叫半合：中神在不在场，是"合有主"与"虚拱"的唯一分界。
    两类混成一条后，报告读者再也看不出寅戌与申子的差别，于是"补了半合"反而让行家更糊涂。

    重复出现（如年支子、日支子）按两支一对各报一条，与六合/六害的配对口径一致：
    这是"两支之间"的关系，出现几次就是几对。
    """
    present = _present(pillars, "zhi")
    half: list[dict] = []
    arch: list[dict] = []
    for group, hua in ZHI_SANHE.items():
        zhong = group[1]                      # 中神：表里居中的那一位（子午卯酉）
        hits = [char for char in group if any(char == seen for _, seen in present)]
        if len(hits) != 2:
            continue
        missing = next(char for char in group if char not in hits)
        ju = "".join(group) + hua + "局"
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                (k1, c1), (k2, c2) = present[i], present[j]
                # 同支自配（两个子）不是合；跨局的两支（子与卯）也不配。
                if c1 == c2 or c1 not in hits or c2 not in hits:
                    continue
                items = [_item(k1, c1), _item(k2, c2)]
                if zhong in (c1, c2):
                    kind, rank = "半合", RANK_BANHE
                    strength = "含中神" + zhong + "：合有主，弱于三支齐的三合"
                    text = (_join(items, "支") + "半合，属" + ju + "（缺" + missing
                            + "）：中神" + zhong + "在场，合有主")
                else:
                    kind, rank = "拱合", RANK_GONGHE
                    strength = "缺中神" + missing + "：两头虚拱，弱于半合"
                    text = (_join(items, "支") + "拱合，属" + ju + "（缺中神" + missing
                            + "）：两支俱在而中神空，只算拱")
                entry = {
                    "type": kind,
                    "pair": c1 + c2,
                    "group": "".join(group),
                    "missing": missing,
                    # `hua` 与三合条目同义：该局所属五行，**不是**"化成了"某五行——
                    # 合化成立与否本盘不判（见 OUT_OF_SCOPE）。
                    "hua": hua,
                    "rank": rank,
                    "strength": strength,
                    "at": items,
                    "text": text,
                }
                (half if kind == "半合" else arch).append(entry)
    return half, arch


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
    banhe, gonghe = _sanhe_partial(pillars)
    return {
        "gan": {
            "he": _pairs(pillars, "gan", GAN_HE, "五合", with_hua=True),
            "chong": _pairs(pillars, "gan", {k: None for k in GAN_CHONG},
                            "相冲", with_hua=False),
        },
        "zhi": {
            # 这六个键的字段与措辞已上线（报告总览、提示词、锚点核对都按名取用），
            # 扩展关系网时不许动它们的语义——新增一律另开键，见下面的 banhe/gonghe。
            "liuhe": _pairs(pillars, "zhi", ZHI_LIUHE, "六合", with_hua=True),
            "sanhe": _groups(pillars, ZHI_SANHE, "三合"),
            "sanhui": _groups(pillars, ZHI_SANHUI, "三会"),
            "chong": _pairs(pillars, "zhi", none_table, "六冲", with_hua=False),
            "hai": _pairs(pillars, "zhi", hai_table, "六害", with_hua=False),
            "xing": _xing(pillars),
            # 新增：三合局缺一支的两种弱合（P1-B）。空列表表示没有，不是 None。
            "banhe": banhe,
            "gonghe": gonghe,
            # 关系层的「不做清单」：不做的事必须留记录，理由要具体到取法分歧，
            # 否则下一个人只会看到"没做"，不知道是克制还是漏了。
            # 放在 zhi 里而不是 relations() 顶层，是因为顶层键集 {gan, zhi} 已被
            # 报告视图、提示词与 tests/test_bazi_relations.py 的集合断言锁死；
            # 加第三个顶层键会让既有测试直接变红，而那是本次扩展的硬约束。
            # 内容跨干跨支，读作"关系层不做清单"即可。
            "out_of_scope": list(OUT_OF_SCOPE),
        },
    }