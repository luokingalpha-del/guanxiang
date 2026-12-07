r"""知识权威性指标 K1–K6 + K5b（P4-0：把 docs/62 §4 的六行表格变成能重跑的数）。

跑法：
    & '.\_tools\python311\python.exe' _tools\knowledge_metrics.py            # 人读
    & '.\_tools\python311\python.exe' _tools\knowledge_metrics.py --json     # 机器读
    & '.\_tools\python311\python.exe' _tools\knowledge_metrics.py --verbose  # 逐条列 id

为什么要有这个脚本：`docs/62 §4` 的六项指标如果不落成脚本事，它们就只是文档里的形容词。
"我们的知识很丰富"必须能被数出来，而且**数法写在代码里**，不能每次换一种数法。

## 六项定义 + 一条补项（这里的定义是唯一口径，文档只是转载）

K5b 不是 K1–K6 里的第七项，而是 D3 为"塔罗/卦的术语不进 K5 那个分母"单开的两条分母；
它排在 K5 后面是因为它只回答 K5 回答不了的那半个问题。

**K1 书页级定位率** = `paragraph` 非空且 `paragraph != text` 的条目 / 条目总数。
  为什么要求 `paragraph != text`：口诀档把韵文本身当段落定位（`paragraph` 等于引文），
  那只说明"这段文本在我们手上"，不说明"我们能指到某书的某一段"。两者混算＝把自证当定位。

**K2 独立来源分布** = 每条 `sources` 里 distinct `book` 数，按 0 / 1 / 2+ 分桶。
  **只数独立源**：`Source.independent=False` 的那些（`本工具结构推演`、`神煞通行口诀`、
  `紫微斗數系通行说法`）即便写了书名也不进这个桶——否则"一句口诀 + 一句通行读法"
  会被算成"两个来源"，而这正是自证的样子。被排除的书名会在输出里点名，不玩暗扣。
  （回填轮修：原实现只排除了自撰与口诀两个**硬编码书名**，且 `_buckets()` 根本没过滤，
  于是 8 条口诀条目与 4 条通行读法条目都被算成"1 部"。修饰词与定义不符时，改实现不改定义。）

**K3 `verified` 条目数** = `citation.status == "verified"` 的条数。
  另给"其中 collation 只有電子本"的条数（P4-1 加字段后才有意义，P4-0 恒为 0）。

**K4 原典覆盖率** = 分母是"我们实际讲的「主题×体系」切片数"（`Rule.topic` × `system`），
  分子是其中至少有一条已挂上 L0 原典落点的切片数。
  **刻意不用条目数当分母**（docs/62 §4 明写"不是条目数"）：条目数是工作量，主题数才是覆盖面。
  另给一个"说法级"诊断数（有落点的条目/条目总数）——它不是 K4，只是同一个分子换了分母，
  用来看 K4 的粗粒度到底粗到什么程度。

**K5 术语挂载率** = 分母是报告口径的术语总数（`engine.reading.lexicon.GLOSSARY`：
  报告里被要求翻成白话的词就是这些），分子是术语↔原典对照表里已挂载 L0 落点的术语数。
  另给下界：49 条知识条目文案里**实际出现**的术语数——那是"实际用到"的硬下界，
  防止分母比实际需要大得离谱（分母虚高会让这个比率永远看起来很低，也是一种骗）。
  **分母剔除塔罗/卦术语**（D3 决策）：这两类词的口径与八字/紫微不同源（PKT 是英文底本、
  卦的术语连对照表都还没有），混进同一个分母等于让两种证据标准共用一个比率。
  剔除后它们仍在报表里，只是挪到 K5b 的两条独立分母上（见下）。

**K5b 塔罗/卦术语挂载率** = 两条**分开**的分母，各给分子：

  - 塔罗：分母＝报告口径术语表里 `group="塔罗"` 的词（塔罗真正会外发、且要求翻白话的黑话）；
  - 卦：分母＝卦板块真实外发的结构词（`本卦/互卦/变卦/动爻/体/用/体用`）
    ＋体用五关系（`比和/用生体/体生用/体克用/用克体`，直接取自
    `engine.gua.meihua.RELATION_TONE` 的键）。

  分子＝这些词里已经挂上原典落点的数量（口径与 K5 同一个术语↔原典对照表 `terms.json`）。

  **K5b 与 K5 的口径差别（不许混算，D3）**：
  1. 分母**不相交**：术语表里凡属塔罗/卦的词，K5 分母一律剔除（`provenance.split_terms()`
     一处定义，本脚本只调用）。所以同一个词不会同时在两条比率里出现；
  2. 分子同一张表：两处都读 `terms.json`，差别只在分母——这样 K5b 涨的时候能立刻分清是
     "塔罗/卦刚挂了原典"还是"八字/紫微分母变了"；
  3. 不合并成一条：把两个小分母并进 228 会让 K5 看起来"掉了几个点"，而那几个点代表的是
     **另一个板块的底本状态**，不是八字/紫微的退步；
  4. 为什么不干脆不算塔罗/卦：不算就等于"这两个板块有没有依据"永远只能靠读代码回答，
     而它们恰好是"底本/坐标好、读法完全没接线"的两个板块（docs/65 §0）——最该被量化的就是它们。

**K6 自撰与无落点显式化** = (`本工具推演` 条目数, `通行说法` 但 `paragraph` 为空的条目数)。
  两个数都必须逐条可见（`--verbose` 给 id），不许在页面上平均成一句"多数条目为通行说法"。

## K1 的分母为什么走出处协议（`engine.knowledge.provenance`）

K1 的分子/分母现在由 `provenance.counted(..., METRIC_K1)` 给出，而不是在本脚本里
再写一遍"遍历 ziwei/bazi/astro"：塔罗与卦的条目**在协议层就按 `counts_in_k1` 字段被过滤掉**，
本脚本没有机会把它们算进去（D3）。塔罗的坐标是校对页、卦只有 64 卦的文本层坐标，
两者都不产生 `paragraph`，所以它们即便被误传进来也不会出现在 K1 的分子里——
但"不会算错"不等于"不会算进去"，字段过滤管的是分母。

## L0 落点的判据（`canon_hit`）

来源的 `book` 有原典索引，**且** `paragraph` 是该索引里的键。只写了个"像段落名"的字符串
不算——这正是 docs/62 §8 第 6 条要防的编造（"填了个看起来像的段位名"）。

原典索引的契约（P4-1 起生效，`engine/knowledge/data/canon/<书>.json`）：

    {"book": "紫微斗數全書", "edition": "…", "source_url": "…",
     "entries": {"卷一·太極星": {"juan": "卷一", "quote": "…", "url": "…",
                                "revision": 123456, "sha256": "…"}, …}}

术语表契约（`canon/terms.json`）：

    {"terms": {"命宫": {"book": "紫微斗數全書", "juan": "卷二", "quote": "…",
                        "url": "…", "revision": 123456, "sha256": "…"}, …}}

所有数字都是**现算**的：脚本里没有一处手写常量（计划值放在 `PLAN` 里，且只用于算差额）。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                         # noqa: E402
from engine.knowledge import provenance as kb_provenance    # noqa: E402
from engine.knowledge import direction as kb_direction      # noqa: E402
from engine.knowledge import rules_for                      # noqa: E402
from engine.knowledge import sources as kb_sources          # noqa: E402
from engine.knowledge.schema import (LEVEL_COMMON, LEVEL_DERIVED,  # noqa: E402
                                     STATUS_VERIFIED)

CANON_DIR = ROOT / "engine" / "knowledge" / "data" / "canon"
SNAPSHOT_DIR = CANON_DIR / "snapshots"

# 不是"独立著作"的 book：一个是本仓库自己的推论，一个是没有著作归属的韵文汇编。
# 这两个名字公开点名，避免"暗扣来源"式作弊。
NON_INDEPENDENT_BOOKS = tuple(source.book for source in kb_sources.SOURCES
                              if not source.independent)

# docs/62 §4 的计划值。只用来算差额，不参与任何"当前值"的计算。
PLAN = {
    "K1": "31 / 49（28 条紫微挂卷次 + 3 条八字升 verified）",
    "K2": "1 部:26、2 部:3（紫微按决策 4 停在 1 部）",
    "K3": "3（八字 3 条，collation=電子本）",
    "K4": "出基线后逐批抬高",
    "K5": "首版 30 个术语",
    "K5b": "D3：两条分开的分母，先出基线（不做计划值）",
    "K6": "2 / 39 逐条可见",
}


# ── 索引加载 ────────────────────────────────────────────────────────────────

def load_canon_index(base: Path | None = None) -> tuple[dict[str, dict[str, dict]], list[str]]:
    """返回 ({书名: {条目键: 条目}}, 问题列表)。

    形状由 `engine.knowledge.canon` 定义（单一口径），这里只做"读不出来要喊"。
    "文件读不出来"绝不等于"有索引"：坏文件进问题列表，并在输出里喊出来。
    """
    from engine.knowledge import canon

    directory = Path(base) if base is not None else canon.CANON_DIR
    if not directory.is_dir():
        return {}, [f"原典索引目录不存在：{_rel(directory)}（P4-1 之后创建）"]
    try:
        return canon.load_all_indexes(directory), []
    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
        return {}, [f"原典索引读不出来（{exc}），本行按 0 本书算"]


def load_term_index(base: Path | None = None) -> tuple[dict[str, dict], list[str]]:
    """返回 ({术语: 挂载记录}, 问题列表)。只认书+卷+引文+url+revision 齐的。"""
    problems: list[str] = []
    directory = Path(base) if base is not None else CANON_DIR
    path = directory / "terms.json"
    if not path.is_file():
        return {}, [f"术语对照表不存在：{_rel(path)}（P4-7 之后创建）"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {}, [f"{_rel(path)} 读不出来（{exc}），按 0 个挂载算"]
    terms = data.get("terms")
    if not isinstance(terms, dict):
        return {}, [f"{_rel(path)} 缺 terms，按 0 个挂载算"]
    mounted: dict[str, dict] = {}
    for term, item in terms.items():
        if not isinstance(item, dict):
            problems.append(f"术语「{term}」的记录不是对象，不算挂载")
            continue
        missing = [key for key in ("book", "juan", "quote", "url", "revision")
                   if not str(item.get(key) or "").strip()]
        if missing:
            problems.append(f"术语「{term}」缺 {missing}，不算挂载")
            continue
        mounted[term] = item
    return mounted, problems


def canon_hit(source, index: dict[str, dict[str, dict]]) -> bool:
    """L0 落点判据：书有索引，且 paragraph 是索引里的键（不是"看起来像"）。"""
    entries = index.get((source.book or "").strip())
    if not entries:
        return False
    key = (source.paragraph or "").strip()
    return bool(key) and key in entries


# ── 指标计算 ────────────────────────────────────────────────────────────────

def _all_rules() -> list[tuple[str, object]]:
    # 星盘（P5-81）进 K2/K4/K6/quadruple 的口径与八字/紫微一致：它也有条目、
    # 来源与主题，不进来会让"条目总数"与 K1 分母（`provenance` 现算）对不上。
    out: list[tuple[str, object]] = []
    for kind in ("ziwei", "bazi", "astro"):
        for rule in rules_for(kind):
            out.append((kind, rule))
    return out


def _buckets(rule) -> str:
    """按**独立**来源的 distinct 书数分桶（`independent=False` 的不算第二部）。"""
    books = {s.book.strip() for s in rule.citation.sources
             if s.book.strip() and s.independent}
    return "2+" if len(books) >= 2 else str(len(books))


def compute(canon_dir: Path | None = None) -> dict:
    """六个指标 + 明细。返回值只含可 JSON 化的原始数据，格式化留给 `render()`。

    `canon_dir` 只给测试换根目录用（造一份假原典索引，验证指标真的会动）。
    """
    index, canon_problems = load_canon_index(canon_dir)
    terms, term_problems = load_term_index(canon_dir)
    rules = _all_rules()

    # K1 ── 书页级定位率。分子分母都来自出处协议：塔罗/卦按 `counts_in_k1` 字段被过滤，
    # 这里没有"记得别把塔罗传进去"这种机会（D3）。
    k1_entries = kb_provenance.counted(kb_provenance.entries(), kb_provenance.METRIC_K1)
    # 分子认 `credits_k1` 而不是 `locates_page`：同向性判定为 `落点不对题` 的条目
    # 段落指得到、但那一段并不在讲这件事，算它就是给假落点记分（`docs/67 §5`）。
    # 分母由 `provenance.STATS_POLICY` 决定（现算，不在本脚本写死）：判定只让分子掉分，
    # 不让分母缩水——星盘 12 条（P5-81）进 K1 后分母随之变大，这是数据变化，不是口径放宽。
    k1_hits = [entry.entry_id for entry in k1_entries if entry.credits_k1]
    k1_offtopic = [entry.entry_id for entry in k1_entries
                   if entry.locates_page and not entry.credits_k1]

    # K2 ── 独立来源分布
    bucket_count = Counter(_buckets(r) for _, r in rules)
    books_count = Counter(s.book for _, r in rules for s in r.citation.sources)
    independent_2plus = sum(
        1 for _, r in rules
        if len({s.book.strip() for s in r.citation.sources
                if s.book.strip() and s.book.strip() not in NON_INDEPENDENT_BOOKS}) >= 2)

    # K3 ── verified
    verified = [r.id for _, r in rules if r.citation.status == STATUS_VERIFIED]
    verified_electronic = [
        r.id for _, r in rules
        if r.citation.status == STATUS_VERIFIED
        and any(getattr(s, "collation", "") == "電子本" for s in r.citation.sources)
    ]

    # K4 ── 原典覆盖率（分母＝主题×体系切片）
    slice_total: set[tuple[str, str]] = set()
    slice_hit: set[tuple[str, str]] = set()
    rule_hits = 0
    for kind, rule in rules:
        slice_key = (kind, rule.topic or "（未分类）")
        slice_total.add(slice_key)
        if any(canon_hit(s, index) for s in rule.citation.sources):
            rule_hits += 1
            slice_hit.add(slice_key)

    # K5 ── 术语挂载率；K5b ── 塔罗/卦各一条独立分母（D3：两条不相交）
    glossary: dict[str, dict] = {}
    glossary_note = ""
    try:
        from engine.reading.lexicon import GLOSSARY
        glossary = dict(GLOSSARY)
    except Exception as exc:                      # noqa: BLE001 —— 术语表坏了要喊，不能静默成 0
        glossary_note = f"术语表导入失败（{exc}）：K5 分母按 0 算，本行数字不可信"
    # 分母口径只在一处定义：`split_terms()` 把塔罗/卦的词从 K5 里剔除，
    # 同时给出 K5b 的两条分母。这里只调用、不另判。
    glossary_for_k5, k5b_terms = kb_provenance.split_terms(glossary)
    rule_text = "\n".join(f"{r.citation.text}\n{r.claim}\n{r.counter}" for _, r in rules)
    terms_in_rules = sorted(t for t in glossary_for_k5 if t and t in rule_text)
    k5_mounted = sorted(term for term in terms if term in glossary_for_k5)
    mounted_all = set(terms)
    k5b_boards = {}
    for board, names in k5b_terms.items():
        hit = sorted(name for name in names if name in mounted_all)
        k5b_boards[board] = {
            "name": kb_provenance.BOARD_NAMES[board],
            "mounted": len(hit),
            "terms": len(names),
            "ids": hit,
            # 分母逐词可见：不给词表，"0 / 9" 里的 9 是哪些词就只能靠读代码
            "denominator_ids": list(names),
        }

    # K6 ── 自撰与无落点
    derived = [r.id for _, r in rules if r.citation.level == LEVEL_DERIVED]
    common_no_locator = [r.id for _, r in rules
                         if r.citation.level == LEVEL_COMMON
                         and not r.citation.paragraph.strip()]

    # L0 盘点（顺带把"快照在不在"也数出来；快照是决策 2 的产物）
    snap_base = (Path(canon_dir) / "snapshots") if canon_dir is not None else SNAPSHOT_DIR
    snapshots = sorted(p for p in snap_base.rglob("*") if p.is_file()) \
        if snap_base.is_dir() else []
    snapshot_bytes = sum(p.stat().st_size for p in snapshots)

    return {
        "total": len(rules),
        "K1": {
            "hit": len(k1_hits),
            "total": len(k1_entries),
            "ids": sorted(k1_hits),
            # 段落指得到、但同向性判定为 `无对应` 的条目：它们**不**算命中。
            # 单列出来是为了让"判之前是 56、判之后是 52，差的 4 条在这"可当场对上。
            "offtopic": sorted(k1_offtopic),
        },
        "K7": kb_direction.coverage(),
        "K2": {
            "buckets": {k: bucket_count.get(k, 0) for k in ("0", "1", "2+")},
            "independent_2plus": independent_2plus,
            "books": dict(sorted(books_count.items(), key=lambda kv: (-kv[1], kv[0]))),
            "non_independent_books": list(NON_INDEPENDENT_BOOKS),
        },
        "K3": {
            "hit": len(verified),
            "ids": sorted(verified),
            "electronic_only": len(verified_electronic),
        },
        "K4": {
            "slices_hit": len(slice_hit),
            "slices_total": len(slice_total),
            "slices": sorted(f"{kind}/{topic}" for kind, topic in slice_total),
            "slices_with_canon": sorted(f"{kind}/{topic}" for kind, topic in slice_hit),
            "rule_level_hit": rule_hits,
            "rule_level_total": len(rules),
        },
        "K5": {
            "mounted": len(k5_mounted),
            "glossary": len(glossary_for_k5),
            "glossary_all": len(glossary),
            "excluded_from_k5": len(glossary) - len(glossary_for_k5),
            "terms_in_rules": len(terms_in_rules),
            "terms_sample": terms_in_rules[:20],
            "note": glossary_note,
        },
        # K5b：塔罗与卦的术语，两条**分开**的分母。分子与 K5 同一张对照表
        # （`terms.json`），但分母不相交——所以两行的比率可以各自解读，不会互相污染。
        "K5b": {
            "boards": k5b_boards,
            "excluded_from_k5": len(glossary) - len(glossary_for_k5),
            "note": "D3：塔罗/卦术语不进 K5 分母，改为这里的两条独立分母（口径见模块说明）",
        },
        "K6": {
            "derived": len(derived),
            "common_no_locator": len(common_no_locator),
            "derived_ids": sorted(derived),
            "common_no_locator_ids": sorted(common_no_locator),
        },
        "canon": {
            "books": {book: len(entries) for book, entries in sorted(index.items())},
            "snapshot_files": len(snapshots),
            "snapshot_bytes": snapshot_bytes,
            "problems": canon_problems + term_problems,
        },
        # 五板块的出处账面（`engine.knowledge.provenance` 现算）。K1/K5b 只覆盖"能计入"的
        # 那些板块；把**每个**板块的落点率与文本坐标分开列出来，才不会出现
        # "卦 64/64 有坐标"被读成"卦 64/64 有依据"这种误读。
        "provenance": kb_provenance.summary(kb_provenance.entries()),
        # docs/62 §6-2：引文四件套（url + revision + retrieved_at + sha256）的落地率。
        # P4-0 只看现状（schema 还没有这三列，所以恒为 0/缺列），P4-1 之后才有意义。
        "quadruple": _quadruple(rules),
    }


def _quadruple(rules) -> dict:
    """四件套落地率：url / revision / retrieved_at / sha256 各有多少来源填了。

    `sha256` 这一列**不查属性**：`Source` 上没有这个字段，摘要由 `quote` 现算。
    上一版在这里 `getattr(source, "sha256", "")`，于是它永远读到空串、永远报 0/53——
    一个测不到的指标比没有指标更坏，因为它会一直显示"缺口"，而缺口并不存在。
    """
    fields = ("url", "revision", "retrieved_at", "sha256")
    counts = {name: 0 for name in fields}
    sources_total = 0
    for _, rule in rules:
        for source in rule.citation.sources:
            sources_total += 1
            for name in fields:
                if name == "sha256":
                    # 有引文就能算摘要（口径与 canon.quote_sha256 同一处，不另写一份）
                    if source.quote and canon.quote_sha256(source.quote):
                        counts[name] += 1
                    continue
                if str(getattr(source, name, "") or "").strip():
                    counts[name] += 1
    return {"sources_total": sources_total, **counts}


# ── 输出 ────────────────────────────────────────────────────────────────────

def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def _pct(hit: int, total: int) -> str:
    return f"{hit * 100 // total}%" if total else "—"


def render(report: dict, verbose: bool = False) -> str:
    k1, k2, k3, k4 = report["K1"], report["K2"], report["K3"], report["K4"]
    k5, k6, canon = report["K5"], report["K6"], report["canon"]
    k5b = report["K5b"]
    quad = report["quadruple"]
    lines: list[str] = []

    lines.append("## K1–K6 + K5b 现状（现算，无手写常量）")
    lines.append("")
    lines.append("| # | 指标 | 当前 | 占比 | 计划值 |")
    lines.append("|---|---|---|---|---|")
    lines.append(f"| K1 | 书页级定位率 | {k1['hit']} / {k1['total']} | "
                 f"{_pct(k1['hit'], k1['total'])} | {PLAN['K1']} |")
    lines.append(f"| K2 | 独立来源分布 | 0 部:{k2['buckets']['0']}、"
                 f"1 部:{k2['buckets']['1']}、2+ 部:{k2['buckets']['2+']} | — | {PLAN['K2']} |")
    lines.append(f"| K3 | verified 条目 | {k3['hit']} | — | {PLAN['K3']} |")
    lines.append(f"| K4 | 原典覆盖率（主题×体系切片） | {k4['slices_hit']} / "
                 f"{k4['slices_total']} | {_pct(k4['slices_hit'], k4['slices_total'])} | "
                 f"{PLAN['K4']} |")
    lines.append(f"| K5 | 术语挂载率（八字/紫微/占星） | {k5['mounted']} / {k5['glossary']}（下界 "
                 f"{k5['terms_in_rules']}） | {_pct(k5['mounted'], k5['glossary'])} | "
                 f"{PLAN['K5']} |")
    for board, part in k5b["boards"].items():
        lines.append(f"| K5b | {part['name']}术语挂载率（分母独立） | "
                     f"{part['mounted']} / {part['terms']} | "
                     f"{_pct(part['mounted'], part['terms'])} | {PLAN['K5b']} |")
    k7 = report["K7"]
    lines.append(f"| K7 | 同向性判定覆盖率（K1 的落点判过没有） | "
                 f"{k7['covered']} / {k7['total']} | — | "
                 f"支持 {k7['counts']['支持']}、弱支持 {k7['counts']['弱支持']}、"
                 f"反向 {k7['counts']['反向']}、无对应 {k7['counts']['无对应']} |")
    lines.append(f"| K6 | 自撰 / 通行无落点 | {k6['derived']} / {k6['common_no_locator']} | — | "
                 f"{PLAN['K6']} |")
    lines.append("")

    lines.append("### K2 来源清单（book → 引用次数）")
    for book, count in k2["books"].items():
        mark = "（非独立著作，不计入 ≥2 部）" if book in k2["non_independent_books"] else ""
        lines.append(f"- {book}：{count}{mark}")
    lines.append(f"- ≥2 部且不含上述两者：{k2['independent_2plus']} 条")
    lines.append("")

    lines.append("### K4 主题切片（分母是覆盖面，不是条目数）")
    lines.append(f"- 切片全量：{'、'.join(k4['slices'])}")
    lines.append(f"- 已有 L0 落点：{'、'.join(k4['slices_with_canon']) or '（无）'}")
    lines.append(f"- 说法级诊断（不是 K4）：{k4['rule_level_hit']} / {k4['rule_level_total']} 条有落点")
    lines.append("")

    lines.append("### K5 术语")
    lines.append(f"- 已挂载原典：{k5['mounted']}")
    lines.append(f"- 报告口径术语表：{k5['glossary']} 个词条"
                 if k5["glossary"] else "- 报告口径术语表：0（见下方问题）")
    if k5["excluded_from_k5"]:
        lines.append(f"- 分母已按 D3 剔除塔罗/卦术语 {k5['excluded_from_k5']} 个"
                     f"（全表 {k5['glossary_all']} → {k5['glossary']}）：它们在 K5b 里单独量，"
                     "两条分母不相交")
    sample = "、".join(k5["terms_sample"]) or "（无）"
    lines.append(f"- {report['total']} 条文案里实际出现的术语（下界 {k5['terms_in_rules']}）：{sample}"
                 + ("…" if k5["terms_in_rules"] > len(k5["terms_sample"]) else ""))
    if k5["note"]:
        lines.append(f"- ⚠ {k5['note']}")
    lines.append("")

    lines.append("### K5b 塔罗/卦术语（两条分母，不与 K5 混算）")
    for board, part in k5b["boards"].items():
        sample = "、".join(part["ids"]) or "（无）"
        lines.append(f"- {part['name']}：已挂载 {part['mounted']} / {part['terms']}"
                     f"（{_pct(part['mounted'], part['terms'])}）；已挂的词：{sample}")
    lines.append(f"- 两条分母相加 = {sum(part['terms'] for part in k5b['boards'].values())} 个词，"
                 "**不并入** K5 的分母（D3）")
    lines.append(f"- {k5b['note']}")
    lines.append("")

    lines.append("### 五板块出处账面（出处协议现算：有坐标 ≠ 有读法落点）")
    for board, part in report["provenance"].items():
        layers = "／".join(f"{layer} {part['by_layer'][layer]}"
                          for layer in kb_provenance.LAYERS if part["by_layer"][layer])
        statuses = "／".join(f"{status} {part['by_status'][status]}"
                            for status in kb_provenance.STATUSES if part["by_status"][status])
        gate = []
        gate.append("进 K1" if part["counts_in_k1"] else "不进 K1")
        gate.append("进 K5" if part["counts_in_k5"] else "不进 K5（在 K5b）")
        lines.append(
            f"- {part['name']}：条目 {part['entries']}；{layers or '（无）'}；"
            f"有读法落点 {part['reading_locators']}（其中书页级段落 {part['page_locators']}）；"
            f"文本层坐标 {part['text_coordinates']}；{'、'.join(gate)}；{statuses or '（无）'}")
    lines.append("")

    lines.append("### K6 逐条（页面上也必须逐条可见，不许平均成一句）")
    lines.append(f"- 本工具推演 {k6['derived']} 条")
    if verbose:
        for rule_id in k6["derived_ids"]:
            lines.append(f"    - {rule_id}")
    lines.append(f"- 通行说法但无落点 {k6['common_no_locator']} 条")
    if verbose:
        for rule_id in k6["common_no_locator_ids"]:
            lines.append(f"    - {rule_id}")
    lines.append("")

    lines.append("### L0 原典层现状")
    if canon["books"]:
        for book, entries in canon["books"].items():
            lines.append(f"- {book}：{entries} 个条目键")
    else:
        lines.append("- 原典索引：无（0 本书）")
    lines.append(f"- 快照文件：{canon['snapshot_files']} 个 / {canon['snapshot_bytes']} 字节")
    for problem in canon["problems"]:
        lines.append(f"- ⚠ {problem}")
    lines.append("")

    lines.append("### 引文四件套（url + revision + retrieved_at + sha256）")
    lines.append(f"- 来源总数：{quad['sources_total']}")
    for name in ("url", "revision", "retrieved_at", "sha256"):
        lines.append(f"- {name} 已填：{quad[name]}")
    lines.append("")

    if verbose:
        lines.append("### K1 命中条目（paragraph 非空且不等于引文）")
        lines.extend(f"- {rule_id}" for rule_id in k1["ids"]) or lines.append("- （无）")
        lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知识权威性指标 K1–K6 + K5b")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--verbose", action="store_true", help="逐条列条目 id")
    args = parser.parse_args(argv)

    report = compute()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=False))
        return 0
    print(render(report, verbose=args.verbose))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
