"""盘面视图模型：把引擎产出的 JSON 映射成"能直接画"的结构。

为什么放在后端而不是前端：**十二宫落在 4×4 哪一格、三方四正是哪几个宫**，
这些是紫微的排布知识，不是样式问题。放前端等于让 UI 定义命理规则，
而且没法用 pytest 钉住。前端只做"按 row/col 摆格子"。

这一层是纯映射：不改数值、不做推算、不调模型。
"""

from __future__ import annotations

from engine.knowledge.schema import card_view
# 展示形状的单一定义处（照 `summary.tarot_cards` 的先例）：这两个函数产出的字段，
# 解读页与报告页都在用，所以视图层只搬运、不再裁一次。
from engine.orchestrator.summary import judgment_rows, yongshen_methods

# 紫微十二宫的传统 4×4 环形排布：巳午未申 在上，寅丑子亥 在下
BRANCH_GRID: dict[str, tuple[int, int]] = {
    "巳": (0, 0), "午": (0, 1), "未": (0, 2), "申": (0, 3),
    "酉": (1, 3), "戌": (2, 3), "亥": (3, 3),
    "子": (3, 2), "丑": (3, 1), "寅": (3, 0),
    "卯": (2, 0), "辰": (1, 0),
}

BRANCH_ORDER = ("子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥")
SANFANG_OFFSETS = (0, 4, 8, 6)     # 本宫、官禄、财帛、迁移（对宫）


def _stars(palace: dict, key: str) -> list[dict]:
    out = []
    for star in palace.get(key) or []:
        if isinstance(star, str):
            out.append({"name": star, "mutagen": "", "brightness": ""})
        else:
            # 亮度（庙旺得利平不陷）引擎在 engine/ziwei/constants.py::BRIGHTNESS 里算了，
            # 一直没发到前端——盘面因此看不出"同一颗星落在哪宫更亮"，这是斗数最基础的信息。
            out.append({"name": star.get("name", ""),
                        "mutagen": star.get("mutagen", ""),
                        "brightness": star.get("brightness") or ""})
    return [s for s in out if s["name"]]


def sanfang(branch: str) -> list[str]:
    """三方四正的地支（本宫 / 官禄 / 财帛 / 对宫）。"""
    if branch not in BRANCH_ORDER:
        return []
    start = BRANCH_ORDER.index(branch)
    return [BRANCH_ORDER[(start + off) % 12] for off in SANFANG_OFFSETS]


def _liunian_view(chart: dict) -> dict | None:
    """流年盘 → 视图。盘上没有 `liunian` 就返回 None，界面不画这一块。

    为什么这一步值得做：流年命宫、流年十二宫、流年四化早就算好了，也一直在给模型看
    （`prompt_view` 里有 `liunian`），但视图层从来没发出去——于是模型在报告里谈流年，
    用户在盘面上找不到对应数据。这和上一批"算出来没画"是同一类缺口。
    """
    liu = chart.get("liunian") or {}
    if not liu.get("target"):
        return None
    target = liu["target"]
    age = liu.get("age") or {}
    tai_sui = liu.get("tai_sui") or {}
    sihua = liu.get("sihua") or {}

    daxian = age.get("daxian") or {}
    range_ = daxian.get("range") or []
    daxian_label = ""
    if range_:
        daxian_label = f"{daxian.get('heavenly_stem', '')}{daxian.get('branch', '')}·{daxian.get('palace_name', '')}"

    return {
        "year_ganzhi": target.get("year_ganzhi", ""),
        "solar": target.get("solar", ""),
        "lunar": target.get("lunar", ""),
        "nominal_age": age.get("nominal"),
        "daxian": {"range": list(range_), "label": daxian_label},
        "soul": {
            "branch": tai_sui.get("branch", ""),
            "natal_palace": tai_sui.get("natal_palace_name", ""),
            "major": list(tai_sui.get("major_stars") or []),
        },
        "sihua": [
            {"kind": kind, "star": (sihua.get(kind) or {}).get("star", ""),
             "palace": (sihua.get(kind) or {}).get("palace_name") or "",
             "branch": (sihua.get(kind) or {}).get("branch") or ""}
            for kind in ("禄", "权", "科", "忌")
        ],
        # 流曜：11 颗，只随流年干支变。dict 的插入顺序就是引擎给的固定顺序，
        # 这里转成列表只是为了让前端直接 map，不必自己再排一次。
        "flow_stars": [
            {"name": name,
             "branch": (pos or {}).get("branch", ""),
             "palace": (pos or {}).get("natal_palace_name", "")}
            for name, pos in (liu.get("flow_stars") or {}).items()
        ],
        "warnings": list(liu.get("warnings") or []),
        # 口径说明跟着数据一起走：流年按农历正月初一换年，与八字立春不同。
        "note": "流年以今天为目标日，按农历正月初一换年；八字的流年按立春，年初两者可能不同。",
    }


# 宫干飞化的界面口径句。写在这里而不是直接搬 `ruleset.flying_sihua_*`：
# ruleset 是写给复现的人看的，里面点名了 JSON 字段与函数调用（`decadal_sihua(chart, limit=…)`），
# 原样上屏就是机器语法。原文另在 `_flying_view()["ruleset"]` 里整段透出，两条路都不省。
_FLYING_SECT_NOTE = (
    "这是飞星派的宫干飞化图层：看某一宫的宫干，把禄权科忌分别化到哪一宫去。"
    "它与本盘默认的三合派「生年四化」是两套读法，不能拼成一套断语——"
    "同一颗星在两层里的化可以不同，报告里谈飞化时必须写清是哪一套。"
)
_FLYING_SELF_NOTE = (
    "「自化」只作几何标记：所化之星落回起化本宫，就是自化。"
    "未区分离心自化与向心自化，也不据此判吉凶——它只说明星没离开本宫。"
)
_FLYING_DECADAL_NOTE = (
    "大限四化＝该大限所在宫的宫干起四化，星曜不随大限移动。"
    "这一层默认取「今日」虚岁所属大限，所以下面标出的虚岁与目标日期就是它的依据；"
    "换一天再看，这一块会变。复现报告时须把目标日期一并记下。"
)
_FLYING_LIUNIAN_NOTE = (
    "流年宫干飞化未做：本图层只有本命宫干与大限宫干两层。"
)


def _flying_view(chart: dict) -> dict | None:
    """宫干飞化图层 → 视图；**没这一层就返回 None**（视图里连键都不出现）。

    为什么这里只搬运不计算：飞化的落宫、大限、自化标记全都已在
    `engine/ziwei/flying.py` 里算完（盘面开启图层时存在 `chart["flying"]`）。
    视图层再算一次就是两处真相，两处迟早对不上——这个仓库在日主强弱那次
    已经吃过"视图自己取了一遍"的亏。

    为什么返回 None 而不是空壳：`/api/chart` 默认不请求这一层，
    若视图里恒有 `flying: null`，默认响应的字节就变了。界面据此显示"本次未启用"，
    并不需要后端替它撒一个空结构。
    """
    layer = chart.get("flying") or {}
    palace_sihua = layer.get("palace_sihua") or {}
    source_rows = palace_sihua.get("palaces") or []
    # 结构不全时整层不显示，而不是画一张缺行的表：
    # 少一宫的四化，读者只会读成"那一宫没有四化"，那是错误的版面。
    # 报错也不对（盘面缺一块不该 500）——退回"没有这一层"最诚实。
    if not source_rows or not all((row or {}).get("sihua") for row in source_rows):
        return None

    # 四化的固定顺序真源在引擎（禄权科忌，与 constants.SIHUA 同一序）。
    # 前端与视图层各抄一份的顺序表，迟早会和引擎漂移。
    from engine.ziwei.flying import HUA_ORDER

    def hua_list(sihua: dict) -> list[dict]:
        out = []
        for kind in HUA_ORDER:
            item = sihua.get(kind) or {}
            out.append({
                "kind": kind,
                "star": item.get("star") or "",
                # 落宫一律读引擎给的 `palace_name`：查不到时引擎写 None 而不是猜一宫，
                # 这里只把 None 换成空串让前端少写一层判空。
                "palace": item.get("palace_name") or "",
                "branch": item.get("branch") or "",
                "self_hua": bool(item.get("self_hua")),
            })
        return out

    rows = [{
        "palace": p.get("name") or "",
        "branch": p.get("branch") or "",
        "stem": p.get("heavenly_stem") or "",
        "palace_index": p.get("palace_index"),
        "hua": hua_list(p.get("sihua") or {}),
    } for p in source_rows]

    dec = layer.get("decadal_sihua") or {}
    limit = dec.get("limit") or {}
    dec_palace = dec.get("palace") or {}
    decadal = {
        # mode/target_date/nominal_age 原样透出：不传 limit 时大限随日期变，
        # 界面要能写出"这是按哪天、几岁算的"，否则这份报告明天复现不出来。
        "mode": limit.get("mode") or "",
        "target_date": limit.get("target_date"),
        "nominal_age": limit.get("nominal_age"),
        "range": list(limit.get("range") or []),
        "palace": ({"palace": dec_palace.get("name") or "",
                    "branch": dec_palace.get("branch") or "",
                    "stem": dec_palace.get("heavenly_stem") or ""}
                   if dec_palace else None),
        "hua": hua_list(dec.get("sihua") or {}),
        "warnings": [str(item) for item in dec.get("warnings") or []],
    }

    rules = {k: v for k, v in (chart.get("ruleset") or {}).items()
             if k.startswith("flying_")}
    return {
        "rows": rows,
        "missing_stars": [str(item) for item in palace_sihua.get("missing_stars") or []],
        "decadal": decadal,
        "sect_note": _FLYING_SECT_NOTE,
        "self_hua_note": _FLYING_SELF_NOTE,
        "decadal_note": _FLYING_DECADAL_NOTE,
        "liunian_note": _FLYING_LIUNIAN_NOTE,
        # 口径原文（`ruleset.flying_sihua_*`）整段透出：界面折叠在"口径原文"里，
        # 不加工也不改写——改写过的口径就不再是复现依据。
        "ruleset": rules,
    }


def ziwei_view(chart: dict) -> dict:
    core = chart.get("core") or {}
    sihua = chart.get("sihua") or {}
    star_mutagen = {star: kind for kind, star in sihua.items() if star}
    ming = next((p for p in chart.get("palaces") or [] if p.get("name") == "命宫"), None)

    cells = []
    for palace in chart.get("palaces") or []:
        branch = palace.get("branch")
        pos = BRANCH_GRID.get(branch)
        if pos is None:
            continue
        major = _stars(palace, "major_stars")
        minor = _stars(palace, "minor_stars")
        for star in major + minor:
            star["mutagen"] = star["mutagen"] or star_mutagen.get(star["name"], "")
        cells.append({
            "row": pos[0], "col": pos[1],
            "palace": palace.get("name", ""),
            "stem": palace.get("heavenly_stem", ""),
            "branch": branch,
            "major": major,
            "minor": minor,
            # 38 杂曜与长生/博士十二神：本盘都已安星（engine/ziwei/extras.py），
            # 但一直没画出来——用户看不见的深度等于没有深度。
            # 杂曜不参与四化，所以只给名字，不给 mutagen。
            "adjective": [s.get("name", "") for s in palace.get("adjective_stars") or []
                          if isinstance(s, dict) and s.get("name")],
            "changsheng": palace.get("changsheng") or "",
            "boshi": palace.get("boshi") or "",
            # 将前/岁前十二神：只按生年支定，每宫各一颗
            "jiangqian": palace.get("jiangqian") or "",
            "suiqian": palace.get("suiqian") or "",
            "decadal": (palace.get("decadal") or {}).get("range") or [],
            "is_body": bool(palace.get("is_body_palace")),
            "is_soul": palace.get("name") == "命宫",
            "sanfang": branch in sanfang(ming.get("branch", "")) if ming else False,
        })
    cells.sort(key=lambda c: (c["row"], c["col"]))
    out = {
        "cells": cells,
        "center": {
            "soul_branch": core.get("soul_branch", ""),
            "body_branch": core.get("body_branch", ""),
            "five_elements": core.get("five_elements", ""),
            "soul_palace_ganzhi": core.get("soul_palace_ganzhi", ""),
            "ziwei_branch": core.get("ziwei_branch", ""),
            "tianfu_branch": core.get("tianfu_branch", ""),
            # 命主/身主/纳音/命宫三方四正：盘面中宫一直只有五个格，其实引擎都有
            "soul_star": core.get("soul_star", ""),
            "body_star": core.get("body_star", ""),
            "soul_palace_nayin": core.get("soul_palace_nayin", ""),
            "soul_four": {
                "branches": (ming.get("surrounded") or {}).get("four_branches", "") if ming else "",
                "names": (ming.get("surrounded") or {}).get("four_names", "") if ming else "",
            },
            "sihua": sihua,
        },
        # 命中的传统读法：不是盘面事实，界面必须显式分开（见 components/KnowledgeList）。
        "knowledge": knowledge_view(chart),
        # 流年块：盘上补了流年才发（`/api/chart` 会给紫微盘补），否则 None。
        "liunian": _liunian_view(chart),
    }
    # 宫干飞化：**只在请求真的算了这一层时才追加键**。
    # 恒发 `flying: null` 会改变默认响应的字节（等于偷偷改了默认 payload），
    # 而这一层是飞星派读法，默认打开就是混派。界面用"本次未启用该图层"补位。
    flying = _flying_view(chart)
    if flying is not None:
        out["flying"] = flying
    return out


def astro_view(chart: dict) -> dict:
    angles = chart.get("angles") or {}
    return {
        "angles": {name: {"sign": v.get("sign"), "deg": round(v.get("deg_in_sign", 0), 2),
                          "lon": v.get("lon", 0)}
                   for name, v in angles.items() if isinstance(v, dict)},
        "cusps": [{"house": h.get("index"), "lon": h.get("cusp_lon", 0),
                   "sign": h.get("sign", "")}
                  for h in chart.get("houses") or []],
        "planets": [{"name": p.get("name"), "lon": p.get("lon", 0),
                     "sign": p.get("sign", ""),
                     "deg": round(p.get("deg_in_sign", 0), 2),
                     "house": p.get("house"),
                     "retrograde": bool(p.get("retrograde"))}
                    for p in chart.get("planets") or []],
        # 相位要能"看出精准"：容许度（orb）、入相/出相、精确角距都发出去。
        # 盘里早就算好了（engine/astro/engine.py:105），以前视图层只留了 orb。
        "aspects": [{"a": a.get("a"), "b": a.get("b"), "type": a.get("type"),
                     "angle": a.get("exact_angle"), "orb": a.get("orb"),
                     "applying": bool(a.get("applying")),
                     "separation": a.get("separation")}
                    for a in chart.get("aspects") or []],
        # 命中的传统读法：不是盘面事实，界面必须显式分开（同紫微/八字）。
        # P5-81 之前这一行不存在，星盘的知识层就只能停在引擎里——
        # 数据在、视图不搬，界面永远看不见。
        "knowledge": knowledge_view(chart),
    }


PILLAR_LABELS = (("year", "年柱"), ("month", "月柱"), ("day", "日柱"), ("time", "时柱"))


def knowledge_view(chart: dict) -> list[dict]:
    """知识库条目 → 视图。只挑界面要用的字段，条数与盘面命中一致（未命中不发）。

    投影本身在 `engine.knowledge.schema.card_view()`：卡片事件（`_card_payload`）与
    这里必须给出同一个形状，前端 `ChartKnowledge` 只声明那 7 个字段。
    """
    out = []
    for item in chart.get("knowledge") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        out.append(card_view(item))
    return out


def _relations_view(chart: dict) -> list[dict]:
    """四柱关系拍平成一列：每条带「天干/地支」大类，界面按大类分组画。

    为什么不分成 gan/zhi 两个嵌套对象：界面上它们只是两组同样样式的标签，
    多一层嵌套会让前端多写一层 map，而这个视图层的职责是"能直接画"。

    这里把中文关系名（`kind_label`）也一并给出：关系名是术语，不是样式，
    前端自己维护一份「he→五合」的映射表迟早会和引擎的表漂移。
    """
    rel = chart.get("relations") or {}
    out: list[dict] = []
    for group, label in (("gan", "天干"), ("zhi", "地支")):
        for kind, items in (rel.get(group) or {}).items():
            for item in items or []:
                if not isinstance(item, dict):
                    continue
                out.append({
                    "group": label,
                    "kind": kind,
                    "kind_label": item.get("type", ""),
                    "at": item.get("at", ""),
                    "pair": item.get("pair") or [],
                    "group_members": item.get("group") or [],
                    "hua": item.get("hua") or "",
                    "text": item.get("text", ""),
                })
    return out


def _shensha_view(chart: dict) -> dict:
    """神煞：命中的逐颗列出（带依据口径），未命中的只报数量与名单。

    未命中的名字也要发：他们证明"这盘查过这颗星、没中"，
    界面把它折叠起来，既不占版面，也不让读者以为漏查。
    """
    data = chart.get("shensha") or {}
    hits = []
    for item in data.get("list") or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        hits.append({
            "name": item["name"],
            "basis": item.get("basis", ""),
            "at": item.get("at", ""),
            "positions": item.get("positions") or [],
            "source": item.get("source", ""),
            "confidence": item.get("confidence", ""),
        })
    absent = [name for name in data.get("absent") or [] if name]
    # 界面文案在视图层重写：引擎那份 `note` 是写给模型看的
    # （里面直接点名 JSON 字段 `basis`），原样搬到界面上就是机器语法。
    note = ("十九颗神煞按通行口诀逐一查过；不同派系的查法不同，本盘不混用口径。"
            "神煞只作旁证，不单独支撑结论。")
    return {"hits": hits, "absent": absent,
            "note": note if (hits or absent) else ""}


def bazi_view(chart: dict) -> dict:
    pillars = chart.get("pillars") or {}
    rows = []
    for key, label in PILLAR_LABELS:
        pillar = pillars.get(key)
        # 不知时辰时引擎会给一根 ganzhi 为 None 的占位柱——
        # 画出来就是"空白时柱"，会让人以为时辰是空值而不是没提供。
        if not pillar or not pillar.get("ganzhi"):
            continue
        rows.append({
            "label": label,
            "ganzhi": pillar.get("ganzhi", ""),
            "gan": pillar.get("gan", ""),
            "zhi": pillar.get("zhi", ""),
            "gan_wuxing": pillar.get("gan_wuxing", ""),
            "zhi_wuxing": pillar.get("zhi_wuxing", ""),
            "shishen": pillar.get("shishen_gan", ""),
            "hide": pillar.get("hide_gan") or [],
            "nayin": pillar.get("nayin", ""),
        })
    dayun = chart.get("dayun") or {}
    if isinstance(dayun, list):          # 兼容旧结构，别让视图层崩
        dayun = {"list": dayun}
    view = {
        "pillars": rows,
        "missing_hour": not (pillars.get("time") or {}).get("ganzhi"),
        # 键名必须照引擎实际字段：day_master_strength 里是 `verdict`、pattern 里是 `selected`。
        # 这里原先写成 `level` / `name`（都不存在），`.get(..., "")` 一路静默拿到空串，
        # 于是界面上「日主强弱」「格局」两行从来没出现过——数据在、视图在、就是不显示。
        # 这类"取错键名"不会报错，只能靠测试钉住，见 tests/test_m3_views.py。
        "strength": (chart.get("day_master_strength") or {}).get("verdict", ""),
        "pattern": (chart.get("pattern") or {}).get("selected", ""),
        # 定格存疑项（P5-73 起引擎给：月令被合/冲、可能的从/化/专旺）。
        # 为什么挂在这一层而不是另开一节：读者看到「格局：正官格」时，下一句就该是
        # "这条定格有什么存疑"——拆到别处，两句话中间隔着整张盘，等于没说。
        # 空列表**不加这个键**：界面上一个空的"存疑"比没有更糟（看起来像没判完）。
        "yongshen": chart.get("yongshen") or {},
        "dayun": [{"ganzhi": d.get("ganzhi", ""),
                   "start_age": d.get("start_age"),
                   "range": d.get("range") or []}
                  for d in (dayun.get("list") or [])][:8],
        "dayun_direction": dayun.get("direction", ""),
        # 关系层与神煞：都是盘面事实（算出来的），与知识库分开渲染。
        "relations": _relations_view(chart),
        "shensha": _shensha_view(chart),
        # 传统读法：不是盘面事实，界面必须显式标出这一区别。
        "knowledge": knowledge_view(chart),
    }
    caveats = [str(item).strip() for item in
               ((chart.get("pattern") or {}).get("caveats") or []) if str(item).strip()]
    if caveats:
        view["pattern_caveats"] = caveats
    # 取用三法并列（P5-41）：展示形状只在 `summary.yongshen_methods` 定义一次，
    # 这里**不另裁一份**——解读页的盘面（`/api/chart`）与报告页的附录
    # （`/session/{id}/report` 的 `appendix.views`）都走本函数，所以两边同一个形状。
    # 盘里没有取用数据（老会话/未排八字）时不加这个键，组件按"整块不渲染"兜底。
    methods = yongshen_methods(chart)
    if methods:
        view["yongshen_methods"] = methods
    return view


def tarot_view(chart: dict) -> dict:
    """塔罗的"盘面"：牌位 + 正逆 + 位置语义 + 分布。

    以前这里只回 `chart["draw"]`（原始抽牌结构），报告页拿它画不出任何东西，
    于是「附 · 盘面」对塔罗只显示一句"没有盘面可画"——而塔罗是三个入口之一。

    `cards` 直接复用语流页面用的 `summary.tarot_cards`：同一份数据结构，
    同一个组件渲染，两边不会各画一套（docs/33）。

    牌上的 `reference`（韦特原文 + 出处 + 同向性档位）也来自那一份：`tarot_cards`
    已经在牌上挂好了展示形状，这里**不再另裁一次**——报告页与阅读页看到的是
    同一个字段、同一种形状（`engine/tarot/reference.py::display_block`）。
    """
    from engine.orchestrator.summary import tarot_cards
    from engine.tarot import reference as tarot_reference

    draw = chart.get("draw") or {}
    analysis = chart.get("analysis") or {}
    positions = {p.get("name"): p for p in chart.get("positions") or []}
    cards = tarot_cards(chart)
    for card in cards:
        meta = positions.get(card["position"]) or {}
        card["watch"] = meta.get("watch") or ""
    view = {
        "cards": cards,
        "spread": draw.get("spread") or "",
        "spread_name": draw.get("spread_name") or "",
        "seed": draw.get("seed"),
        "time_factor": draw.get("time_factor") or "",
        "question": draw.get("question") or "",
        "major_ratio": analysis.get("major_ratio"),
        "major_verdict": (analysis.get("major_verdict") or {}).get("text") or "",
        "reversed_verdict": (analysis.get("reversed_verdict") or {}).get("text") or "",
        "element_count": analysis.get("element_count") or {},
        "absent_suits": analysis.get("absent_suits") or [],
        "absent_note": analysis.get("absent_note") or "",
        "adjacent": [pair.get("hints") or []
                     for pair in analysis.get("adjacent_pairs") or []],
        "reproduce": chart.get("reproduce") or {},
        "warnings": chart.get("warnings") or [],
    }
    # 原文的公共说明（书名、引的是哪一段、逆位口径）。措辞由
    # `reference.texts_meta` 统一给，与阅读页同一个函数；盘里没有 `texts`
    #（P5-37 之前存进会话的老盘）就不加这个键，组件按"整块不渲染"兜底。
    texts = chart.get("texts") or {}
    if texts:
        view["texts"] = tarot_reference.texts_meta(texts)
    return view


def zodiac_view(chart: dict) -> dict:
    """太阳星座的"盘面"：一个位置、一条属性带，没有轮盘可画。

    刻意不画星座圆盘：单星座只有 1 个位置，画成十二宫轮盘会让人误以为
    "我也有本命盘了"。界面用属性带 + 一句精度声明（docs/33）。
    """
    return {
        "sign": chart.get("sign") or "",
        "range": chart.get("range") or "",
        "element": chart.get("element") or "",
        "modality": chart.get("modality") or "",
        "ruler": chart.get("ruler") or "",
        "season": chart.get("season") or "",
        "traits": list(chart.get("traits") or []),
        "blindspot": chart.get("blindspot") or "",
        "disclaimer": chart.get("disclaimer") or "",
        # 交界日：太阳换座时刻逐年不同，通用日期表可能偏一天（实测 1990 年 19 个交界日里 3 天不一致）
        "boundary": chart.get("boundary") or "",
    }


VIEWS = {"bazi": bazi_view, "ziwei": ziwei_view, "astro": astro_view,
         "tarot": tarot_view, "zodiac": zodiac_view}


def view_for(kind: str, chart: dict) -> dict | None:
    """盘 → 视图。**顺带挂上这张盘命中的原典判据**（P5-41）。

    判据为什么挂在 view 上、而不是报告层另开一段：`api/report.py` 的
    `_views_of` 只按体系把 `view_for` 的结果搬进 `appendix.views`，视图是
    唯一能同时被"解读页（/api/chart）"与"报告页（appendix.views）"拿到的通道。
    把展示形状放在这一处，两页就不可能有第二种裁法。

    判据没有就**不加这个键**（与 `reference` 同一个约定）：空数组会让界面
    画一个点开是空的抽屉，读者以为页面坏了。报告页把所有体系的那几份
    合成一块（`web/lib/report.ts::sessionJudgments`）——一条判据不许按体系
    拆成两处，读者会以为是两拨证据。
    """
    builder = VIEWS.get(kind)
    if not (builder and chart):
        return None
    view = builder(chart)
    if not view:
        return view
    rows = judgment_rows({kind: chart})
    if rows:
        view["judgments"] = rows
    return view
