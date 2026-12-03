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
- ("太阳星座", 星座名)          星座入口那张事实表里的 `sign` 正是这颗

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
**判据**：只认 `pattern.selected`（月令本气定格，月令为禄/刃时是建禄/羊刃格），
**不**把中气/余气的候选也算成格——那会把一张盘说成同时有几个格，而本工具没有做
「中气透干方成格」的判定，拿候选冒充定格就是硬判。
**代价**：`pattern` 层自己写着 `disputed: True`（子平正格简化版，特殊格局未判），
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
"""

from __future__ import annotations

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


def holds(chart: dict, system: str, pred: tuple) -> bool:
    name = pred[0]
    if name == "宫有星":
        _, palace_name, star = pred
        return star in _stars(_palace(chart, palace_name))
    if name == "宫无主星":
        _, palace_name = pred
        return not (_palace(chart, palace_name).get("major_stars") or [])
    if name == "十神干":
        _, key, shishen = pred
        return _pillar(chart, key).get("shishen_gan") == shishen
    if name == "十神支":
        _, key, shishen = pred
        return shishen in (_pillar(chart, key).get("shishen_zhi") or [])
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


def match(chart: dict, rules) -> list[dict]:
    """返回命中条目（按规则表顺序，去重）。

    命中即"盘上确实有这个结构"，所以这里不需要模型参与；
    也正因为如此，报告里每一句基于知识库的话都能回指到一个可复算的 id。

    每条命中带一个 `origin`：**同向性判定**（`docs/67`）。为什么在命中层拼、而不是写进
    条目的 `citation`：判定会随回查影印本而变，写进条目就等于把"判定"冻进数据，
    改一次判定要改 50 处文本；拼在这里，改登记表一处，提示词与报告同时变。
    """
    from engine.knowledge import direction

    hits: list[dict] = []
    for rule in rules:
        if all(holds(chart, rule.system, pred) for pred in rule.when):
            item = rule.to_dict()
            origin = direction.payload(rule.id)
            if origin:
                item["origin"] = origin
            hits.append(item)
    return hits