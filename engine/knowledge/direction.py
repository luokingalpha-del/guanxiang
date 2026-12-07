# -*- coding: utf-8 -*-
"""同向性登记表：**原文那一段到底有没有在说我们那句话**。

## 为什么单独一个模块

K1 量的是「书页级定位率」——它只证明"能指到某书某段"。`docs/62 §8` 早就写过
「引文 `in` 得到只证明**没被篡改**，不证明**同向**」，但直到 P5 结束，
61 条里 50 条的落点从没判过同向性。这个模块把那 50 条判完的结果变成**机器可读的数据**，
让 K1 与「档位」不再靠"有段落就等于有依据"这个默认假设。

规程（判据、四种判定、后果）在 `docs/67-同向性判定规程.md`，本模块只做三件事：
读登记表、验登记表、把判定翻译成档位与统计口径。

## 数据放在哪、为什么不放在 canon 目录

`engine/knowledge/data/direction.json`。**不放 `data/canon/` 是因为 `canon.load_all_indexes()`
会把该目录下每个 `*.json` 当成一本典籍索引**（只跳过 `terms.json`），
登记表混进去会立刻抛「缺 book 或 entries」。这不是洁癖：那个函数是 K1 分母的来源，
让它把判定表当书读，就等于让"书"的数量莫名多一本。

## 为什么值是**列表**

一条条目可能引多段（`bz.kuigang` 引三本书）。判定是**对着某一段**做的，
所以登记表存的是"该条目的所有段落判定"，一条一记录。`grade_for()` 取其中**最强**的
一条（顺序：支持 > 弱支持 > 反向 > 无对应）——但每条原始判定都留着，
因为"三段里只有一段支持"这件事本身必须可查，不能被"取最强"抹掉。

## 登记表为什么带 `quote_sha256`

判定是**对着某一段引文**做的。引文一改（换版、改字、补段），旧判定就不再成立，
但它的 `verdict` 还留在文件里，看起来像"已经判过了"。所以每条判定记下引文摘要：
摘要对不上就当**过期**，`validate()` 报出来。**宁可让统计报错，
也不许让一条过期判定继续给档位作保。**
"""

from __future__ import annotations

import json
from pathlib import Path

from engine.knowledge import canon

# ── 四种判定（`docs/67 §2`，没有第五种） ────────────────────────────────────

VERDICT_SUPPORT = "支持"      # 原文直接说了 claim 的核心
VERDICT_WEAK = "弱支持"       # 原文只覆盖一部分/上位概念（必须写出缺哪一环）
VERDICT_REVERSE = "反向"      # 原文说的方向相反
VERDICT_NONE = "无对应"       # 引的这段里没有一句在讲这件事（假落点）
VERDICTS = (VERDICT_SUPPORT, VERDICT_WEAK, VERDICT_REVERSE, VERDICT_NONE)

# 强度排序：一条条目引多段时取最强。`无对应` 排最后（它连"在讲这件事"都不成立）。
_STRENGTH = {VERDICT_SUPPORT: 3, VERDICT_WEAK: 2, VERDICT_REVERSE: 1, VERDICT_NONE: 0}

# 「原文确实在讲这件事」的三档。`无对应` 不在里面：假落点不能算"指到了原文"。
ANCHORING_VERDICTS = (VERDICT_SUPPORT, VERDICT_WEAK, VERDICT_REVERSE)

# 判定 → 协议档位（`docs/67 §5` 的表，这里是唯一实现处）。
# 用字符串而不是 import `provenance` 的常量，是为了避免循环导入；
# `tests/test_knowledge_direction.py` 拿 `provenance.GRADES` 核对这四个值都在里面。
#
# 为什么 `无对应` 不落成「本工具推演」：那条读法确实是我们的，但它**另外**有一件
# 必须被看见的事实——我们引了一段并不在讲这件事的原文。落成「本工具推演」会把这件
# 事藏进一个中性词里；落成「落点不对题」才让人一眼看见"这里引错了"。
GRADE_BY_VERDICT = {
    VERDICT_SUPPORT: "原典直引",
    VERDICT_WEAK: "原典部分支持",
    VERDICT_REVERSE: "反证入仓",
    VERDICT_NONE: "落点不对题",
}

DIRECTION_PATH = Path(__file__).resolve().parent / "data" / "direction.json"

MIN_ANCHOR_CHARS = 4


class DirectionError(ValueError):
    """登记表坏了、过期了、或判定与规程冲突。**一律抛错，不静默跳过。**"""


def _normalize(text: str) -> str:
    return "".join(text.split())


def _as_records(value) -> list[dict]:
    """一条登记值允许是单记录或记录列表；统一成列表。

    允许单记录是为了手写方便（只有一段的条目占 80%），但**内部一律按列表处理**，
    免得"单条"与"多条"两条代码路径各自出错。
    """
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    raise DirectionError(f"登记值既不是对象也不是列表：{value!r}")


def load(path: Path | None = None) -> dict[str, list[dict]]:
    """读登记表 → {条目 id: [判定记录, …]}。文件不存在返回空字典（=一条都没判）。

    按 (路径, mtime, 大小) 缓存：`match()` 会对每一张盘、每一条命中条目问一次判定，
    不缓存就是每问一次读一次盘。缓存键里有 mtime，改文件后立刻失效——
    不缓存内容而缓存"文件版本"，所以不会出现"改了登记表但进程还吐旧判定"。
    """
    target = Path(path) if path is not None else DIRECTION_PATH
    if not target.is_file():
        return {}
    stat = target.stat()
    key = (str(target), stat.st_mtime_ns, stat.st_size)
    cached = _CACHE.get("key")
    if cached == key:
        return _CACHE["value"]  # type: ignore[return-value]
    data = json.loads(target.read_text(encoding="utf-8"))
    verdicts = data.get("verdicts")
    if not isinstance(verdicts, dict):
        raise DirectionError(f"{target.name} 缺 verdicts：没有条目就不是登记表")
    loaded = {str(k): _as_records(v) for k, v in verdicts.items()}
    _CACHE["key"] = key
    _CACHE["value"] = loaded
    return loaded


# 进程内缓存：(路径, mtime, 大小) → 登记表。见 `load()` 里的理由。
_CACHE: dict[str, object] = {}


def _index_lookup(book: str, paragraph: str) -> str | None:
    """在典籍索引里找出该段的引文；找不到返回 None（调用方按"落点不存在"处理）。"""
    index = canon.load_index(book)
    if not index:
        return None
    entry = index.get("entries", {}).get(paragraph)
    if not isinstance(entry, dict):
        return None
    quote = str(entry.get("quote") or "")
    return quote or None


def validate(verdicts: dict[str, list[dict]] | None = None) -> list[str]:
    """检查登记表的每一条记录，返回问题清单（空 = 没问题）。

    检查项（每条都能单独说明为什么）：

    1. `verdict` 必须是四值之一——发明第五种就等于让统计口径悄悄分叉；
    2. `anchor` 必须**逐字**出现在该段引文里（去空白后比较）——这是判定的证据，
       找不到 anchor 的判定等于没判（`docs/67 §3`）；
    3. `anchor` 至少 4 字——一个字的 anchor 谁都能凑；
    4. `quote_sha256` 必须与该段引文现在的摘要一致——否则是**过期判定**；
    5. `book`/`paragraph` 必须真的在索引里——判定不许挂在一个不存在的落点上；
    6. `why`/`doubt`/`judged_by`/`judged_at` 不许空——空着就是没人负责；
    7. `弱支持` 的 `why` 里必须有「缺」字（规程要求写出缺哪一环）——不给这一条，
       `弱支持` 会变成所有拿不准的判定都能躲的挡箭牌；
    8. 同一条目**同一段**不许有两条判定（两套结论并存 = 没判）。
    """
    items = load() if verdicts is None else verdicts
    problems: list[str] = []
    for rule_id, records in sorted(items.items()):
        if not records:
            problems.append(f"{rule_id}: 判定为空列表")
            continue
        seen: set[tuple[str, str]] = set()
        for record in records:
            verdict = str(record.get("verdict") or "").strip()
            book = str(record.get("book") or "").strip()
            paragraph = str(record.get("paragraph") or "").strip()
            key = (book, paragraph)
            if key in seen:
                problems.append(f"{rule_id}: {book}/{paragraph} 有两条判定（等于没判）")
            seen.add(key)
            if verdict not in VERDICTS:
                problems.append(f"{rule_id}: 判定 {verdict!r} 不在四种之内")
                continue
            quote = _index_lookup(book, paragraph)
            if quote is None:
                problems.append(f"{rule_id}: 索引里找不到 {book}/{paragraph}")
                continue
            anchor = str(record.get("anchor") or "").strip()
            if len(_normalize(anchor)) < MIN_ANCHOR_CHARS:
                problems.append(
                    f"{rule_id}: anchor 少于 {MIN_ANCHOR_CHARS} 字（{anchor!r}）——判定没有证据")
            elif _normalize(anchor) not in _normalize(quote):
                problems.append(f"{rule_id}: anchor {anchor!r} 不在该段引文里")
            sha = str(record.get("quote_sha256") or "").strip()
            if not sha:
                problems.append(f"{rule_id}: 缺 quote_sha256——没有摘要就防不住引文改动")
            elif sha != canon.quote_sha256(quote):
                problems.append(f"{rule_id}: 引文已变，判定过期（请重判）")
            for field in ("why", "doubt", "judged_by", "judged_at"):
                if not str(record.get(field) or "").strip():
                    problems.append(f"{rule_id}: {field} 为空")
            if verdict == VERDICT_WEAK and "缺" not in str(record.get("why") or ""):
                problems.append(f"{rule_id}: 弱支持必须在 why 里写出「缺」哪一环")
    return problems


def verdict_for(rule_id: str) -> dict | None:
    """取一条条目的**有效**判定记录（多段时取最强）；没有就返回 None。

    返回的记录里多一个 `verdicts` 字段，列出该条目所有段落判定，
    便于报告里说"三段里只有一段支持"。
    """
    records = load().get(rule_id)
    if not records:
        return None
    best = max(records, key=lambda record: _STRENGTH.get(
        str(record.get("verdict") or "").strip(), -1))
    out = dict(best)
    out["verdicts"] = tuple(str(record.get("verdict") or "").strip() for record in records)
    return out


def grade_for(rule_id: str) -> str | None:
    """判定 → 档位。未判返回 None——**不返回默认档位**：默认值会让"没判"看起来像"判过了"。"""
    record = verdict_for(rule_id)
    if not record:
        return None
    return GRADE_BY_VERDICT.get(str(record.get("verdict") or "").strip())


def anchors(rule_id: str) -> bool:
    """该条目的落点是否真的在讲这件事（`支持`/`弱支持`/`反向` 为真，`无对应`/未判为假）。

    K1 用这个判据把 `无对应` 从分子里剔除。**未判按假处理**是刻意的：
    宁可让 K1 显示"没判过的不算"，也不许它靠"还没看"拿分。
    """
    record = verdict_for(rule_id)
    if not record:
        return False
    return str(record.get("verdict") or "").strip() in ANCHORING_VERDICTS


def coverage() -> dict:
    """K7 同向性判定覆盖率：已判条目 / 应判条目。

    "应判" = 引了原典落点的条目（`Source.is_canonical` 非空且 `paragraph` 非空）。
    与 K1 的分母同源，但问的是两件事：K1 问"有没有落点"，K7 问"落点判过没有"。
    """
    from engine.knowledge import rules_for

    judged = load()
    total = 0
    covered = 0
    missing: list[str] = []
    # 星盘（P5-81）的 12 条也挂原典落点，所以同样进 K7 的应判集合：
    # 只量八字/紫微会让"星盘判过没有"这个问题没有答案。
    for board in ("bazi", "ziwei", "astro"):
        for rule in rules_for(board):
            canonical = [s for s in rule.citation.sources
                         if s.is_canonical and s.paragraph.strip()]
            if not canonical:
                continue
            total += 1
            if rule.id in judged:
                covered += 1
            else:
                missing.append(rule.id)
    counts = {verdict: 0 for verdict in VERDICTS}
    per_record = {verdict: 0 for verdict in VERDICTS}
    for records in judged.values():
        for record in records:
            verdict = str(record.get("verdict") or "").strip()
            if verdict in per_record:
                per_record[verdict] += 1
        effective = verdict_for_from(records)
        if effective in counts:
            counts[effective] += 1
    return {"covered": covered, "total": total, "missing": tuple(missing),
            "counts": counts, "records": sum(len(r) for r in judged.values()),
            "per_record": per_record}


def verdict_for_from(records: list[dict]) -> str:
    """给定一组记录，返回最强判定（空列表返回空串）。`verdict_for()` 的内部实现，外露供测试。"""
    if not records:
        return ""
    best = max(records, key=lambda record: _STRENGTH.get(
        str(record.get("verdict") or "").strip(), -1))
    return str(best.get("verdict") or "").strip()


# 判定 → 给读者/模型看的一句话。**只能在这么一处写**：
# 报告里、提示词里、导出文档里各写一份，迟早出现"报告说原文支持、提示词说原文反对"。
# 三条声称"原文在讲这件事"的档位都要附上 anchor——读者要能自己回去核对那一句。
_NOTE_BY_VERDICT = {
    VERDICT_SUPPORT: "原典直接讲过这一点（原文「{anchor}」）",
    VERDICT_WEAK: "原典只支持其中一半，缺的那环是我们的推演（原文「{anchor}」）",
    VERDICT_REVERSE: ("**原文方向与此相反**（原文「{anchor}」）：引用它时须说明这是反证，"
                      "不能当作支持；把它说成「原典认为如此」就是造假"),
    VERDICT_NONE: ("所引段落并未论及此点（那一段只讲到「{anchor}」）："
                   "这条读法属本工具推演，不要说出「原典说」三个字"),
}


def describe(rule_id: str) -> str | None:
    """一条条目的同向性说明（给报告/提示词直接用的那句话）；没判过返回 None。"""
    record = verdict_for(rule_id)
    if not record:
        return None
    verdict = str(record.get("verdict") or "").strip()
    template = _NOTE_BY_VERDICT.get(verdict)
    if template is None:
        raise DirectionError(f"未知判定 {verdict!r}：只在 {VERDICTS} 里")
    return template.format(anchor=record.get("anchor") or "")


def uncited(rule_id: str, cited) -> str | None:
    """最强判定的那段**在不在该条目的依据里**；不在就返回一句人话，在就返回 None。

    为什么要这条检查（P5-22）：direction.json 与 
ules_*.py 是两份独立的数据，
    它们各自都自洽，**但没人保证它们指向同一段**。P5-21 就撞到过这个缝：
    z.ditian.tongguan 的最强判定来自〈戰合論〉，而依据只引了〈通隔論〉——
    读者拿到一个在自己能查的那段里找不到的 anchor，这正是本项目最想消灭的
    「看起来可核」。修法是给该条目补上那个段落（_ditian_two()），
    而不是把判定挪回去迎合依据。

    cited 收 (book, paragraph) 的集合，不直接收 Rule：direction 是数据层，
    反过来依赖 schema/
ules_* 会让判定在讲哪一段这件事与条目定义互相牵扯。
    """
    record = verdict_for(rule_id)
    if not record:
        return None
    book = str(record.get("book") or "").strip()
    paragraph = str(record.get("paragraph") or "").strip()
    pairs = {(str(b).strip(), str(p).strip()) for b, p in cited}
    if (book, paragraph) in pairs:
        return None
    return (f"{rule_id} 的最强判定（{record.get('verdict')}）落在 {book}/{paragraph}，"
            f"但这条依据只引了 {sorted(p for _, p in pairs)}：读者找不到那个 anchor，"
            "请把该段落补进依据，不要为了对上而改判定")


def payload(rule_id: str) -> dict | None:
    """结构化版本，给 `match()` 塞进命中条目（模型与前端都从这一处取）。"""
    record = verdict_for(rule_id)
    if not record:
        return None
    return {
        "verdict": str(record.get("verdict") or "").strip(),
        "grade": GRADE_BY_VERDICT.get(str(record.get("verdict") or "").strip(), ""),
        "anchor": record.get("anchor") or "",
        "paragraph": record.get("paragraph") or "",
        "note": describe(rule_id) or "",
        "why": record.get("why") or "",
    }
