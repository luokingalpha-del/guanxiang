# -*- coding: utf-8 -*-
"""原典判据卡：把引擎已经算好的原典判据裁成"写手能用的材料"。

## 为什么需要这一层（Fact，实测）

引擎其实已经把原典算进来了：八字盘里带 `knowledge`（本机实测 **10 条**，紫微 1 条），
每条长这样——

    id        bz.tiande
    claim     「天德在盘：遇到麻烦时容易出现化解口……」
    evidence  {text: 原典原文, book: 三命通會（维基文库电子本…）, paragraph: 卷三·论天月德}
    counter   反方 + 「原书口径」辨析（哪一句取、哪一句不取）
    when      适用条件 [[神煞, 天德贵人]]
    origin    {verdict: 支持/弱支持/反向/无对应, grade: 原典部分支持/反证入仓…}

**但它一条都没发给写手**：`llm_writer.BAZI_KEYS` 只发 `pillars/day_master_strength/pattern/
yongshen/dayun/liunian`，`prompts/` 目录里「原典」出现 0 次。
于是写手拿到的全是结论碎片，写"事"只能靠一般社会经验——这就是套话与通用标题的根因。

## 这一层做什么、不做什么

- **做**：把 knowledge 裁成判据卡（去重、去内部字段、`when` 说成人话），随 payload 发给写手。
- **不做**：不截断引文。引文一字不改是本仓的硬约束（`claim`/`citation.text`/`quote` 不许动），
  所以宁可少发几条，也不把原典揉成半句。条数由 `limit` 控制，不由裁剪控制。
- **不做**：不让写手自己去检索原典（全库 RAG）。"这一条判断该挂哪本原典"是引擎按判据生成的，
  交给模型检索等于把这个最专业的判断交给运气。

## 材料顺序（P5-53）

发给写手的顺序必须由**这次的入口**决定，不能由调用方恰好怎么拼 `charts` 决定。
`oneshot.CHART_KINDS` 现在是 `("bazi", "ziwei", "astro")`，所以八字首轮"看起来"八字在前；
那是插入顺序的偶然结果，不是契约——换一个调用方（报告、合参、将来的紫微入口）拼法一变就会翻。
所以 `cards_from(primary=...)` 显式把主体系排到前面，顺序断言由 `tests/test_p553_*` 钉住。

**不丢次要体系**：跨体系互证是有价值的（P5-42 的合参路径就靠它），这里只改顺序，
不因为"不是主体系"删条目。真正会少条目的是每体系 `MAX_PER_SYSTEM` 那道上限，
它以前静默截断；现在把 `stats["dropped"]` 交出去（`llm_writer` 记进写手的 `last_meta`），
截了多少条、截的是哪个体系，可查。
"""
from __future__ import annotations

MAX_PER_SYSTEM = 6

# 判据卡只带写手要用的字段。`strength`/`topic` 留在引擎里：写手看到"旁证"会开始讨论证据等级，
# 那不是读者要的东西；证据等级由 `judgment_cards.py` 之外的界面层表达。
CARD_FIELDS = ("id", "claim", "quote", "source", "verdict", "grade", "counter", "when")

# 适用条件里的位置编码 → 人话。只翻这几个：其余是中文或专名，翻了反而错。
WHEN_TOKENS = {"year": "年柱", "month": "月柱", "day": "日柱", "hour": "时柱",
               "pillar": "柱", "palace": "宫"}


def _when_text(when) -> str:
    """适用条件说成人话：`[[神煞, 天德贵人]]` → `神煞：天德贵人`。"""
    rows: list[str] = []
    for row in when or []:
        if isinstance(row, (list, tuple)):
            # 中间一格是引擎的位置编码（month/hour…）。原样发给写手会变成
            # 「十神干：month：正印」这种夹生话，只能说成人话。
            parts = [WHEN_TOKENS.get(str(item).strip().lower(), str(item).strip())
                     for item in row if str(item).strip()]
            if parts:
                rows.append("·".join(parts))
        elif str(row).strip():
            rows.append(str(row).strip())
    return "；".join(rows)


def _source_text(evidence: dict) -> str:
    """出处：书名 + 篇/卷。书名里已经带了版本说明（"未与影印本对校"），照抄不改。"""
    book = (evidence.get("book") or "").strip()
    paragraph = (evidence.get("paragraph") or "").strip()
    if book and paragraph:
        return f"{book}·{paragraph}"
    return book or paragraph


def card_of(item: dict) -> dict | None:
    """一条 knowledge → 一张判据卡。没有原文引用的不放行：没有引文就不是"可核"。"""
    evidence = item.get("evidence") or {}
    if not isinstance(evidence, dict):
        return None
    quote = (evidence.get("text") or "").strip()
    claim = (item.get("claim") or "").strip()
    ident = (item.get("id") or "").strip()
    if not (ident and claim and quote):
        return None
    origin = item.get("origin") or {}
    return {
        "id": ident,
        "claim": claim,
        "quote": quote,
        "source": _source_text(evidence),
        "verdict": (origin.get("verdict") or "").strip(),
        "grade": (origin.get("grade") or "").strip(),
        "counter": (item.get("counter") or "").strip(),
        "when": _when_text(item.get("when")),
    }


def _ordered_systems(charts: dict | None, primary: str | None) -> list[tuple[str, dict]]:
    """主体系在前，其余保持调用方给的相对顺序。

    `primary` 是 `llm_writer` 从 `ctx["kind"]` 取的那个"这次以谁为主"。
    它不在 `charts` 里时（星座/单盘/调用方没给）退回插入顺序——不猜、不补。
    """
    charts = charts or {}
    order = ([primary] if primary in charts else []) + [k for k in charts if k != primary]
    return [(kind, charts[kind]) for kind in order if isinstance(charts[kind], dict)]


def cards_from(charts: dict | None, *, limit: int = MAX_PER_SYSTEM,
               primary: str | None = None,
               stats: dict | None = None) -> list[dict]:
    """本会话所有体系的判据卡，**主体系在前**、每体系最多 `limit` 条。

    顺序即引擎给知识的顺序（已按判据重要度排过），这里不按"好看"重排——
    重排会让"为什么先给我这条"变成一个新的不可解释的规则。唯一的例外是体系之间：
    当前盘的主体系先入列（八字入口 → 八字条目在前），次要体系随后，但不删。

    `stats` 是出参（与 `oneshot.reading(charts_out=...)` 同一个模式）：填
    `{"primary", "by_system", "dropped", "total"}`。`dropped` 只记真被
    `limit` 截掉的条数——以前这处截断是静默的，写手看见 6 条、引擎有 9 条，
    事后没人能说出少了哪三条。
    """
    out: list[dict] = []
    by_system: dict[str, int] = {}
    dropped: dict[str, int] = {}
    for kind, chart in _ordered_systems(charts, primary):
        taken = 0
        over = 0
        for item in chart.get("knowledge") or []:
            if not isinstance(item, dict):
                continue
            card = card_of(item)
            if card is None:
                continue
            if taken < limit:
                out.append(card)
                taken += 1
            else:
                over += 1
        by_system[kind] = taken
        if over:
            dropped[kind] = over
    if stats is not None:
        stats.update({"primary": primary, "by_system": by_system,
                      "dropped": dropped, "total": len(out)})
    return out


def index_of(charts: dict | None) -> dict[str, dict]:
    """id → 判据卡（**不设上限**）。校验与界面解析用，写手那只给前几条。"""
    index: dict[str, dict] = {}
    for chart in (charts or {}).values():
        if not isinstance(chart, dict):
            continue
        for item in chart.get("knowledge") or []:
            if not isinstance(item, dict):
                continue
            card = card_of(item)
            if card is not None:
                index.setdefault(card["id"], card)
    return index


def resolve(ids: list[str] | tuple[str, ...], charts: dict | None) -> list[dict]:
    """卡片声明的判据 id → 可展示的判据卡（含原文与出处）。查不到的 id 原样标出来。"""
    index = index_of(charts)
    out: list[dict] = []
    for ident in ids or []:
        card = index.get(ident)
        if card is None:
            out.append({"id": ident, "quote": "", "source": "", "verdict": "unknown"})
        else:
            out.append({"id": card["id"], "claim": card["claim"], "quote": card["quote"],
                        "source": card["source"], "verdict": card["verdict"],
                        "grade": card["grade"]})
    return out
