"""报告：把一次会话变成一份**可以截图发出去**的四段式报告。

四段是固定的（能量总览 / 底牌 / 破局 / 金句），因为它们对应读者的四个问题：
我这张盘是什么 → 依据在哪 → 我该做什么 → 记住哪一句。

三条约束，和整套系统的口径一致：

1. **只重排不改写**：总览与金句全部由程序按字段拼出来，模型一个字都不参与；
   解读正文照抄已生成的段落，建议只收通过三要素校验的条目。没有的不补写。
2. **每行都标来源**：总览表每一行带 `from`（bazi / ziwei / astro / tarot），
   读者能看出"这句话出自哪个体系"，也方便以后做"结论溯源"。
3. **金句必须带依据**：给不出字段依据的金句等于鸡汤，不许出现。
"""

from __future__ import annotations

import datetime as _dt
import json
import re

from api.viewmodel import view_for
from engine.orchestrator import events as ev
from engine.orchestrator.publication_document import (legacy_publishable_cards,
                                                       valid_publication)

CATEGORY = {"career": "事业", "love": "感情", "money": "财运", "health": "健康",
            "study": "学业", "social": "人际", "overall": "整体"}
KIND_LABEL = {"bazi": "八字", "ziwei": "紫微斗数", "astro": "西方本命盘", "tarot": "塔罗",
              "zodiac": "太阳星座"}

DISCLAIMER = (
    "> 本报告由程序排盘、模型解读生成，用于自我梳理；不构成医疗、法律、投资或"
    "重大人生决定建议。涉及健康问题请就医，涉及财务决策请咨询持牌人士。"
)

# 星座会话的精度声明：接在通用免责之后，**只说这一次多出来的那部分风险**。
# 报告是会被截图转发的产物，而它的读者看不到入口页那句「十二分之一」——
# 一份写满事业、感情结论的"命理分析报告"，如果只承认"不构成专业建议"，
# 就等于默认这些结论有本命盘的精度（`engine/zodiac/knowledge.py` 的
# `disclaimer` 说的是同一件事，只是它到达的是面板，不是导出的报告）。
ZODIAC_DISCLAIMER = (
    "本次只用了太阳星座一个位置（十二分之一精度），没有出生时刻，"
    "不含宫位、相位与上升。"
)

GOLDEN_NOTE = "由程序按盘面字段生成，未经模型改写"


def disclaimer_for(charts: dict | None) -> str:
    """按本次盘面补免责：只有用到星座时才追加精度声明。

    **只追加、不替换**：通用法律免责对每种会话都成立，不能因为星座而丢掉它；
    反过来，非星座会话也一个字都不该多（`tests/test_m4_choice.py` 钉住这条）。
    """
    if not (charts or {}).get("zodiac"):
        return DISCLAIMER
    return DISCLAIMER + ZODIAC_DISCLAIMER


# ---------------------------------------------------------------- 出生信息

def _slot_lines(slots: dict) -> list[str]:
    precision = {"L0": "分钟级", "L1": "时辰推断", "L2": "模糊", "L3": "不知时辰"}
    parts = [f"- 出生日期：{slots.get('birth_date') or '未提供'}"]
    if slots.get("hour") is not None:
        parts.append(f"- 出生时刻：{slots['hour']:02d}:{slots.get('minute') or 0:02d}"
                     f"（精度：{precision.get(slots.get('time_precision'), '未知')}）")
    else:
        parts.append(f"- 出生时刻：未提供（{precision.get(slots.get('time_precision'), '未知')}）")
    gender = slots.get("gender")
    parts.append(f"- 性别：{'男' if gender == 'male' else '女' if gender == 'female' else '未提供'}")
    if slots.get("birthplace"):
        parts.append(f"- 出生地：{slots['birthplace']}")
    return parts


# ---------------------------------------------------------------- 一、能量总览

def _row(key: str, value, source: str) -> dict:
    return {"key": key, "value": "" if value is None else str(value), "from": source}


def _bazi_rows(chart: dict) -> list[dict]:
    rows: list[dict] = []
    pills = chart.get("pillars") or {}
    labels = (("year", "年柱"), ("month", "月柱"), ("day", "日柱"), ("time", "时柱"))
    faces = []
    for key, label in labels:
        ganzhi = (pills.get(key) or {}).get("ganzhi")
        faces.append(f"{label}{ganzhi or '未排'}")
    if faces:
        rows.append(_row("四柱", " ".join(faces), "bazi"))

    day = pills.get("day") or {}
    strength = (chart.get("day_master_strength") or {})
    if day.get("gan"):
        rows.append(_row("日主", f"{day['gan']}（{day.get('gan_wuxing') or day.get('day_master_wuxing') or ''}）"
                        f" · {strength.get('verdict') or '未判'}", "bazi"))

    pattern = chart.get("pattern") or {}
    if pattern.get("selected"):
        flag = "（有争议候选）" if pattern.get("disputed") else ""
        rows.append(_row("格局", f"{pattern['selected']}{flag}", "bazi"))

    ys = chart.get("yongshen") or {}
    if ys.get("favorable"):
        rows.append(_row("喜用", "、".join(ys.get("favorable") or []), "bazi"))
    if ys.get("unfavorable"):
        rows.append(_row("忌", "、".join(ys.get("unfavorable") or []), "bazi"))

    percent = (chart.get("wuxing_balance") or {}).get("percent") or {}
    if percent:
        ordered = sorted(percent.items(), key=lambda kv: kv[1], reverse=True)
        rows.append(_row("五行占比", " · ".join(f"{k} {v}%" for k, v in ordered), "bazi"))
    return rows


def _ziwei_rows(chart: dict) -> list[dict]:
    rows: list[dict] = []
    core = chart.get("core") or {}
    branch = core.get("soul_branch") or ""
    stars: list[str] = []
    for palace in chart.get("palaces") or []:
        if palace.get("branch") == branch:
            stars = [s.get("name", "") for s in (palace.get("major_stars") or [])]
            break
    if branch:
        rows.append(_row("命宫", f"{branch}（{core.get('soul_palace_ganzhi') or '—'}）", "ziwei"))
    if stars:
        rows.append(_row("命宫主星", "、".join(stars), "ziwei"))
    if core.get("five_elements"):
        rows.append(_row("五行局", core["five_elements"], "ziwei"))
    if core.get("body_branch"):
        rows.append(_row("身宫", core["body_branch"], "ziwei"))
    return rows


def _astro_rows(chart: dict) -> list[dict]:
    rows: list[dict] = []
    angles = chart.get("angles") or {}
    for name in ("上升", "天顶"):
        item = angles.get(name) or {}
        if item.get("sign"):
            rows.append(_row(name, f"{item['sign']} {round(float(item.get('deg_in_sign') or 0), 2)}°", "astro"))
    planets = {p.get("name"): p for p in (chart.get("planets") or [])}
    for name in ("太阳", "月亮"):
        item = planets.get(name) or {}
        if item.get("sign"):
            house = f" 第{item['house']}宫" if item.get("house") else ""
            retro = "（逆行）" if item.get("retrograde") else ""
            rows.append(_row(name, f"{item['sign']}{house}{retro}", "astro"))
    return rows


def _tarot_rows(chart: dict) -> list[dict]:
    draw = chart.get("draw") or {}
    rows: list[dict] = []
    if draw.get("spread_name") or draw.get("spread"):
        rows.append(_row("牌阵", draw.get("spread_name") or draw.get("spread"), "tarot"))
    cards = []
    for item in draw.get("cards") or []:
        if not item.get("card"):
            continue
        orient = item.get("orientation") or ("逆位" if item.get("reversed") else "正位")
        cards.append(f"{item.get('position') or '牌'}：{item['card']}{'（逆）' if orient == '逆位' else ''}")
    if cards:
        rows.append(_row("牌面", " · ".join(cards), "tarot"))
    if draw.get("seed") is not None:
        rows.append(_row("复现", f"seed {draw['seed']} · {draw.get('time_factor') or '-'}", "tarot"))
    return rows


def _gua_rows(record: dict) -> list[dict]:
    """卦的总览行：只放盘里现成的值，末行把"复现所需"写全。

    `raw` 必须进报告：时间卦要能看出取数的四个数字、数字卦要看到原始数、
    摇卦要看到六次结果；否则报告只有结论、没有来由，谁也没法复核。

    「起卦」那一行读的是 `anchors`，不是另找一套：锚点是模型引用与报告共用的
    扁平块，而它的「体系」「起卦方式」两条由 `record._anchors()` **从
    `declaration` 派生**——报告行与起卦声明卡因此不可能各说各话
    （`tests/test_gua_record_shape.py` 钉住这条派生关系）。
    """
    cast = record.get("cast") or {}
    anchors = record.get("anchors") or {}
    rows = [
        _row("本卦", cast.get("primary_text") or "—", "gua"),
        _row("动爻", "、".join(cast.get("moving_labels") or []) or "无动爻", "gua"),
    ]
    for label, key in (("互卦", "mutual"), ("变卦", "changed")):
        full = (cast.get(key) or {}).get("full")
        if full:
            rows.append(_row(label, full, "gua"))
    body_use = cast.get("body_use") or {}
    relation = body_use.get("relation") or {}
    if relation.get("kind"):
        rows.append(_row("体用", f"{relation['kind']}（{relation.get('leaning') or '—'}）", "gua"))
    rows.append(_row("起卦", f"{anchors.get('体系') or ''} · {anchors.get('起卦方式') or ''} · "
                             f"{anchors.get('起卦时间') or ''} · {anchors.get('起卦地点') or ''}", "gua"))
    raw = record.get("raw") or {}
    if raw.get("numbers"):
        rows.append(_row("原始数", "、".join(str(n) for n in raw["numbers"]), "gua"))
    if raw.get("throws"):
        rows.append(_row("摇卦记录", "、".join(str(n) for n in raw["throws"]), "gua"))
    if record.get("uncertain"):
        rows.append(_row("不确定", "；".join(record["uncertain"]), "gua"))
    return rows


_ROW_BUILDERS = {"bazi": _bazi_rows, "ziwei": _ziwei_rows, "astro": _astro_rows,
                 "tarot": _tarot_rows, "gua": _gua_rows}


def overview_rows(charts: dict) -> list[dict]:
    """按固定体系顺序出总览行，保证每次导出的排版一致。"""
    rows: list[dict] = []
    for kind in ("bazi", "ziwei", "astro", "tarot", "gua"):
        chart = (charts or {}).get(kind)
        if chart:
            rows += _ROW_BUILDERS[kind](chart)
    return rows


# ---------------------------------------------------------------- 四、金句

def golden_line(charts: dict) -> dict:
    """从盘面字段拼一句可复述的话，**并且把依据一起给出来**。

    模板按"信息确定性"排序：喜用神 > 日月升 > 抽到的牌。
    一条依据都拼不出来的盘（例如只有星座），就老实返回空——不生成鸡汤。
    """
    charts = charts or {}

    bazi = charts.get("bazi") or {}
    ys = (bazi.get("yongshen") or {}).get("favorable") or []
    strength = (bazi.get("day_master_strength") or {}).get("verdict")
    if ys:
        return {
            "text": f"把力气用在{ '、'.join(ys) }上：这张盘缺的是往里补，不是往外顶。",
            "basis": [f"八字.yongshen.favorable = {ys}",
                      f"八字.day_master_strength.verdict = {strength or '未判'}"],
            "from": "bazi",
        }

    astro = charts.get("astro") or {}
    angles = astro.get("angles") or {}
    planets = {p.get("name"): p for p in (astro.get("planets") or [])}
    up = (angles.get("上升") or {}).get("sign")
    sun = (planets.get("太阳") or {}).get("sign")
    if up and sun:
        return {
            "text": f"别人先看到你的{up}，你自己更像{sun}——两者不一致时，先解释，再动手。",
            "basis": [f"星盘.angles.上升.sign = {up}", f"星盘.planets[太阳].sign = {sun}"],
            "from": "astro",
        }

    gua = charts.get("gua") or {}
    gua_relation = ((gua.get("cast") or {}).get("body_use") or {}).get("relation") or {}
    if gua_relation.get("kind"):
        return {
            "text": f"{gua_relation.get('leaning') or ''}：{gua_relation.get('gloss') or ''}".strip("："),
            "basis": [f"卦.cast.body_use.relation = {gua_relation.get('kind')}",
                      f"卦.cast.primary_text = {(gua.get('cast') or {}).get('primary_text')}"],
            "from": "gua",
        }

    tarot = charts.get("tarot") or {}
    cards = [c for c in ((tarot.get("draw") or {}).get("cards") or []) if c.get("card")]
    if cards:
        from engine.tarot.meanings import describe
        first = cards[0]
        info = describe(first["card"], first.get("orientation") or "正位")
        keys = [k for k in info.get("keywords") or []]
        if keys:
            return {
                "text": f"此刻的牌是{first['card']}{'逆' if first.get('orientation') == '逆位' else '正'}：{'、'.join(keys)}。",
                "basis": [f"塔罗.draw.cards[0] = {first['card']}/{first.get('orientation')}",
                          f"塔罗.meanings.keywords = {keys}"],
                "from": "tarot",
            }

    return {"text": "", "basis": [], "from": ""}


# ---------------------------------------------------------------- 底牌 / 破局

ASK_KINDS = {"ask", "chips"}


def _reply_kind(message: dict) -> str:
    for event in message.get("events") or []:
        if event.get("type") == "reply":
            return (event.get("data") or {}).get("kind") or ""
    return ""


def _pair(messages: list[dict]) -> list[tuple[str, str]]:
    """按顺序把 user 与它后面紧邻的 assistant 配对。

    两条规则：
    1. **信息收集轮不算问答**——"1990年5月20日…男，北京"是喂数据，不是提问，
       它已经出现在「出生信息」里了，再列一次只会让报告显得啰嗦。
    2. 末尾没有回答的提问也要出现——用户问过的句子不该从报告里消失。
    """
    pairs: list[tuple[str, str]] = []
    pending: str | None = None
    for message in messages or []:
        role = message.get("role")
        text = (message.get("text") or "").strip()
        if role == "user":
            if pending is not None:
                pairs.append((pending, ""))
            pending = text
        elif role == "assistant" and pending is not None:
            if _reply_kind(message) not in ASK_KINDS:
                pairs.append((pending, text))
            pending = None
    if pending is not None:
        pairs.append((pending, ""))
    return pairs


def _evidence_rows(text: str, charts: dict | None) -> list[dict]:
    """一段解读的「可核对清单」；没有锚点就返回空列表（前端据此不显示折叠）。

    刻意**不**在这里做拦截：报告是生成之后才拼的，此时闸门已经判完
    （`engine/reading/verify.py` 与段级校验）。这里只负责把结论背后的盘面值摆出来，
    让用户自己能核对——`ok=None` 表示"盘面无法一眼核对"，不是"错了"。
    """
    if not text or not charts:
        return []
    from engine.reading.verify import anchor_evidence

    try:
        return anchor_evidence(text, charts)
    except Exception:                      # noqa: BLE001 — 证据面板不该毁掉整份报告
        return []


def _valid_report_publication(publication, contract: str = "") -> bool:
    """Report-side view of the single shared publication validator."""
    return valid_publication(publication, contract=contract,
                             allow_legacy_status=True)


def _card_rows(cards: dict | None, publication: dict | None = None,
               contract: str = "") -> list[dict]:
    """主题卡的可导出形态；现代发表文档缺失时按合同 fail-closed。"""
    use_pub = _valid_report_publication(publication, contract)
    if use_pub:
        rows: list[dict] = []
        for record in publication.get("cards") or []:
            payload = record.get("payload") or {}
            unsupported = bool(record.get("unsupported")
                               or payload.get("unsupported"))
            inference = record.get("status") == "inference" or unsupported
            row = {
                "index": record.get("card_id"),
                "publication_status": record.get("status") or "",
                "unsupported": unsupported,
                "title": record.get("title") or payload.get("title") or "",
                "takeaway": payload.get("takeaway") or "",
                "main_claim": record.get("main_claim") or "",
                "basis_line": payload.get("basis_line") or "",
                "script": payload.get("script") or "",
                "tradition": payload.get("tradition") or "",
                "observe": payload.get("observe") or "",
                "scenes": payload.get("scenes") or [],
                "tension": payload.get("tension") or "",
                "attempt": payload.get("attempt") or "",
                "reflect": payload.get("reflect") or [],
                "anchors": record.get("published_anchors") or [],
                "basis": "" if inference else (payload.get("basis") or ""),
                "judgments": [] if inference else (record.get("published_judgments") or []),
                "judgment_note": "" if inference else (payload.get("judgment_note") or ""),
            }
            claim = payload.get("source_claim")
            if (not inference and record.get("status") == "source"
                    and isinstance(claim, str) and claim.strip()):
                row["source_claim"] = claim.strip()
            rows.append(row)
        return rows
    if publication is not None or contract == "term_v1":
        return []
    if not cards:
        return []
    rows: list[dict] = []
    for index, card in legacy_publishable_cards(cards):
        inference = (card.get("publication_status") == "inference"
                     or bool(card.get("unsupported")))
        if "published_judgments" in card:
            judgments = card.get("published_judgments") or []
        else:
            judgments = card.get("judgments") or []
        row = {
            "index": index,
            "publication_status": card.get("publication_status") or "legacy",
            "unsupported": bool(card.get("unsupported")),
            "title": card.get("title") or f"主题 {index + 1}",
            "takeaway": card.get("takeaway") or "",
            "main_claim": card.get("main_claim") or "",
            "blocked": card.get("blocked") or [],
            "basis_line": card.get("basis_line") or "",
            "script": card.get("script") or "",
            "tradition": card.get("tradition") or "",
            "observe": card.get("observe") or "",
            "scenes": card.get("scenes") or [],
            "tension": card.get("tension") or "",
            "attempt": card.get("attempt") or "",
            "reflect": card.get("reflect") or [],
            "anchors": card.get("published_anchors") or card.get("anchors") or [],
            "basis": "" if inference else (card.get("basis") or ""),
            "judgments": [] if inference else judgments,
            "judgment_note": "" if inference else (card.get("judgment_note") or ""),
        }
        claim = card.get("source_claim")
        if (not inference and row["publication_status"] == "source"
                and isinstance(claim, str) and claim.strip()):
            row["source_claim"] = claim.strip()
        rows.append(row)
    return rows


def _suggestions_from_cards(cards: dict | None) -> list[dict]:
    """卡上的「尝试」→ 建议三要素。`verify` 优先用反思问题（那就是自检）。"""
    rows: list[dict] = []
    for index, card in enumerate((cards or {}).get("cards") or []):
        attempt = (card.get("attempt") or "").strip()
        if not attempt:
            continue
        reflect = card.get("reflect") or []
        rows.append({"when": "近期", "do": attempt,
                     "verify": reflect[0] if reflect else "你自己觉得这次做到了没有",
                     "index": index})
    return rows


def _advice_items(suggestions: list[dict] | None) -> list[dict]:
    out = []
    for index, item in enumerate(suggestions or []):
        if not isinstance(item, dict):
            continue
        do = item.get("do") or ""
        verify = item.get("verify") or ""
        if not (do and verify):
            continue  # 三要素不全的不进报告：宁可少一条，也不放空话
        # `index` 是它在 `suggestion_items` 里的原始位置：反馈要按这个号回写，
        # 用渲染后的数组下标会在"过滤掉不合规条目"之后错位（docs/32）。
        out.append({"index": index, "when": item.get("when") or "",
                    "do": do, "verify": verify})
    return out


_ADVICE_LINE_RE = re.compile(r"^\s*(?:\d+[.、)]|[-*•])\s*[\[【]")


def _strip_advice_lines(text: str) -> str:
    """把回答正文里的建议清单切掉——它已经在「破局」段以卡片形式出现了。

    真实截图里发现的重复：正文一遍 `1. [2026-11-25 至 2026-12-08] 每天睡前记一行…`，
    下面「破局」再来一遍同样的三条，只有排版不同。同一件事说两遍，
    读者会以为这是两组不同的建议。

    只切「编号/项目符号 + 方括号时间窗」开头的行，不碰普通句子——
    模型有时在依据里也用 `1.`，所以必须同时要求方括号。
    """
    kept: list[str] = []
    for line in (text or "").splitlines():
        if _ADVICE_LINE_RE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


# ---------------------------------------------------------------- 组装

def self_check_of(messages: list[dict]) -> dict | None:
    """整篇级自检（`seg=form`）的唯一一份：从**会话里存下的那条事件**原样取回。

    为什么从 `messages` 取，而不是另开一个会话字段：
    `seg=form` 的 `detail` 就是整篇级 findings（`card:repeated_frame`、
    `form:identical_card_fields`、`plan:*`、`shape:*`、`insight:jargon`、
    `quality:internal_language` 那一批）。它本来是一条 SSE 事件，
    落库时随 assistant 消息存进 `events`（`api/routes/reading.py::_persist`）。
    报告从这里取，与解读页读的是**同一条事件、同一个对象**——不裁第二份，
    也就没有"两页各说一套"的机会（P5-37 的口径）。

    老会话没有这条事件（P5-59 之前落库的）：返回 None，报告页整块不渲染。
    不补造、不拿 `degraded` 冒充 findings——"这次有段落没过自检"说的是另一件事。
    """
    found: dict | None = None
    for message in messages or []:
        for event in message.get("events") or []:
            if not isinstance(event, dict):
                continue
            data = event.get("data")
            if (event.get("type") == ev.SEGMENT and isinstance(data, dict)
                    and data.get("seg") == ev.SEG_FORM):
                found = data          # 同一会话只生成一次；真有多条时取最后一条
    return found


def build_report_sections(*, session_id: str, slots: dict, charts: dict,
                          summaries: dict[str, str], messages: list[dict],
                          suggestions: list[dict] | None = None,
                          cards: dict | None = None,
                          publication: dict | None = None,
                          contract: str = "") -> dict:
    """返回结构化报告：前端可以直接按段渲染，导出时再拼 Markdown。

    `cards` 是主题卡文档（`plan["cards_doc"]`）。有卡时报告多一节「主题卡」，
    而「破局」的建议由卡的「尝试」派生——**不另写一份建议清单**，
    否则同一件事会以两种措辞出现，读者还得自己对齐（docs/46）。
    """
    rows = overview_rows(charts)
    pairs = _pair(messages)
    advice = _advice_items(suggestions)
    line = golden_line(charts)

    base: list[dict] = []
    for kind, summary in (summaries or {}).items():
        base.append({"type": "summary", "from": kind,
                     "label": KIND_LABEL.get(kind, kind), "text": summary})
    for question, answer in pairs:
        body = answer or "（这条还没答——会话中断了）"
        if advice:
            body = _strip_advice_lines(body)     # 建议只在「破局」出现一次
        base.append({"type": "qa", "from": "reading", "question": question,
                     "answer": body,
                     # 「为什么是这样说的？」：每条解读自带可核对清单。
                     # 只把盘里真有的锚点列出来，核对用 verify.anchor_evidence（与闸门同源）。
                     "evidence": _evidence_rows(body, charts)})

    use_pub = _valid_report_publication(publication, contract)
    card_rows = _card_rows(cards, publication, contract=contract)
    if card_rows:
        # 主题卡里的「尝试」就是行动层：报告不再另起一份建议清单，
        # 否则同一件事会以两种措辞出现，读者还得自己对齐（docs/46）。
        advice_source = ({"cards": [record.get("payload") or {}
                                for record in (publication or {}).get("cards") or []]}
                         if use_pub else cards)
        advice = _advice_items(_suggestions_from_cards(advice_source)) or advice

    return {
        "meta": {
            "session_id": session_id,
            "generated_at": _dt.date.today().isoformat(),
            "kinds": sorted((charts or {}).keys()),
            "has_reading": bool(pairs),
        },
        "birth": _slot_lines(slots or {}),
        "sections": [
            {"id": "overview", "title": "能量总览", "kind": "table", "rows": rows},
            {"id": "base", "title": "底牌", "kind": "blocks", "blocks": base},
            # 主题卡插在「底牌」与「破局」之间：先看这张盘说了什么，
            # 再看能做什么。没有卡（星座/塔罗/旧会话）时这一节不出现。
            *([{"id": "cards", "title": "主题卡", "kind": "cards",
                "insight": ((publication or {}).get("insight", "")
                            if use_pub else (cards or {}).get("insight", "")),
                "items": card_rows,
                "boundary": ((publication or {}).get("boundary") or []
                             if use_pub else (cards or {}).get("boundary") or [])}] if card_rows else []),
            {"id": "advice", "title": "破局", "kind": "list", "items": advice},
            {"id": "line", "title": "今日金句", "kind": "quote",
             "text": line["text"], "basis": line["basis"],
             "from": line["from"], "note": GOLDEN_NOTE if line["text"] else ""},
        ],
        "appendix": {"charts": charts or {}, "views": _views_of(charts)},
        # 整篇级自检（P5-60）：与 SSE `segment(seg=form)` 事件的 `data` **逐字段相同**
        # （`status` / `why` / `detail`，外加判别位 `seg`）。报告页复用解读页的
        # `SelfCheckFold` 渲染同一份原话；没有就是 None，前端不画空抽屉。
        "self_check": self_check_of(messages),
        # 本次用到哪几格能力（docs/56 §2）：报告是会被截图转发的产物，
        # 它得自己说清"这些结论背后是哪些技法、哪些只是旁证"。
        "capabilities": _capability_rows(charts),
        # 星座会话额外补一句精度（`charts` 里没有 zodiac 时与 `DISCLAIMER` 逐字相同）
        "disclaimer": disclaimer_for(charts),
    }


KIND_TO_SYSTEM = {"bazi": "bazi", "ziwei": "ziwei", "astro": "astro",
                  "tarot": "tarot", "gua": "gua", "zodiac": "cross"}


def _capability_rows(charts: dict | None) -> list[dict]:
    """把"这次用到的技法"按体系列出来，只列 implemented 的格子。

    `out_of_scope` 不进报告：报告是这次阅读的产物，不是能力清单；
    不做的东西在能力地图页（`/capability`）说明，免得每份报告都扛一遍免责。
    但 `computable`（只能作旁证）要进来——它正是读者最该警惕的那类结论。
    """
    from engine import capability as cap

    systems = {KIND_TO_SYSTEM.get(kind, kind) for kind in (charts or {})}
    rows: list[dict] = []
    for item in cap.CAPABILITIES:
        if item.system not in systems:
            continue
        if item.state not in (cap.IMPLEMENTED, cap.COMPUTABLE):
            continue
        rows.append({"id": item.id, "name": item.name, "state": item.state,
                     "spec": item.spec, "reason": item.reason})
    return rows


def _views_of(charts: dict | None) -> dict[str, dict]:
    """盘面的**可画版本**（与 `/api/chart` 同一套 `view_for`）。

    为什么报告页也要视图：报告是唯一会被截图、被转发的产物，而它过去只画了四段文字，
    盘面退化成一张 JSON 折叠——用户看到"命盘分析报告"却看不到盘。

    **不重算**：视图只从会话里存下的 chart 搬运。这一点必须守住，因为会话里的紫微盘
    是在生成当时就附好流年的（`engine/orchestrator/oneshot.py`），
    重算会让去年生成的报告今天打开时流年变成今年的——那不是刷新，是篡改。
    """
    if not charts:
        return {}
    out: dict[str, dict] = {}
    for kind, chart in charts.items():
        if not chart:
            continue
        view = view_for(kind, chart)
        if view:
            out[kind] = view
    return out


def render_markdown(report: dict) -> str:
    meta = report.get("meta") or {}
    lines = ["# 命理分析报告", "",
             f"- 生成时间：{meta.get('generated_at')}", f"- 会话：`{meta.get('session_id')}`", ""]

    lines += ["## 出生信息", ""] + list(report.get("birth") or []) + [""]

    for section in report.get("sections") or []:
        sid = section.get("id")
        lines += [f"## {section.get('title')}", ""]
        if sid == "overview":
            rows = section.get("rows") or []
            if not rows:
                lines += ["（尚未排盘）", ""]
            else:
                lines += ["| 项目 | 内容 | 出处 |", "|---|---|---|"]
                lines += [f"| {r['key']} | {r['value']} | {KIND_LABEL.get(r['from'], r['from'])} |"
                          for r in rows]
                lines.append("")
        elif sid == "base":
            blocks = section.get("blocks") or []
            if not blocks:
                lines += ["（本次会话还没有解读）", ""]
            for block in blocks:
                if block.get("type") == "summary":
                    lines += [f"**{block['label']}**：{block['text']}", ""]
                else:
                    lines += [f"**Q：{block['question']}**", "", block["answer"], ""]
        elif sid == "cards":
            insight = section.get("insight") or ""
            if insight:
                lines += [f"> {insight}", ""]
            for card in section.get("items") or []:
                lines += [f"### {card['title']}", ""]
                is_inference = (card.get("publication_status") == "inference"
                                or bool(card.get("unsupported")))
                if is_inference:
                    lines += ["**盘面推读 · 无原典支持**", ""]
                elif (card.get("publication_status") == "source"
                      and card.get("source_claim")):
                    lines += [f"**原典支持**：「{card['source_claim']}」", ""]
                if card.get("basis_line"):
                    lines += [f"- 盘面：{card['basis_line']}"]
                lines += [f"- 观察：{card['observe']}", "- 场景："]
                lines += [f"  - {scene}" for scene in card.get("scenes") or []]
                lines += [f"- 张力：{card['tension']}", f"- 尝试：{card['attempt']}"]
                if card.get("reflect"):
                    lines += ["- 反思：" + "；".join(card["reflect"])]
                if card.get("tradition"):
                    lines += [f"- 传统：{card['tradition']}"]
                if (not is_inference and card.get("tradition") and card.get("basis")):
                    lines += ["- 依据：" + card["basis"]]
                elif card.get("anchors"):
                    lines += ["- 依据：" + " ".join(card["anchors"])]
                if not is_inference and card.get("tradition"):
                    if card.get("judgments"):
                        lines += ["- 判据：" + "、".join(str(item) for item in card["judgments"])]
                    elif card.get("judgment_note"):
                        lines += ["- 判据：" + card["judgment_note"]]
                lines.append("")
            boundary = section.get("boundary") or []
            if boundary:
                lines += ["**边界**", ""] + [f"- {item}" for item in boundary] + [""]
        elif sid == "advice":
            items = section.get("items") or []
            if not items:
                lines += ["（本次没有通过三要素校验的建议）", ""]
            for i, item in enumerate(items, 1):
                when = f"**[{item['when']}]** " if item.get("when") else ""
                lines.append(f"{i}. {when}{item['do']}（自检：{item['verify']}）")
            lines.append("")
        elif sid == "line":
            if section.get("text"):
                lines += [f"> {section['text']}", "",
                          f"依据：{'；'.join(section.get('basis') or [])}", "",
                          f"（{section.get('note')}）", ""]
            else:
                lines += ["（本盘没有可用于生成金句的字段）", ""]

    charts = (report.get("appendix") or {}).get("charts") or {}
    if charts:
        lines += ["## 附录 · 盘面原始数据", "",
                  "<details><summary>展开（JSON）</summary>", "",
                  "```json", json.dumps(charts, ensure_ascii=False, indent=1)[:20000], "```",
                  "", "</details>", ""]

    lines += ["---", "", report.get("disclaimer") or DISCLAIMER, ""]
    return "\n".join(lines)


def build_report(*, session_id: str, slots: dict, charts: dict,
                 summaries: dict[str, str], messages: list[dict],
                 suggestions: list[dict] | None = None) -> str:
    """兼容入口：直接拿 Markdown。"""
    return render_markdown(build_report_sections(
        session_id=session_id, slots=slots, charts=charts, summaries=summaries,
        messages=messages, suggestions=suggestions))
