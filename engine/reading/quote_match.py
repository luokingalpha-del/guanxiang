"""原文到底有没有被逐字引到：归一化 + 最长连续对齐 + 聚合口径。

## 为什么单独一个模块

同一条判据（`quote:not_verbatim`）有两个消费者，而它们看的不是同一份文本：

1. **卡片路径**（`engine/orchestrator/cards.py::_quote_problems`）：chart / gua 走
   `stream_cards`，逐张卡查"这张卡有没有抄原话"；
2. **三段式路径**（`engine/orchestrator/segment_check.py`）：星座 / 塔罗走
   `stream_answer`，逐段查"结论 / 依据里有没有抄原话"。

判据本身是 P5-37 的 commit `88c231f` 加的，但它只长在卡片路径上——`answer.py` 里
只有一处 `check_card(...)`。于是 P5-37 把塔罗韦特原文、星座 36 条读法送进材料之后，
**没有任何机械判据能看它们有没有被用上**（P5-38）。要让两个入口都判得动，比对逻辑
必须先有一个中立的落点，否则只能抄一份。

## 不许复制第二份实现（这条是付过钱换来的）

P5-37 为"两份裁剪逻辑"返工过一次：`6a1166a` 把塔罗原文块的展示裁剪写在
`oneshot._tarot_reference_view()` 里，`490c9e1` 又要给报告页同一块裁剪，两处各自
演化；最后只能提到 `engine/tarot/reference.py::display_block()`，两边都改成调它，
再加"两页逐字段相等"的断言钉住。**同一件判断写两遍，代价不是多打二十行，而是
两边迟早各改一处，而且改错的那一处看起来完全正常。**

所以这里的边界划得很死：

- 本模块只放**比对**：归一化、最长连续对齐、阈值、以及聚合（哪些段参与判定、
  一段都没引到算不算没引、最接近的是哪一段）。
- **不放**"哪个体系的原文从哪来"——那是 `cards._quote_sources()` / `_tarot_quotes()`
  的事，它们还得知道"哪些数据真的发给了写手"（没发出去的原文不许判，见那两处注释）。

## 不做的事（写清楚，免得下次有人顺手"优化"）

不转繁简、不剔异体字、不忽略助词、不做同义改写匹配、不按"分散凑够若干字"累计。
这五样一旦上桌，"改写了原文"和"抄了原文"就再也分不开，判据也就只剩自我安慰。
"""

from __future__ import annotations

import math
import re
import unicodedata

# 判"逐字引了"的比例：一段原文里**连续**对得上六成以上，才算引过。
#
# 为什么不要求 100%：契约是"要引就整句照抄"（`prompts/theme_cards.md:191-193`、
# `prompts/gua_cards.md:58`），不是"每一段原文都必须出现"。卦辞可长达 20 字以上，
# 模型常常只引其中一句再翻成生活语言（`gua_cards.md:59` 的例子就只引一句爻辞）。
# 按 100% 判，一句合法的引用会被判成"没引"——那是判格式，不是判引用。
#
# 为什么不更低：这条判据要防的正是"只重合几个字也算引了"的自欺。0.6 意味着
# 13 字的否卦卦辞要连续对上 8 个字（「不利君子贞大往小来」够，「不利」两个字不够）。
# 两批真样本的对齐度是 **0**，离 0.6 有极大余量——阈值在两边都不吃紧，取
# "半个以上、且连成一段"就够了。
QUOTE_RATIO = 0.6

# 短于这个字数的原文不参与"没引"的判定。`engine/gua/data/yijing.json` 的真实分布
# （去掉标点后）：卦辞 64 条，最短 2 字（大壮「利贞」、大有「元亨」）、中位数 8.5；
# 爻辞 386 条，最短 4 字。2–5 字的原文（16 条卦辞、25 条爻辞）任何一段中文都可能
# 顺带出现，按比例判等于把"凑巧"算成"引用"。取 6 之后，48/64 条卦辞与 361/386 条
# 爻辞落在判定范围内；再往上就会把「坤」这种 7 字卦辞（「元亨。利牝马之贞。」）
# 整卦放过——判据在真数据上一半不生效，比漏报还糟。短段仍可凭"整段原样出现"
# 证明引过（见 `_quote_hit`），只是不能反过来当"没引"的证据。宁可不判，也不逐条误报。
QUOTE_MIN_CHARS = 6

# reason 里原文展示几个字：够核对是哪一段，又不把整段古文糊到界面上。
QUOTE_HEAD_CHARS = 12

# 爻辞前缀（`六五：黄裳，元吉。` 的 `六五：`）。它标的是"第几爻"，不是原文本身：
# 写手写「黄裳，元吉」而不写「六五」，仍然是逐字引用。比对前两边都剥掉。
YAO_LABEL_RE = re.compile(
    r"^\s*(初[六九]|[六九][二三四五]|上[六九]|用[六九])\s*[：:，,、]?\s*")


def _compact(text: str) -> str:
    """比对用的归一化：只留文字与数字，去掉空白与全部标点（含全角）。

    为什么去掉标点而不只是空白：**断句是排版，不是内容**。同一句卦辞，
    维基文库作「元亨。利牝马之贞。」，模型可能写「元亨，利牝马之贞」；
    把标点算进比对，判的是谁记得逗号，不是谁抄了原话。去掉之后仍然要求
    **逐字相连**：中间插一句自己的翻译，「否之匪人」与「不利君子贞」之间
    就隔着字，`_longest_common_run` 立刻看得见。

    不做的事（写清楚，免得下次有人顺手放宽）：不转繁简、不剔异体字、不忽略
    助词。那三样一旦上桌，"改写了原文"和"抄了原文"就再也分不开。
    """
    return "".join(ch for ch in str(text or "") if unicodedata.category(ch)[0] not in "PZC")


def _longest_common_run(left: str, right: str) -> int:
    """两段归一化文本里**连续**公共部分的最长长度。

    自己用 `str.find` 扫，不用 `difflib.SequenceMatcher`：后者的 `autojunk` 会把
    长文本里出现频次超过 1% 的字符当杂讯丢掉，而「之」「不」「君」「子」正是古文里
    最常见的字——丢掉一个，一段真引文就被切成两半，判成"没引用"。关掉 `autojunk`
    才对，可那样它和下面这十行就是同一件事，没必要为少写十行把口径交给别人的
    启发式（另外 `tests/test_requirements.py:33-42` 的标准库白名单里也没有 difflib）。

    规模：一边是"一段原文"（`yijing.json` 实测最长 29 字，塔罗英文引文最长一百多
    字符），另一边是一张卡或一段解读（一二百字到上千字）。扫短边足够快。
    """
    if not left or not right:
        return 0
    if len(left) > len(right):
        left, right = right, left        # 扫短的那一边，代价按短边算
    if left in right:
        return len(left)
    span, best = len(left), 0
    for start in range(span):
        if span - start <= best:         # 剩下这截再长也超不过 best，停
            break
        pos = right.find(left[start])
        while pos != -1:
            run = 1
            while (start + run < span and pos + run < len(right)
                   and left[start + run] == right[pos + run]):
                run += 1
            if run > best:
                best = run
                if best == span:
                    return best
            pos = right.find(left[start], pos + 1)
    return best


def _quote_hit(source: str, body: str) -> tuple[bool, int]:
    """这段原文有没有以逐字形式出现在正文里。返回 (算不算引过, 最长连续对齐字数)。

    `body` 是"读者实际读到的那一段文字"：卡片路径给一整张卡（含 `raw`，见
    `cards._card_text`），三段式路径给一段（结论段或依据段，不含建议段）。
    """
    want, got = _compact(source), _compact(body)
    if not want or not got:
        return False, 0
    run = _longest_common_run(want, got)
    if len(want) < QUOTE_MIN_CHARS:
        return run == len(want), run
    return run >= math.ceil(len(want) * QUOTE_RATIO), run


def quote_audit(segments, body: str) -> dict:
    """一组原文 vs 一段正文：判"有没有真的逐字引到"，并交出最接近的那一段。

    返回 `{"judged", "quoted", "labels", "best_label", "best_quote", "best_run",
    "head"}`：

    - `judged=False`：**所有**原文都短于 `QUOTE_MIN_CHARS`，这条判据判不了，
      调用方必须闭嘴。"宁可不判，也不逐条误报"是这条判据的底线。
    - `quoted=True`：至少一段原文被逐字引到（短段被整段引到也算），此时不报。
    - 只有 `judged=True and quoted=False` 才报一条，报 `best_*` 那一段——**一个体系
      只报一条**：引了卦辞没引爻辞不算问题（契约是"要引就整句照抄"，不是"每段都要
      出现"），而"六条判据各报一条"只会把 metrics 变成噪音。

    聚合口径**只写在这里**，两个消费者都调它：原先这套循环长在
    `cards._quote_problems` 里，若三段式那边各写一遍，"短段能不能证明引过"、
    "`best` 从哪一段起算"这类细节会立刻分叉——而分叉之后两边都"看起来对"。
    """
    rows = [(str(label), str(quote), len(_compact(quote))) for label, quote in segments or ()]
    labels = [label for label, _quote, size in rows if size >= QUOTE_MIN_CHARS]
    if not labels:
        return {"judged": False, "quoted": False, "labels": [],
                "best_label": "", "best_quote": "", "best_run": 0, "head": ""}
    # 短段也能证明"引过"（整段原样出现），但不能当"没引"的证据——
    # 所以循环扫全部段，只有够长的段参与 best_run 的比较。
    first = next(row for row in rows if row[2] >= QUOTE_MIN_CHARS)
    best_label, best_quote, best_run = first[0], first[1], 0
    for label, quote, size in rows:
        ok, run = _quote_hit(quote, body)
        if ok:
            return {"judged": True, "quoted": True, "labels": labels,
                    "best_label": label, "best_quote": quote, "best_run": run,
                    "head": _compact(quote)[:QUOTE_HEAD_CHARS]}
        if size >= QUOTE_MIN_CHARS and run > best_run:
            best_label, best_quote, best_run = label, quote, run
    return {"judged": True, "quoted": False, "labels": labels,
            "best_label": best_label, "best_quote": best_quote, "best_run": best_run,
            "head": _compact(best_quote)[:QUOTE_HEAD_CHARS]}
