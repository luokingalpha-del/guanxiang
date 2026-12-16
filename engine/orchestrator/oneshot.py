"""选择式解读：用户选一样，直接给结果（产品主路径）。

和旧的对话框流程的区别只在**入口**：
- 对话框：用户打字 → 抽槽位 → 猜意图 → 追问补信息 → 排盘 → 解读
- 选择式：用户点选 → 槽位已完整 → 焦点已明确 → 排盘 → 解读

所以这里不做意图分类、不做追问，也**永远不发 `reply/ask/chips` 事件**。
校验、重写、建议解析全部复用 `answer.stream_answer`，两条路径不会漂移。

三种入口：
| mode | 需要的输入 | 产出 |
|---|---|---|
| `chart` | 出生年月日时 + 性别 + 城市 | 八字 + 紫微 + 西方本命盘 |
| `zodiac` | 出生月日（不要时辰） | 太阳星座通用解读（明确声明不是本命盘） |
| `tarot` | 只要一个问题 | 抽牌 + 牌面 + 解读 |
| `gua` | 起卦方式 + 起卦时间/地点（或原始数/六次摇卦记录） + 所问之事 | 梅花卦象 + 卦象卡 |
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Iterator

from engine.gua import record as gua_record
from engine.knowledge.schema import card_view
from engine.orchestrator import events as ev
from engine.orchestrator.answer import stream_answer, stream_cards
from engine.orchestrator.glance import facts
from engine.orchestrator.settings import MODES
from engine.orchestrator.slots import Slots

# 八字四柱的键是英文，卡片上要写中文
PILLAR_LABEL = {"year": "年柱", "month": "月柱", "day": "日柱", "time": "时柱"}
from engine.orchestrator.summary import KIND_LABEL, SUMMARY, tarot_cards
from engine.tarot import reference as tarot_reference
from engine.reading.safety import detect_crisis, pick_crisis_response
from engine.zodiac import knowledge as zodiac
from engine.ziwei.liunian import attach_liunian

MODES_SUPPORTED = ("chart", "zodiac", "tarot", "gua")
STEP_LABEL = {"chart": "正在排盘", "zodiac": "正在识象", "tarot": "正在抽牌",
              "gua": "正在起卦"}
# 关注点（focus）→ 中文标签。`academic`（学业：升学、考试、求学、专业选择）与
# `study`（学习成长：偏个人成长）是**两个不同的方向**，不合并、不改名——
# 前者问"这次升学/考试该怎么走"，后者问"我想长成什么样的人"。
# 顺序上 academic 紧挨在 study 之前：学业是和事业/感情/钱财同级的**具体处境**，
# 成长是更泛的那一格（前端列表与 `engine/reading/feedback.py::FOCUS_ORDER` 同序）。
FOCUS_LABEL = {"overall": "整体运势", "career": "事业工作", "love": "感情关系",
               "money": "财务收入", "academic": "学业", "study": "学习成长"}
CHART_KINDS = ("bazi", "ziwei", "astro")


@dataclass
class ReadingRequest:
    mode: str
    slots: dict = field(default_factory=dict)
    zodiac_sign: str | None = None
    focus: str = "overall"
    question: str = ""
    spread: str = "three"
    tier: str = "standard"
    # 起卦参数（梅花）：method/when/place/numbers/throws。
    # 原样转给引擎，**不在这一层补默认值**——起卦是唯一一次性的输入，
    # 补一个默认等于换了另一卦。
    gua: dict = field(default_factory=dict)
    # 校准（docs/47）：上一轮被标记"不太像/想深入"的主题名。
    # 只影响措辞与展开，**不影响任何盘面数值**——与 docs/32 的边界一致。
    avoid: tuple[str, ...] = ()
    deeper: tuple[str, ...] = ()
    # 这次要看哪几套盘（P5-101）：`None` = 按入口默认（chart 三盘、zodiac 只太阳星座）。
    # 生辰测算传 ("bazi","ziwei")：读者要的是中式两套，星盘不该混进来；
    # 星座补了生辰后传 ("astro",)：升级成星盘，太阳星座那一段自然消失。
    systems: tuple[str, ...] | None = None
    # 同一个 client 最近几次解读的 {方向: 标题列表}，只用于跨方向重复检测。
    recent_titles: dict = field(default_factory=dict)


def _focus_text(req: ReadingRequest) -> str:
    label = FOCUS_LABEL.get(req.focus, "整体运势")
    if req.mode == "gua":
        question = (req.question or "").strip()
        return f"围绕「{question or label}」起了一卦，请解读"
    if req.mode == "tarot":
        return f"围绕「{req.question or label}」抽到的牌，请解读"
    if req.mode == "zodiac":
        return f"{req.zodiac_sign}座，想看{label}"
    return f"看我的{label}"


def question_text(req: ReadingRequest) -> str:
    """把"用户的选择"写成一句人话：报告的问答段与模型提示都用它。

    选择式产品没有输入框，但报告里总得有一行"这次看的是什么"，
    否则导出的文件只有盘面没有来由。
    """
    return _focus_text(req)


def _charts_of(req: ReadingRequest, engines, today: _dt.date | None = None,
               scope=None, queries_out: dict | None = None) -> dict:
    """按 mode 取盘。这里不猜、不补：缺什么就抛错，由 API 层转成 422。

    紫微在这一步补流年：引擎早就算得出来（`engine/ziwei/liunian.py`），
    但原先只有融合路径调用，用户在「三盘合参」里看不到——报告有、解读没有，
    正是那种最容易被当成玄学忽悠的分叉。`today` 由调用方传入，测试才能冻结年份。
    """
    if req.mode != "chart":
        return {}
    slots = Slots(**{k: v for k, v in req.slots.items()
                     if k in ("birth_date", "hour", "minute", "time_precision",
                              "gender", "birthplace", "calendar_type")})
    charts = {}
    kinds = tuple(kind for kind in CHART_KINDS
                  if not req.systems or kind in req.systems)
    for kind in kinds:
        if scope is not None and hasattr(engines, "build_with_scope"):
            chart, query = engines.build_with_scope(kind, slots, scope=scope)
            charts[kind] = chart
            if query is not None and queries_out is not None:
                queries_out[kind] = query
        else:
            charts[kind] = engines.build(kind, slots)
    if "ziwei" in charts:
        charts["ziwei"] = attach_liunian(charts["ziwei"], today or _dt.date.today())
    return charts


def _description(req: ReadingRequest, charts: dict, today: _dt.date) -> dict:
    kind = {"tarot": "tarot", "zodiac": "zodiac", "gua": "gua"}.get(req.mode, "bazi")
    # 选了体系就用第一套当主体系：生辰测算传 ("bazi","ziwei") → 八字；
    # 星座补生辰后传 ("astro",) → 星盘。没传才退回按入口判断。
    if req.systems:
        kind = req.systems[0]
    ctx = {
        "kind": kind,
        "kind_label": KIND_LABEL.get(kind, "命盘"),
        "secondary": [k for k in charts if k != "bazi"],
        "intent": {"domain": req.focus, "action": "advice", "confidence": 1.0},
        # 方向的中文标签：卡片路径要拿它和计划段里声明的方向对账
        #（实测「选事业」那次四张卡里三张是通用标题，见 docs/65 §6-26）。
        # 只在这里查表，不让 orchestrator 反向 import 本模块——那会成环。
        "focus_label": FOCUS_LABEL.get(req.focus, ""),
        "slots": req.slots,
        "charts": charts,
        "user_text": _focus_text(req),
        "today": today.isoformat(),
        "mode": "pro",
        "tier": req.tier,
        "avoid": list(req.avoid),
        "deeper": list(req.deeper),
        # 跨方向重复检测用（方案 R 收尾）：同一个 client 最近几次解读的标题。
        # 由路由层填，引擎只读；缺省空 dict = 不检测（离线/回放不受影响）。
        "recent_titles": dict(getattr(req, "recent_titles", {}) or {}),
        # 首轮解读要四层推演（依据 400–700 字）。星座/塔罗不标：
        # 太阳星座只有 1 个位置、塔罗只有牌面，凑不出四层，硬写就是编。
        "deep": req.mode == "chart",
    }
    if req.mode == "zodiac":
        ctx["kind"] = "zodiac"
        ctx["kind_label"] = "星座"
        _month, _day = _month_day(req.slots)
        ctx["zodiac"] = zodiac.facts(req.zodiac_sign or "", _month, _day) or {}
    if req.mode == "tarot":
        ctx["kind_label"] = "塔罗"
    if req.mode == "gua":
        ctx["kind_label"] = "卦象"
    return ctx


def reading(req: ReadingRequest, *, writer, engines,
            today: _dt.date | None = None,
            charts_out: dict | None = None, scope=None) -> Iterator[ev.Event]:
    """流式产出事件。

    `charts_out` 是**出参**：把算好的盘交给调用方（API 层要落库、导出报告要完整数据），
    免得为了持久化再排一次盘——排两次不只是浪费，还可能因为时区/日期漂移给出不同的盘。
    """
    today = today or _dt.date.today()
    tier = MODES.get(req.tier) or MODES["standard"]

    # 危机优先于一切：状态机删除之后，这条判断必须由新管线自己承担。
    # 塔罗是唯一有自由文本的入口，所以在这里拦；拦下就不抽牌、不解读。
    if req.mode in ("tarot", "gua") and detect_crisis(req.question or ""):
        yield ev.state(ev.SX, label="先停一下")
        yield ev.reply(pick_crisis_response(), kind="crisis")
        yield ev.done(message_id=f"crisis_{today.isoformat()}", degraded=False,
                      writer=getattr(writer, "name", "unknown"),
                      plan={"mode": req.mode, "focus": req.focus, "tier": tier.name,
                            "charts": [], "suggestion_items": [], "halted": "crisis"})
        return

    yield ev.state(ev.S3, label=STEP_LABEL[req.mode])
    evaluation_queries: dict = {}
    charts = _charts_of(req, engines, today, scope=scope,
                        queries_out=evaluation_queries)
    if req.systems:
        wanted = set(req.systems)
        charts = {kind: chart for kind, chart in charts.items() if kind in wanted}
        evaluation_queries = {kind: query for kind, query in evaluation_queries.items()
                              if kind in wanted}
    if req.mode == "tarot":
        charts = {"tarot": engines.draw(req.question or FOCUS_LABEL.get(req.focus, ""),
                                        req.spread)}
    elif req.mode == "gua":
        # 起卦全部交给引擎：这里只转参数，**不补默认值**。
        # 缺起卦时间/摇卦记录时引擎抛 ValueError，由 API 层转 422。
        charts = {"gua": gua_record.build(gua_record.GuaRequest(**req.gua)).to_dict()}
    elif req.mode == "zodiac":
        # 星座"盘"就是那张事实表：不是排盘结果，但要进 session，报告与导出才有摘要可写
        _month, _day = _month_day(req.slots)
        charts = {"zodiac": zodiac.facts(req.zodiac_sign or "", _month, _day) or {}}

    if charts_out is not None:
        charts_out.update(charts)

    for kind, chart in charts.items():
        yield ev.chart_card(kind, SUMMARY[kind](chart), anchors=[KIND_LABEL.get(kind, kind)],
                            payload=_card_payload(kind, chart))

    if req.mode == "zodiac":
        warning = zodiac.boundary_warning(*_month_day(req.slots))
        if warning:
            yield ev.reply(warning, kind="note")

    # 确认卡：先让用户核对"我按什么算的"。全是输入与规则集，不含解读。
    if req.mode == "chart":
        yield ev.subject(_subject(req, charts))
    elif req.mode == "gua":
        # 卦的确认卡换成"起卦声明"：体系、起卦方式、时间地点、取数、不确定项。
        # 用同一个 subject 事件而不是新事件类型：界面已经有"确认卡"这个位置，
        # 多一种事件只是多一条没人渲染的分支。
        yield ev.subject(_gua_subject(charts["gua"]))

    yield ev.state(ev.S4)
    ctx = _description(req, charts, today)
    # 术语型合同只给八字/紫微；星盘/合盘/星座/塔罗仍走旧合同。
    contract = ("term_v1" if req.mode == "chart" and charts
                and set(charts) <= {"bazi", "ziwei"} else "legacy")
    ctx["contract"] = contract
    # 三盘合参与卦象走主题卡（docs/46、docs/50）：解释/行动/边界分五层，不再写一篇通稿。
    # 星座与塔罗凑不出 3 张有生活场景的卡，硬凑就是编，仍走三段。
    if req.mode in ("chart", "gua"):
        joined, degraded, facts, cards_doc = yield from stream_cards(
            writer, ctx, charts=charts, tier=tier, scope=scope,
            evaluation_queries=evaluation_queries)
        yield ev.done(message_id=f"r_{today.isoformat()}", degraded=degraded,
                      writer=getattr(writer, "name", "unknown"),
                      plan={"mode": req.mode, "focus": req.focus, "tier": tier.name,
                            "contract": contract,
                            "judgment_ids": ctx.get("judgment_ids") or [],
                            "judgment_snapshot": ctx.get("_judgment_snapshot"),
                            "publication": ctx.get("publication"),
                            "card_diagnostics": ctx.get("card_diagnostics") or {},
                            "unpublished_cards": ctx.get("unpublished_cards") or 0,
                            "charts": sorted(charts), "suggestion_items": [],
                            # 指标给界面与脚本看；文档给报告与导出用
                            "cards": facts, "cards_doc": cards_doc})
        return

    joined, degraded, items = yield from stream_answer(writer, ctx, charts=charts,
                                                       tier=tier)

    yield ev.done(message_id=f"r_{today.isoformat()}", degraded=degraded,
                  writer=getattr(writer, "name", "unknown"),
                  plan={"mode": req.mode, "focus": req.focus, "tier": tier.name,
                        "charts": sorted(charts), "suggestion_items": items})


def _subject(req: ReadingRequest, charts: dict) -> dict:
    """出生信息确认卡：日期、时刻、精度、地点、坐标、时区、宫制。

    精度是一等字段：`L3`（时辰未知）时宫位与上升都不可靠，界面必须跟着降级，
    不能默认正午补洞（那是编）。
    """
    slots = req.slots or {}
    astro = charts.get("astro") or {}
    input_block = astro.get("input") or {}
    ruleset = astro.get("ruleset") or {}
    uncertainty = astro.get("uncertainty") or {}

    precision = slots.get("time_precision") or "L0"
    labels = {"L0": "精确到分钟", "L1": "精确到两小时（时辰）",
              "L2": "只知大致时段", "L3": "时辰未知"}
    return {
        "date": slots.get("birth_date"),
        "calendar": slots.get("calendar_type") or "solar",
        "hour": slots.get("hour"),
        "minute": slots.get("minute"),
        "precision": precision,
        "precision_label": labels.get(precision, precision),
        "birthplace": slots.get("birthplace"),
        "latitude": input_block.get("latitude"),
        "longitude": input_block.get("longitude"),
        # 引擎给的是一天内的偏移分钟数（北京 +540）。直接展示，不在前端折算时区名：
        # 夏令时/历史时区规则都在引擎里，界面只负责照抄。
        "tz_offset_minutes": input_block.get("tz_offset_minutes"),
        "utc": input_block.get("utc"),
        "house_system": ruleset.get("house_system"),
        "zodiac": ruleset.get("zodiac"),
        "orbs": ruleset.get("orbs"),
        # 引擎自己算出的不确定度（上升/宫头随出生时间漂移多少）
        "uncertainty": uncertainty or {},
    }


def _gua_subject(record: dict) -> dict:
    """起卦声明卡：体系与起卦方式、时间与地点、取数、卦象、不确定项。

    与出生信息卡同构（都是"我按什么算的"），但字段完全不同，
    所以带 `system` 让界面走另一套渲染——两套字段混在一张卡上，
    出生日期和起卦时间会互相冒充。
    """
    declaration = record.get("declaration") or {}
    cast = record.get("cast") or {}
    return {
        # `system` 是这张卡的**判别位**（界面靠它走另一套渲染），不是体系名；
        # 体系名在 `label`，与 `method` 一样从 `declaration` 取——record 顶层
        # 已经没有同值副本了，这里若自己写一份字面量，等于把去重又撤回去。
        "system": "gua",
        "label": declaration.get("system"),
        "method": declaration.get("method"),
        "method_source": declaration.get("method_source"),
        "reading": declaration.get("reading"),
        "note": declaration.get("note"),
        "when": record.get("when"),
        "place": record.get("place"),
        "true_solar": record.get("true_solar"),
        "lunar": record.get("lunar"),
        "raw": record.get("raw"),
        "cast": {
            "primary": cast.get("primary"),
            "primary_text": cast.get("primary_text"),
            "moving": cast.get("moving"),
            "moving_labels": cast.get("moving_labels"),
            "mutual": cast.get("mutual"),
            "changed": cast.get("changed"),
            "body_use": cast.get("body_use"),
            "lines": cast.get("lines"),
        },
        # 原文：卦辞 + 动爻爻辞 + 来源 + 是否存疑。
        # 界面要能展开看见"引的是哪一句、哪来的"——只写译文不给出处，
        # 就是拿古人背书。
        "texts": record.get("texts") or {},
        # uncertain = 这次起卦的输入/结构不确定（时区、交节、体用）；
        # textual   = 卦辞原文的断句/异文/来源单一。两类分开送到前端，
        # 免得"原文版本存疑"被读成"这张卦不可信"。
        "uncertain": record.get("uncertain") or [],
        "textual": record.get("textual") or [],
        "warnings": record.get("warnings") or [],
    }


def _card_payload(kind: str, chart: dict) -> dict | None:
    """给前端的**最小可视化数据**：塔罗的牌面、星座的属性、盘面的知识库条目。

    为什么不把整张盘塞进事件：事件是给"画一张卡"用的，整盘走 `/api/chart`。
    多塞一个字节都是在浪费带宽，也会让人误以为那就是解读数据。

    `knowledge` 是例外，而且必须给：正文里的知识库引用（`[citation:<id>]`，旧写法
    `[citation:KB.<id>]` 同样认）要在**流式页面**上显示读法与失效条件，否则用户看到的
    是一串机器 id。只带命中的几条，
    而且**只带展示形状**（`schema.card_view`：读法、失效条件、强度、主题、依据档、书名）。
    早先这里塞的是 `to_dict()`，也就是把每条来源的 url / revision / quote / lineage
    一起发出去——A4 之后一张八字样例盘的卡片负载因此从 ~4 KB 涨到 7.2 KB，
    撞了 6 KB 的前提。证据形状 ≠ 展示形状，这一处按前者发就是拿带宽当缓存用。
    """
    if kind == "tarot":
        draw = chart.get("draw") or {}
        cards = tarot_cards(chart)
        if not cards:
            return None
        # 原文与出处：牌上的 `reference` 由 `tarot_cards` 统一挂上（报告页也从同一个
        # 函数拿），这里**不再另裁一份**——两页共用一个形状，报告页与阅读页才对得上
        #（`tests/test_tarot_report_texts.py` 逐字段比对）。只补与具体牌无关的那三项。
        texts = chart.get("texts") or {}
        payload = {"cards": cards, "spread": draw.get("spread", ""),
                   "spread_name": draw.get("spread_name", ""),
                   "seed": draw.get("seed"), "time_factor": draw.get("time_factor", "")}
        if texts:
            payload["texts"] = tarot_reference.texts_meta(texts)
        return payload
    if kind == "gua":
        # 卦的迷你卡：六爻 + 本/互/变 + 体用倾向。全是盘里现成的字段，
        # 界面不做换算（与 docs/39 同一条纪律：口径不许复制到渲染层）。
        cast = chart.get("cast") or {}
        body_use = cast.get("body_use") or {}
        return {
            "primary_text": cast.get("primary_text", ""),
            "primary_number": (cast.get("primary") or {}).get("number"),
            "lines": cast.get("lines") or [],
            "moving_labels": list(cast.get("moving_labels") or []),
            "mutual": (cast.get("mutual") or {}).get("full", ""),
            "changed": (cast.get("changed") or {}).get("full", ""),
            "body": (body_use.get("body") or {}).get("name", ""),
            "use": (body_use.get("use") or {}).get("name", ""),
            "relation": (body_use.get("relation") or {}).get("kind", ""),
            "leaning": (body_use.get("relation") or {}).get("leaning", ""),
        }
    if kind == "zodiac":
        return {"sign": chart.get("sign", ""), "element": chart.get("element", ""),
                "modality": chart.get("modality", ""), "ruler": chart.get("ruler", ""),
                "traits": list(chart.get("traits") or []),
                # 交界日提示：卡片上就要看得见，不能只留在解读正文里
                "boundary": chart.get("boundary", "")}
    knowledge = chart.get("knowledge") or []
    payload: dict = ({"knowledge": [card_view(item) for item in knowledge
                                    if isinstance(item, dict) and item.get("id")]}
                     if knowledge else {})
    # 一瞥：界面上「三盘对照 + 时间条」要用的几条事实，由后端从盘里取（只取字段，不做推断）。
    # 塞进事件而不是让前端再请求一次 /api/chart：两者同源，多一次请求就多一次
    # "卡片和解读不同步"的机会。实测每条 5 个键值、约 0.3 KB。
    glance = facts(kind, chart)
    if glance:
        payload["facts"] = glance
    # 三列卡片各自的"那一眼"：八字给八个字，紫微给四化，星盘给元素分布。
    # 都是盘里现成的字段，前端不做任何换算（docs/39：口径不许复制到渲染层）。
    if kind == "bazi":
        payload["pillars"] = [
            {"label": PILLAR_LABEL.get(key, key), "gan": item.get("gan", ""),
             "zhi": item.get("zhi", ""), "gan_wuxing": item.get("gan_wuxing", ""),
             "zhi_wuxing": item.get("zhi_wuxing", "")}
            for key, item in (chart.get("pillars") or {}).items()
        ]
        balance = (chart.get("wuxing_balance") or {}).get("percent") or {}
        if balance:
            payload["elements"] = {k: v for k, v in balance.items()}
    if kind == "ziwei":
        sihua = chart.get("sihua") or {}
        if isinstance(sihua, dict) and sihua:
            payload["sihua"] = [{"kind": label, "star": sihua[key]}
                                for key, label in (("禄", "禄"), ("权", "权"),
                                                   ("科", "科"), ("忌", "忌")) if sihua.get(key)]
    if kind == "astro":
        balance = (chart.get("balance") or {}).get("elements") or {}
        if balance:
            payload["elements"] = {k: v for k, v in balance.items()}
    return payload or None


def _month_day(slots: dict) -> tuple[int, int]:
    raw = (slots or {}).get("birth_date") or ""
    try:
        parsed = _dt.date.fromisoformat(str(raw)[:10])
        return parsed.month, parsed.day
    except ValueError:
        return 0, 0
