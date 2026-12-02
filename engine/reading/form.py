# -*- coding: utf-8 -*-
"""报告正文的**形态**检查：分节、分点、术语加粗、长度。

## 为什么要有这一层（与已有的三层闸门分工）

| 层 | 管什么 | 在哪 |
|---|---|---|
| 锚点 | 每个论断值对不对 | `verify.check_anchors` |
| 实体 | 有没有提到盘外干支/星曜 | `verify.check_entities` |
| 语气 | 有没有灾祸化/宿命化/巴纳姆 | `barnum.scan_barnum` + `tone_shared.md` |
| **形态** | 读者能不能扫读：有没有分节、分点、术语解释，一段是不是塞了五件事 | 本文件 |

前三层管"说的对不对"，这一层管"读不读得下去"。它们必须分开：
把形态判据混进锚点校验，会让"锚点全对但写成一大坨"的报告判合格，
也会让"结构漂亮但值错"的报告因为格式分扣不掉而蒙混过关。

## 口径（每条都能在文本上机械判定，不靠感觉）

1. **分节**：至少 4 个 `## ` 节，且次序就是模板给的次序（本文件只数节，不判内容）。
2. **分点**：除总览/口径/不可用结论这类"清单节"外，每个判定节至少 2 个分点（`- ` 或 `1. `）。
3. **一点一件事**：单个分点 ≤ 90 字。超过就是把两三件事塞进一条，读者扫不到。
4. **术语加粗要解释**：`**术语**` 之后 30 字内必须出现解释标记（即/就是/指的是/意思是/：）。
   只加粗不解释，等于把术语原样丢给读者——这正是「白话没到读者眼前」的形态版。
5. **加粗有上限**：全文加粗 ≤ 8 处。满屏加粗等于没加粗。
6. **emoji 只上标题**：小节标题行允许一个 emoji（帮助扫读），**正文行一律不许**。
   正文里夹 emoji 会让报告像营销物料，而这份东西是要被截图转发的。

## 现在的接线状态（诚实写下来）

本文件目前只被 `tests/test_report_form.py` 使用：**没有**接进段级重写回路。
原因是重写回路按"段"触发（`segment_check.check_segment` 的 `verdict`/`reason`/`advice`），
而形态是**整篇**属性；要接进去得先扩一个整篇级事件，并且前端要知道怎么显示它。
在那之前，它的用途是：① 把口径写成可执行的判据（口径不落成代码就会漂）；
② 给下一批的重写回路当现成组件；③ 让"形态合格"的金样板有东西可校。
"""

from __future__ import annotations

import re

SECTION_RE = re.compile(r"^##\s+(.+?)\s*$", re.M)
BULLET_RE = re.compile(r"^\s*(?:[-*]\s+|\d+[.、]\s+)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
EXPLAIN_RE = re.compile(r"(即|就是|指的是|意思是|：|——)")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")

# 这些节是清单/口径节，允许只写一行或不分点
LISTISH = ("总览", "口径", "不可用", "待补充", "依据", "建议", "盘面", "牌阵", "表")

# 事件契约里的段名（engine/orchestrator/events.py 的 SEG_FORM 同值）。
# 这里重报一份字面量而不是 import events：form 属于 reading 层，
# 让 reading 反向依赖 orchestrator 会在别的入口（报告页、知识台账）带进整条事件栈。
SEGMENT_NAME = "form"

MAX_BULLET_CHARS = 90
MAX_BOLD = 8
BOLD_EXPLAIN_WINDOW = 30
MIN_SECTIONS = 4
MIN_BULLETS = 2
MAX_BULLETS_PER_SECTION = 8


def _sections(text: str) -> list[tuple[str, list[str]]]:
    """切成 [(标题, 该节正文行)]。第一个 `## ` 之前的内容不进任何节。"""
    out: list[tuple[str, list[str]]] = []
    matches = list(SECTION_RE.finditer(text))
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        out.append((match.group(1), text[start:end].splitlines()))
    return out


def lint_body(text: str) -> list[dict]:
    """返回形态问题（空列表＝形态合格）。每条都有 `code` 与 `detail`，severity 一律 advisory。"""
    problems: list[dict] = []

    def add(code: str, detail: str) -> None:
        problems.append({"code": code, "detail": detail, "severity": "advisory",
                         "kind": "form"})

    body = text or ""
    sections = _sections(body)
    if len(sections) < MIN_SECTIONS:
        add("too_few_sections",
            f"只有 {len(sections)} 个 `## ` 节，至少要 {MIN_SECTIONS} 个："
            "没有分节的报告是一坨字，读者扫不到重点，也没法只读他关心的那一节")

    for title, lines in sections:
        bullets = [line for line in lines if BULLET_RE.match(line)]
        prose = [line for line in lines if line.strip() and not BULLET_RE.match(line)
                 and not line.lstrip().startswith(("|", "```", ">"))]
        if not any(word in title for word in LISTISH):
            if len(bullets) < MIN_BULLETS and len(prose) <= 2:
                add("section_without_bullets",
                    f"「{title}」既没有分点、正文也只有 {len(prose)} 行："
                    "判定节要么分点，要么就是还没写")
            if len(bullets) > MAX_BULLETS_PER_SECTION:
                add("too_many_bullets",
                    f"「{title}」有 {len(bullets)} 个分点：超过 {MAX_BULLETS_PER_SECTION} 条，"
                    "读者只会挑前一两条看，后面的等于没写")

        for line in bullets:
            stripped = BULLET_RE.sub("", line).strip()
            if len(stripped) > MAX_BULLET_CHARS:
                add("bullet_too_long",
                    f"「{stripped[:16]}…」有 {len(stripped)} 字，超过 {MAX_BULLET_CHARS} 字："
                    "一条分点只放一件事；塞成一段就等于没分点")

    bolded = BOLD_RE.findall(body)
    if len(bolded) > MAX_BOLD:
        add("too_many_bold",
            f"全文加粗 {len(bolded)} 处，超过 {MAX_BOLD} 处：满屏加粗等于没加粗")
    for match in BOLD_RE.finditer(body):
        # 只看**同一行**的后文：跨行取窗口会让下一行的「就是」替上一行打掩护，
        # 于是加粗不解释这类问题恰好被后面一条正确的分点盖住（这是第一版真踩到的坑）。
        tail = body[match.end():match.end() + BOLD_EXPLAIN_WINDOW]
        tail = tail.split("\n", 1)[0]
        if not EXPLAIN_RE.search(tail):
            add("bold_without_explanation",
                f"**{match.group(1)}** 之后 {BOLD_EXPLAIN_WINDOW} 字内没有解释（即/就是/指的是/"
                "意思是/：）：术语加粗却不解释，等于把术语原样丢给读者")

    # emoji 只许在标题行：标题行本来就是扫读锚点，正文里夹 emoji 是噪声
    for index, line in enumerate(body.splitlines(), start=1):
        if EMOJI_RE.search(line) and not line.lstrip().startswith("#"):
            add("emoji_in_body",
                f"第 {index} 行正文里有 emoji：「{line.strip()[:20]}」："
                "emoji 只用在标题上帮扫读，正文里会显得像营销文案")

    problems.extend(_contrast_problems(body))
    problems.extend(_meta_problems(body))

    return problems


# ── 并列对照 ────────────────────────────────────────────────────────────────
# 定死的写法：`对照：<甲名>：<甲的表现>／<乙名>：<乙的表现>`（一行，可挂在分点下）。
# 为什么必须定死：不固定就没法判——"丙子较旺，丁丑较静"、"前者…后者…"、
# 甚至两句分开写的都算并列，判据只能靠猜。定死之后正则就是判据，写的人也知道该长什么样。
CONTRAST_RE = re.compile(
    r"^\s*(?:[-*]\s+|\d+[.、]\s+)?对照[：:]\s*"
    r"[^：:／]{1,12}[：:]\s*\S.*?[／]\s*[^：:／]{1,12}[：:]\s*\S")


def _contrast_problems(body: str) -> list[dict]:
    """提到「对照」的每一行，都必须长成固定写法。

    为什么判"提到就管"而不是"看着像并列就管"：后者要猜。前者可判可教——
    模型只要不写这两个字，就不会被这条规则盯上；写了，就必须写成固定形状。
    """
    out: list[dict] = []
    for line in body.splitlines():
        # 只管**当成标签用**的那种「对照：」（行首或有冒号紧跟）。像「与上一步对照来看」
        # 这种顺带提到的说法不该被判——判据只覆盖声明出来的对照，不去猜哪句在对比。
        # 代价说清：写「与前者相比…」能绕过这条规则。那是语义判断，
        # 硬做成关键词匹配只会误伤（见模块说明）。
        if not re.search(r"对照[：:]", line):
            continue
        if CONTRAST_RE.match(line):
            continue
        out.append({
            "code": "contrast_without_form",
            "detail": (f"「{line.strip()[:20]}…」提到对照但没写成固定形状："
                       "应写成「对照：甲名：甲的表现／乙名：乙的表现」——"
                       "两边各说一次，不许用「前者/后者」含混带过"),
            "severity": "advisory",
            "kind": "form",
        })
    return out


def findings(text: str) -> list[dict]:
    """事件层的形状：与段级 findings 一样带 `kind`/`reason`/`severity`。

    `kind` 取 `form:<code>`，与既有的 `quality:*` 同一套命名——
    `answer.ADVISORY_KINDS` 靠这个前缀决定"只标黄、不重写"。
    """
    out: list[dict] = []
    for problem in lint_body(text):
        out.append({
            "kind": f"form:{problem['code']}",
            "code": problem["code"],
            "reason": problem["detail"],
            "detail": problem["detail"],
            "severity": "advisory",
        })
    return out


# ── 元话语 ──────────────────────────────────────────────────────────────────
# 元话语是"交代我要说什么"，不是"说什么"：这一节回答 / 接下来 / 总的来说 / 需要注意的是。
# 为什么限量而不禁绝：开头一句"这份报告怎么读"是有用的（用户给的参考图也有），
# 但它**全篇只能有一次**。十节十句导语，读者读到的是目录不是判断。
META_OPENER_RE = re.compile(
    r"(这一节|本节|下一节|接下来|首先|其次|最后|总的来说|总之|综上所述|"
    r"需要注意的是|值得一提的是|换句话说|简单来说|可以说|从这个角度看)")

MAX_META_OPENERS = 2


def _meta_problems(body: str) -> list[dict]:
    hits = META_OPENER_RE.findall(body)
    if len(hits) <= MAX_META_OPENERS:
        return []
    return [{
        "code": "too_many_meta_openers",
        "detail": (f"全文有 {len(hits)} 处导语（{'、'.join(hits[:5])}…），"
                   f"上限 {MAX_META_OPENERS} 处：开头交代一次读法就够了，"
                   "之后每节第一句应当是判断"),
        "severity": "advisory",
        "kind": "form",
    }]
