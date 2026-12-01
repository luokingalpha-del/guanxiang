"""A4：刑冲合会（卷二）＋ 神煞（卷三）这批新条目的守门测试。

这批条目做的事是"把算了没讲的能力变成可核的落点"：`match.holds()` 早就认识
六合/三合/三会/六冲/六害/刑/五合/天干相冲，`shensha.py` 也早就算 19 颗神煞，
但八字侧只用过其中 1 种关系与 8 颗星。**本批没有新增任何谓词、没有新增任何星**，
只是把已有谓词能表达的结构补上原典落点。

所以这份测试守的不是"内容像不像"，而是五件能机器判的事：

1. **落点是三方核对**：`paragraph` 是索引里真实存在的键、`sha256` 对得上、
   那条引文能在对应卷的快照里逐字 `in` 到（`canon.verify_entry` 一次答完）；
   另加一条更严的：引文必须整段落在快照的**同一段**里——
   按去空白口径比对时，跨空行拼接也会"找得到"，那正是最容易造假的写法；
2. **谓词是 `match.py` 认可的**：写错名字要当场炸（`PredicateError`），
   而不是等页面渲染时才发现这条规则永远不命中；
3. **取值域从代码里取**：关系名来自 `match._relations()` 的 mapping（解析源码，
   不在测试里手抄一份），星名来自 `shensha.SHENSHA_NAMES`；
4. **不是死条目**：这条盘要真能命中，几百张真实盘里也要真能命中；
5. **反证会红**：改一个字、挂错卷、编一个键，`verify_entry()` 都必须报错。

同一批还登了 6 个**只供术语表**的索引键（六冲/华盖/驿马/天乙贵人/空亡/孤辰寡宿），
它们没有对应条目、也不该有：登记它们只是因为术语表取坐标时只能从同卷索引条目里拿
（见 `TERM_ONLY_KEYS`）。它们走同一条"三方核对 + 不跨段"的校验，只是不参与条目那几条断言。

第 3 条为什么不能手抄：本项目已经因为"测试里抄一份取值域"吃过亏——
抄的那份与实现里的那份是两份真源，改一处就漂，而测试会一直绿着替漂移背书。
"""

from __future__ import annotations

import importlib
import inspect
import re

import pytest

import engine.knowledge as knowledge
from engine.bazi import shensha as shensha_mod
from engine.knowledge import canon
from engine.knowledge.match import PredicateError, holds
from engine.knowledge.schema import (LEVEL_COMMON, QUOTE_LIMIT, STATUS_CITED,
                                     STRENGTH_CORROBORATE)

# 注意：`engine.knowledge` 包把 `match` 这个名字**重导出**成了函数（`__init__.py`
# 里 `match = _match`），所以 `from engine.knowledge import match` 拿到的是函数、
# 不是模块。要取模块本身必须走 importlib，否则拿不到 `_relations()` 的源码。
match_mod = importlib.import_module("engine.knowledge.match")

BOOK = "三命通會"
NEW_JUANS = ("卷二", "卷三")

# 本批新增的 9 条（白名单）。改这个清单的人要同时说清两件事：
# 新条目的落点在**哪一卷的哪一段**（键必须已在索引里），以及它用的是**哪个已有谓词**。
RELATION_RULE_IDS = (
    "bz.wuhe.tiangan",      # 五合   ← 卷二·论十干合
    "bz.liuhe.zhizhi",      # 六合   ← 卷二·论支元六合
    "bz.sanhe.zhizhi",      # 三合   ← 卷二·论支元三合
    "bz.xing.zhizhi",       # 刑     ← 卷二·论三刑
    "bz.hai.zhizhi",        # 六害   ← 卷二·论六害
)
SHENSHA_RULE_IDS = (
    "bz.lushen",            # 禄神       ← 卷三·论十干禄
    "bz.jinyu",             # 金舆       ← 卷三·论金舆
    "bz.taiji",             # 太极贵人   ← 卷三·论太极贵
    "bz.yuede",             # 月德贵人   ← 卷三·论天月德
)
NEW_RULE_IDS = RELATION_RULE_IDS + SHENSHA_RULE_IDS

# 同一批里**不属于本批 9 条新条目**的索引键：它们或是给术语表用的坐标，
# 或是回填轮里被改口径的存量条目的落点（`bz.chong.sizhu` → 卷二·论冲击）。
# 为什么术语也要登索引键：`_tools/build_terms_index.py` 给术语表取坐标（url / revision）
# 时只能从**同卷的索引条目**里拿，某卷没有索引键，那一卷的术语就立不了落点。
# 这里把它们点名登记，是为了让 `test_new_keys_and_new_rules_stay_in_step()`
# 能区分"有正当理由的例外"与"往索引里塞没人用的键凑数"。
TERM_ONLY_KEYS = (
    "卷二·论冲击",        # 术语：六冲（回填轮里也被存量条目 bz.chong.sizhu 引用）
    "卷二·论将星华盖",    # 术语：华盖
    "卷三·论驿马",        # 术语：驿马
    "卷三·论天乙贵人",    # 术语：天乙贵人
    "卷三·论空亡",        # 术语：空亡
    "卷三·论孤辰寡宿",    # 术语：孤辰/寡宿
)

# `counter` 里必须交代"原书怎么断、我们取哪一层"。这几个词就是那句话的落点：
# 只写"需要注意"而不说清我们放弃了什么，等于把原书的凶断悄悄改成好话。
DISCLOSURE_MARKERS = ("不取", "只取", "只判", "不作", "不据此", "不承诺")


def _by_id() -> dict:
    return {rule.id: rule for rule in knowledge.rules_for("bazi")}


def _new() -> list:
    rules = _by_id()
    return [rules[rule_id] for rule_id in NEW_RULE_IDS]


def _index_entries() -> dict:
    index = canon.load_index(BOOK)
    assert index, f"{BOOK} 的原典索引不存在"
    return index["entries"]


def _flat(text: str) -> str:
    """去空白口径（与 `canon.verify_entry()` 同一个口径：折行不算改字）。"""
    return re.sub(r"\s+", "", text or "")


def _source(rule):
    located = [source for source in rule.citation.sources if source.is_canonical]
    assert len(located) == 1, f"{rule.id} 应当只有一个原典来源，实际 {len(located)} 个"
    return located[0]


def _referenced_in_new_juan() -> set[str]:
    """**全部**条目（不只本批）在 卷二/卷三 引用到的段落键。

    为什么不复用 `_source()`：那个是按"必须恰好一个原典源"写的，而口诀档与
    「通行说法无落点」的条目**没有**原典源，一律调用会直接炸。这里只挑有坐标的那些。
    """
    keys: set[str] = set()
    for rule in _by_id().values():
        for source in rule.citation.sources:
            paragraph = (source.paragraph or "").strip()
            if source.is_canonical and paragraph:
                keys.add(paragraph)
    return {key for key in keys
            if key.startswith(tuple(f"{juan}·" for juan in NEW_JUANS))}


# ── 1. 落点：三方核对 ＋ 不许跨段拼接 ────────────────────────────────────────

@pytest.mark.parametrize("rule_id", NEW_RULE_IDS)
def test_locator_verifies_against_index_and_snapshot(rule_id):
    """键在索引里 ＋ sha256 对得上 ＋ 引文能在该卷快照里 `in` 到。"""
    rule = _by_id()[rule_id]
    source = _source(rule)

    assert source.book == BOOK
    assert source.paragraph in _index_entries(), \
        f"{rule_id} 的段落 {source.paragraph!r} 不在索引里：段落定位必须是索引里的键"
    assert len(source.quote) <= QUOTE_LIMIT
    assert canon.verify_entry(source.book, source.paragraph, source.quote) == []

    entry = _index_entries()[source.paragraph]
    # 键即定位：`卷二·…` 只能挂在 卷二 的快照上
    assert source.paragraph.startswith(entry["juan"] + "·")
    assert entry["juan"] in NEW_JUANS
    assert canon.find_in_snapshot(BOOK, entry["juan"], source.quote), \
        f"{rule_id} 的引文在 {entry['juan']} 快照里找不到"


@pytest.mark.parametrize("rule_id", NEW_RULE_IDS)
def test_quote_stays_inside_one_paragraph(rule_id):
    """引文必须整段落在快照的**同一段**里，不许跨空行把两处话拼成一句。

    `verify_entry()` 用的是"去空白后子串"口径，跨段拼接也能通过——所以这里
    按空行切段再比：跨段是行文造假里最省力的一种，必须单独钉住。
    """
    rule = _by_id()[rule_id]
    source = _source(rule)
    entry = _index_entries()[source.paragraph]
    raw = canon.read_snapshot(BOOK, entry["juan"])
    assert raw, f"{BOOK}/{entry['juan']} 的快照没入仓"

    blocks = [_flat(part) for part in re.split(r"\n\s*\n", raw) if _flat(part)]
    needle = _flat(source.quote)
    assert any(needle in block for block in blocks), (
        f"{rule_id} 的引文跨了段落（或不在该卷任何一段里）：引文只能从一段里截取")


def test_both_volumes_are_really_used():
    """这批任务的一半价值在"卷二与卷三都用上了"：两卷都得有键，且键都落到条目上。"""
    juans = {_index_entries()[_source(rule).paragraph]["juan"] for rule in _new()}
    assert juans == set(NEW_JUANS), f"新增条目覆盖的卷次是 {sorted(juans)}"


@pytest.mark.parametrize("key", TERM_ONLY_KEYS)
def test_term_only_key_verifies_and_points_at_the_right_volume(key):
    """这 6 个键同样是"可核坐标"：键在索引里、摘要对得上、引文在该卷快照里。

    它们不挂本批 9 条新条目（其中 `卷二·论冲击` 被存量条目 `bz.chong.sizhu`
    的改口径引用，另 5 个只供术语表），所以不走上一条测试；但**坐标的可信度
    不能因为用途不同就打折**：术语表只从同卷索引条目取 url/revision，
    这里若不核，"可重取"就是二手的。
    """
    entry = _index_entries()[key]
    assert entry["juan"] in NEW_JUANS
    assert key.startswith(entry["juan"] + "·")
    assert len(entry["quote"]) <= QUOTE_LIMIT
    assert canon.verify_entry(BOOK, key, entry["quote"]) == [], key

    raw = canon.read_snapshot(BOOK, entry["juan"])
    blocks = [_flat(part) for part in re.split(r"\n\s*\n", raw) if _flat(part)]
    assert any(_flat(entry["quote"]) in block for block in blocks), \
        f"{key} 的引文跨了段落（或不在该卷任何一段里）"


def test_new_keys_and_new_rules_stay_in_step():
    """索引里的 卷二/卷三 键 = 全部条目引用到的键 ∪ 术语专用键，两边必须一一对上。

    防的是一种看着很美的凑数：往索引里塞几个谁都不引用的键（K1 的分子不动，
    看起来"索引更全了"），或者条目里写一个索引里没有的键（渲染时才炸）。
    术语专用的 6 个键是有正当理由的例外（见 `TERM_ONLY_KEYS`），其余一律不许留余量。

    **P5-1 之后改成"全部条目"而不是"本批新条目"**：那时新加的 `卷二·论咸池` 与
    `卷三·论天月德（天德）` 是被**存量**条目（桃花、天德）引用的。判据不变（键必须有人引用），
    只是把"有人"的范围改对了——若照旧只认本批新条目，正确的接线会被判成凑数，
    那就只能靠往白名单里堆例外来消红，白名单一长，这条测试就形同虚设。
    """
    indexed = {key for key in _index_entries()
               if key.startswith(tuple(f"{juan}·" for juan in NEW_JUANS))}
    referenced = _referenced_in_new_juan()
    claimed = referenced | set(TERM_ONLY_KEYS)
    assert indexed == claimed, {
        "索引里有但既没条目引用、也不是术语键（凑数）": sorted(indexed - claimed),
        "条目引用了但索引里没有（编造的键）": sorted(referenced - indexed),
        "登记为术语键但索引里没有": sorted(set(TERM_ONLY_KEYS) - indexed),
    }


# ── 2. 谓词：必须是 `match.py` 认可的那些 ───────────────────────────────────

@pytest.mark.parametrize("rule_id", NEW_RULE_IDS)
def test_predicates_are_accepted_by_match(rule_id, bazi_chart):
    """写错谓词名要当场炸，而不是静默返回 False（本项目已经因此丢过一整层数据）。

    "能命中真实盘"由本文件末尾的 `test_no_new_entry_is_dead()`（576 张盘）负责，
    这里只管"名字被 `match.py` 认得"。
    """
    rule = _by_id()[rule_id]
    assert rule.when, f"{rule_id} 没有条件"
    for pred in rule.when:
        try:
            holds(bazi_chart, rule.system, pred)
        except PredicateError as exc:
            pytest.fail(f"{rule_id} 的谓词 {pred!r} 不被 match 认可：{exc}")


# ── 3. 取值域：从代码里取，不许在测试里手抄一份 ─────────────────────────────

def _relation_kind_to_field() -> dict[str, tuple[str, str]]:
    """`("关系", kind)` 的合法 kind → (`gan`/`zhi`, relations.py 的字段名)。

    做法是解析 `match._relations()` 的**源码**：那张 mapping 就是"谓词认哪些名字"
    的唯一真源。在测试里手抄一份清单，等于让两份真源各自漂——
    这里宁可依赖源码形状（解析不出来就当场红，见下面的 `assert mapping`）。
    """
    source = inspect.getsource(match_mod._relations)          # noqa: SLF001
    pairs = re.findall(r'"([^"]+)":\s*(zhi|gan)\.get\("([^"]+)"\)', source)
    return {kind: (container, field) for kind, container, field in pairs}


def test_relation_names_are_known_to_match_and_point_at_a_real_field(bazi_chart):
    """关系名要同时满足三件事：mapping 里有它、relations.py 里有那个字段、
    谓词与那个字段在这张盘上同真同假。"""
    mapping = _relation_kind_to_field()
    assert mapping, ("从 match._relations() 里解析不出 mapping："
                     "它的形状变了，这条测试要跟着改，不能静默跳过")

    rel = bazi_chart["relations"]
    for rule_id in RELATION_RULE_IDS:
        pred = _by_id()[rule_id].when[0]
        assert pred[0] == "关系", rule_id
        kind = pred[1]
        assert kind in mapping, (
            f"{rule_id} 用了 match 不认识的关系名 {kind!r}；"
            f"认得的是 {sorted(mapping)}")
        container, field = mapping[kind]
        assert field in rel[container], (
            f"{rule_id} 的关系名 {kind!r} 指向 relations.py 的 {container}.{field}，"
            "但那张盘的关系层里没有这个字段")
        items = rel[container].get(field) or []
        assert holds(bazi_chart, "bazi", pred) == bool(items), (
            f"{rule_id} 的谓词与 relations.{container}.{field} 不同真同假："
            "说明它取的不是这个字段")


def test_relation_names_hold_the_same_over_a_grid():
    """上一条只比了一张盘；这里在多张盘上再比一遍，防"碰巧对上"。"""
    from engine.bazi.engine import build_bazi_chart

    mapping = _relation_kind_to_field()
    for month in (1, 3, 5, 7, 9, 11):
        chart = build_bazi_chart({"calendar_type": "solar",
                                  "birth": {"year": 1990, "month": month, "day": 17,
                                            "hour": 10, "minute": 0},
                                  "gender": "female", "time_precision": "L0"})
        for rule_id in RELATION_RULE_IDS:
            pred = _by_id()[rule_id].when[0]
            container, field = mapping[pred[1]]
            items = chart["relations"][container].get(field) or []
            assert holds(chart, "bazi", pred) == bool(items), (rule_id, month)


def test_shensha_names_come_from_the_engine_table():
    """星名必须是 `shensha.py` 实算的那一份，而不是另立一个星名。"""
    declared = tuple(shensha_mod.SOURCE)          # 19 颗的真源：这张出处表
    assert shensha_mod.SHENSHA_NAMES == declared, \
        "SHENSHA_NAMES 应当就是 SOURCE 的键序，不是另一份清单"

    for rule_id in SHENSHA_RULE_IDS:
        pred = _by_id()[rule_id].when[0]
        assert pred[0] == "神煞" and len(pred) == 2, rule_id
        assert pred[1] in shensha_mod.SHENSHA_NAMES, (
            f"{rule_id} 的神煞名 {pred[1]!r} 不在实算的 {len(declared)} 颗里："
            f"{declared}")


@pytest.mark.parametrize("rule_id", SHENSHA_RULE_IDS)
def test_shensha_name_is_actually_computed(rule_id):
    """星名要在真实盘的神煞表里出现过：`SHENSHA_NAMES` 里有名字，不等于算得出来。"""
    from engine.bazi.engine import build_bazi_chart

    name = _by_id()[rule_id].when[0][1]
    seen = False
    for month in (1, 4, 7, 10):
        chart = build_bazi_chart({"calendar_type": "solar",
                                  "birth": {"year": 1990, "month": month, "day": 17,
                                            "hour": 10, "minute": 0},
                                  "gender": "male", "time_precision": "L0"})
        names = {item["name"] for item in chart["shensha"]["list"]}
        if name in names:
            seen = True
            break
    assert seen, f"{rule_id} 的 {name} 在样本盘里一次都没被算出来"


# ── 4. 真实盘命中 ＋ 不是死条目 ─────────────────────────────────────────────

def test_a_real_chart_hits_new_entries(bazi_chart):
    """`conftest` 那张真实盘（1990-05-20 14:30）必须命中本批条目。"""
    hits = knowledge.match("bazi", bazi_chart)
    ids = {hit["id"] for hit in hits}
    caught = ids & set(NEW_RULE_IDS)
    assert caught, ("真实盘一条新条目都没命中：要么谓词写错，要么这张盘刚好没有这些结构"
                    f"（本批清单：{sorted(NEW_RULE_IDS)}）")
    for hit in hits:
        if hit["id"] in caught:
            assert hit["evidence"]["status"] == STATUS_CITED, hit["id"]
            assert hit["when"], hit["id"]


@pytest.mark.slow
def test_no_new_entry_is_dead():
    """576 张真实盘里，任何一条从未命中就是死条目（条件写错或结构不存在）。"""
    from engine.bazi.engine import build_bazi_chart

    hits = {rule_id: 0 for rule_id in NEW_RULE_IDS}
    for year in (1988, 1990):
        for month in range(1, 13):
            for day in (3, 17):
                for hour in range(0, 24, 2):
                    chart = build_bazi_chart(
                        {"calendar_type": "solar",
                         "birth": {"year": year, "month": month, "day": day,
                                   "hour": hour, "minute": 0},
                         "gender": "male", "time_precision": "L0"})
                    for hit in chart["knowledge"]:
                        if hit["id"] in hits:
                            hits[hit["id"]] += 1
    dead = [rule_id for rule_id, count in hits.items() if not count]
    assert not dead, f"这些新条目在 576 张真实盘里从未命中：{dead}"


# ── 5. 反证：改一个字/挂错卷/编一个键，都必须红 ─────────────────────────────

def test_one_changed_character_in_a_quote_is_caught():
    """把本批某条引文的最后一个字改掉：摘要对不上，快照里也找不到。

    构造样例走 `verify_entry()`，**不改仓里的任何文件**：
    要证明的是这条护栏会红，不是把真文件改红。
    """
    key = "卷二·论十干合"
    quote = _index_entries()[key]["quote"]
    tampered = quote[:-1] + ("改" if quote[-1] != "改" else "变")
    assert tampered != quote

    problems = canon.verify_entry(BOOK, key, tampered)
    assert any("sha256" in item for item in problems), problems
    assert any("找不到这条引文" in item for item in problems), problems


def test_quote_from_another_volume_is_caught():
    """把卷三的引文挂到卷二的键上：坐标与引文对不上，摘要先红。"""
    entries = _index_entries()
    wrong = entries["卷三·论十干禄"]["quote"]
    problems = canon.verify_entry(BOOK, "卷二·论十干合", wrong)
    assert any("sha256" in item for item in problems), problems


def test_invented_key_is_caught():
    """编一个"看起来像卷里段落名"的键：索引里没有它，必须当场报。"""
    problems = canon.verify_entry(BOOK, "卷二·论不存在的段", "随便一句")
    assert problems and "没有条目键" in problems[0], problems


# ── 6. 文案纪律：`claim`/`counter` 是我们的白话，原句只进 `quote` ────────────

def _longest_common_run(left: str, right: str) -> str:
    """最长公共子串（用来量"抄了多长一段原文"）。"""
    best = ""
    previous = [0] * (len(right) + 1)
    for i in range(1, len(left) + 1):
        current = [0] * (len(right) + 1)
        for j in range(1, len(right) + 1):
            if left[i - 1] == right[j - 1]:
                current[j] = previous[j - 1] + 1
                if current[j] > len(best):
                    best = left[i - current[j]:i]
        previous = current
    return best


@pytest.mark.parametrize("rule_id", NEW_RULE_IDS)
def test_claim_and_counter_do_not_copy_the_source_sentence(rule_id):
    """原句进索引的 `quote`，`claim`/`counter` 必须是我们自己的读法。

    阈值取 8：术语（六合、三合、太极贵、禄前二辰这类）不可避免地重合，
    但连续 8 个字与原文一模一样，基本就是把原句搬过来当自己的话了。
    """
    rule = _by_id()[rule_id]
    quote = _source(rule).quote
    for field_name in ("claim", "counter"):
        text = getattr(rule, field_name)
        run = _longest_common_run(text, quote)
        assert len(run) < 8, (
            f"{rule_id} 的 {field_name} 与原文连续重合 {len(run)} 字：{run!r}"
            "——原句归 quote，读法要自己写")


@pytest.mark.parametrize("rule_id", NEW_RULE_IDS)
def test_counter_says_what_the_source_says_and_what_we_decline(rule_id):
    """原书若作吉凶断，`counter` 必须写明"我们只取结构、不取判词"。

    这条防的是一种很隐蔽的改写：把"某煞主血光"读成"你反应快"，
    读者看到的是好话，却没有任何地方告诉他原文说的是凶。
    """
    rule = _by_id()[rule_id]
    assert "原书" in rule.counter, (
        f"{rule_id} 的 counter 没提原书怎么讲：中性读法必须交代它与原文断语的关系")
    assert any(marker in rule.counter for marker in DISCLOSURE_MARKERS), (
        f"{rule_id} 的 counter 没说清我们放弃了原书的哪一层："
        f"至少要出现 {DISCLOSURE_MARKERS} 之一")


# ── 7. 档位：单源只到 cited，旁证不冒充主证 ─────────────────────────────────

@pytest.mark.parametrize("rule_id", NEW_RULE_IDS)
def test_status_level_and_strength_are_the_declared_ones(rule_id):
    rule = _by_id()[rule_id]
    citation = rule.citation

    assert rule.system == "bazi"
    assert citation.status == STATUS_CITED, (
        f"{rule_id} 只有一部书的落点：corroborated/verified 要两个独立来源，凑不得")
    assert citation.level == LEVEL_COMMON
    assert citation.verified is False
    assert rule.strength == STRENGTH_CORROBORATE, (
        f"{rule_id} 是不该冒充主证的：神煞只作旁证，关系结构也只说明盘上有这个结构")
    assert len(citation.sources) == 1
    assert citation.validate() == [], (rule_id, citation.validate())


def test_topics_are_not_newly_invented():
    """topic 必须落在既有条目的标签集里：现有集合从表里取，不手抄一份。

    新开一个 topic 等于给报告分段加一格，那是产品层面的决定；
    跟着一批条目顺手加标签，页面就会多出一段没人想过的内容。
    """
    existing = {rule.topic for rule in knowledge.rules_for("bazi")
                if rule.id not in NEW_RULE_IDS}
    assert existing, "既有条目一个 topic 都没有：先看 rules_bazi.py 是不是被清空了"
    for rule in _new():
        assert rule.topic in existing, (
            f"{rule.id} 的 topic {rule.topic!r} 不在既有标签 {sorted(existing)} 里")
