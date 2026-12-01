"""主题卡：把模型的输出解析成结构化卡片，并逐张自检。

为什么不是"再写一段散文"（docs/46）：散文读起来像通稿，读者抓不住重点，
也没法逐条反馈。卡片化之后每张卡自带五个字段——观察 / 场景 / 张力 / 尝试 / 反思，
外加一行 `依据：` 锚点。字段缺了就是**可检出的**缺陷，而不是"读起来有点空"。

这一层只做两件事：
1. `parse_cards()` 把流式文本切成 `{洞察, 卡[], 边界[]}`；
2. `check_cards()` 给每张卡一组 finding（缺字段、场景太少、没锚点、恐吓词、通用文案、绝对化）。

它与三段式那套（`segment_check.py`）并存：卡路径只用于 `chart` 模式，
星座 / 塔罗 / 合盘仍走三段——它们凑不出 3 张有生活场景的卡，硬凑就是编。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# 三个段落标记。与提示词 `prompts/theme_cards.md` 一一对应。
MARK_INSIGHT = "洞察"
MARK_THEMES = "主题"
MARK_BOUNDARY = "边界"
MARKER_RE = re.compile(r"^\s*(?:<{2,4}\s*(洞察|主题|边界)\s*>{2,4})\s*$", re.MULTILINE)

# 卡片标题：`## 表达方式` / `## 关系中的安全感`
CARD_HEAD_RE = re.compile(r"^##\s+(?P<title>.+?)\s*$", re.MULTILINE)
# 字段行：`观察：…` `张力：…` `尝试：…` `依据：…`
FIELD_RE = re.compile(r"^\s*(?P<key>金句|观察|场景|张力|尝试|反思|依据)\s*[：:]\s*(?P<value>.*)$")
BULLET_RE = re.compile(r"^\s*(?:[-·•*]|\d+[.、)])\s+(?P<text>.+)$")
ANCHOR_RE = re.compile(r"\[(?P<prefix>[^\[\].]+)\.[^\[\]]+?=(?P<value>[^\[\]]*)\]")

REQUIRED_FIELDS = ("观察", "场景", "张力", "尝试")

# 恐吓 / 宿命 / 过度精确：这些词一旦出现，读者的第一反应是防御，不是共鸣。
HARSH_WORDS = ("注定", "难免", "一定会", "必定", "躲不过", "逃不掉", "灾难", "危机",
               "破财", "孤独终老", "血光", "绝症", "完蛋", "毁掉")
ABSOLUTE_WORDS = ("必然", "永远", "永远不", "从来", "绝对", "肯定", "无一例外",
                  "谁也改变不了", "天生如此")
# 换谁都能套的句子：这类文案是最容易"看起来准、实际没用"的东西
GENERIC_PATTERNS = (
    re.compile(r"有时.{0,12}有时"),
    re.compile(r"既.{1,10}又.{1,10}"),
    re.compile(r"内心深处"),
    re.compile(r"其实你(?:很|是)"),
    re.compile(r"你(?:既|一方面).{0,20}另一方面"),
)
# 洞察句里不该出现的术语：读者第一眼就该看懂，不该先查词
JARGON_WORDS = ("宫位", "相位", "四分", "三分", "对分", "合相", "容许度", "十神",
                "日主", "伤官", "正官", "偏财", "化忌", "化禄", "大限", "流年",
                "上升", "天顶", "食神", "比肩", "劫财", "月亮", "太阳", "水星",
                "金星", "火星", "木星", "土星", "上升星座", "命宫", "星盘",
                # 卦的术语：一句话洞察要"没有术语"。这些词一进洞察句，
                # 读者第一眼看到的是行话，不是自己。
                "本卦", "互卦", "变卦", "动爻", "体用", "卦辞", "爻辞",
                "上卦", "下卦", "六亲", "六神", "世应", "比和")
# `第七宫` / `第 7 宫` 这种也是术语，但没法用词表穷举，单列一条正则
JARGON_PATTERNS = (re.compile(r"第\s*[0-9一二三四五六七八九十]+\s*宫"),)

CARD_MIN, CARD_MAX = 3, 5
# 一卦一事：卦只回答一个具体问题。硬凑到 5 张，必然出现"这张卡和所问无关"，
# 正好撞上规范里"全领域覆盖导致重点消失"那条禁项。下限放到 2：两张说透胜过三张注水。
GUA_CARD_RANGE = (2, 3)

# 反思问题里的灾难化开头：它让读者预演最坏结果，而不是想象想要的结果
FEAR_WORDS = ("最坏", "万一", "如果失败", "要是…怎么办", "会不会重演", "崩了",
              "失去", "被讨厌", "最糟")

# 张力两面都要落地（启发式，advisory）：**能力面**要能被别人看见，
# **代价面**要说得出失去什么。「也」「但」这类连接词不算——它们只证明有转折，
# 不证明转出了好处（实测：「也让别人低估你」两头都是代价）。
BENEFIT_MARKERS = ("好处", "优势", "让你成为", "让你能", "让你在", "换来的",
                   "反而", "很少", "擅长", "得力", "别人知道", "信得过", "托得住")
COST_MARKERS = ("代价", "但", "不过", "可是", "然而", "失去", "错过", "久了",
                "攒", "咽", "沉", "牺牲")


def card_range(charts: dict | None = None) -> tuple[int, int]:
    """本会话的卡片张数契约：(下限, 上限)。"""
    return GUA_CARD_RANGE if "gua" in (charts or {}) else (CARD_MIN, CARD_MAX)
SCENE_MIN = 2


@dataclass
class Card:
    """一张主题卡。缺哪一项就留空——**不补默认值**，让自检看得见缺口。"""

    title: str
    # 金句：≤16 字，能被单独摘出来的那一句。慢读者靠它一秒抓重点，
    # 也是将来分享卡的核心（docs/55）。缺了不算不合格——先在 advisory 里
    # 记着，等真模型稳定产出之后再决定要不要升级成硬字段。
    takeaway: str = ""
    observe: str = ""
    scenes: list[str] = field(default_factory=list)
    tension: str = ""
    attempt: str = ""
    reflect: list[str] = field(default_factory=list)
    anchors: list[str] = field(default_factory=list)
    raw: str = ""

    def to_dict(self) -> dict:
        return {"title": self.title, "takeaway": self.takeaway,
                "observe": self.observe, "scenes": self.scenes,
                "tension": self.tension, "attempt": self.attempt,
                "reflect": self.reflect, "anchors": self.anchors}


@dataclass
class CardsDoc:
    insight: str = ""
    cards: list[Card] = field(default_factory=list)
    boundary: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"insight": self.insight,
                "cards": [card.to_dict() for card in self.cards],
                "boundary": self.boundary}


def _split_sections(text: str) -> dict[str, str]:
    """按 `<<<洞察>>>` / `<<<主题>>>` / `<<<边界>>>` 切段。缺的段留空。"""
    sections: dict[str, str] = {}
    matches = list(MARKER_RE.finditer(text or ""))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1)] = text[start:end]
    return sections


def _parse_card(block: str) -> Card:
    """一张卡的正文 → Card。`场景:` 下面的短横线行归到 scenes。"""
    lines = block.split("\n")
    title = ""
    for line in lines:
        hit = CARD_HEAD_RE.match(line)
        if hit:
            title = hit.group("title").strip()
            break

    card = Card(title=title, raw=block.strip())
    current: str | None = None
    for line in lines:
        if CARD_HEAD_RE.match(line):
            continue
        field_hit = FIELD_RE.match(line)
        if field_hit:
            key, value = field_hit.group("key"), field_hit.group("value").strip()
            current = key
            if key == "金句":
                card.takeaway = value
            elif key == "观察":
                card.observe = value
            elif key == "张力":
                card.tension = value
            elif key == "尝试":
                card.attempt = value
            elif key == "依据":
                card.anchors.extend(match.group(0) for match in ANCHOR_RE.finditer(value))
            elif key == "场景" and value:
                card.scenes.append(value)
            elif key == "反思" and value:
                card.reflect.append(value)
            continue
        bullet = BULLET_RE.match(line)
        if bullet and current in ("场景", "反思"):
            text = bullet.group("text").strip()
            if text:
                (card.scenes if current == "场景" else card.reflect).append(text)
    return card


def parse_cards(text: str) -> CardsDoc:
    """整份输出 → CardsDoc。不做修补：缺字段就是缺，交给 `check_cards` 说。"""
    sections = _split_sections(text)
    doc = CardsDoc()
    # 流式时标记可能只到一半（`<<<主题`），它既不成行也不算正文：
    # 不切掉的话，洞察句后面会拖一串尖括号（实测）。
    doc.insight = re.sub(r"\s*<{1,4}[^\n]*$", "",
                         (sections.get(MARK_INSIGHT) or "").strip()).strip()

    themes = sections.get(MARK_THEMES) or ""
    blocks: list[str] = []
    current: list[str] = []
    for line in themes.split("\n"):
        if CARD_HEAD_RE.match(line):
            if current:
                blocks.append("\n".join(current))
            current = [line]
        elif current:
            current.append(line)
    if current:
        blocks.append("\n".join(current))
    doc.cards = [_parse_card(block) for block in blocks if block.strip()]

    boundary_text = sections.get(MARK_BOUNDARY) or ""
    for line in boundary_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        bullet = BULLET_RE.match(stripped)
        doc.boundary.append((bullet.group("text") if bullet else stripped).strip())
    return doc


# ---------------------------------------------------------------- 自检


def _anchor_problems(card: Card, charts: dict) -> list[dict]:
    from engine.reading.verify import KIND_BY_PREFIX, anchor_view, check_anchors

    # 前缀→模块名**只从 verify 取**。这里原先自己抄了一份四前缀字典（八字/紫微/星盘/占星），
    # 于是「卦」的锚点全部走到下面的 `chart is None → continue`：卡片要求必须有锚点，
    # 却从不核对锚点值——模型写 `[卦.本卦=火水未济]` 也能进报告，信任链在卦这一格是断的。
    problems: list[dict] = []
    for anchor in card.anchors:
        prefix = ANCHOR_RE.match(anchor)
        kind = KIND_BY_PREFIX.get(prefix.group("prefix")) if prefix else None
        chart = charts.get(kind) if kind else None
        if chart is None:
            continue
        for finding in check_anchors(anchor, anchor_view(kind, chart)):
            # `check_anchors` 返回的是 `{anchor, reason, detail, suggest}`——**没有 `kind`**。
            # 这里原先却按 `finding.get("kind","").startswith("anchor")` 过滤，
            # 于是每条结果都被丢掉：卡片要求"必须有锚点"，而锚点从来没被核对过
            # （八个板块全都如此，不只是卦）。现在按本仓段级校验的同一形状重写：
            # `kind="anchor"` + `code=<reason>`，`value_mismatch` 与 `path_not_found` 分开可判。
            problems.append({
                "kind": "anchor",
                "code": finding.get("reason"),
                "reason": f"锚点校验失败：{finding.get('reason')}",
                "detail": finding.get("detail") or anchor,
                "anchor": anchor,
                # 严重性按"值错"与"字段名错"分开，与段级校验同一条口径
                # （`segment_check.py` 的注释：`path_not_found` 不该判死整段）。
                # 值错 = 对盘面断言了一个不存在的事实，卡片进 `blocked` 标待核；
                # 字段名错 = 写法问题，进 `quality` 即可。
                "severity": "fatal" if finding.get("reason") == "value_mismatch"
                            else "advisory",
                "card": card.title,
            })
    return problems


def check_card(card: Card, charts: dict) -> list[dict]:
    """一张卡的自检。返回 finding 列表，空列表表示这张卡合格。"""
    findings: list[dict] = []

    def add(kind: str, reason: str, severity: str = "advisory") -> None:
        findings.append({"kind": kind, "reason": reason, "severity": severity,
                         "card": card.title})

    missing = [name for name in REQUIRED_FIELDS if not getattr(
        card, {"观察": "observe", "场景": "scenes", "张力": "tension",
               "尝试": "attempt"}[name])]
    if missing:
        add("card:missing_field", f"「{card.title}」缺少：{'、'.join(missing)}")
    if card.scenes and len(card.scenes) < SCENE_MIN:
        add("card:thin_scene", f"「{card.title}」只有 1 个场景，读者很难对号入座")
    if not card.anchors:
        # 没有锚点的卡等于"我说了算"：界面上的依据折叠会是空的，信任链断了。
        add("card:no_anchor", f"「{card.title}」没有引用任何盘面字段，无法溯源", "fatal")
    if not card.reflect:
        add("card:no_reflection", f"「{card.title}」没有反思问题")
    if not card.takeaway:
        add("card:no_takeaway", f"「{card.title}」没有金句（读者扫读时抓不到重点）")
    if card.reflect:
        # 灾难化问法把"自省"变成"预演最坏结果"，焦虑的人读完会更紧（docs/55 §3）。
        for question in card.reflect:
            if any(word in question for word in FEAR_WORDS):
                add("reflection:fear", f"「{card.title}」的反思问题在预演最坏结果：{question[:20]}")
                break
    if card.tension:
        # 只写代价不写能力，三张连着读就是"我好委屈"——张力两面都要落地（docs/55 §1）
        has_benefit = any(word in card.tension for word in BENEFIT_MARKERS)
        has_cost = any(word in card.tension for word in COST_MARKERS)
        if not (has_benefit and has_cost):
            missing_side = "能力面" if not has_benefit else "代价面"
            add("card:one_sided_tension",
                f"「{card.title}」的张力缺{missing_side}：读者带走的是标签，不是判断")

    body = " ".join([card.observe, card.tension, card.attempt, *card.scenes])
    harsh = [word for word in HARSH_WORDS if word in body]
    if harsh:
        add("tone:harsh", f"「{card.title}」用了吓人的词：{'、'.join(harsh)}")
    absolute = [word for word in ABSOLUTE_WORDS if word in body]
    if absolute:
        add("tone:absolute", f"「{card.title}」把话说过头了：{'、'.join(absolute)}")
    for pattern in GENERIC_PATTERNS:
        hit = pattern.search(body)
        if hit:
            add("tone:generic", f"「{card.title}」有换谁都能套的句子：「{hit.group(0)}」")
            break

    findings.extend(_anchor_problems(card, charts))
    return findings


def check_cards(doc: CardsDoc, charts: dict | None = None) -> list[dict]:
    """整份文档的自检：卡数、洞察、逐卡字段、语气、锚点。"""
    charts = charts or {}
    findings: list[dict] = []

    if not doc.cards:
        findings.append({"kind": "cards:none",
                         "reason": "没有解析出任何主题卡（格式标记缺失或模型跑题）",
                         "severity": "fatal", "card": ""})
        return findings

    low, high = card_range(charts)
    if not low <= len(doc.cards) <= high:
        findings.append({"kind": "shape:card_count",
                         "reason": f"主题卡 {len(doc.cards)} 张，契约要求 {low}–{high} 张",
                         "severity": "advisory", "card": ""})

    if not doc.insight:
        findings.append({"kind": "shape:no_insight", "reason": "缺一句话洞察",
                         "severity": "advisory", "card": ""})
    else:
        if len(doc.insight) > 60:
            findings.append({"kind": "shape:long_insight",
                             "reason": f"洞察句 {len(doc.insight)} 字，契约要求 ≤40 字",
                             "severity": "advisory", "card": ""})
        jargon = [word for word in JARGON_WORDS if word in doc.insight]
        jargon += [hit.group(0) for pattern in JARGON_PATTERNS
                   for hit in [pattern.search(doc.insight)] if hit]
        if jargon:
            findings.append({"kind": "insight:jargon",
                             "reason": f"洞察句里出现术语：{'、'.join(jargon)}",
                             "severity": "advisory", "card": ""})

    if not doc.boundary:
        findings.append({"kind": "shape:no_boundary",
                         "reason": "没有写边界声明（时间精度 / 宫位 / 行运倾向）",
                         "severity": "advisory", "card": ""})

    for card in doc.cards:
        findings.extend(check_card(card, charts))
    return findings


def metrics(doc: CardsDoc, text: str, charts: dict | None = None) -> dict:
    """给内容质量看的几个数：锚点密度、负向词、通用句、卡数。

    这些数进 `done` 事件的 plan，既能给界面显示，也能被 `_tools/` 的脚本抓出来
    做跨次对比（"同一份出生信息两次解读是否矛盾"就是靠它）。
    """
    charts = charts or {}
    findings = check_cards(doc, charts)
    anchors = sum(len(card.anchors) for card in doc.cards)
    harsh = sum(text.count(word) for word in HARSH_WORDS)
    generic = sum(len(pattern.findall(text)) for pattern in GENERIC_PATTERNS)
    return {
        "cards": len(doc.cards),
        "anchors": anchors,
        "anchors_per_card": round(anchors / len(doc.cards), 2) if doc.cards else 0.0,
        "harsh_hits": harsh,
        "generic_hits": generic,
        "boundary_items": len(doc.boundary),
        "findings": len(findings),
    }
