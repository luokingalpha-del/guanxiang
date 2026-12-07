"""知识库可核清单端点：`GET /api/knowledge`。

这一页不是知识展示，是**证据台账**（docs/22、docs/56 §2）：读者要能按图索骥地挑错，
所以这里只回答三件事——我们引的是什么、核到哪一步、还缺什么。

## 为什么 `gaps` 必须现算

写死一句"尚未核校原文"最省事，但那会让这页从台账退化成免责声明：
哪天真的补到第二个独立来源，页面还会继续自陈"没核过"，于是没人看得出该更新哪一行。
所以缺口全部从 49 条的 `status` / `sources` / `paragraph` / `retrieved` 现算：
改一条数据，缺口就跟着变——`tests/test_knowledge_api.py` 正是照这个写的（构造一条
verified 的条目，断言缺口数字与状态分布同时变化）。

## 口径文案的地位

`LEVEL_CRITERIA` / `STATUS_CRITERIA` 描述的是 `engine/knowledge/schema.py` 的
`Citation.validate()`，不是第二次声明事实，所以这里只写"门槛是什么"。
它们**没有**从代码里复算：真要复算就得把 validate() 的判据整套搬出来，那是另一种分叉。
防分叉的办法是测试钉住键集（少一档就红），并让页面把四个门槛挨着条目一起显示，
好让读者对着数据自己判断这条到底够不够格。

## 计数为什么重算一遍而不是直接调 `stats()`

`knowledge.stats()` 只认死表（`rules_ziwei.RULES` / `rules_bazi.RULES` /
`rules_astro.RULES`），无法对构造样例求值，而缺口与计数在构造样例上的行为恰好是这一页
唯一能测的部分。
所以按同形重算一次，并由测试钉住 `payload["counts"]["by_system"] == knowledge.stats()`：
两边一旦分叉立刻红，不需要靠"记得同步"。
"""

from __future__ import annotations

from fastapi import APIRouter

from api.routes.capability import SYSTEM_LABEL
from engine import knowledge
from engine.knowledge import sources
from engine.knowledge import (LEVEL_COMMON, LEVEL_DERIVED, LEVELS,
                              OUTBOUND_STATUSES, STATUS_CORROBORATED,
                              STATUS_CITED, STATUS_DRAFT, STATUS_RANK, STATUSES,
                              STATUS_VERIFIED, Rule)
from engine.knowledge.match import PredicateError

router = APIRouter(tags=["knowledge"])

# 体系顺序：与能力地图同一套标签、同一套次序（先紫微后八字），
# 免得同一个体系在两页上叫两个名字。
SYSTEM_ORDER = ("ziwei", "bazi", "astro")

# ── 依据三档的口径（docs/22 定的三档，不许新增或改写含义） ──────────────────
LEVEL_CRITERIA = {
    "口诀": "表由这句韵文推出来，可复现；但它只说明这句话在仓库里，不说明出自哪本影印本",
    "通行说法": "知道这一系这么讲（有书名、有版本印象）；影印本没核过，所以只能停在 cited 档",
    "本工具推演": "我们自己的结构推论，古籍未必这么讲；它永远不能充当「独立来源」",
}

# ── 出处四档的口径：逐条对应 schema.Citation.validate() 的前置条件 ─────────
STATUS_LABEL = {
    STATUS_DRAFT: "未落地",
    STATUS_CITED: "已引",
    STATUS_CORROBORATED: "已互校",
    STATUS_VERIFIED: "已核原文",
}

STATUS_CRITERIA = {
    STATUS_DRAFT: "只写了说法、出处还没落地：不需要来源，也不许出站（不在出站白名单里）",
    STATUS_CITED: "≥1 个来源（书目＋版本），段落可空；只够说「这书系统里这么讲」",
    STATUS_CORROBORATED: "≥2 个来源，book 两两不同**且 lineage 写明、不全同**"
                         "（同书不同印次、同祖本异名都不算第二个源）；"
                         "只说明两个独立版本说过同一件事",
    STATUS_VERIFIED: "≥2 个不同 book、lineage 不全同的来源，且每个都有非空段落、"
                     "文本都在手上（retrieved=True）、**并申报了原典落点**"
                     "（url + revision + retrieved_at + collation 四件齐）；"
                     "即与两个版本逐字核过，且别人能凭坐标重取",
}

PILLAR_CN = {"year": "年", "month": "月", "day": "日", "time": "时"}

# 三层来源（docs/62 §1）：这一位回答"这条依据是原典、语料，还是我们自己写的"。
# 判据来自数据本身，不看书名白名单：
#   原典（L0）= 申报了 url + revision 这套坐标（`is_canonical`），能凭坐标重取到原文；
#   自撰（L2）= 出处就是本仓库的推论（书名为自撰那本）；
#   语料（L1）= 其余：有书名与版本印象、文本也可能在手上（含我们汇编的口诀），但没有坐标。
# 注意「神煞通行口诀」落在语料层而不是自撰：韵文是通行的，我们做的是**汇编**。
# 为什么要在页面上分这三层：`verified` 只说明"两个独立来源逐字核过"，
# 它不告诉你那两段是原典原文还是别人整理过的本子；不分层会让转述看起来和原文一样硬。
LAYER_CANON = "原典"
LAYER_CORPUS = "语料"
LAYER_SELF = "自撰"
LAYER_LABEL = {
    LAYER_CANON: "原典（能凭 url+revision 重取）",
    LAYER_CORPUS: "语料（有书名与版本，无坐标）",
    LAYER_SELF: "自撰（本工具的结构推论）",
}

SELF_BOOK = sources.SELF_DERIVATION.book


def _layer_of(source) -> str:
    if source.is_canonical:
        return LAYER_CANON
    if source.book == SELF_BOOK:
        return LAYER_SELF
    return LAYER_CORPUS


# ── 命中条件的人话：谓词 → 一句能对着盘面核的话 ─────────────────────────────
def _when_label(pred) -> str:
    """把一个 `when` 谓词翻成人话。

    谓词表在 `engine/knowledge/match.py`；这里漏一个就抛错，不返回空串——
    空串会让页面上某条条目的"命中条件"安静地少一截，而读者恰恰是拿这一行去核盘的
    （同一个坑 `match.py` 的 PredicateError 已经踩过一次）。
    """
    name = pred[0]
    if name == "宫有星":
        return f"{pred[1]}有{pred[2]}"
    if name == "宫无主星":
        return f"{pred[1]}无主星（空宫）"
    if name == "十神干":
        return f"{PILLAR_CN.get(pred[1], pred[1])}干为{pred[2]}"
    if name == "十神支":
        return f"{PILLAR_CN.get(pred[1], pred[1])}支藏干见{pred[2]}"
    if name == "神煞":
        return f"命带{pred[1]}"
    if name == "关系":
        return f"四柱有{pred[1]}"
    if name == "三合五行":
        return f"三合成{pred[1]}局"
    if name == "三会五行":
        return f"三会成{pred[1]}局"
    if name == "日主旺衰":
        # 说清楚是**本工具判定**的旺衰，不是原书那套"旺中有衰"的分层（见 match.py 的说明）。
        return f"日主判为{pred[1]}（本工具判定）"
    if name == "格局":
        # 与 `match.py` 同一条纪律：只报**定格**（`pattern.selected`），
        # 不把中气/余气的候选写成格——那是两件不同的事。
        return f"月令定格为{pred[1]}"
    if name in ("五行偏旺", "五行偏弱"):
        # 阈值（30/10）是**本工具**选的切点，原书没有这条线；页面必须自己说出来，
        # 否则读者会以为"三成"是《滴天髓》的门槛（见 rules_bazi.py 健康批的写作口径）。
        sign = "≥" if name == "五行偏旺" else "≤"
        return f"{pred[1]}在五行权重里{sign}{pred[2]}%（本工具阈值）"
    if name == "忌神":
        # 忌神名单出自简易扶抑法（`yongshen.disputed=True`），不是原书判的"所忌之神"。
        return f"{pred[1]}为忌神（本工具取用）"
    if name == "行星在宫":
        # 星盘（P5-81）：宫制写在 ruleset 里，页面只说"按本盘宫制"。
        return f"{pred[1]}落第{pred[2]}宫"
    if name == "行星在座":
        return f"{pred[1]}落{pred[2]}座"
    if name == "宫主星":
        # 盘里的 ruler 是**传统七曜**（match.py 的宫主星谓词只认这一列）。
        return f"第{pred[1]}宫宫主星为{pred[2]}"
    if name == "相位":
        return f"{pred[1]}与{pred[2]}成{pred[3]}"
    raise PredicateError(
        f"谓词 {name!r} 没有中文摘要：请在 api/routes/knowledge._when_label 补一条，"
        "否则这一页会安静地少写一个命中条件")


def _when_summary(when) -> str:
    return " 且 ".join(_when_label(tuple(pred)) for pred in when)


# ── 逐条 ────────────────────────────────────────────────────────────────────
def _entry(rule: Rule) -> dict:
    citation = rule.citation
    sources = []
    for source in citation.sources:
        item = source.to_dict()
        # 「段落就是正文本身」：口诀档的 paragraph 是那句韵文，挂在来源上是为了
        # 让"表由它推出"可回指，但它**不是**书页落点。这一位决定缺口②怎么算。
        item["paragraph_is_text"] = bool(source.paragraph) and source.paragraph == citation.text
        item["layer"] = _layer_of(source)
        item["layer_label"] = LAYER_LABEL[item["layer"]]
        sources.append(item)

    return {
        "id": rule.id,
        "system": rule.system,
        "system_label": SYSTEM_LABEL.get(rule.system, rule.system),
        "level": citation.level,
        "status": citation.status,
        "status_label": STATUS_LABEL.get(citation.status, citation.status),
        "status_rank": STATUS_RANK.get(citation.status, -1),
        "outbound": citation.status in OUTBOUND_STATUSES,
        "strength": rule.strength,
        "topic": rule.topic,
        "tags": list(rule.tags),
        "claim": rule.claim,
        "counter": rule.counter,
        # 能复现的那句话：台账要让人核的是"这句话凭什么这么写"，所以它必须出站
        "evidence_text": citation.text,
        "book": citation.book,
        "when": [list(pred) for pred in rule.when],
        "when_summary": _when_summary(rule.when),
        "paragraph_locators": sum(1 for source in citation.sources
                                  if source.paragraph.strip() and source.paragraph != citation.text),
        "sources": sources,
    }


def _systems(rules_by_system: dict[str, tuple[Rule, ...]]) -> tuple[str, ...]:
    known = tuple(kind for kind in SYSTEM_ORDER if kind in rules_by_system)
    extra = tuple(sorted(kind for kind in rules_by_system if kind not in SYSTEM_ORDER))
    return known + extra


def _items(rules_by_system: dict[str, tuple[Rule, ...]]) -> list[dict]:
    return [_entry(rule) for kind in _systems(rules_by_system)
            for rule in rules_by_system[kind]]


# ── 来源去重 ────────────────────────────────────────────────────────────────
def _source_rows(items: list[dict]) -> list[dict]:
    """按（书名，版本）去重：同一本书的不同印次在状态机里不算两个源，清单也不该算两行。

    行里带 `items`（被哪几条引用）而不是只给个计数：台账的用法是"沿着这本书往回找"，
    只有数字就没法顺着查。
    """
    rows: dict[tuple[str, str], dict] = {}
    for item in items:
        for source in item["sources"]:
            key = (source["book"], source["edition"])
            row = rows.get(key)
            if row is None:
                row = rows[key] = {
                    "book": source["book"],
                    "edition": source["edition"],
                    "label": source["label"],
                    "retrieved": True,
                    "paragraphs": [],
                    "paragraph_flags": set(),
                    "items": [],
                    "levels": {},
                    "systems": [],
                }
            # 整本书是否取回过文本：只要有一条引用说没取回，这本书就没拿到
            row["retrieved"] = row["retrieved"] and source["retrieved"]
            if source["paragraph"] and source["paragraph"] not in row["paragraphs"]:
                row["paragraphs"].append(source["paragraph"])
            if source["paragraph"]:
                row["paragraph_flags"].add(source["paragraph_is_text"])
            if item["id"] not in row["items"]:
                row["items"].append(item["id"])
            row["levels"][item["level"]] = row["levels"].get(item["level"], 0) + 1
            if item["system"] not in row["systems"]:
                row["systems"].append(item["system"])

    out = []
    for row in rows.values():
        flags = row.pop("paragraph_flags")
        out.append({
            **row,
            # 段落定位"全是正文本身"时，这本书没有书页落点可用；混合时也不算有
            "paragraph_is_text": bool(flags) and flags == {True},
            "paragraph_count": len(row["paragraphs"]),
            "has_paragraph": bool(row["paragraphs"]),
            "count": len(row["items"]),
        })
    # 按引用条数降序：读起来就是"哪本撑得最多"。不靠插入顺序，免得规则表一排序就变。
    out.sort(key=lambda row: (-row["count"], row["book"]))
    return out


# ── 缺口：缺什么才能升档，全部现算 ─────────────────────────────────────────
def _gaps(items: list[dict], source_rows: list[dict]) -> list[dict]:
    total = len(items)
    gaps: list[dict] = []

    with_two_books = [item for item in items
                      if len({source["book"] for source in item["sources"]}) >= 2]
    gaps.append({
        "key": "independent_sources",
        "title": "没有第二条独立来源",
        "statement": f"corroborated 要求两个独立来源、book 两两不同；"
                     f"{len(with_two_books)}/{total} 条够格，缺 {total - len(with_two_books)} 条。",
        "need": "为每条补一个不同书的第二版本；同一本书的两个印次不算——它共享同一祖本的讹误，互校等于自证",
        "counts": {"with_two_books": len(with_two_books), "missing": total - len(with_two_books),
                   "total": total},
    })

    with_locator = [item for item in items if item["paragraph_locators"] > 0]
    text_only = [item for item in items
                 if item["paragraph_locators"] == 0
                 and any(source["paragraph"] for source in item["sources"])]
    empty_paragraph = [item for item in items
                       if not any(source["paragraph"] for source in item["sources"])]
    gaps.append({
        "key": "page_locator",
        "title": "没有书页级段落定位",
        "statement": f"{len(with_locator)}/{total} 条能指到段落；"
                     f"{len(empty_paragraph)} 条的来源段落为空（只知道有这本书，不知道落点在哪）；"
                     f"{len(text_only)} 条的「段落」就是该条正文本身（口诀韵文，不是书页）。"
                     f"verified 要求每个来源都有非空段落，且文本都在手上。",
        "need": "拿到影印件或校勘本之后逐条登记段落落点：段落要能回到具体一页，不能是复述正文",
        "counts": {"with_locator": len(with_locator),
                   "empty_paragraph": len(empty_paragraph),
                   "paragraph_is_text": len(text_only), "total": total},
    })

    pending_books = sorted({row["book"] for row in source_rows if not row["retrieved"]})
    pending_items = [item for item in items
                     if any(not source["retrieved"] for source in item["sources"])]
    listed = f"（{'、'.join(pending_books)}）" if pending_books else ""
    gaps.append({
        "key": "unretrieved_books",
        "title": "书目只有名字，文本不在手上",
        "statement": f"retrieved=False 的书目 {len(pending_books)} 个{listed}："
                     f"{len(pending_items)}/{total} 条挂在这些书上。"
                     f"没拿到文本就谈不上逐字核，所以这些条目最多只能停在 cited。",
        "need": "取到影印件或校勘本（并把版本写进 Source.edition），再谈上一档",
        "counts": {"pending_books": len(pending_books),
                   "pending_items": len(pending_items), "total": total},
    })

    # P5-22：判据从"来源个数"改成"独立来源的 distinct book 数"。
    # 原来的写法与它自己的 `need`（补第二个**不同书**的来源）不一致：
    # 同书两段合引会让 `len(sources)` 变 2，于是这条缺口少一条，而互校能力一点没长。
    # 数 distinct book 才是"能不能升到 corroborated"的真实障碍，也与 K2 的分桶同口径。
    def _independent_books(item: dict) -> set[str]:
        return {str(source.get("book") or "").strip()
                for source in item["sources"]
                if source.get("independent") and str(source.get("book") or "").strip()}

    single = [item for item in items if len(_independent_books(item)) < 2]
    gaps.append({
        "key": "single_source",
        "title": "可互校的独立来源不足 2 个",
        "statement": f"{len(single)}/{total} 条的独立来源不足 2 个（distinct 书名为准）。"
                     f"状态机要求 corroborated 至少 2 个独立来源，所以这批条目在结构上"
                     f"就到不了第二档；同一本书的两段原文不算两个来源。",
        "need": "补第二个不同书的来源（同书不同印次、同书不同段落都不算）",
        "counts": {"single_source": len(single), "total": total},
    })

    # 出处就是我们自己的文本：retrieved=True、无段落、无外部地址。
    # 这个判据只看字段，不认书名，免得靠"本工具结构推演"这个字符串硬编码。
    self_text = [item for item in items
                 if all(source["retrieved"] and not source["paragraph"] and not source["url"]
                        for source in item["sources"])]
    gaps.append({
        "key": "self_derived",
        "title": "有一部分条目挂的是我们自己的推演",
        "statement": f"{len(self_text)}/{total} 条的唯一来源是仓库内文本、没有段落也没有外部地址"
                     f"——出处就是我们自己的推论。这类来源永远不能充当第二个独立源，"
                     f"所以这几条只能当读法，不能当凭证。",
        "need": "要么找到独立书目支持同一条断语（升档），要么就让它停在「本工具推演」这一档上",
        "counts": {"self_derived": len(self_text), "total": total},
    })

    ladder = "、".join(f"{STATUS_LABEL[status]}（{status}）"
                       f"{sum(1 for item in items if item['status'] == status)} 条"
                       for status in STATUSES)
    top = max((item["status"] for item in items),
              key=lambda status: STATUS_RANK.get(status, -1), default=STATUS_DRAFT)
    gaps.append({
        "key": "status_ceiling",
        "title": "最高档位停在哪",
        "statement": f"四档分布：{ladder}。最高档是{STATUS_LABEL.get(top, top)}"
                     f"（{top}），离 verified 还差一段逐字核对。",
        "need": "影印件到手后按状态机的门槛逐条申报；不要先改 status 再补证据，那正是这份台账要防的",
        "counts": {status: sum(1 for item in items if item["status"] == status)
                   for status in STATUSES},
    })

    return gaps


# ── 计数 ────────────────────────────────────────────────────────────────────
def _tally(rules_by_system: dict[str, tuple[Rule, ...]]) -> dict[str, dict]:
    """与 `engine.knowledge.stats()` 同形的计数（模块文档解释了为什么重算）。"""
    out: dict[str, dict] = {}
    for kind in _systems(rules_by_system):
        by_level: dict[str, int] = {}
        by_status: dict[str, int] = {}
        for rule in rules_by_system[kind]:
            by_level[rule.citation.level] = by_level.get(rule.citation.level, 0) + 1
            by_status[rule.citation.status] = by_status.get(rule.citation.status, 0) + 1
        out[kind] = {"total": len(rules_by_system[kind]),
                     "by_level": by_level, "by_status": by_status}
    return out


def build_payload(rules_by_system: dict[str, tuple[Rule, ...]]) -> dict:
    """把条目表算成这一页要的形状。纯函数：测试用构造样例直接喂它验缺口。"""
    items = _items(rules_by_system)
    source_rows = _source_rows(items)
    tally = _tally(rules_by_system)

    by_level: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in tally.values():
        for level, count in row["by_level"].items():
            by_level[level] = by_level.get(level, 0) + count
        for status, count in row["by_status"].items():
            by_status[status] = by_status.get(status, 0) + count

    # 三层交叉（体系 × 档位 × 状态）：页面按体系/档位筛的时候，读者要能看出筛出来的
    # 那几条处在哪一档，而不是只看到一个总数。
    cross: dict[str, dict[str, dict[str, int]]] = {}
    for item in items:
        slot = cross.setdefault(item["system"], {}).setdefault(item["level"], {})
        slot[item["status"]] = slot.get(item["status"], 0) + 1

    systems = [{"value": kind, "label": SYSTEM_LABEL.get(kind, kind), **tally[kind]}
               for kind in tally]

    levels = [{"value": level, "label": level, "criteria": LEVEL_CRITERIA[level],
               "count": by_level.get(level, 0)} for level in LEVELS]

    statuses = [{"value": status, "label": STATUS_LABEL[status],
                 "criteria": STATUS_CRITERIA[status], "rank": STATUS_RANK[status],
                 "outbound": status in OUTBOUND_STATUSES,
                 "count": by_status.get(status, 0)} for status in STATUSES]

    return {
        "counts": {"total": len(items), "by_system": tally, "systems": systems,
                   "by_level": by_level, "by_status": by_status, "cross": cross},
        "levels": levels,
        "statuses": statuses,
        "sources": source_rows,
        "items": items,
        "gaps": _gaps(items, source_rows),
        "transparency": _transparency(items),
    }


def _transparency(items: list[dict]) -> dict:
    """K6 的逐条版：自撰条目与「通行说法但没有落点」的条目，**点名**列出来。

    为什么必须逐条列而不能只说一个数（docs/62 §4 的 K6）：一个数字读起来像"统计"，
    读不出"哪几条其实是我们的推论"。读者要能照着 id 去挑错，所以这里给的是 id 清单，
    顺序按 id 排（不按插入顺序，规则表一排序页面就变，那是另一种不稳定）。
    """
    derived = sorted(item["id"] for item in items if item["level"] == LEVEL_DERIVED)
    no_locator = sorted(
        item["id"] for item in items
        if item["level"] == LEVEL_COMMON and item["paragraph_locators"] == 0)
    return {
        "derived": {"count": len(derived), "ids": derived,
                    "note": "这一档的依据就是我们自己的结构推论，古籍未必这么讲；"
                            "它们可以出站，但报告里必须写成「本工具推演」"},
        "common_without_locator": {
            "count": len(no_locator), "ids": no_locator,
            "note": "通行说法但没有书页段落定位：只能说「这一系通常这么讲」，"
                    "不许写成「某书某卷这么写」",
        },
    }


@router.get("/knowledge")
def get_knowledge() -> dict:
    """条目逐条 + 来源清单 + 缺口（条数现算，不写死）。

    一次给全（不分页、不按需）：页面要能本地筛选；
    分页会把"总共只有这些条"这件事藏起来，而这恰恰是最该被看见的事实之一。
    """
    return build_payload({kind: knowledge.rules_for(kind) for kind in SYSTEM_ORDER})
