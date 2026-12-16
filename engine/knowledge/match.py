"""谓词求值：`when` 里的条件由这里对 chart_json 求值，不由模型判断。

谓词必须是"看一眼就能核"的小集合。加新谓词的成本不是写代码，而是**它必须能被测试穷举**：
每加一个，`tests/test_knowledge.py` 里的守门检查要能证明它真的会命中、也真的会不命中。

现有谓词（第一条元素是名字）：

- ("宫有星", 宫名, 星名)      该宫的主星/辅星/杂曜里有这颗
- ("宫无主星", 宫名)          该宫没有主星（空宫）
- ("十神干", 柱名, 十神)      该柱天干的十神
- ("十神支", 柱名, 十神)      该柱地支藏干的十神之一
- ("神煞", 星名)              神煞表里命中了这颗
- ("关系", 类型)              四柱间存在该类关系（六冲/六合/六害/三合/三会/刑/五合/天干相冲）
- ("三合五行", 五行)          三合成局的五行
- ("三会五行", 五行)          三会成方的五行
- ("日主旺衰", 身强|身弱|中和)  日主强弱判定（读盘上的 `day_master_strength.verdict`）
- ("格局", 格名)               月令定格（读盘上的 `pattern.selected`）
- ("五行偏旺", 五行, 阈值)      `wuxing_balance.percent[五行] >= 阈值`
- ("五行偏弱", 五行, 阈值)      `wuxing_balance.percent[五行] <= 阈值`
- ("忌神", 五行)               该行在 `yongshen.unfavorable` 里
- ("太阳星座", 星座名)          星座入口那张事实表里的 `sign` 正是这颗
- ("行星在宫", 行星名, 宫号)     星盘 `planets[].house` 等于该宫号（1–12）
- ("行星在座", 行星名, 星座名)   星盘 `planets[].sign` 正是这个星座
- ("宫主星", 宫号, 行星名)       星盘 `houses[].ruler`（**传统宫主星**）正是这颗
- ("相位", 行星A, 行星B, 类型)   星盘 `aspects` 里有这两颗星的该类相位（合/对/三分/四分/六分）

`行星在宫` / `行星在座` / `宫主星` / `相位` 是 P5-81 加的（星盘知识层，`rules_astro.py`）。
**为什么四个一起加**：星盘盘面能给的入口就这四类结构（落宫、落座、宫主星、相位），
少任何一个，都会出现"盘上算得出、条目写不了"的缺口。用户要求 12 条里含 2 条相位类，
而既有谓词只读落宫/落座——没有 `相位` 这一条，那两条只能退回"星落宫"，是另一件事。
**代价**：它们读的都是 `engine/astro/engine.py` 已经算好的字段，不是新算法；
`行星在宫` 用的是**本盘选定的宫制**（默认 Placidus，极圈退回整宫），
换宫制同一颗星的宫号会变——所以谓词证明的是"按本盘宫制它落第 N 宫"。
`相位` 只收十行星，不把上升/天顶/北交点混进来（盘里确实有这些相位，但本批条目不用）。
**测试**：`tests/test_knowledge.py::TestAstroPredicates` 穷举命中/不命中，
并证明写错行星名、宫号越界、星座名错、相位类型错、拿非星盘求值都会抛 `PredicateError`。

`日主旺衰` 是 P5-13 加的，加它的理由与代价都写在这里：
**理由**：滴天髓的衰旺论/从化论整篇都在讲"旺""衰""极"，没有这个谓词，那几张原典页
就只能挂在 `counter` 里当说话，没法让规则真的按盘命中。
**代价**：它读的是 `engine/bazi/strength.py` 已经算出来的判定，不是新算法；
但"身强"是**本工具的简化判定**（支持/耗泄加权求和后划线），不是原书的口径——
原书的"旺中有衰/衰中有旺/旺之极"要细得多。所以用它写规则时，
`counter` 必须写明"这一层是以本工具的身强身弱为入口，原书的分层更细"。
**测试**：`tests/test_knowledge.py::TestBaziStrengthPredicate` 穷举三个取值，
并证明第四种写法会抛 `PredicateError`（不许静默返回 False）。

`格局` 是 P5-58 加的（八字知识层补「格」这一层，见 `rules_bazi.py` 的 P5-58 一节）。
**理由**：八字 32 条里事业类 0 条，命中的全是偶发神煞——真样本里写手自己写了
「没有一条对应收入入口」。而「格」是子平最核心的一层，`engine/bazi/strength.py`
早就算出了 `pattern.candidates/selected`，只是没有谓词去读它。
**判据**：只认 `pattern.selected`。定格规则以月令**本气**为主；P5-73 起，本气藏干未透而
**中气透于年/月/时干**（且不被本气所克）时，中气格会成为 `selected`——所以"候选不算格"
这条边界仍然成立：算不算是 `strength.py` 的事，这里只读结论。
**不**把 `candidates` 里其余候选也算成格——那会把一张盘说成同时有几个格。
**代价**：`pattern` 层自己写着 `disputed: True`（子平正格简化版，特殊格局未判，
月令被合/冲只在 `caveats` 里声明、不改 `selected`），
所以这个谓词证明的是「本工具的定格是哪一格」，不是「这张盘在命理上只能是这一格」。
写规则时 `counter` 必须写明这一层，并且不得把格名直接等同于职业。
**测试**：`tests/test_knowledge.py::TestBaziPatternPredicate` 穷举命中／不命中，
并证明写错格名、缺 `pattern.selected`、拿非八字盘求值都会抛 `PredicateError`。

`太阳星座` 是 P5-37 加的（星座入口的知识层，`engine/knowledge/rules_zodiac.py`）。
**理由**：星座入口的"盘"只有一张 11 字段的事实表，用户只给了太阳星座——没有出生时刻，
行星落宫与相位在这条入口里**根本没有输入**（不是没写代码）。没有这个谓词，那 36 条读法
就只能挂在一句笼统的"白羊座如何如何"上，等于把回忆的活又还给模型。
**代价**：它只读 `chart["sign"]`，所以它证明的是"这张表是白羊"，证明不了盘上有任何别的结构。
凡是要多一层结构的读法（上升、月亮、宫位）这条路走不了——想写就得先有出生时刻，别硬编。
**测试**：`tests/test_knowledge.py::TestZodiacSignPredicate` 穷举命中／不命中，
并证明写错星座名、拿非星座盘求值都会抛 `PredicateError`（不许静默返回 False）。

`五行偏旺` / `五行偏弱` / `忌神` 是**健康批**加的（`rules_bazi.py` 的 `bz.jiankang.*` 四条）。
**理由**：《滴天髓·疾病論》那套判据（五行和者一世無災、血氣亂者多疾、忌神入五臟、木不受水）
读的都是"某一行在盘上偏多／偏少／是不是忌神"，而 `engine/bazi/strength.py` 早就算出了
`wuxing_balance.percent` 与 `yongshen.unfavorable`，此前没有谓词去读——健康这一列因此是空的。
**代价**：`percent` 是**加权占比**（天干各 1.0、藏干本气/中气/余气 1.0/0.5/0.25、月支×1.5），
不是原书说的"旺衰"，更不是生克流向；阈值 0–100 是**本工具选的切点**，原书没有这条线。
所以谓词证明的是"按本盘的权重口径，这一行占到多少"，不是"这一行在命理上旺不旺"。
`忌神` 只读 `yongshen.unfavorable`（简易扶抑法，`disputed=True`），判不出原书要的
「不制不化，不沖不散」，也判不出忌神往哪一处落。写规则时这两层限度必须进 `counter`。
**测试**：`tests/test_knowledge.py::TestBaziWuxingPredicates` 穷举命中／不命中与边界值，
并证明行名写错、阈值非整数/越界、盘上没算 `wuxing_balance`/`yongshen`、拿非八字盘求值
都会抛 `PredicateError`（不许静默返回 False，也不许把缺数据当成不命中）。

三条谓词的共同纪律：**行名只认 金木水火土**（取值域由 `_wuxing_names()` 从
`engine/common/calendar.WUXING` 取，不另抄一份），阈值只认 0–100 的整数。
"""

from __future__ import annotations

import copy

from engine.bazi import relations as _bazi_relations
from engine.bazi import shensha as _bazi_shensha

PALACE_STAR_FIELDS = ("major_stars", "minor_stars", "adjective_stars")
PILLAR_KEYS = ("year", "month", "day", "time")
PILLAR_LABELS = {"year": "年", "month": "月", "day": "日", "time": "时"}
# `engine/bazi/strength.py` 只产出这三个判定值；写死在谓词里，写错立刻炸。
STRENGTH_VERDICTS = ("身强", "身弱", "中和")


class PredicateError(ValueError):
    """谓词写错时应立刻炸，而不是静默返回 False。

    静默失败正是本项目踩过两次的坑（三合系神煞取不到组头、术语表把已实现功能当禁词）：
    规则永远不命中，没人报错，报告就少了一整层。
    """


def _palace(chart: dict, name: str) -> dict:
    for palace in chart.get("palaces") or []:
        if palace.get("name") == name:
            return palace
    raise PredicateError(f"宫里没有这个宫名：{name}")


def _stars(palace: dict) -> list[str]:
    out: list[str] = []
    for field in PALACE_STAR_FIELDS:
        for star in palace.get(field) or []:
            if isinstance(star, dict) and star.get("name"):
                out.append(star["name"])
    return out


def _pillar(chart: dict, key: str) -> dict:
    if key in PILLAR_LABELS:                 # 已允许 year/month/day/time
        pillar = (chart.get("pillars") or {}).get(key) or {}
    else:                                    # 也允许写中文柱名
        zh = {"年": "year", "月": "month", "日": "day", "时": "time"}.get(key)
        if not zh:
            raise PredicateError(f"没有这个柱名：{key}")
        pillar = (chart.get("pillars") or {}).get(zh) or {}
    if not pillar:
        raise PredicateError(f"该柱不存在或未排：{key}")
    return pillar


def _shensha_names(chart: dict) -> set[str]:
    return {item.get("name") for item in (chart.get("shensha") or {}).get("list") or []}


def _relations(chart: dict, kind: str) -> list[dict]:
    rel = chart.get("relations") or {}
    zhi = rel.get("zhi") or {}
    gan = rel.get("gan") or {}
    mapping = {
        "六合": zhi.get("liuhe"), "三合": zhi.get("sanhe"), "三会": zhi.get("sanhui"),
        "六冲": zhi.get("chong"), "六害": zhi.get("hai"), "刑": zhi.get("xing"),
        "五合": gan.get("he"), "天干相冲": gan.get("chong"),
    }
    if kind not in mapping:
        raise PredicateError(f"没有这种关系：{kind}")
    return mapping[kind] or []


def _pattern_names() -> set[str]:
    """`strength.pattern_candidates()` 能产出的全部格名——从代码里取，不另抄一份真源。

    「建禄格」「羊刃格」两个名字是在 `engine/bazi/strength.py:182-193` 里直接写下的
    字面量（那里没有导出常量），所以这里只能按同一处补上；其余 10 个格名从
    `PATTERN_BY_SHISHEN.values()` 取。若哪天 strength.py 改了名字，这里会立刻对不上，
    而不是让规则静默不命中。

    延迟导入：`engine.bazi.strength` 在八字引擎那一侧，顶层 import 会把引擎依赖
    带进知识库包的导入期（`engine.bazi.engine` 反向导入 `engine.knowledge`）。
    """
    from engine.bazi.strength import PATTERN_BY_SHISHEN

    return {"建禄格", "羊刃格"} | set(PATTERN_BY_SHISHEN.values())


def _wuxing_names() -> tuple[str, ...]:
    """五行的取值域：从 `engine.common.calendar.WUXING` 取，不另抄一份。

    延迟导入的理由与 `_pattern_names()` 相同：知识库包不该在导入期把排盘那条链拽进来。
    """
    from engine.common.calendar import WUXING

    return WUXING


def _element(element) -> str:
    """校验一个五行名。写错（含拿别的字当五行）当场炸，不许静默不命中。"""
    known = _wuxing_names()
    if element not in known:
        raise PredicateError(f"五行只有 {known} 这五个取值，收到 {element!r}")
    return element


def _threshold(value, name: str) -> float:
    """校验 `五行偏旺` / `五行偏弱` 的阈值：只认 0–100 的**整数**。

    为什么整数而不是浮点：`percent` 已经是 1 位小数，阈值再取小数就等于把
    "读法"伪装成"精度"——而且 30.0 与 30 写成两种东西，规则表就没人能一眼核。
    `True` 在 Python 里是 `int` 的子类（`True == 1`），所以先单独挡掉。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise PredicateError(f"{name} 的阈值必须是 0–100 的整数，收到 {value!r}")
    if not 0 <= value <= 100:
        raise PredicateError(f"{name} 的阈值必须落在 0–100 之间，收到 {value!r}")
    return float(value)


def _wuxing_percent(chart: dict, element: str) -> float:
    """读 `wuxing_balance.percent[element]`。

    **缺数据与不命中是两件事**（本模块开头那个坑）：盘上没有 `wuxing_balance`
    （或没有 `percent`、或 `percent` 里没有这一行）说明这张盘不是八字盘或引擎形状变了，
    一律抛错，不返回 False——返回 False 会让整批健康条目集体失效而没人报错。
    """
    balance = chart.get("wuxing_balance")
    if not isinstance(balance, dict) or not balance:
        raise PredicateError(
            "盘上没有 wuxing_balance：五行谓词读不到，不是「盘不符合」，"
            "是这张盘不是八字盘或没算（别把缺输入当成不命中）")
    percent = balance.get("percent")
    if not isinstance(percent, dict) or not percent:
        raise PredicateError(
            "盘上没有 wuxing_balance.percent：五行谓词读不到，不是「盘不符合」，是没算")
    if element not in percent:
        raise PredicateError(
            f"wuxing_balance.percent 里没有 {element}（现有 {sorted(percent)}）："
            "引擎的形状变了，谓词必须跟着改，不能静默不命中")
    return float(percent[element])


def _unfavorable(chart: dict) -> list[str]:
    """读 `yongshen.unfavorable` 并校验它的取值，返回忌神名单。

    `unfavorable` 为空列表是**算出来的结论**（扶抑法判不出忌神），不是缺数据，
    所以空列表合法、返回空名单；键缺失或不是列表才是缺数据。
    """
    yongshen = chart.get("yongshen")
    if not isinstance(yongshen, dict) or not yongshen:
        raise PredicateError(
            "盘上没有 yongshen：忌神谓词读不到，不是「盘不符合」，是没算"
            "（别把缺数据当成不命中）")
    unfavorable = yongshen.get("unfavorable")
    if not isinstance(unfavorable, list):
        raise PredicateError(
            "盘上没有 yongshen.unfavorable 列表：忌神谓词读不到，是没算或引擎形状变了")
    known = _wuxing_names()
    unknown = [item for item in unfavorable if item not in known]
    if unknown:
        raise PredicateError(
            f"yongshen.unfavorable 里有不是五行的取值 {unknown}（只允许 {known}）："
            "引擎的形状变了，谓词必须跟着改")
    return unfavorable


def _astro_constants():
    """延迟导入星盘常量：`engine.astro.constants` 只是个表，但知识库包不该在
    导入期把星盘整条链拽进来（与 `_pattern_names()` 延迟导入八字同一个理由）。"""
    from engine.astro import constants as K

    return K


def _astro_planet(chart: dict, name: str) -> dict:
    """按名字取一颗行星。名字不在十行星里 / 盘上没这颗 → 抛错。

    **缺数据与不命中是两件事**：盘上没有 `planets` 说明它不是星盘（或没算），
    静默返回 False 会让整批条目集体失效而没人报错（本模块开头那个坑）。
    """
    known = _astro_constants().PLANETS
    if name not in known:
        raise PredicateError(f"星盘只有 {known} 这十颗行星，收到 {name!r}")
    planets = chart.get("planets")
    if not isinstance(planets, list) or not planets:
        raise PredicateError(
            "盘上没有 planets：行星谓词读不到，不是「盘不符合」，是这张盘不是星盘"
            "（别把缺输入当成不命中）")
    for planet in planets:
        if planet.get("name") == name:
            return planet
    raise PredicateError(f"盘上没有这颗行星：{name}（盘上有 {[p.get('name') for p in planets]}）")


def _astro_house(chart: dict, index: int) -> dict:
    """按宫号取一宫。宫号必须是 1–12 的整数，越界当场炸。"""
    if isinstance(index, bool) or not isinstance(index, int) or not 1 <= index <= 12:
        raise PredicateError(f"宫号必须是 1–12 的整数，收到 {index!r}")
    houses = chart.get("houses")
    if not isinstance(houses, list) or not houses:
        raise PredicateError(
            "盘上没有 houses：星盘谓词读不到，不是「盘不符合」，是这张盘不是星盘")
    for house in houses:
        if house.get("index") == index:
            return house
    raise PredicateError(f"盘上没有第 {index} 宫（盘上有 {[h.get('index') for h in houses]}）")


def _ctx_pillar(context: dict, key: str) -> dict:
    norm = key if key in ('year', 'month', 'day', 'time') else {
        '年': 'year', '月': 'month', '日': 'day', '时': 'time'}.get(key, key)
    pillars = context.get('pillars') or {}
    if norm not in pillars:
        raise PredicateError(f"该柱不存在或未排：{key}")
    item = pillars[norm]
    if (not isinstance(item, dict) or item.get("unarranged")
            or "malformed" in item):
        raise PredicateError(f"该柱不存在或未排：{key}")
    return {"norm": norm, "item": item}


def _ctx_palace(context: dict, name: str) -> dict:
    for palace in context.get('palaces') or []:
        if isinstance(palace, dict) and palace.get('name') == name:
            return palace
    raise PredicateError(f"宫里没有这个宫名：{name}")


def _pillar_tables():
    from engine.common.calendar import BRANCHES, STEMS
    return STEMS, BRANCHES


def _is_legally_unarranged_time(key: str, pillar: dict) -> bool:
    if (key != "time" or not isinstance(pillar, dict)
            or "malformed" in pillar):
        return False
    if pillar.get("present") is not True or pillar.get("known") is not False:
        return False
    return all(field in pillar and pillar[field] is None
               for field in ("gan", "zhi", "ganzhi"))


def _validate_pillar_fields(key: str, pillar, *, require_full: bool) -> bool:
    if (not isinstance(pillar, dict) or "malformed" in pillar
            or pillar.get("unarranged")):
        return False
    if _is_legally_unarranged_time(key, pillar):
        return True
    stems, branches = _pillar_tables()
    if not any(field in pillar for field in ("gan", "zhi", "ganzhi")):
        return False
    if require_full:
        for field in ("gan", "zhi", "ganzhi"):
            if field not in pillar or pillar.get(field) is None:
                return False
    if "gan" in pillar:
        gan = pillar.get("gan")
        if not isinstance(gan, str) or gan not in stems:
            return False
    if "zhi" in pillar:
        zhi = pillar.get("zhi")
        if not isinstance(zhi, str) or zhi not in branches:
            return False
    if "gan" in pillar and "zhi" in pillar:
        if (stems.index(pillar["gan"]) % 2) != (branches.index(pillar["zhi"]) % 2):
            return False
    if "ganzhi" in pillar:
        ganzhi = pillar.get("ganzhi")
        if (not isinstance(ganzhi, str) or len(ganzhi) != 2
                or ganzhi[0] not in stems or ganzhi[1] not in branches
                or (stems.index(ganzhi[0]) % 2) != (branches.index(ganzhi[1]) % 2)):
            return False
        if "gan" in pillar and ganzhi[0] != pillar["gan"]:
            return False
        if "zhi" in pillar and ganzhi[1] != pillar["zhi"]:
            return False
    return True


def _shensha_at_valid(item: dict, real_at: set, pillars: dict) -> bool:
    at = item.get('at')
    if not isinstance(at, list) or not at:
        return False
    fields = {"干": "gan", "支": "zhi", "柱": "ganzhi"}
    for hit in at:
        if not isinstance(hit, dict):
            return False
        pillar_key = hit.get('pillar')
        unit = hit.get('unit')
        char = hit.get('char')
        if (not isinstance(pillar_key, str) or not isinstance(unit, str)
                or not isinstance(char, str)):
            return False
        if (pillar_key, unit, char) not in real_at:
            return False
        field = fields.get(unit)
        pillar = pillars.get(pillar_key)
        if field is None or not isinstance(pillar, dict) or pillar.get(field) != char:
            return False
    return True


def _evaluate_supported(context: dict, system: str, pred: tuple):
    """Return (ok, evidence) from the frozen P1b evaluation context."""
    name = pred[0]
    if name == "日主旺衰":
        if system != "bazi":
            raise PredicateError("日主旺衰谓词只用于八字")
        _, wanted = pred
        if wanted not in STRENGTH_VERDICTS:
            raise PredicateError("未知日主旺衰取值")
        entry = context.get('day_master_strength')
        if not isinstance(entry, dict) or entry.get('verdict') is None:
            raise PredicateError("盘上没有 day_master_strength.verdict")
        actual = entry.get('verdict')
        if not actual:
            raise PredicateError("盘上没有 day_master_strength.verdict")
        ok = actual == wanted
        return ok, {"expected": wanted, "observed": actual,
                    "field_refs": ["day_master_strength.verdict"],
                    "field_exists": True, "ok": ok}
    if name == "关系":
        if system != "bazi":
            raise PredicateError("关系谓词只用于八字")
        _, kind = pred
        if kind not in ("六冲", "六合"):
            return None
        relations = context.get('relations') or {}
        field = "liuhe" if kind == "六合" else "chong"
        entries = (relations.get('zhi') or {}).get(field)
        ok = bool(entries)
        legal_pairs = (_bazi_relations.ZHI_LIUHE if kind == "六合"
                       else _bazi_relations.ZHI_CHONG)
        pillars = context.get('pillars') or {}
        pillars_ok = isinstance(pillars, dict) and all(
            _validate_pillar_fields(key, pillar, require_full=False)
            for key, pillar in pillars.items())
        valid = False
        if isinstance(entries, list) and entries and pillars_ok:
            valid = True
            for item in entries:
                if not isinstance(item, dict) or item.get('type') != kind:
                    valid = False
                    break
                pair = item.get('pair')
                at = item.get('at')
                if (not isinstance(pair, str) or len(pair) != 2
                        or not isinstance(at, list) or len(at) != 2):
                    valid = False
                    break
                ends = []
                for end in at:
                    if not isinstance(end, dict):
                        valid = False
                        break
                    pillar_key = end.get('pillar')
                    char = end.get('char')
                    if pillar_key not in ('year', 'month', 'day', 'time') or not isinstance(char, str):
                        valid = False
                        break
                    pillar = pillars.get(pillar_key)
                    if not isinstance(pillar, dict) or pillar.get('zhi') != char:
                        valid = False
                        break
                    ends.append((pillar_key, char))
                if not valid:
                    break
                if (len({end[0] for end in ends}) != 2
                        or frozenset(pair) != frozenset(end[1] for end in ends)
                        or frozenset(pair) not in legal_pairs):
                    valid = False
                    break
        return ok, {"expected": kind, "observed": copy.deepcopy(entries),
                    "field_refs": ["relations.zhi." + field],
                    "field_exists": valid, "ok": ok}
    if name == "神煞":
        if system != "bazi":
            raise PredicateError("神煞谓词只用于八字")
        _, star = pred
        known = isinstance(star, str) and star in _bazi_shensha.SHENSHA_NAMES
        shensha = context.get('shensha')
        items = shensha.get('list') if isinstance(shensha, dict) else None
        matches = ([item for item in items
                    if isinstance(item, dict) and item.get("name") == star]
                   if isinstance(items, list) else [])
        ok = bool(known and matches)
        valid = False
        if known and matches:
            pillars = context.get('pillars')
            clean_pillars = None
            if isinstance(pillars, dict):
                keys = set(pillars)
                if ({"year", "month", "day"} <= keys
                        and keys <= {"year", "month", "day", "time"}
                        and all(_validate_pillar_fields(key, pillar, require_full=True)
                                for key, pillar in pillars.items())):
                    clean_pillars = {}
                    for key in ("year", "month", "day", "time"):
                        if key not in pillars:
                            continue
                        pillar = pillars[key]
                        if _is_legally_unarranged_time(key, pillar):
                            continue
                        clean_pillars[key] = {
                            "gan": pillar["gan"],
                            "zhi": pillar["zhi"],
                            "ganzhi": pillar["gan"] + pillar["zhi"],
                        }
            real = None
            if clean_pillars is not None:
                try:
                    real = _bazi_shensha.shensha(clean_pillars)
                except (KeyError, ValueError, TypeError):
                    real = None
            real_items = real.get('list') if isinstance(real, dict) else []
            real_at = set()
            for entry in real_items or []:
                if not isinstance(entry, dict) or entry.get('name') != star:
                    continue
                for hit in entry.get('at') or []:
                    if isinstance(hit, dict):
                        real_at.add((hit.get('pillar'), hit.get('unit'), hit.get('char')))
            valid = (clean_pillars is not None and bool(real_at)
                     and all(_shensha_at_valid(item, real_at, clean_pillars)
                             for item in matches))
        return ok, {"expected": star, "observed": copy.deepcopy(items),
                    "field_refs": ["shensha.list"],
                    "field_exists": valid, "ok": ok}
    if name == "十神干":
        if system != "bazi":
            raise PredicateError("十神干谓词只用于八字")
        _, key, shishen = pred
        pill = _ctx_pillar(context, key)
        item = pill["item"]
        exists = ("shishen_gan" in item and "shishen_gan_missing" not in item
                  and "malformed" not in item)
        actual = item.get("shishen_gan") if exists else None
        ok = bool(exists and actual == shishen)
        return ok, {
            "expected": shishen, "observed": actual,
            "field_refs": ["pillars[" + pill["norm"] + "].shishen_gan"],
            "field_exists": exists, "ok": ok,
        }
    if name == "宫有星":
        if system != "ziwei":
            raise PredicateError("宫有星谓词只用于紫微")
        _, palace_name, star = pred
        palace = _ctx_palace(context, palace_name)
        refs = []
        stars = []
        for field in PALACE_STAR_FIELDS:
            entry = palace.get(field)
            if not isinstance(entry, dict) or not entry.get('present'):
                continue
            refs.append("palaces[" + palace_name + "]." + field + "[].name")
            value = entry.get('value')
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and isinstance(item.get('name'), str):
                        stars.append(item['name'])
        ok = star in stars
        return ok, {
            "expected": star, "observed": stars,
            "field_refs": refs,
            "field_exists": bool(refs), "ok": ok,
        }
    if name == "宫无主星":
        if system != "ziwei":
            raise PredicateError("宫无主星谓词只用于紫微")
        _, palace_name = pred
        palace = _ctx_palace(context, palace_name)
        entry = palace.get('major_stars')
        if entry is None:
            return True, {
                "expected": [], "observed": None,
                "field_refs": ["palaces[" + palace_name + "].major_stars"],
                "field_exists": False, "ok": True,
            }
        value = entry.get('value')
        ok = not value
        # Only a real empty list is proof; null/false/non-list are legacy hits only.
        eligible = isinstance(value, list) and value == []
        return ok, {
            "expected": [], "observed": value,
            "field_refs": ["palaces[" + palace_name + "].major_stars"],
            "field_exists": eligible, "ok": ok,
        }
    return None


def holds(chart: dict, system: str, pred: tuple) -> bool:
    from engine.knowledge.match_record import build_context
    result = _evaluate_supported(build_context(chart, system), system, pred)
    if result is not None:
        return result[0]
    return _holds_legacy(chart, system, pred)


def _holds_legacy(chart: dict, system: str, pred: tuple) -> bool:
    name = pred[0]
    if name == "十神支":
        _, key, shishen = pred
        if system != "bazi":
            raise PredicateError("十神支谓词只用于八字")
        pillar = _pillar(chart, key)
        actual = list(pillar.get("shishen_zhi") or [])
        return shishen in actual
    if name == "神煞":
        _, star = pred
        if system != "bazi":
            raise PredicateError("神煞谓词只用于八字")
        return star in _shensha_names(chart)
    if name == "关系":
        _, kind = pred
        return bool(_relations(chart, kind))
    if name == "三合五行":
        _, element = pred
        return any(item.get("hua") == element for item in _relations(chart, "三合"))
    if name == "三会五行":
        _, element = pred
        return any(item.get("hua") == element for item in _relations(chart, "三会"))
    if name == "日主旺衰":
        _, verdict_wanted = pred
        if system != "bazi":
            raise PredicateError("日主旺衰谓词只用于八字")
        if verdict_wanted not in STRENGTH_VERDICTS:
            # 静默 False 会让"写了但永远不命中"的规则混过去，这正是本模块开头说的那个坑。
            raise PredicateError(
                f"日主旺衰只有 {STRENGTH_VERDICTS} 三种取值，收到 {verdict_wanted!r}")
        verdict = (chart.get("day_master_strength") or {}).get("verdict")
        if not verdict:
            raise PredicateError(
                "盘上没有 day_master_strength.verdict：日主旺衰谓词读不到，"
                "不是「盘不符合」，是没算（别把缺数据当成不命中）")
        return verdict == verdict_wanted
    if name == "格局":
        _, wanted = pred
        if system != "bazi":
            raise PredicateError("格局谓词只用于八字")
        known = _pattern_names()
        if wanted not in known:
            # 写错格名却静默不命中，会让整批 6 条格规则集体失效而没人报错。
            raise PredicateError(f"格局只有 {sorted(known)} 这些取值，收到 {wanted!r}")
        pattern = chart.get("pattern") or {}
        selected = pattern.get("selected")
        if not selected:
            raise PredicateError(
                "盘上没有 pattern.selected：格局谓词读不到，不是「盘不符合」，"
                "是没算（别把缺数据当成不命中）")
        if selected not in known:
            raise PredicateError(
                f"pattern.selected={selected!r} 不在已知格名 {sorted(known)} 里："
                "引擎的定格写法变了，谓词必须跟着改，不能静默不命中")
        # 只认定格。候选（中气/余气）不据此判——见模块 docstring 的「判据」一段。
        return selected == wanted
    if name in ("五行偏旺", "五行偏弱"):
        if len(pred) != 3:
            raise PredicateError(f"{name} 需要 (\"{name}\", 五行, 阈值)，收到 {pred!r}")
        _, element, threshold = pred
        if system != "bazi":
            raise PredicateError(f"{name}谓词只用于八字")
        _element(element)
        limit = _threshold(threshold, name)
        value = _wuxing_percent(chart, element)
        return value >= limit if name == "五行偏旺" else value <= limit
    if name == "忌神":
        if len(pred) != 2:
            raise PredicateError(f"忌神 需要 (\"忌神\", 五行)，收到 {pred!r}")
        _, element = pred
        if system != "bazi":
            raise PredicateError("忌神谓词只用于八字")
        _element(element)
        return element in _unfavorable(chart)
    if name == "行星在宫":
        _, planet_name, house_index = pred
        if system != "astro":
            raise PredicateError("行星在宫谓词只用于星盘")
        planet = _astro_planet(chart, planet_name)
        house = _astro_house(chart, house_index)
        actual = planet.get("house")
        if actual is None:
            # 有这颗星却没有 house：那是引擎字段漂移，不是"不在这一宫"。
            raise PredicateError(f"行星 {planet_name} 没有 house 字段：引擎形状变了，谓词要跟着改")
        return actual == house["index"]
    if name == "行星在座":
        _, planet_name, sign = pred
        if system != "astro":
            raise PredicateError("行星在座谓词只用于星盘")
        signs = _astro_constants().SIGNS
        if sign not in signs:
            raise PredicateError(f"星盘只有 {signs} 这十二个星座，收到 {sign!r}")
        planet = _astro_planet(chart, planet_name)
        actual = planet.get("sign")
        if not actual:
            raise PredicateError(f"行星 {planet_name} 没有 sign 字段：引擎形状变了，谓词要跟着改")
        return actual == sign
    if name == "宫主星":
        _, house_index, ruler = pred
        if system != "astro":
            raise PredicateError("宫主星谓词只用于星盘")
        # 只认传统七曜的宫主星：盘里 `houses[].ruler` 就是传统表，
        # `modern_ruler` 是另一列。写成冥王星之类会当场炸，而不是静默不命中。
        rulers = set(_astro_constants().RULER_TRADITIONAL.values())
        if ruler not in rulers:
            raise PredicateError(f"宫主星只认传统七曜 {tuple(sorted(rulers))}，收到 {ruler!r}")
        house = _astro_house(chart, house_index)
        actual = house.get("ruler")
        if not actual:
            raise PredicateError(f"第 {house_index} 宫没有 ruler 字段：引擎形状变了，谓词要跟着改")
        return actual == ruler
    if name == "相位":
        _, first, second, aspect = pred
        if system != "astro":
            raise PredicateError("相位谓词只用于星盘")
        constants = _astro_constants()
        for planet_name in (first, second):
            if planet_name not in constants.PLANETS:
                raise PredicateError(
                    f"相位谓词只收十行星 {constants.PLANETS}，收到 {planet_name!r}")
        if first == second:
            raise PredicateError(f"相位谓词的两颗星不能相同：{first!r}")
        labels = {label for label, _angle, _orb in constants.ASPECTS}
        if aspect not in labels:
            raise PredicateError(f"相位只有 {tuple(sorted(labels))}，收到 {aspect!r}")
        aspects = chart.get("aspects")
        if aspects is None:
            raise PredicateError(
                "盘上没有 aspects：相位谓词读不到，不是「盘不符合」，是这张盘不是星盘")
        pair = {first, second}
        return any({item.get("a"), item.get("b")} == pair and item.get("type") == aspect
                   for item in aspects)
    if name == "太阳星座":
        _, wanted = pred
        if system != "zodiac":
            raise PredicateError("太阳星座谓词只用于星座入口")
        # 延迟导入：`engine.zodiac.knowledge.facts()` 会回调 `knowledge.match()`，
        # 顶层 import 会把"包还没装好就先读星座表"这一步带进来（同 direction 的理由）。
        from engine.zodiac.knowledge import ORDER

        if wanted not in ORDER:
            # 静默 False 会让整批 36 条集体不命中而没人报错，
            # 那正是本模块开头写的那个坑（三合系神煞、术语表都栽在这上面）。
            raise PredicateError(
                f"太阳星座只有 {ORDER} 这十二个取值，收到 {wanted!r}")
        sign = chart.get("sign")
        if not sign:
            raise PredicateError(
                "盘上没有 sign：太阳星座谓词读不到，不是「盘不符合」，"
                "是这张盘根本不是星座入口（别把缺输入当成不命中）")
        return sign == wanted
    raise PredicateError(f"未知谓词：{name}")


def match(chart: dict, rules, kind: str = "", scope=None) -> list[dict]:
    return match_with_batch(chart, rules, kind=kind, scope=scope)[0]


def match_with_batch(chart: dict, rules, kind: str = "", scope=None):
    return _match_impl(chart, rules, kind=kind, scope=scope)


def _match_impl(chart: dict, rules, kind: str = "", scope=None):
    """返回命中条目；P1a 只在三谓词同一次求值成功时生成 MatchRecord。

    MatchRecord 由本函数当场生成，不接受外部 trace，也不能拿别的 chart 重打包。
    未覆盖谓词/混合规则仍按 legacy 命中，但不挂记录。
    """
    import copy

    from engine.knowledge import direction
    from engine.knowledge.match_record import (build_context as _build_context,
                                                record_id as _record_id,
                                                rule_version as _rule_version,
                                                snapshot_id as _snapshot_id)

    from engine.knowledge.match_record import BatchEvaluationError, _BatchCollector
    batch = _BatchCollector(scope) if scope is not None else None
    if scope is not None:
        rules = tuple(rules)
        seen_versions: dict[str, str] = {}
        for rule in rules:
            version = _rule_version(rule)
            if rule.id in seen_versions and seen_versions[rule.id] != version:
                raise BatchEvaluationError("two versions of one rule in one batch")
            seen_versions[rule.id] = version
    aliases = {"紫微": "ziwei", "ziwei": "ziwei", "八字": "bazi", "bazi": "bazi"}
    trusted_kind = aliases.get(kind, kind)
    contexts: dict[str, dict] = {}
    snapshots: dict[str, str] = {}
    hits: list[dict] = []
    for rule in rules:
        evidence: list[dict] = []
        all_supported = True
        matched = True
        if rule.system not in contexts:
            contexts[rule.system] = _build_context(chart, rule.system)
            snapshots[rule.system] = _snapshot_id(contexts[rule.system], rule.system)
        context = contexts[rule.system]
        for index, pred in enumerate(rule.when):
            result = _evaluate_supported(context, rule.system, pred)
            if result is None:
                all_supported = False
                if not _holds_legacy(chart, rule.system, pred):
                    matched = False
                    break
                continue
            ok, item = result
            if not ok:
                matched = False
                break
            item["predicate_index"] = index
            item["operator"] = pred[0]
            item["operands"] = list(pred[1:])
            item["rule_id"] = rule.id
            item["system"] = rule.system
            evidence.append(item)
        if not matched:
            continue
        hit = rule.to_dict()
        origin = direction.payload(rule.id)
        if origin:
            hit["origin"] = origin
        kind_ok = not trusted_kind or rule.system == trusted_kind
        if (kind_ok and all_supported and evidence and len(evidence) == len(rule.when)
                and all(item.get("field_exists") is True for item in evidence)):
            version = _rule_version(rule)
            snapshot = snapshots[rule.system]
            hit["match_record"] = {
                "schema_version": 1,
                "rule_id": rule.id,
                "rule_version": version,
                "system": rule.system,
                "evaluation_snapshot_id": snapshot,
                "evaluation_record_id": _record_id(version, rule.system, snapshot),
                "trace": copy.deepcopy(evidence),
                "claim": rule.claim,
                "counter": rule.counter,
                "sources": copy.deepcopy((hit.get("evidence") or {}).get("sources") or []),
                "origin": copy.deepcopy(origin),
                "evaluated": True,
            }
            if batch is not None:
                batch.add(rule.id, hit["match_record"])
        hits.append(hit)
    return hits, (batch.seal() if batch is not None else None)