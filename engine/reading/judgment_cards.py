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

## `quote` 是原文，`reading` 是我们的读法（这一节是修过的错，Fact）

旧实现的 `card_of` 把 `evidence["text"]`（**我们写的主表述**）塞进卡片的 `quote`，
界面「原典依据（N）」与提示词都把它当"原典原文"用。真实的逐字原文在
`evidence["sources"][i]["quote"]`（形如 `三命通會` / `紫微斗數全書` 的原文）。
实测：八字 38 条 + 紫微 44 条里 `citation.text`
能在底本快照里逐字找到的只有 **6 条**——也就是说旧 `quote` 里绝大多数是我们自己的话。

所以卡片现在有两个文本字段，读者侧与写手侧各用各的：

| 字段 | 是什么 | 来源 | 没有时 |
|---|---|---|---|
| `quote` | **原书逐字原文** | `sources[i]["quote"]`（按来源顺序取第一条非空） | 空串 |
| `reading` | **我们的读法/主表述**，不是原文 | `evidence["text"]` | 空串 |
| `verbatim` | `quote` 非空 ⇔ 这条能逐字核对 | 派生 | — |

**两档形状，不是一刀切**（用户定案）：

- 写手侧（`cards_from`）**两档都发**。星座 36 条全部没有底本（`attributed_common`，
  `quote` 恒空），而那是星座解读**唯一**的材料；把它们砍掉，星座就只剩标题。
  通行说法这一档必须存在，只是不许被当成原文（提示词里的引文纪律按 `quote` 走）。
- 读者侧（`resolve`）**只出 `verbatim` 为真的行**。读者点开「原典判据」是要拿原话去
  对书的；把我们的读法摆在那儿，他会照着一段我们编的话去核对结论——那是这一层最贵的错。
  没有原文的条目不是不存在，它只是不进这个"原典"栏。

预期影响（实测，设计意图不是 bug）：八字 1 条、紫微 5 条、星座 36 条没有
`source.quote`——写手侧仍在（`verbatim=False`），读者侧不列；八字 37、紫微 39 条的
`quote` 从"我们的读法"换成逐字原文。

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
#
# `reading` 与 `quote` 必须同时在场（见模块 docstring）：只留一个，写手就分不清
# "这句能照抄"与"这句是我们的概括"；界面也只能把两者画成一行。
CARD_FIELDS = ("id", "claim", "quote", "reading", "verbatim", "source",
               "verdict", "grade", "counter", "when")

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


def _first_quote(evidence: dict) -> str:
    """来源链里**第一条非空**的 `quote`（按 `sources` 顺序）；一条都没有就空串。

    为什么是"第一条非空"而不是死取 `sources[0]`：一条判断可以挂多个来源
    （`sources.cite_many`），主源未必带引文——`attributed_common` / 未校勘的通行本
    就允许 `quote` 空。此时次源的原文仍然**是**原文、仍然逐字可核；
    按顺序取第一条有字的就是"主源优先"，不是"只认主源"。
    """
    for source in evidence.get("sources") or []:
        if not isinstance(source, dict):
            continue
        quote = (source.get("quote") or "").strip()
        if quote:
            return quote
    return ""


def _lang_of(quote: str) -> str:
    """这条引文是中文底本还是外文底本：`zh` / `en`。

    为什么要在数据里标出来，而不是让前端按"看起来有没有汉字"猜：
    §10 第 1 错就是"英文原文进中文正文"。星盘（Tetrabiblos）的原文是英文——
    读者要的是中文读法，原文放在数据里供核对就够了，不必在版面上摆一段 200 字的英文。
    判据只看"汉字占比"：低于 10% 就算外文（中英混排的引文极少，且我们的底本边界清楚）。
    """
    text = (quote or "").strip()
    if not text:
        return "zh"
    han = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    return "zh" if han / max(1, len(text)) >= 0.1 else "en"


def _first_quote_and_source(evidence: dict) -> tuple[str, str]:
    """返回同一来源对象里的 (quote, source)，不把主源出处配到次源原文上。"""
    main_source = _source_text(evidence)
    evidence_book = (evidence.get("book") or "").strip()
    for source in evidence.get("sources") or []:
        if not isinstance(source, dict):
            continue
        quote = (source.get("quote") or "").strip()
        if quote:
            src_book = (source.get("book") or "").strip()
            paragraph = (source.get("paragraph") or "").strip()
            # 同一来源的版别可能写在 evidence.book（含馆藏/电子本说明），
            # 而 source.book 只有书名；只有前缀匹配时才合并，避免把 B 的原文配 A 的出处。
            book = evidence_book if src_book and evidence_book.startswith(src_book) else src_book
            if not book:
                # 无坐标的引文宁可降级，也不能回配主源。
                return quote, ""
            if paragraph:
                return quote, f"{book}·{paragraph}"
            return quote, book
    return "", main_source


def card_of(item: dict) -> dict | None:
    """一条 knowledge → 一张判据卡。

    `quote` 只认真原文（`sources[i]["quote"]`），`reading` 是我们的读法
    （`evidence["text"]`），`verbatim` 标出这条能不能逐字核对——三者不许混用，
    见模块 docstring。

    放行条件：`id` 与 `claim` 都在，且 `quote` / `reading` **至少一个非空**。
    只有读法、没有原文的条目照样出卡（通行说法也是材料，写手侧要它），
    但 `verbatim=False`，读者侧由 `resolve` 过滤。两样都空的才不放行——
    那种条目连"我们在说什么"都给不出，发出去只是一行书名。
    """
    evidence = item.get("evidence") or {}
    if not isinstance(evidence, dict):
        return None
    quote, source_text = _first_quote_and_source(evidence)
    reading = (evidence.get("text") or "").strip()
    claim = (item.get("claim") or "").strip()
    ident = (item.get("id") or "").strip()
    if not (ident and claim and (quote or reading)):
        return None
    origin = item.get("origin") or {}
    card = {
        "id": ident,
        "claim": claim,
        "quote": quote,
        "reading": reading,
        "lang": _lang_of(quote),
        "verbatim": bool(quote),
        "source": source_text,
        "verdict": (origin.get("verdict") or "").strip(),
        "grade": (origin.get("grade") or "").strip(),
        "counter": (item.get("counter") or "").strip(),
        "when": _when_text(item.get("when")),
    }
    # 表现种子（docs/74 P1-4）：可选。不是原典、不进 `evidence`——
    # 它只是一条"这种组合在生活里长什么样"的通行示例，写手有它就不必自己编形容词。
    from engine.knowledge.scene_seeds import scene_seed_for

    seed = scene_seed_for(ident)
    if seed:
        card["scene_seed"] = seed
    from engine.knowledge.limited_claims import limited_claim
    short_claim = limited_claim(ident)
    if short_claim:
        card["limited_claim"] = short_claim
    return card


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
               stats: dict | None = None,
               focus: str | None = None) -> list[dict]:
    """本会话所有体系的判据卡，**主体系在前**、每体系最多 `limit` 条。

    **两档都发**：有原文的（`verbatim=True`）与只有通行说法的（`verbatim=False`）
    都在这里。读者侧那栏由 `resolve` 过滤，与这里不是同一份——见模块 docstring。

    顺序即引擎给知识的顺序（已按判据重要度排过），这里不按"好看"重排——
    重排会让"为什么先给我这条"变成一个新的不可解释的规则。唯一的例外是体系之间：
    当前盘的主体系先入列（八字入口 → 八字条目在前），次要体系随后，但不删。

    `stats` 是出参（与 `oneshot.reading(charts_out=...)` 同一个模式）：填
    `{"primary", "by_system", "dropped", "total"}`。`dropped` 只记真被
    `limit` 截掉的条数——以前这处截断是静默的，写手看见 6 条、引擎有 9 条，
    事后没人能说出少了哪三条。

    `focus`（P5-111）：本方向只看 `focus.FOCUS_TOPICS` 里的主题。
    以前这里不看方向——六个方向发的是同一批材料，只换了标签，
    于是六份解读读起来是同一个角度（用户实测）。`focus=None` 保留旧行为。
    """
    from engine.reading import focus as focus_mod

    allowed = focus_mod.topics_for(focus)
    out: list[dict] = []
    by_system: dict[str, int] = {}
    dropped: dict[str, int] = {}
    filtered = 0
    for kind, chart in _ordered_systems(charts, primary):
        # 主题轮转（P5-107）：先每个主题取 1 条，再按原顺序补满。
        # 为什么：按表序取前 N 条时，八字前 10 条全是"性格"类（七杀/伤官/桃花/天德/合），
        # 写手每次拿到的方向集合几乎一样，读起来"永远在讲规则与压力"。
        # 轮转后健康/学业/财务这些排在表尾的主题也有名额。
        cards_by_topic: dict[str, list[dict]] = {}
        order: list[str] = []
        for item in chart.get("knowledge") or []:
            if not isinstance(item, dict):
                continue
            topic = str(item.get("topic") or "")
            if allowed is not None and topic not in allowed:
                filtered += 1
                continue
            card = card_of(item)
            if card is None:
                continue
            if topic not in cards_by_topic:
                cards_by_topic[topic] = []
                order.append(topic)
            cards_by_topic[topic].append({**card, "system": kind,
                                          "primary": kind == primary, "topic": topic})
        # 性格只是底色：跑偏方向时最多留 1 条，避免六份都变成"你是个讲规矩的人"。
        picked: list[dict] = []
        from engine.knowledge.limited_claims import REVIEWED
        for topic in order:
            group = cards_by_topic[topic]
            # Reviewed limited-claim items win the topic quota without changing
            # the remaining table order; the per-topic cap stays unchanged.
            group.sort(key=lambda c: 0 if c.get("id") in REVIEWED else 1)
            picked.append(group[0])
            if topic == "性格":
                del group[1:]
        if len(picked) < limit:
            for topic in order:
                for card in cards_by_topic[topic][1:]:
                    if len(picked) >= limit:
                        break
                    picked.append(card)
                if len(picked) >= limit:
                    break
        taken = picked[:limit]
        out.extend(taken)
        by_system[kind] = len(taken)
        over = sum(len(group) for group in cards_by_topic.values()) - len(taken)
        if over > 0:
            dropped[kind] = over
    # 方向证据补充（方案 R）：学业/成长两张表里原典太少，一张盘常一条都匹配不上。
    # 补的是「通行说法」——`verbatim=False`，读者侧 `resolve` 不会展示，
    # 只进写手材料，并在 `source` 里如实写明不是原典。
    if focus and len(out) < 3:
        from engine.knowledge.direction_evidence import evidence_for

        for item in evidence_for(focus):
            if len(out) >= 4:
                break
            out.append({
                "id": item["id"],
                "claim": item["claim"],
                "quote": "",
                "reading": item["claim"],
                "lang": "zh",
                "verbatim": False,
                "source": "通行说法（本工具整理）",
                "verdict": "通行说法",
                "grade": "",
                "counter": item.get("counter") or "",
                "when": item.get("fields") or "",
                "system": primary or "",
                "primary": True,
                "topic": "补充",
            })
    if stats is not None:
        stats.update({"primary": primary, "by_system": by_system,
                      "dropped": dropped, "total": len(out),
                      "focus": focus, "filtered_by_focus": filtered})
    return out


def index_of(charts: dict | None) -> dict[str, dict]:
    """id → 判据卡（**不设上限、不过滤**）。校验与解析用，写手那只给前几条。

    这里不丢没有原文的条目：`cards.check_card` 的 `judgment:unknown_id`
    要判的是"这个 id 本会话到底有没有"，通行说法也是本会话给过的材料——
    把它当"不存在"，写手照 `judgment_cards` 里那份写反而会被判编造出处。
    读者侧要的是另一件事，过滤在 `resolve`。
    """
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
    """判据 id → **读者能逐字核对**的判据行（「原典依据（N）」/ 报告页「原典判据」）。

    **只输出 `verbatim` 为真的行**。读者点开这一栏是要拿原话去对书的；我们的读法
    （`reading`）摆在这里会被当成原文读——旧实现正是这样把八字 38 + 紫微 44 条里的
    6 条冒充成了全部。没有原文的条目**不是不存在**：它仍在 `cards_from` 那一侧
    给写手当材料（星座 36 条的全部材料就是这一档），只是不进这个"原典"栏。

    所以写手侧与读者侧走两条路，口径不同是**有意的**：`cards_from` 两档都发、
    `resolve` 只发原话。`summary.judgment_rows` 用本函数的输出，于是报告页与
    解读页的「原典判据」都只摆能核的那几条。

    查不到的 id 仍原样标出来（`verdict: "unknown"`）：那是"编造出处"的形状，
    与"有材料但没原文"是两件事，不能混成一个空格。
    """
    index = index_of(charts)
    out: list[dict] = []
    for ident in ids or []:
        card = index.get(ident)
        if card is None:
            out.append({"id": ident, "quote": "", "reading": "", "source": "",
                        "verdict": "unknown"})
            continue
        if not card.get("verbatim"):
            continue
        out.append({"id": card["id"], "claim": card["claim"], "quote": card["quote"],
                    "reading": card["reading"], "lang": card["lang"],
                    "source": card["source"],
                    "verdict": card["verdict"], "grade": card["grade"]})
    return out
