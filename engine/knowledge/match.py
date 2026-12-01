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

`日主旺衰` 是 P5-13 加的，加它的理由与代价都写在这里：
**理由**：滴天髓的衰旺论/从化论整篇都在讲"旺""衰""极"，没有这个谓词，那几张原典页
就只能挂在 `counter` 里当说话，没法让规则真的按盘命中。
**代价**：它读的是 `engine/bazi/strength.py` 已经算出来的判定，不是新算法；
但"身强"是**本工具的简化判定**（支持/耗泄加权求和后划线），不是原书的口径——
原书的"旺中有衰/衰中有旺/旺之极"要细得多。所以用它写规则时，
`counter` 必须写明"这一层是以本工具的身强身弱为入口，原书的分层更细"。
**测试**：`tests/test_knowledge.py::TestBaziStrengthPredicate` 穷举三个取值，
并证明第四种写法会抛 `PredicateError`（不许静默返回 False）。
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