"""真模型写手：把 provider 的 token 流变成三段式回复。

这是 M2 的核心替换点——`ReplayWriter` 换成它，业务代码一行不改（都走 `stream(ctx)`）。

流式的三段各自提交（`docs/10` §6.1）：
- 标记在流里被切分时由 `SegmentParser` 还原；
- 每段结束时由编排器调 `segment_check` 验收；
- 只有失败的那一段才重写，已提交的段落不动。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from engine.llm.base import LLMProvider, Message
from engine.orchestrator.segments import SegmentParser
from engine.orchestrator.settings import MODES, pick_tier
from typing import Iterable

from engine.reading import focus as focus_mod
from engine.reading.prompt_builder import anchor_alias_lines, anchor_rules

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "chat_system.md"
DEPTH_PATH = Path(__file__).resolve().parent / "prompts" / "depth_brief.md"
SYNASTRY_APPEND = Path(__file__).resolve().parent / "prompts" / "synastry_append.md"
FOLLOWUP_PATH = Path(__file__).resolve().parent / "prompts" / "followup.md"
BASICS_PATH = Path(__file__).resolve().parent / "prompts" / "basics.md"
CARDS_PATH = Path(__file__).resolve().parent / "prompts" / "theme_cards.md"
# 旧合同（星座/塔罗/星盘/合盘）仍用逐词白话那版；术语型只给八字/紫微。
LEGACY_CARDS_PATH = Path(__file__).resolve().parent / "prompts" / "theme_cards_legacy.md"
# 卦用另一份卡片契约：术语、卡数上限、边界都要换（docs/50）。
# 不写进 theme_cards.md 的原因很实际——两份规则混在一起，模型会挑它先看到的执行。
GUA_CARDS_PATH = Path(__file__).resolve().parent / "prompts" / "gua_cards.md"

# 只在提示里放"模型需要引用"的部分，不把整张盘（含自检、规则副本）塞进去
BAZI_KEYS = ("pillars", "day_master_strength", "pattern", "yongshen", "dayun", "liunian")
ZIWEI_KEYS = ("core", "palaces", "sihua", "dayun")
# 星盘：`knowledge` 是 P5-81 补的。白名单是**过滤器**，不是备忘录——少写一个键
# 不会报错，只会让那一层从写手材料里消失（星座那条注释已经为同一件事写过一次）。
# 星盘知识层上线后，命中的条目必须随盘发给写手，否则判据卡与正文会各说各话。
ASTRO_KEYS = ("angles", "houses", "planets", "aspects", "balance", "knowledge")
# 塔罗：`draw` 是抽到什么，`positions` 是"这个位置在问什么、要防什么"，
# `analysis` 是大阿卡纳占比/逆位张数/花色与元素分布/缺失花色——三个都是可核对的事实。
# P5-36 之前只发 `draw`：旧报告路径（`prompt_builder.py` 的 `prompt_view`）本来是发的，
# 现役写手路径把它丢了。实测后果是写手只能按牌名自由联想，牌位契约看不见。
#
# **`texts` 是 P5-39 补的**：`tarot_system.md` 一直要求"引原文"，而 `texts`
# （PKT 逐字引文 + `provenance` 三档）只在 `chart["texts"]` 里，白名单没有它，
# 于是写手**一次都没见过原文**，"这张牌的牌义来自原典"只能是它自己的宣称。
# 与 GUA_KEYS 补 `texts`（P5-36）同构，同为"提示词要的东西 payload 里没有"。
# 体积实测（`_tools/_scratch/p539_measure_tarot.py`，UTF-8 字节）：
#   three 牌阵 draw+positions+analysis 2604 B → 带 texts 6623 B（+4019）；
#   celtic 十张 7708 B → 19071 B（+11363）。
# `quote` 一个字都不截（引文一字不改是本仓硬约束）；这一版发的是**证据形状**，
# 因此多带了 url/revision/keywords（十张约 +2.0 KB）。要瘦身只能砍这三个溯源字段，
# 那需要在 `_compact()` 里加一个 `display_block()` 分支，不在本轮授权范围内，
# 记为未闭合项；`prompt_builder.TAROT_QUOTE_RULES` 里另有"溯源坐标不要写进正文"一条。
TAROT_KEYS = ("draw", "positions", "analysis", "texts")
# 星座：`charts.zodiac` 与 `ctx["zodiac"]` 本来是同一份事实表（`zodiac.facts()`），
# 以前这里没有 zodiac 键，`_compact()` 走了"没有白名单就整份发"的分支——能跑，
# 但等于没有契约。P5-37 把键列出来，顺手钉住两件事：
#   ① `knowledge` 必须在列表里，漏写就等于把知识条目悄悄从写手的材料里删掉
#      （白名单是过滤器，不是备忘录：少写一个键不会报错，只会让那一层消失）；
#   ② 这张表只有太阳星座，没有行星/宫位/相位——别在这里期待本命盘字段。
ZODIAC_KEYS = ("sign", "range", "element", "modality", "ruler", "season", "traits",
               "blindspot", "disclaimer", "boundary", "is_boundary", "knowledge")

# 合盘没有"该发哪几个键"的问题：它发的是 `synastry_view.prompt_view()` 裁好的表，
# 不是引擎原始结果——那张表里的键名与锚点白名单一一对应，模型不用做翻译。
# 卦：整个 record 都是解读材料（声明、时间、农历、卦象、体用、不确定项、卦辞爻辞），
# 但 `warnings` 与 `textual` 不给模型：前者是界面提醒，后者是"我们引的原文版本不够硬"
# 这件事本身——写手知道得越多越容易把它当素材复述，而这句话应由界面说，不由解读说。
# 少给一条就少一处被误抄的机会。
#
# **`texts` 是 P5-36 补的**：`prompts/gua_cards.md` 明确要求"引用卦辞爻辞原文"，
# 而这里一直没有把 `texts` 发出去——提示词要的东西 payload 里没有，是契约自相矛盾。
# 实测（18 份真模型样本）卦辞引用 0/6，而同批 `texts.available` 是 6/6。
# 补上之后材料才可能进输出；`texts.note` 自己写着"单一来源、未做第二版本对校"，
# 这份边界也随材料一起到写手手里，比藏起来更安全。
GUA_KEYS = ("declaration", "when", "place", "true_solar", "lunar", "raw", "cast",
            "texts", "anchors", "uncertain")
FIELDS = {"bazi": BAZI_KEYS, "ziwei": ZIWEI_KEYS, "astro": ASTRO_KEYS, "tarot": TAROT_KEYS,
          "gua": GUA_KEYS, "zodiac": ZODIAC_KEYS}
SYNASTRY_KEY = "synastry"

# 排盘体系 → 方向块的体系键（`focus.FOCUS_BRIEF_BY_MODE` 的键）。
#
# 为什么需要这张表：`ctx["mode"]` 在本仓有**两个含义**，这是本文件最容易踩错的一处。
#   ① `oneshot._description` 写的是 `"pro"`、`followup._context` 写的是 `"chat"`、
#      `synastry_reading` 写的也是 `"pro"`——那是交给 `pick_tier` 的**档位偏好**，
#      不是入口（`settings.pick_tier` 收了这个参数却没用它，但那不是这里的凭据）；
#   ② 真正的入口在 `ctx["kind"]`：bazi/ziwei/astro/gua/zodiac/tarot/synastry。
# 方向块要的是 ②。所以 `_mode_of` 先认 ①（有些调用方与测试确实把入口写进 `mode`），
# 认不出再按 ② 归一——不这么做的话，产线上 `mode` 恒为 "pro"/"chat"，
# 四张词表一张都取不到，生辰的方向块会**静默消失**（比原来更糟）。
MODE_BY_KIND = {
    "bazi": "chart", "ziwei": "chart", "astro": "chart",
    # 合盘不在这四个入口里，但它交叉的正是八字/星盘/紫微三套，词域与 chart 相同
    # （今天的 focus 取值 overall/bazi/astro/ziwei 注入的也是 chart 的 overall 那一块）。
    "synastry": "chart",
    "gua": "gua", "zodiac": "zodiac", "tarot": "tarot",
}


def _mode_of(ctx: dict) -> str:
    """`ctx` 属于哪个体系（`chart`/`gua`/`zodiac`/`tarot`）；**认不出 → 空串**。

    空串是"不注入"的信号，不是兜底成 chart：见 `focus.brief_for` 的说明。
    第三层回落看 `charts` 的键：`oneshot` 拼出来的 `charts` 与 `kind` 同源，
    但追问/合盘/离线脚本的 ctx 形状并不统一（有的只给 charts），多认一层不吃亏。
    """
    mode = str(ctx.get("mode") or "")
    if mode in focus_mod.FOCUS_BRIEF_BY_MODE:
        return mode
    kind = str(ctx.get("kind") or "")
    if kind in MODE_BY_KIND:
        return MODE_BY_KIND[kind]
    for key in (ctx.get("charts") or {}):
        if key in MODE_BY_KIND:
            return MODE_BY_KIND[key]
    return ""


# 洞察句的格式按体系分（`docs/78b` P0-2，与 H3 同一个落点）：命盘走「术语：断语」，
# 卦则**不许有术语**（`prompts/gua_cards.md:62`：本卦/动爻/体用/生克都不许进洞察句）。
# 为什么必须一起改：注入给卦的方向块现在写着"洞察不写术语"，而这段格式写死"术语：断语"
# ——两句话直接打架，模型只能二选一（实测它选了先看到的那个）。
# zodiac/tarot 不走卡片路径（`oneshot` 只把 chart/gua 送进 `stream_cards`），
# 真被调用时沿用命盘那一套：那是本函数的历史行为，且这两个入口不生成洞察。
_INSIGHT_RULES: dict[str, tuple[str, list[str]]] = {
    "chart": (
        "格式：术语：断语（≤40 字）。术语直接上场；断语是一句可核对的行为规律。",
        ["① 不出现\"你\"，不写比较、不写心理活动；",
         "② 它的术语不能与下面任何一张卡的术语相同（词序不同也不行）；",
         "③ 内容只写两盘的共同点，或最反常识的那一点，不要复述任何一张卡。"],
    ),
    "gua": (
        "格式：一句话（≤40 字），不许出现任何卦象术语"
        "（本卦/互卦/变卦/动爻/体用/生克），写画面不写结论。",
        ["① 不出现\"你\"，不写比较、不写心理活动；",
         "② 它不能与下面任何一张卡重复同一个说法（词序不同也不行）；",
         "③ 内容只写这一卦里最反常识的那一点，不要复述任何一张卡。"],
    ),
}


def _system_prompt(kinds: Iterable[str] | None = None, *, deep: bool = False) -> str:
    """分段写手的系统提示词。

    必须带**锚点白名单**：实测里模型在这里反复写不存在的字段
    （`八字.流年.关系类型`、`塔罗.位置.现在.牌`），因为提示词只说"照抄白名单"
    却没给白名单。清单由 `anchor_alias_lines()` 从别名表生成，不会漂。

    `kinds` 是本会话真有哪几张盘：太阳星座模式只给星座白名单，否则模型会去引
    本盘没有的上升/行星（实测它就写了 `[占星.上升.星座=处女]`，docs/34）。
    """
    base = PROMPT_PATH.read_text(encoding="utf-8")
    parts = [base]
    # 合盘另有一份显式约束：它最容易被写成"你俩挺配"这类无依据的关系评价，
    # 而单人盘的三条底线拦不住那种句子（docs/36 §3）。
    if kinds is not None and SYNASTRY_KEY in tuple(kinds):
        parts.append(SYNASTRY_APPEND.read_text(encoding="utf-8"))
    parts.append(BASICS_PATH.read_text(encoding="utf-8"))
    parts.append(anchor_rules(kinds))
    parts.append(anchor_alias_lines(kinds))
    # 首轮解读走"四层推演"契约（结构/机制/时间/互证与反证，依据 400–700 字）。
    # 追问不追加：同一份详细契约会让每次追问都写满四层，读者问一句"那我该怎么办"
    # 却收到一篇推演，那是另一种失败（docs/41）。
    if deep:
        parts.append(DEPTH_PATH.read_text(encoding="utf-8"))
    return "\n".join(parts)


def _calibration_block(avoid: Iterable[str] | None,
                       deeper: Iterable[str] | None) -> str:
    """把上一轮的「不太像 / 想深入」写进系统提示词（docs/47）。

    只说两件事：哪些角度别重复、哪些主题要写更深。
    **不许**因此改盘面数值、不许因此把张力写轻——用户标记的是"没说到我身上"，
    不是"我不想听难听的"（docs/32 的边界在这里同样成立）。
    """
    avoid, deeper = list(avoid or []), list(deeper or [])
    lines: list[str] = []
    if avoid:
        lines.append("上一轮这些主题被本人标记为「不太像」：" + "、".join(avoid))
        lines.append("→ 换一个角度或换一种说法写，不要重复上一轮的判断角度；"
                     "如果这盘确实没有别的可说，宁可少写一张卡，不要硬凑。")
    if deeper:
        lines.append("上一轮这些主题被标记为「想深入」：" + "、".join(deeper))
        lines.append("→ 这些主题的场景写得更具体（什么场合、对着谁、你做了什么动作），"
                     "字段与长度上限不变。")
    if not lines:
        return ""
    return "\n\n【已知反馈】\n" + "\n".join(lines) + "\n"


def _cards_prompt(kinds: Iterable[str] | None = None, *, deep: bool = True,
                  avoid: Iterable[str] | None = None,
                  deeper: Iterable[str] | None = None,
                  contract: str = "") -> str:
    """主题卡契约：底线 + 卡片规则 + 锚点白名单（+ 已知反馈）。

    **不带三段式格式块**：卡路径输出的是 `洞察/主题/边界`，
    两套格式同时在场时模型会二选一，通常选它先看到的那个。
    """
    kind_tuple = tuple(kinds or ())
    if "gua" in kind_tuple:
        cards_path = GUA_CARDS_PATH
    elif contract == "term_v1" and kind_tuple and set(kind_tuple) <= {"bazi", "ziwei"}:
        cards_path = CARDS_PATH
    else:
        cards_path = LEGACY_CARDS_PATH
    parts = [BASICS_PATH.read_text(encoding="utf-8"),
             cards_path.read_text(encoding="utf-8"),
             anchor_rules(kinds), anchor_alias_lines(kinds),
             _calibration_block(avoid, deeper)]
    return "\n".join(parts)


def _followup_prompt(kinds: Iterable[str] | None = None) -> str:
    """追问用的系统提示词：同一份盘、同一份锚点白名单，但**只要 2–4 句**。"""
    # 只带「底线 + 追问规则 + 锚点白名单」，**不带三段式格式块**：
    # 带上之后模型会一边被要求"分三段"、一边被要求"2–4 句"，它通常听前者。
    parts = [BASICS_PATH.read_text(encoding="utf-8"),
             FOLLOWUP_PATH.read_text(encoding="utf-8"),
             anchor_rules(kinds), anchor_alias_lines(kinds)]
    return "\n".join(parts)


def _compact(chart: dict, kind: str) -> dict:
    if kind == SYNASTRY_KEY:
        # 只发裁好的视图，不发原始结果：原始结果里的 ruleset.upstream、
        # 每条相位的 separation 等字段都不是解读材料，发过去只会诱使模型引用它们。
        from engine.reading.synastry_view import prompt_view as synastry_prompt_view

        return synastry_prompt_view(chart)
    wanted = FIELDS.get(kind)
    if not wanted:
        return chart
    return {k: chart[k] for k in wanted if k in chart}


def build_payload(ctx: dict, *, metrics: dict | None = None) -> dict:
    """给模型的最小必要数据。多一个字节都是浪费，少一个字段它就只能瞎猜。

    `metrics` 是出参（写手把它并进 `last_meta`）：记判据卡发了多少条、
    哪个体系被 `MAX_PER_SYSTEM` 截掉了几条。**不静默截断**——这条数以前只活在
    引擎里，写手与复盘脚本都看不见（P5-53）。
    """
    charts = ctx.get("charts") or {}
    primary = ctx.get("kind")
    out = {
        "question": ctx.get("user_text", ""),
        "today": ctx.get("today", ""),
        "intent": ctx.get("intent") or {},
        "primary_system": primary,
        "secondary_systems": ctx.get("secondary") or [],
        "charts": {kind: _compact(chart, kind) for kind, chart in charts.items()},
        "birth": ctx.get("slots") or {},
    }
    if ctx.get("zodiac"):
        out["zodiac"] = ctx["zodiac"]
    # 原典判据卡（P5-34）。引擎早就算好了，只是此前从没发给写手——
    # 写手只拿到 pins/l强度/格局这类结论碎片，于是"写事"只能靠一般社会经验。
    # 不截断引文（引文一字不改），只限条数；没有判据的会话不加这个键。
    #
    # P5-53：**主体系在前**。`charts` 的键序是调用方拼出来的（`oneshot.CHART_KINDS`），
    # 不是"这次以谁为主"的契约；八字入口恰好凑巧在前，换入口/换拼法就会翻。
    # 这里把 `ctx["kind"]` 显式交给 `cards_from`，顺序从此有据可查。
    from engine.reading.judgment_cards import cards_from

    # 首轮证据清单必须冻结：第二次洞察/重写再调 build_messages 时，
    # 不能重新裁一批材料，否则校验、展示、回放会各说各话。
    snapshot = ctx.get("_judgment_snapshot")
    if snapshot is None:
        stats: dict = {}
        focus = ctx.get("focus") or (ctx.get("intent") or {}).get("domain")
        judgments = cards_from(charts, primary=primary, stats=stats, focus=focus)
        snapshot = {
            "cards": judgments,
            "stats": stats,
            "ids": [str(item.get("id")) for item in judgments if item.get("id")],
            "by_id": {str(item.get("id")): item for item in judgments if item.get("id")},
        }
        ctx["_judgment_snapshot"] = snapshot
    judgments = snapshot["cards"]
    if judgments:
        out["judgment_cards"] = judgments
    # 实际送达清单：校验与展示都以这份为准，不能再用 index_of 的全集。
    ctx["judgment_ids"] = list(snapshot["ids"])
    ctx["judgment_by_id"] = dict(snapshot["by_id"])
    if metrics is not None:
        metrics["judgment_cards"] = snapshot["stats"]
    return out


def build_messages(ctx: dict, *, extra: str = "",
                   system: str | None = None,
                   metrics: dict | None = None) -> list[Message]:
    user = ["以下是已经算好的盘面数据（JSON），只能用这里出现过的值：",
            "```json",
            json.dumps(build_payload(ctx, metrics=metrics), ensure_ascii=False),
            "```",
            f"用户问：{ctx.get('user_text', '')}"]
    if ctx.get("secondary"):
        user.append("如果主体系之外还有盘，可以用一两句做交叉参考，但不要罗列。")
    if extra:
        user.append(extra)
    kinds = tuple((ctx.get("charts") or {}).keys())
    prompt = system or _system_prompt(kinds, deep=bool(ctx.get("deep")))
    # 方向倾向（P5-111）：六个方向不能只换标签。这里把「只看/不看/一句话」
    # 与选材（`cards_from(focus=...)`）、判据（`focus.FOCUS_TERMS`）同源注入。
    #
    # 按体系取表（docs/78 H3）：词表有四份（命盘/梅花/星象/牌面），体系认不出时
    # `brief` 是空串、**不注入**。以前这里是无条件注入命盘那一份，于是卦的洞察里
    # 出现"官禄宫"（违反 `gua_cards.md` 的禁词），星座被注入"夫妻宫/第七宫"
    # （而它明令不许提宫位）——那不是方向，是把别的体系的话塞进提示词。
    mode = _mode_of(ctx)
    focus_key = ctx.get("focus") or (ctx.get("intent") or {}).get("domain")
    brief = focus_mod.brief_for(focus_key, mode)
    if brief:
        prompt = f"{prompt}\n\n## 本方向（只按这一段取角度）\n{brief}"
    # 方案 R：方向先定"该问什么"，卡片再去回答。只对命盘入口注入——
    # 这 33 条问题里的字段是八字/紫微/星盘的（官禄宫、文昌、大运），
    # 卦/星座/塔罗读到只会照抄成禁词。
    if mode == "chart":
        from engine.reading import directions as directions_mod

        questions = directions_mod.brief_for(focus_key)
        if questions:
            prompt = f"{prompt}\n\n{questions}"
    return [Message("system", prompt), Message("user", "\n".join(user))]


class LLMWriter:
    """三段式流式写手。没有密钥/连不上时会抛 `EngineUnavailableError`（不静默降级）。"""

    name = "llm"

    def __init__(self, provider: LLMProvider):
        self.provider = provider
        self.last_mode = MODES["standard"]
        # 最近一次调用的结束信息（finish_reason / reasoning_chars）。
        # 编排器用它判断"是不是被截断了"——回放写手永远补齐三段，真模型会断在半句上。
        self.last_meta: dict = {}
        # 最近一次 `stream()` 里**尖括号数不对**的标记（`<<建议>>>` 这类）。
        # 标记在解析器里就被吃掉了，逐段校验只看得到「段名 + 正文」，看不到标记；
        # 所以由写手把偏差交出去，`answer.stream_answer` 收尾时报 `form:marker_two_angle`。
        # 与 `last_meta` 同一个模式：写手只管记录，判定留给验收层。
        self.marker_deviations: list[dict] = []

    def stream(self, ctx: dict) -> Iterator[tuple[str, str]]:
        mode = pick_tier(ctx.get("user_text", ""),
                         action=(ctx.get("intent") or {}).get("action", ""),
                         mode=ctx.get("mode", "pro"))
        if ctx.get("deep") and mode.name == "quick":
            # 选择式首轮的问题文本很短（"整体，想看…"），`pick_tier` 会判成 quick：
            # 2000 token、重写 0 次。四层推演 + 思考过程塞不进这个预算，
            # 而且 0 次重写意味着任何一次校验失败都直接落成"没有解读"。
            mode = MODES["deep"]
        self.last_mode = mode
        meta: dict = {}
        self.last_meta = meta
        self.marker_deviations = []
        parser = SegmentParser()
        for chunk in self.provider.stream(build_messages(ctx, metrics=meta),
                                          temperature=mode.temperature,
                                          max_tokens=mode.max_tokens,
                                          meta=meta):
            for seg, text in parser.feed(chunk):
                yield seg, text
        for seg, text in parser.flush():
            yield seg, text
        # 流出去了才算数：解析器在 `feed/flush` 里才见到标记。
        self.marker_deviations = list(parser.deviations)

    def insight(self, ctx: dict, titles: list[str], avoid: list[str] | None = None) -> Iterator[str]:
        """第二遍：卡片写完之后，单独生成那一句「洞察」（P5-117，用户选两次生成）。

        为什么不放在第一遍：实测模型写卡片时会忘掉洞察用过哪个术语，
        结果洞察和某张卡说同一件事。把卡片标题回喂给它，才能保证不重复。

        方向块**不在这里拼**：`build_messages` 会按体系注入（`## 本方向`）。
        以前这里自己也拼了一份，于是同一段方向块在提示词里出现两次——一个位置
        改词表、另一个位置忘改，就又漂移了。
        """
        mode = _mode_of(ctx)
        fmt, rules = _INSIGHT_RULES.get(mode, _INSIGHT_RULES["chart"])
        focus = ctx.get("focus") or (ctx.get("intent") or {}).get("domain")
        listed = "\n".join(f"- {title}" for title in titles if title)
        lines = [
            "你在读完一份命理解读的所有卡片之后，补写页面顶部的那一句「洞察」。",
            "只输出一句话，不要标记、不要解释。",
            fmt,
            "硬约束：",
            *rules,
        ]
        if avoid:
            lines += [
                "",
                f"上一版出现了这些与卡片重复的术语，必须换掉：{'、'.join(avoid)}",
                "这一版**不要再用任何宫位词**（第N宫/夫妻宫/官禄宫/命宫…），"
                "换一个不含宫位的角度（例如格局、十神、五行、生克）。",
            ]
        if listed:
            lines += ["", "已经写好的卡片：", listed]
        system = "\n".join(lines) + "\n"
        meta: dict = {}
        self.last_meta = meta
        messages = build_messages(ctx, system=system, metrics=meta)
        parts = [chunk for chunk in self.provider.stream(messages, temperature=0.4,
                                                        max_tokens=300, meta=meta)]
        value = "".join(parts).strip()
        # 方向术语越界（docs/78 H3 的最后一条）：判据本体在 `focus.off_focus_terms`，
        # 这里是它唯一的生产调用点——**只记 advisory，不改写、不降级**。
        # 只对命盘跑：`FOCUS_TERMS` 是命盘词表，别的体系没有"方向白名单"可对照
        #（理由与出口缺口见 `focus` 模块 docstring）。
        note = focus_mod.off_focus_finding(value, focus) if mode == "chart" else None
        if note:
            meta.setdefault("focus", {})["off_terms"] = note["terms"]
        return value

    def stream_cards(self, ctx: dict) -> Iterator[str]:
        """主题卡：**原样吐文本**，由编排器边收边切卡。

        不在这里解析：卡片的边界（`## 标题`）需要跨 chunk 判断，
        交给 `orchestrator.cards` 一处处理，避免两套切分规则。
        """
        mode = pick_tier(ctx.get("user_text", ""),
                         action=(ctx.get("intent") or {}).get("action", ""),
                         mode=ctx.get("mode", "pro"))
        if ctx.get("deep") and mode.name == "quick":
            mode = MODES["deep"]
        kinds = tuple((ctx.get("charts") or {}).keys())
        self.last_mode = mode
        meta: dict = {}
        self.last_meta = meta
        messages = build_messages(
            ctx, system=_cards_prompt(kinds, avoid=ctx.get("avoid"),
                                      deeper=ctx.get("deeper"),
                                      contract=str(ctx.get("contract") or "")),
            metrics=meta,
            extra=(("按「卦象卡」契约输出：<<<主题>>> 2–3 张卡 → <<<边界>>>。"
                    "洞察由系统随后单独生成，**不要写 <<<洞察>>> 段**。"
                    "只用梅花的术语（本卦/互卦/变卦/动爻/体用），不要用六亲、六神、世应、纳甲。")
                   if "gua" in kinds else
                   ("按「主题卡」契约输出：<<<主题>>> 3–5 张卡 → <<<边界>>>。"
                    "洞察由系统随后单独生成，**不要写 <<<洞察>>> 段**。"
                    "不要写结论/依据/建议三段，也不要复述盘面数字。")))
        for chunk in self.provider.stream(messages, temperature=mode.temperature,
                                          max_tokens=mode.max_tokens, meta=meta):
            if chunk:
                yield chunk

    def answer(self, ctx: dict) -> str:
        """追问：整段返回，不分三段。

        为什么不复用 `stream()`：那套解析器只在遇到 `<<<结论>>>` 这类标记时才分桶，
        追问本来就不该有标记，硬套只会把整段文字塞进 "reason" 桶，
        界面上凭空多出一个「依据」标题（读者会以为这是第二份依据）。
        """
        mode = pick_tier(ctx.get("user_text", ""),
                         action=(ctx.get("intent") or {}).get("action", ""),
                         mode="chat")
        self.last_mode = mode
        meta: dict = {}
        self.last_meta = meta
        kinds = tuple((ctx.get("charts") or {}).keys())
        messages = build_messages(ctx, system=_followup_prompt(kinds), metrics=meta)
        parts = [chunk for chunk in self.provider.stream(
            messages, temperature=mode.temperature,
            max_tokens=min(mode.max_tokens, 1600), meta=meta)]
        return "".join(parts).strip()

    def rewrite(self, seg: str, text: str, findings: list[dict], ctx: dict) -> str:
        """只重写这一段。返回该段的整段新文本（不含标记）。

        返回空字符串表示"这次没改成"——调用方必须保留原文（`answer.py` 里 `if fixed:` 已守住）。
        真实模型会出现"思考把预算吃光、正文为空"的改写，那种空结果绝不能当新段落。
        """
        why = "；".join(f["reason"] for f in findings[:3])
        instruction = (
            f"你刚才写的「{seg}」这一段没通过自检：{why}。\n"
            "请只重写这一段，保持原来的信息量，修正上面的问题。"
            "不要输出标记，不要解释，直接给出这一段正文。"
            if seg != "advice" else
            f"你刚才写的「建议」段没通过自检：{why}。\n"
            "请只重写建议段，严格用「序号. [时间窗] 动作（自检：可验证结果）」的格式，"
            "每条都要能被用户自己验证。不要输出标记，不要解释。"
        )
        meta: dict = {}
        self.last_meta = meta
        messages = build_messages(ctx, extra=instruction, metrics=meta)
        messages.append(Message("assistant", text))
        messages.append(Message("user", instruction))
        parts = [chunk for chunk in self.provider.stream(
            messages, temperature=0.2,
            max_tokens=max(self.last_mode.max_tokens, 2600), meta=meta)]
        return "".join(parts).strip()
