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

## 两条判据，不是一条（P5-44）

`quote_audit` 判"有没有引"，`quote_truncation` 判"引全没引全"。它们必须分开出现，
因为结论不同、修法不同，而且**判据互相排斥**：前者报的是"一句没抄"，后者报的是
"抄了半句"；同一段正文不可能既是这个又是那个（见 `quote_truncation` 的第一道闸门）。
合并成一条只会让 report 里出现"既没引又没引全"这种自相矛盾的话，也会把
"整段重写"这种代价付两次。

## 短原文那一档（P5-45）

`quote_truncation` 原先复用了 `QUOTE_MIN_CHARS=6` 当尾巴门槛，而这个门槛在算术上
只对 **15 字以上**的原文可达（`0.4×len >= 6` 的最小整数解）——短于 15 字的原文
**一条都判不到**，而 `yijing.json` 里 67% 的原文（卦辞 42/64、爻辞 258/386）落在
那一档。P5-45 因此给短档单独定了一条规则，判据本体仍是同一个函数、同一份归一化，
只是门槛**分长度**：尾巴下限 6 → 2，并补上一条"断点必须落在字中间"的判据。
为什么不是把引用率阈值往下调——实测两类断点在引用率上完全重叠（见
`quote_truncation` 的"短档"一节），引用率做不了分离器。理由与代价都写在那个函数里。

## 第三条：槽有没有交代（P5-46）

`quote_slot` 判的不是"引得好不好"，而是**「依据」这一格填了没有**：契约要求它必填
二选一（抄一句原文 / 写一句弃权语＋理由），`quote_slot` 只说填的是哪一个。
它和上面两条不同族：那两条量"抄得像不像"，这条量"写手躲没躲"。
所以它的出口也不同——`style`（只进 metrics），不进 `quality`（「待核」）；
三条都**不触发重写**：P5-38 的血账是引用类度量一旦触发重写，重写会把英文原句
塞进中文正文。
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

# ── 短原文那一档（P5-45）─────────────────────────────────────────────────────
#
# 这个数是**旧口径自己算出来的**，不是挑的：引文要过 `QUOTE_RATIO`(0.6)、尾巴要够
# `QUOTE_MIN_CHARS`(6)，两条同时成立意味着尾巴最多只剩 `len - ceil(0.6×len)` 个字。
# len=14 → 最多剩 5 个字（够不到 6），len=15 → 最多剩 6 个字（刚好够）。
# 所以 **15 是旧口径唯一可能生效的最小原文长度**，短于它的原文一条都判不了。
# `yijing.json` 实测（`_tools/_scratch/p545_cuts.py`，爻名先剥掉）：
# 卦辞 64 + 爻辞 386 = 450 条里，`len < 6` 的 103 条（任何一句中文都可能顺带出现，
# 按比例判等于把"凑巧"算成引用，见 `QUOTE_MIN_CHARS` 的注释），`6 <= len < 15` 的
# **294 条**（旧口径整档失明），`len >= 15` 的 53 条。
QUOTE_SHORT_CHARS = 15

# 短档的尾巴下限：2 个字。
#
# 为什么不沿用 6：短档里尾巴**最多**只有 `len - ceil(0.6×len)` 个字（13 字的否卦卦辞
# 剩 5 个、7 字的坤卦辞剩 2 个），要求 6 等于把整档关掉——那正是 P5-44 自己报的漏报。
# 为什么不是 1：只差一个字与"句尾收笔 / 断句差异的残留"在字面上分不开（「元亨利贞」
# 引成「元亨利」），这条边界旧口径的 docstring 里已经写过（"少引三五个字可能是收笔"）。
QUOTE_SHORT_TAIL = 2

# 句读（半角与全角都算）。**只服务短档的断点分类**，不比内容——`_compact` 照样把
# 它们全丢掉，所以它影响不了"引到哪儿"，只用来判"断点是不是一个句子边界"。
CLAUSE_MARKS = "，,。．.；;！!？?、：:"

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


# ── 掐半句：引了原文开头，却在原文中途停下 ────────────────────────────────────
#
# 这半段是 P5-44 加的，起因是一条真样本（P5-39 采样，8016 端口那批）：
#
#   账里原文：The surety of possessions, cleaving to that which one has, gift, legacy, inheritance.
#   正文写的：原文说的是 the surety of possessions, cleaving to that which one has
#
# 前半句逐字对，后半句整段没了。`_quote_hit` 在这一对上返回 True（连续对上 46/68 字，
# 0.68 ≥ `QUOTE_RATIO`），所以 `quote:not_verbatim` **安静通过**——它判的是"有没有
# 引"，而这一段确实引了。读者读到的却是一句没了谓语的残句。


def _fold(text: str) -> str:
    """比对前的大小写归一：**只折 ASCII 字母**，其余原样、长度不变。

    为什么 `_compact` 不顺手做这件事：`_compact` 是既有判据（`quote:not_verbatim`）
    的口径，动它等于悄悄放宽"有没有引"那条判据——有人就靠大小写不同在复述。
    这一层只服务"全不全"：英文原文 `The surety…` 被正文写成 `the surety…` 时，
    前缀会断在第一个字符上，整条判据当场失效——而真样本（P5-39 `r3_tarot_t1`）
    正是这么写的（`_quote_hit` 侥幸过线，靠的是从第二个字符起算的连续对齐）。

    大小写在这里与标点同级：**排版，不是内容**。折完仍然要求逐字相连。
    长度必须不变，否则 `quoted_chars` 对不回原文下标——所以只折 ASCII
    （`ß`/`İ` 这类会变长的字符一律不碰；它们也不出现在这两部底本里）。
    """
    return "".join(ch.lower() if ch.isascii() else ch for ch in str(text or ""))


def _prefix_match(want: str, got: str) -> int:
    """原文的**开头**有多少字被逐字引进了正文（归一化文本上的字数；0 = 没引到开头）。

    只量开头那一段，不量"最长公共段"：最长公共段能落在原文任何位置，而这里的判据
    要的是"从第一个字开始引、引到半路停下"。开头没引到（写手引的是后一句）时这条
    判据没有定义——那是**选引**，见 `quote_truncation` 的边界说明。

    做法与 `_longest_common_run` 同构（自己用 `str.find` 扫，不用 `difflib`，理由见
    那个函数的 docstring），只是把"任意起点"收成"原文起点对齐"：对正文里每一个
    与原文首字相同的位置，往后数到第一个不同为止。
    """
    if not want or not got:
        return 0
    best = 0
    pos = got.find(want[0])
    while pos != -1:
        run = 0
        while (run < len(want) and pos + run < len(got)
               and want[run] == got[pos + run]):
            run += 1
        if run > best:
            best = run
            if best == len(want):        # 整段引全了，再找也不会有更长
                return best
        pos = got.find(want[0], pos + 1)
    return best


def _raw_prefix_end(source: str, chars: int) -> int:
    """原文按归一化口径数满 `chars` 个字，落在原文的第几个下标上（含标点的原文坐标）。

    报告里的 `quoted` / `tail` 要给**读者看得懂的原文**（带标点），而判定发生在
    `_compact` 之后（`_fold` 只换大小写、不换长度，所以下标不用另算）；两者只差
    "被丢掉的那些字符"，所以按同一套 `_compact` 数回去，不另定一套"哪里算断句"的
    规则（那又会变成第二份口径）。
    """
    text = str(source or "")
    seen = 0
    for index, ch in enumerate(text):
        if seen >= chars:
            return index
        if _compact(ch):
            seen += 1
    return len(text)


def _stops_at_clause(source: str, end: int) -> bool:
    """原文在第 `end` 个下标处断开时，断点后面紧跟的是不是一个句读（=断在句子边界上）。

    `end` 由 `_raw_prefix_end` 给：它是"引到第 N 个归一化字"之后原文里的**下一个**
    字符下标。空白跳过（空白是排版，`_compact` 也不数它），第一个实字决定分类：

    - 是句读（`CLAUSE_MARKS`）→ 写手停在了一个句子/分句的边界上 = **节选整句**；
    - 是实字 → 断在句子中间 = **掐掉半句**，引文按原样在原文里查不到。

    为什么要跳过空白而不是直接看 `source[end]`：英文原文的句读后面还跟着空格
    （`one has, gift`），那条逗号仍然落在内容位置之后的第一个非空白字符上。
    """
    for ch in str(source or "")[max(end, 0):]:
        if ch.isspace():
            continue
        return ch in CLAUSE_MARKS
    return True            # 走到原文末尾：断点就是末尾，算边界（实际被尾巴门槛挡住）


def quote_truncation(source: str, card_text: str) -> dict | None:
    """这段原文被"掐半句"了吗：从原文开头逐字引起，却在原文中途停下且没有下文。

    判"全不全"，与 `quote_audit` 判"有没有"是两条判据。命中返回一个定位用的 dict，
    不命中返回 `None`（**只在真截断时返回东西**，调用方不需要再判一次）。

    返回 `{"source", "quoted", "tail", "quoted_chars", "tail_chars", "ratio"}`：

    - `source`：原文全段，原样（未归一化）；
    - `quoted`：卡里**实际引到的那一截**——取原文的前缀切片（标点照原文）。为什么
      不贴正文里那几个字：判定只保证归一化后逐字相等，正文的标点可能不同；把正文
      切片贴出来，读的人会以为原文就长那样；
    - `tail`：被砍掉的尾部，也取原文切片——够定位是哪半句没了；
    - `quoted_chars` / `tail_chars`：两截在 `_compact` 口径下的字数；
    - `ratio`：`quoted_chars / len(_compact(source))`，即引了多少（三位小数）。

    归一化沿用本模块的 `_compact`（不另起一套），只在它之上多折一层 ASCII 大小写
    （`_fold`，理由见那个函数）：真样本把 `The surety…` 写成了 `the surety…`。

    ### 判据边界（五道闸门，顺序就是语义顺序）

    1. **必须已经"引到了"**：`_quote_hit(source, card_text)` 为 False 时一律判不了。
       那是 `quote:not_verbatim` 的地盘（"一句没抄"），不是这条判据的事。这条闸门
       让两条判据**互斥**：同一段正文不会既报"没引"又报"没引全"。
    2. **引的必须是原文开头**：只量前缀（`_prefix_match`），不量任意位置的片段。
       开头没引到时不算（理由见"误判"第一条）。
    3. **被砍掉的尾巴够长**：**分长度**，因为在旧口径里 `QUOTE_MIN_CHARS` 这个数
       只对长原文可行（见下"短档"一节）。
       - 长档（原文 ≥ `QUOTE_SHORT_CHARS`=15 字）：尾巴 ≥ `QUOTE_MIN_CHARS`=6 个字。
         少引三五个字，可能是句尾收笔、也可能是标点差异的残留，字面上分不开。
       - 短档（原文 < 15 字）：尾巴 ≥ `QUOTE_SHORT_TAIL`=2 个字。**不加这一档，
         短原文一条都判不了**——这是 P5-44 自己报的漏报，不是新边界。
       引全了（`tail == ""`）自然走这一条返回 `None`。
    4. **断点之后不许再接着引原文的尾巴**：被砍掉那截里若有足够多的**连续**字出现
       在正文里，说明写手是**挑着引**（引前半句、写自己的话、再引后半句），不是掐断。
       门槛取 `min(QUOTE_MIN_CHARS, len(tail))`：长档下尾巴本来 ≥ 6，退化成原来的 6；
       短档下尾巴只有 2–5 个，就要求**整条尾巴**都出现在正文里才算选引——短尾巴的
       偶然重合（两个常用字）在中文里到处都是，"命中两个字"不是"后面还接着引"的证据。
    5. **（只对短档）断点必须落在字中间**：断点紧跟句读（`CLAUSE_MARKS`）= 写手停在
       一个句子边界上 = **节选整句**，不报；断点后面紧跟实字 = **掐掉半句**，报。
       判据依据与实测见下"短档"一节；长档**不设这道闸门**（那一刀可能正好切在逗号上，
       真样本就是这么切的，见"选引 vs 掐断"）。

    ### 选引 vs 掐断，怎么分（本判据最脆弱的一步）

    两个字面形状完全一样：**正文里只有原文的前半段**。区别在正文后面还有没有原文。
    所以判的不是"断点在哪"，而是"断点之后原文还出现过没有"：

    - **掐断**：`[原文开头 A][写手自己的话，再也不提原文]`。被砍掉的那截 `tail`
      和正文的最长连续公共段短于门槛 → 报。
    - **选引**：`[原文开头 A][写手自己的话][原文的后半段 B]`。`B` 是 `tail` 的一段，
      连续长度 ≥ 门槛 → 不报。中间用「……」明示省略也算选引：写手把"我省了"写在了
      纸上，读者看得见，那不是"掐"。

    反过来说：**长档不允许**用"断点落在原文某个逗号上"来判选引。真样本那一刀正好切在
    `one has` 后面的逗号上，它仍然是掐断——"挑了一句"和"该说的没说"在标点上看不出
    差别，只有"后面还接不接"看得看出差别。

    ### 短档为什么用"断点位置"而当不了"只看引用率"（P5-45，数据在这里）

    短档里闸门 4 结构上失效：尾巴最多 5 个字，达不到"连续 6 字"的门槛，于是
    "后面还接不接"这条证据在短原文上根本取不到。剩下的候选判据只有引用率，
    但它**分不开两类断点**。`_tools/_scratch/p545_cuts.py` 把 `yijing.json` 450 条
    真原文（卦辞 64 + 爻辞 386，爻名先剥掉）的每一个"引到这里就停"的断点都枚举一遍，
    按断点是否紧跟句读分成两类（都只数过闸门 1、尾巴下限之后的位置）：

       句中切断（残句，读者在原文里查不到）548 个：引用率 最小 0.600 / 中位 0.700 / 最大 0.857
       句读处停下（节选整句，查得到）      214 个：引用率 最小 0.600 / 中位 0.692 / 最大 0.857

    两个分布几乎完全重合。于是"只看引用率 >= T"的任何取值都只是把误报换成熟视无睹：

       T=0.70 → 该报的句中断点 297 个，被连坐的句读断点 104 个（每 3 条命中 1 条误报）
       T=0.80 → 88 / 31      T=0.85 → 14 / 2      T=0.90 → 0 / 0（整档失明）

    所以短档改用断点位置：它和数据是同一件事的两面——**引文按原样在原文里能不能查到**。
    句中切断的那一截（「元亨。利牝马」）在任何本子里都查不到，这正是这条 finding 进
    `quality`（"读者无法核实"）桶的理由；句读处停下的那一截（「否之匪人，不利君子贞」）
    在原文里逐字查得到，只是少了一句，契约（`prompts/theme_cards.md:192`）禁的是
    "节选**半句**"，所以不报。

    ### 什么情况下会误判（这是给人看的，不是免责声明）

    - **引了中间一句、后面没有别的引文** → 不报。这是**故意的漏报**：`_prefix_match`
      量的是原文开头，写手若只引第二句（`卦辞「不利君子贞，大往小来」` 这种合法写法），
      前缀很短甚至为 0，这条判据根本不开工。拿"没从头引"当截断，等于禁止引整句里
      的任意一句，而契约（`prompts/gua_cards.md:59`）明确允许那样引。
    - **短档：在句读处停下** → 不报。这是短档**主要的漏报面**，量得到：450 条原文里
      过闸门 1、尾巴 ≥ 2 的句读断点共 214 个（短档 194 / 长档 20），占短档可判形状的
      29%（194/(477+194)）。例：否卦卦辞 13 字，引「否之匪人不利君子贞」（9 字，够
      `QUOTE_RATIO`）丢掉「大往小来」——断点落在「，」上，与"只引其中一句"同形，不报。
      同一条原文若断在「君子|贞」之间（句中），就报。**这是刻意的取舍**：短档判据的
      误报会直接点亮「· 待核」，代价由合格的输出承担，比漏报贵。
    - **短档：`否之匪人` 这种"只引半句里的前半"** → 不报，而且**根本不是截断**：
      13 字里引 4 字，连 `QUOTE_RATIO`(0.6) 都过不去，闸门 1 就把它归到
      `quote:not_verbatim`（"一句原话都没照抄"）那一格。截断的前提是"引过了"，
      没引够就不是"掐掉尾巴"，是没引。
    - **换词复述尾巴** → 会报。判据只认逐字、不做词形还原（`has` 与 `hath`、
      `possessions` 与 `possession` 都是两个词），认不出"改了词但意思在"，所以在
      "掐断 + 顺手把剩下半句改写成自己的话"这种最常见的写法上它会报。这是判据的
      立场（要引就整句照抄），不是 bug——但报的时候要交出 `tail`，说清砍掉的是哪
      半句，否则写手会以为自己的改写被无视了。
    - **空格** → 不在误判之列：`_compact` 去空白。**大小写**也被 `_fold` 折掉了
      （那是排版）；但 `_quote_hit` 那道闸门仍按原口径（折大小写之前）判，
      所以"只差大小写"的引文照样过闸门。短档的断点分类也跳过空白（见 `_stops_at_clause`）。
    - **正文把原文引了两遍**（一次全、一次半）→ 不报：全的那次让 `tail` 落空。
    - **同一个体系里另一段原文偶然撞上尾巴** → 长档不报（`tail` 长得像别人的句子时，
      连续 6 字命中就足以骗过闸门 4）；短档不适用——那里要求**整条尾巴**命中，
      撞上的门槛更高，但两个字的重合仍然容易撞上，所以短档另有一条漏报。
    - **原文在正文里被"倒装"引用**（先引后半句、再引前半句）→ 报了也白报：闸门 4
      只看"后面接没接"，不看先后。实测没遇到，但它属于已知的粗糙处。
    - **短档的"句读"是半角/全角混着认的**（`CLAUSE_MARKS` 两套都收）。中文底本里
      不会混，但英文原文若写成 `has - gift`（连字符断句）会被判成句中切断——判据
      只认标点，不认"这一类分隔符"，短档里英文原文几乎不存在（韦特引文都 > 60 字符），
      影响面记在这里。

    为什么**不能**并进 `quote:not_verbatim`：那一条答的是"材料给了、原话一句没抄"
    （`quoted=False`），本条答的是"抄了，但只抄了前半句"（`quoted=True` 且引文过线）。
    二者的判定前提互斥，修法也不同：前者要求写手去抄，后者要求写手把同一句抄完；
    若并成一条 kind，report 里那句"一句原话都没照抄"会在明明引了半句的卡上出现——
    那是假话，而假话比漏报更贵。粒度也不同：前者按体系聚合、一段正文报一条，
    后者按**每段原文**定位（要交出 `quoted` / `tail` 才修得动）。
    """
    want, got = _fold(_compact(source)), _fold(_compact(card_text))
    if not want or not got:
        return None

    # 闸门 2/3：引的是不是原文开头，引到哪儿停下。引全了（tail 为空）在这里就返回。
    # 尾巴下限**分长度**：旧口径那个 6 在算术上只对 15 字以上的原文可达
    # （`len - ceil(0.6×len) >= 6` 的最小解是 15），短档用 2。见 `QUOTE_SHORT_TAIL`。
    covered = _prefix_match(want, got)
    tail = want[covered:]
    short = len(want) < QUOTE_SHORT_CHARS
    if len(tail) < (QUOTE_SHORT_TAIL if short else QUOTE_MIN_CHARS):
        return None

    # 闸门 1：得先算"引到了"。没引到就是 `quote:not_verbatim` 那一格，不是这一格。
    # （开头一个字都没引到时 `covered == 0`，`tail` 就是全文；若正文里有一段 ≥6 字的
    # 原文，它会被闸门 4 认成选引，否则在这里被这条闸门挡掉。）
    if not _quote_hit(source, card_text)[0]:
        return None

    # 闸门 4：断点之后还接着引了原文的尾巴 → 选引，不是掐断。
    # 门槛取 min(6, len(tail))：长档下尾巴本来 ≥ 6，与旧口径逐字相同；短档下尾巴只有
    # 2–5 个字，要求**整条尾巴**命中才算选引（两个常用字的偶然重合不算证据）。
    if _longest_common_run(tail, got) >= min(QUOTE_MIN_CHARS, len(tail)):
        return None

    text = str(source or "")
    end = _raw_prefix_end(text, covered)
    # 闸门 5（只对短档）：断点落在句读上 = 停在句子边界 = 节选整句，不报。
    # 长档不走这一条：真样本那一刀正好切在逗号上（见 docstring 的"选引 vs 掐断"）。
    if short and _stops_at_clause(text, end):
        return None
    return {"source": text,
            "quoted": text[:end],
            "tail": text[end:],
            "quoted_chars": covered,
            "tail_chars": len(tail),
            "ratio": round(covered / len(want), 3)}


def quote_truncations(segments, body: str) -> list[dict]:
    """一组原文 vs 一段正文：逐段报"引了前半句、掐了尾巴"，并交出定位用的两截。

    与 `quote_audit` 的聚合口径**故意不同**，理由在 `quote_truncation` 的最后一节：

    - `quote_audit` 按**体系**聚合（一个体系最多报一条）：它答的是"这个体系的原话
      有没有被交给读者"，引到一段就够了；
    - 本函数按**原文段**逐条报：它答的是"哪一句被掐了"，修法就是把那一句抄完，
      而"六条揉成一条"会让写手不知道该改哪句。`quote_truncation` 已经把 `quoted` /
      `tail` 切好，一条 finding 自带定位，所以逐段报不会变成噪音。

    返回 `[{label, source, quoted, tail, quoted_chars, tail_chars, ratio}]`，
    命中为零时返回空列表。两个消费者（卡片路径 / 三段式路径）都调它，
    这样"哪些段参与判定""一个体系报几条"这类细节只写在一处。
    """
    rows: list[dict] = []
    for label, quote in segments or ():
        hit = quote_truncation(str(quote), body)
        if hit is None:
            continue
        rows.append({"label": str(label), **hit})
    return rows


# ── 「依据」槽：必填二选一（`quote:slot_missing`，P5-46）─────────────────────
#
# ## 为什么要有这一条
#
# P5-45 之后判据侧已经到边界了：6 份真样本里 `quote:not_verbatim` 16 条，
# 另做一次**不靠判据**的独立复核（枚举原文所有窗口、只去空白、纯 `in`），
# 35 对（原文 × 正文）里 32 对零字重合——**真模型一句原文都不抄**。
# 两条引文判据（`not_verbatim` 判"一句没抄"、`truncated` 判"抄了半句"）都在、都 advisory，
# 再往上加第三条只会扩误报面。瓶颈不在判据，在**写手肯不肯抄**。
#
# 所以 P5-46 动的是契约：`依据：` 那一行从"贴锚点"改成**必填二选一**——
# ① 抄一句与本卡结论直接相关的原文（逐字、不掐半句）；或
# ② 写一句弃权语并**给出理由**。
# 本函数判的就是这一格：写手填了哪一个。它量的是**躲没躲**，不是"读者核不核得到"。
#
# ## 为什么"没引到"在这里不设 `judged` 闸门
#
# `quote_audit` 在原文全短于 `QUOTE_MIN_CHARS` 时返回 `judged=False`，调用方必须闭嘴
# （"宁可不判，也不逐条误报"，见那个常数的注释）。那是对的——它判的是**"引了没有"**，
# 而短原文"没引"在字面上分不清是引用还是凑巧。本函数判的是**"槽有没有交代"**：
# 短原文被整段抄进槽里时 `_quote_hit` 照样认（`run == len(want)`），所以
# "槽里既没有原文、也没有弃权语"在**任何原文长度下**都是一句真话，不需要长度门槛。
# 这也是本函数**不调 `quote_audit`** 的原因（它的早退会把短原文整档跳过），
# 而比对本身仍然共用 `_quote_hit`——与 `quote_truncations` 同一种分工：
# 聚合口径不同，归一化与阈值只有一份。
#
# ## 弃权语为什么必须带理由
#
# 只要说一句「本盘无合适可引原文」就能交差的话，这句话会立刻变成新的套话：
# 每张卡都写一遍，写手与读者都不再相信它——那是把"允许不引"重新变成"允许沉默"。
# 理由是把弃权从**口号**变成**陈述**的唯一成分（"原文只给了盘面值、没有原典条目"
# 是能复核的）。所以没给理由也报，只是 reason 里说明缺的是理由。
SLOT_ABSTAIN_RE = re.compile(
    r"(?:无|没有|没|找不到|未见|暂无|缺乏|缺)\S{0,6}?(?:原文|引文|原典)"
    r"|放弃引用|放弃引文|不做引用|不宜引|不引原文")

# "给了理由"的判法（两条任一即可，判定见 `quote_slot`）：
SLOT_REASON_RE = re.compile(r"(因为|由于|原因|理由是|理由如下|皆因|盖因|出于)")
# 没有连词时，弃权语**后面**至少还要有这么多字（归一化口径）。取 8：一个具体的
# "为什么没有"，八个字才说得成一句（「只有盘面值」「没有原典条目」正好 5–7 字，
# 撑不起一句陈述；「原文表里没有这一卦的落点」14 字，够了）。
SLOT_REASON_MIN_CHARS = 8

# 四种状态。前两种不报，后三种各报一条（`code` 就是机器可判的那个）。
SLOT_QUOTED = "quoted"                     # 槽里抄了原文
SLOT_ABSTAINED = "abstained"               # 槽里写了弃权语 + 理由
SLOT_ABSTAIN_NO_REASON = "abstain_no_reason"   # 弃权了，但没说为什么
SLOT_DODGED = "no_quote_no_abstain"        # 既没引、也没弃权（只贴了锚点）
SLOT_EMPTY = "empty"                       # 「依据：」行是空的


def quote_slot(slot: str, segments) -> dict:
    """「依据」槽填了哪一个：抄原文 / 弃权＋理由 / 弃权没理由 / 都没写 / 空。

    `slot` 是**读者看到的那一行依据**（卡片路径是「依据：」的内容本身，
    三段式路径是依据段全文）；`segments` 是本会话**真的发给写手**的那批原文
    （`[(段标签, 原文)]`，由 `cards._quote_sources` / `_tarot_quotes` 提供，
    本模块不负责"原文从哪来"，见模块说明）。

    返回 `{"state", "code", "label", "abstain", "has_reason", "head"}`：

    - `state`：`SLOT_QUOTED` / `SLOT_ABSTAINED` / `SLOT_ABSTAIN_NO_REASON` /
      `SLOT_DODGED` / `SLOT_EMPTY`；
    - `code`：直接当 finding 的 `code`（`quoted` / `abstained` 时为空串）；
    - `label`：命中的那一段原文的标签（只在 `quoted` 时有意义）；
    - `abstain`：认出来的那句弃权语（报告里贴原话，别让写手猜）；
    - `has_reason`：弃权语后面跟没跟理由；
    - `head`：原文开头几个字（`SLOT_DODGED` 时给报告用，与 `quote_audit` 同源）。

    ## 判据顺序（就是语义顺序）

    1. 槽是空的 → `SLOT_EMPTY`。空槽与"没锚点"是同一行的两面，但问题不同：
       没锚点问"凭什么这么说"，空槽问"原典这一格交代了吗"。
    2. 槽里有一句原文被逐字引到（逐段问 `_quote_hit`，同一份归一化与阈值）→
       `SLOT_QUOTED`。**短原文整段出现也算**——那不是凑巧，是逐字。
       （这里不走 `quote_audit`：它在"原文全短于 `QUOTE_MIN_CHARS`"时整段跳过，
       理由见下面那段注释。）
    3. 槽里认得出弃权语 → 看有没有理由（`SLOT_REASON_RE`，或弃权语之后
       还有 `SLOT_REASON_MIN_CHARS` 个以上的实字）：有 → `SLOT_ABSTAINED`；
       没有 → `SLOT_ABSTAIN_NO_REASON`。
    4. 都没有 → `SLOT_DODGED`。

    ## 什么情况下会误判（写给人看，不是免责声明）

    - **引了原文却没挂引号、写在自己的话里** → 仍算 `SLOT_QUOTED`（本判据不看引号，
      只看字；`quote:truncated` 另判"引全没引全"）。
    - **理由写在弃权语之前、且不带连词**（「原文只给了盘面值，本盘无可引原文」）→
      认成"没理由"。这是**故意的漏判方向**：把"弃权语前面的一切"都当理由，
      等于把紧挨着的锚点也算成理由——那会让这一格永远通过。
    - **"引哪一句"这一格判不了**：契约要求引"与本卡结论直接相关"的那一句、
      同一条原文整篇只许用一次，但"相关"和"凑数"在字面上同形（引「元亨」也是逐字）。
      这是 `quote_truncation` 那边就写过的同一条边界（选引 vs 掐断），
      本批只量"躲没躲"，不量"挑得好不好"——后者靠采样人眼对账，不靠判据。
    """
    text = str(slot or "").strip()
    if not text:
        return {"state": SLOT_EMPTY, "code": "empty_slot", "label": "",
                "abstain": "", "has_reason": False, "head": ""}

    # 逐段问 `_quote_hit`（同一份归一化、同一个阈值），**不调 `quote_audit`**：
    # 后者在"所有原文都短于 `QUOTE_MIN_CHARS`"时会提前返回 `judged=False` 并
    # 整段跳过（它的 docstring 写着"短段也能证明引过"，但那条早退把这一步挡掉了）。
    # 那个早退对"有没有引"是对的——短原文的"没引"分不清是引用还是凑巧；
    # 对"槽里填了哪个"却不对：短原文被整段抄进槽里就是逐字，而一个字没抄
    # 同样是一句真话。所以这里自己遍历（与 `quote_truncations` 同一种做法：
    # 聚合口径不同，比对实现共用）。
    best_label, best_head, best_run = "", "", 0
    for label, quote in segments or ():
        ok, run = _quote_hit(str(quote), text)
        if ok:
            return {"state": SLOT_QUOTED, "code": "", "label": str(label),
                    "abstain": "", "has_reason": False,
                    "head": _compact(quote)[:QUOTE_HEAD_CHARS]}
        if run > best_run:
            best_label, best_run = str(label), run
            best_head = _compact(quote)[:QUOTE_HEAD_CHARS]

    hit = SLOT_ABSTAIN_RE.search(text)
    if not hit:
        return {"state": SLOT_DODGED, "code": "no_quote_no_abstain", "label": best_label,
                "abstain": "", "has_reason": False, "head": best_head}

    has_reason = bool(SLOT_REASON_RE.search(text)) or \
        len(_compact(text[hit.end():])) >= SLOT_REASON_MIN_CHARS
    return {"state": SLOT_ABSTAINED if has_reason else SLOT_ABSTAIN_NO_REASON,
            "code": "" if has_reason else "abstain_without_reason",
            "label": "", "abstain": hit.group(0), "has_reason": has_reason,
            "head": best_head}


# ── 正文引文占比上限（`quote:overweight`，P5-49）───────────────────────────────
#
# ## 为什么要有第四条（这一条量的东西与前三条都不同）
#
# 前三条都判**有没有**（引了吗 / 引全了吗 / 槽交代了吗）。P5-47 的 24 份真样本
# （`_tools/_scratch/p547/{A,B}`）暴露的是另一件事：**引得太多了**。
# 塔罗 12 份里有 9 份的依据段把韦特 PKT 的整句英文原样贴进来（一段 3 句、
# 每句 60–200 字符），中文正文被切成"中文一句 + 英文一段"的形状：读者拿到的是
# 一份必须自己读英文才能核对的解读。前三条判据对这一格**全部安静**——它确实引了、
# 引全了、槽也交代了。占比是第四件事，只能有第四条判据。
#
# ## 口径：正文，不是「依据」
#
# 「依据：」行（卡片路径 `Card.basis`）是读者核对用的槽，P5-46 刚把它改成必填
# 二选一：**那里的引文是合规的**，不该被这条判据管。所以本函数只吃调用方给的
# "散文正文"（卡片路径 `cards._reader_prose` = 金句 + 观察/场景/张力/尝试/反思；
# 三段式是 verdict 段与 reason 段；建议段不判）。"哪几块算正文"留在调用方，
# 本模块只管聚合口径——与本模块其他函数同一种分工。
#
# 三段式的 reason 段**照判**（它就是卡片路径「依据：」行的对应物，`SLOT_SEGMENT`
# 写着这件事），取舍与实测在这里：P5-47 的 24 份样本里，英文墙 7 处**全部**在
# reason 段、verdict 段一处 0%（`p549_measure.txt`）；豁免 reason 等于这条判据
# 一份都报不出来。豁免的是"卡片那一行依据"，不是"三段式的依据段"。
#
# ## 占比怎么算（逐字，不是"像不像"）
#
# 把正文按 `_compact`（去空白与标点）＋ `_fold`（只折 ASCII 大小写）归一化，
# 再用**原文所有 `QUOTE_MIN_CHARS` 字窗口**去标正文里被原文覆盖到的位置，
# 占比 = 被覆盖字数 / 正文字数。为什么窗口取 `QUOTE_MIN_CHARS`(6) 而不是新定一个数：
# 那个常数在本模块里的含义正是"多长的连续原文才算引到了"（`_quote_hit` 对短原文
# 走的就是"整段 6 字以上"），再定第二个"多长算一个字"只会多一套口径。
# 窗口并集覆盖法等价于"所有长度 ≥6 的连续对齐段"，所以一句 100 字的英文原句
# 会被整段计入，而 6 个字的偶然撞车最多贡献 6 个字（占比里可忽略，见下面的实测）。
#
# 不做的事：不判"引的是哪一句""相关不相关"（那是 `quote_truncation` 与采样人眼的
# 边界），**不改写任何原文**——本判据只报告，一个字都不动（本仓铁律：引文一字不改）。
QUOTE_SHARE_WINDOW = QUOTE_MIN_CHARS

# 占比上限。这个数是**量出来的**，不是拍的：`_tools/_scratch/p549_measure.py`
# 拿 P5-47 的 24 份真样本（A/B 两臂 × 卦/塔罗 × 三类措辞）逐块算占比，输出在
# `_tools/_scratch/p549_measure.txt`。分布（正文 = `cards._reader_prose` /
# 三段式的 verdict 段与 reason 段；**不含「依据」**）：
#
#   卦   36 张卡（正文 218–347 字）：34 张 0%，B g2 4.1%(13/317)、B g6 5.7%(18/314)、
#        A g6 2.4%(7/291) —— 中文底本一份都没贴进正文
#   塔罗 verdict 段 12 份：全 0%
#   塔罗 reason 段 12 份：0%(2) / 3.5%(1) / 19.0%(1) / 22.6%(1) ‖ 33.7% / 35.3% /
#        43.0% / 50.7% / 53.9% / 60.3% / 69.7%
#
# 于是两个簇之间的空档是 **22.6% → 33.7%**（11.1 个百分点）。取中点 28%：
# 对下界留 5.4 个点、对上界留 5.7 个点，两边等距。
#
# 为什么不取 15%（"看起来合适"）：15% 会把 B 臂 t3/t6（19.0%、22.6% 那一档，
# 也就是"中文正文里夹一句英文原话当例子"——P5-47 里这是可读的最差一档但还没成墙）
# 一起报进来，等于把阈值定在干净簇内部。为什么不取 40%：A 臂 t4（35.3%，
# docs/68 §6.7 点名的那一份）会漏。**阈值必须落在空档里，而空档是数据给的。**
#
# 口径敏感性（同一份脚本的旁列，见 `p549_measure.txt`）：
#   - 窗口 8 / 10 / 12 重算，两个簇与空档一字不变（22.6%–33.7%）——空档不是窗口挑出来的；
#   - **剔掉锚点**（`[塔罗.位置.过去.牌=…]`，`_jargon_problems` 有剔的先例）会让整簇上移：
#     同样的 28% 下会多报 B 臂 t4（22.6% → 32.5%），干净簇上界升到 23.8%、
#     脏簇下界落到 32.5%，空档从 11.1 个点缩到 8.7 个点。所以本判据**不剔锚点**：
#     量的是"这段文字本身有多长、其中多少字是原文"，锚点也是写手写出来的字；
#     剔掉它换来的语义纯度要用 2.4 个百分点的空档去买，而且正好把"中文里夹一句
#     英文原话"那一档（B t4）推进脏簇——阈值会变得两边都吃紧。
QUOTE_SHARE_LIMIT = 0.28


def _window_grams(want: str, window: int) -> set[str]:
    """一段归一化原文的全部 `window` 字窗口（用来标正文里被它覆盖到的位置）。"""
    if len(want) < window:
        return set()
    return {want[start:start + window] for start in range(len(want) - window + 1)}


def quote_share(segments, body: str) -> dict:
    """正文里有多少字是**逐字照搬原文**：占比口径（不是"引没引"）。

    `segments` 与 `body` 的含义与 `quote_audit` 一致（`[(段标签, 原文)]` 与本会话
    真发给写手的那批原文；`body` 是读者读到的那一段散文）。返回：

        {"judged", "share", "chars", "body_chars", "window",
         "labels", "per_label"}

    - `judged=False`：正文为空，或**所有原文都短于 `QUOTE_SHARE_WINDOW`**——
      6 字以下的原文本模块本来就判不了（见 `QUOTE_MIN_CHARS`），占比也判不了，
      调用方必须闭嘴（"宁可不判，也不逐条误报"）；
    - `share`：被原文逐字覆盖的字数 / 正文字数，三位小数；
    - `chars` / `body_chars`：分子分母的原始字数（`_compact` 口径），报告里要贴出来，
      否则读者无法判断"超了多少"；
    - `per_label`：各段原文各被贴了多少字（报告里指出是哪几句堆进来的）。

    归一化与本模块其他判据**同一份**：`_compact` ＋ `_fold`（只折 ASCII 大小写，
    理由见 `_fold`——大小写与标点是排版，不是内容）。不转繁简、不忽略助词。

    ## 边界（写给人看）

    - **正文里合法的引用也会被计入**：这是故意的。判据量的不是"这句引用合不合规"，
      而是"读者读到的字里有多少不是中文解读"。一句 9 字的卦辞夹在 400 字正文里
      只占 2%，触不到阈值；触到阈值的一定是"整段原文当正文"。
    - **同一段原文被贴两遍会重复计入**（两处位置都算），因为读者确实读了两遍。
    - **英文与中文一起用同一套字号**：`_compact` 只去标点空白，不区分语种。这是
      有意的：判据不该"只抓英文"，它抓的是"逐字原文占了多少"——中文底本贴多了
      同样是可读性回退，只是 P5-47 样本里没走到那一步。
    """
    got = _fold(_compact(body))
    rows = [(str(label), _fold(_compact(quote))) for label, quote in segments or ()]
    rows = [(label, want) for label, want in rows if want]
    empty = {"judged": False, "share": 0.0, "chars": 0, "body_chars": len(got),
             "window": QUOTE_SHARE_WINDOW, "labels": [], "per_label": {}}
    if not got or not rows:
        return empty
    # 窗口 → 它出自哪几段原文。一段原文的所有窗口合起来 = "这段原文的任何 ≥window
    # 字的连续片段"，所以正文里命中窗口的位置**并集**就是"被原文逐字覆盖的字"。
    grams: dict[str, set[str]] = {}
    for label, want in rows:
        for gram in _window_grams(want, QUOTE_SHARE_WINDOW):
            grams.setdefault(gram, set()).add(label)
    if not grams:                       # 原文全短于窗口：与 `judged=False` 同义
        return empty
    per_label: dict[str, set[int]] = {label: set() for label, _want in rows}
    covered: set[int] = set()
    for start in range(len(got) - QUOTE_SHARE_WINDOW + 1):
        labels = grams.get(got[start:start + QUOTE_SHARE_WINDOW])
        if not labels:
            continue
        span = range(start, start + QUOTE_SHARE_WINDOW)
        covered.update(span)
        for label in labels:
            per_label[label].update(span)
    labels = [label for label, _want in rows
              if per_label.get(label)]
    return {"judged": True,
            "share": round(len(covered) / len(got), 3),
            "chars": len(covered),
            "body_chars": len(got),
            "window": QUOTE_SHARE_WINDOW,
            "labels": labels,
            "per_label": {label: len(per_label[label]) for label in labels}}


# ── 合规弃权：`quote:not_verbatim` 的豁免条件（P5-48）─────────────────────────
#
# ## 两个判据原先为什么打架
#
# P5-46 把契约改成"必填二选一"（引一句原文 / 写弃权语＋理由），于是 `quote:slot_missing`
# 对**合规弃权**闭嘴；可 `quote:not_verbatim` 还在同一条正文上报"一句原话都没照抄：
# 要引就整句照抄"。两句话同时成立时，读者读到的是一条**假指令**：它要求写手去做
# 契约刚刚允许他不做的事。实测（P5-47 A 臂，`_tools/_scratch/p548_replay.py`）：
# 13 条 `not_verbatim` 里有 **6 条**落在合规弃权的卡上——全部是误报。
#
# ## 为什么是一个函数，不是两处各写一个判断
#
# "合规弃权"的定义**只能有一份**：弃权语长什么样（`SLOT_ABSTAIN_RE`）、理由算不算给了
# （`SLOT_REASON_RE` / `SLOT_REASON_MIN_CHARS`）都在 `quote_slot` 里。消费者侧若各写
# 一半，两份实现必然漂移，而漂移之后两边都"看起来对"（本仓为"两份裁剪逻辑"付过一次
# 返工，见模块说明）。所以这里**只是把 `quote_slot` 的结论转成一个是非题**：
#
#   - `SLOT_ABSTAINED`（弃权语＋理由）→ True：槽已经交代过了，`not_verbatim` 不再报；
#   - `SLOT_EMPTY` / `SLOT_ABSTAIN_NO_REASON` / `SLOT_DODGED` → False：没交代，
#     `not_verbatim` 照旧报（同时 `slot_missing` 也会报它自己那一条——两条问的不是
#     同一件事：一条说"你没引"，一条说"你的弃权不合规"，两个事实同时为真不算重复）。
#
# ## 它不改变任何既有口径
#
# 不改 `_compact` / `_quote_hit` / `QUOTE_RATIO` / `quote_slot` 的任何行为：本函数是
# 新增的**读法**，不是新增的判据。`quote_slot` 的返回字典仍然只有五态，界限不变。
def slot_abstained(slot: str, segments) -> bool:
    """这条「依据」槽写的是不是**合规弃权**（弃权语＋理由）。

    `slot` 与 `segments` 的含义与 `quote_slot` 完全一致（卡片路径给依据行与该体系
    的原文段；三段式路径给依据段与原文段）。**只回答一个是非题**，因为调用方要的
    就是"这一块算不算已经交代了"。

    边界（刻意如此，两条都不是 bug）：

    - **依据行空着不算弃权**：那是 `SLOT_EMPTY`，"没写"与"写了弃权语"是两件事，
      只有后者能免除 `not_verbatim`（前者连理由都没有，谈不上交代）。
    - **弃权语没理由不算弃权**：`SLOT_ABSTAIN_NO_REASON` 返回 False——契约要的是
      "陈述"，不是"口号"（理由见 `SLOT_REASON_MIN_CHARS` 上面的注释）。
    - **只认这一块自己的槽**：卡片路径是 `Card.basis`，三段式路径是依据段本身。
      结论段不是槽（`SLOT_SEGMENT`），那里的一句弃权语不能替别段免责。
    """
    return quote_slot(slot, segments)["state"] == SLOT_ABSTAINED


# ── 凑数引用（`quote:padding`，P5-50）────────────────────────────────────────
#
# ## 为什么还要第五条
#
# P5-46 的契约把「依据：」改成必填二选一，并在同一条里点名三条**不许**：
# 「挑最没信息量的那句来凑数」、「同一条原文在同一份输出里只许用一次」、
# 「不许掐半句」。掐半句有 `quote:truncated`，"必填"有 `quote:slot_missing`，
# `quote:overweight` 管"贴太多"——**唯独"凑数"本身没有任何判据**，它是整批改动里
# 唯一只靠人眼的地方。本条把它变成可机检的：三种形态，各一条 `code`。
#
# ## 只判可机械判定的凑数，**不判语义相关性**
#
# 「这句原文是否真的支撑这张卡的结论」需要语义理解，本批明确不做，也不假装能做。
# 判的是三件**字面上就能确定**的事：
#
#   1. `too_short`：当依据抄进来的那一截短到承载不了任何结论（≤ `PAD_SHORT_CHARS` 字）；
#   2. `judgment_only`：抄的这一段**只由断语词组成**（元亨 / 利贞 / 无咎 / 悔亡…），
#      它只有吉凶、没有任何内容（词表怎么来的见 `PAD_JUDGMENT_WORDS`）；
#   3. `reused`：同一段原文被**两张以上卡**的依据行当作依据（契约点名不许）。
#
# 前两条互相独立：`judgment_only` 与长度无关（「元亨利贞无咎」6 个字照样只有吉凶），
# `too_short` 与内容无关（「包羞」2 个字是内容，但撑不起一个结论）。两条同时成立时
# 报 `judgment_only`——它说清了"为什么这么短还值得报"。
#
# ## 判哪一格：只判「依据」，且只判"确实引了"的那种槽
#
# 卡片路径是 `Card.basis`（依据行），三段式是 `SLOT_SEGMENT`（依据段）。
# **正文不判**：正文里的短引文是 `quote:overweight` / `quote:truncated` 的地盘；
# 本判据问的是"这一格的交代值不值钱"。
#
# 只判 `_quote_hit` 为真的槽（"引了"），第二个闸门见 `quote_padding`：
# 半个字都没引到、或只重合三五个字的槽一律不判，那是 `quote:slot_missing`
# （"这一格没交代"）与 `quote:not_verbatim`（"一句原话都没照抄"）的地盘。
# 两条理由：
#
# - 判据之间**不许说出互相矛盾的话**：同一格既报"你没引"又报"你引得太短"是假话之一；
# - 实测支持这条边界：24 份真样本里"没引到但仍有重合"的那一档，重合字数出现过
#   **4 与 5**（各 1 对）——拿"重合很短"当凑数，会把凑巧撞上四个字判成违规。
#
# ## 出口：style + advisory，**绝不触发重写**
#
# 它量的是"引用的质量差"，不是"读者核不到"：
# 引文是逐字的，读者拿去原文一句不差地查得到（这与 `quote:truncated` 正相反——
# 那里引的是半句，读者**查不到**，所以那条进 `quality`）。所以本条的出口与
# `quote:not_verbatim` / `quote:slot_missing` / `quote:overweight` 同桶：
# `cards.STYLE_KINDS`（只进 metrics，不点亮「· 待核」）＋ `answer.ADVISORY_KINDS`
# （不花重写预算）。P5-38 的血账：引用类度量一旦触发重写，重写会把英文原句塞进
# 中文正文——而"换一句更有内容的话来引"这件事，整段重写恰恰做不到（它不知道
# 该引哪一句，实测里它只会把同一段再写一遍，或者更短）。
#
# 引文**一个字都不改**：本判据只读槽、只报，不动任何原文（本仓铁律）。

# 引文下限：短于这个字数的一截当不了依据。
#
# 这个数是**从真样本的分布里取的**，不是拍的：`_tools/_scratch/p550_measure.py`
# 把 P5-47 的 24 份 A/B 臂逐卡的「依据：」行（35 条，空 0 条）跑一遍生产判据
# （`quote_slot` 分状态 → QUOTED 的 17 条槽里 `_quote_hit` 命中的 18 对），
# 引文长度（`_quote_hit` 的连续对齐字数）分布是：
#
#   最小 8 / 中位 10 / 最大 15；逐条：8×3、9×2、10×3、11×1、13×6、15×2
#   ——18 对里 **18 对的 run 都等于原文整段长度**（写手是整句照抄的）
#
# 也就是说"真引用"最短是 **8 个字**。取 5：对下界留 3 个字余量（8 → 5），
# 而 5 又正好落在本模块早已定下的噪声带里——`QUOTE_MIN_CHARS`(6) 的注释写着
# "2–5 字的原文，任何一段中文都可能顺带出现，按比例判等于把凑巧算成引用"。
# 短于 6 字的原文，本模块本来就不承认它能证明任何事；把它当"依据"报凑数是
# 同一条口径的推论，不是新阈值。
#
# 为什么不取更大（例如 6 或 8）：8 就是真引用最短，取到 8 会把 18 对里的 3 对
# 真引用（8 字那三条）判成凑数——那正是"引用了一句 8~12 字但确实相关的原文"
# 这一档，用户点名的**不许误伤**。为什么不取 2：p550 的旁列里，**弃权语里提到
# 原文**的三个槽（「本盘无合适可引原文，原因：卦辞『利女贞』…」，`利女贞` 3 字）
# 会被 2 判中——那三个槽是 P5-46 允许的写法，报它就是误伤（见 `quote_padding`
# 的闸门 2）。5 与它们之间也留着 2 个字的余量。
PAD_SHORT_CHARS = 5

# 断语词表：**只由吉凶、没有内容**的那些词。
#
# 怎么取的（`_tools/_scratch/p550_measure.py`，可重算）：
#
# 1. 把 `engine/gua/data/yijing.json` 的 450 条原文（卦辞 64 + 爻辞 386，爻名先剥掉，
#    与 `cards._yao_quotes` 同源）按 `CLAUSE_MARKS` 切成分句，得 1338 个、去重 910 个；
# 2. 数**每个分句出现在几个不同卦里**。内容句各不相同（只出现 1 次的 831 个），
#    反复出现的那种只可能是占辞：复用 ≥2 卦的共 79 个，分布是
#    `{2:46, 3:6, 4:4, 5:4, 6:1, 7:4, 8:1, 9:4, 10:2, 12:1, 18:1}`；
# 3. 取 **≥4 个不同卦**（词表要有"反复出现"这个证据，2–3 卦的 52 个里混着
#    「有孚挛如」「密云不雨」这种一篇一处的句子）**且 ≤2 字**（见下），得 21 个。
#
# 为什么还要"≤2 字"这道闸：≥4 卦的 3–4 字分句有 6 个，它们**都带宾语/条件**——
# 利涉大川（涉川）、利见大人（见大人）、利有攸往 / 有攸往（攸往）、无攸利、无不利。
# 它们是占辞里的**行动计划**，不是"只有吉凶"；把它们算进来，益卦辞
# 「利有攸往，利涉大川」（8 字）与恒卦辞「亨，无咎，利贞，利有攸往」（9 字）
# 就会被整段判成凑数——那正是"8~12 字但确实相关"那一档。所以 3 字以上交给
# `PAD_SHORT_CHARS` 兜底（它们本来就 ≤4 字，跑不掉），词表只收 1–2 字的吉凶素。
#
# 按这套口径，450 条里整段能由词表吃完的只有 **10 条**：2 字 5 条（大壮卦辞
# 「利贞」、大有卦辞「元亨」、大壮九二「贞吉」、恒九二「悔亡」、解初六「无咎」）、
# 3 字 2 条（兑卦辞「亨利贞」、鼎卦辞「元吉亨」）、4 字 2 条（乾卦辞「元亨利贞」、
# 萃九四「大吉无咎」）、6 字 1 条（随卦辞「元亨利贞无咎」）——它们**确实只有吉凶**。
# 反例（必须不被吃掉）：潜龙勿用 / 黄裳元吉 / 亢龙有悔 / 利女贞 / 飞龙在天 / 包羞。
# 已知的少报记在这里：归妹卦辞「征凶，无攸利」通篇是占辞，但「无攸利」是 3 字词
# 被闸门挡住，判据看不见它（≤4 字时由 `PAD_SHORT_CHARS` 兜底，5 字就漏）。
# 这条等价关系由 `tests/test_quote_padding.py` 从 `yijing.json` **重算一遍**钉住：
# 改这一个常量而不改数据，测试会红。
PAD_JUDGMENT_WORDS = frozenset({
    "元亨", "元吉", "利贞", "勿恤", "大吉", "征凶", "征吉", "悔亡",
    "无咎", "无悔", "有孚", "终吉", "贞凶", "贞厉", "贞吉", "贞吝",
    "亨", "凶", "厉", "吉", "吝"})

# 贪心切分要**长词优先**：`元亨利贞` 必须先认 `元亨` 再认 `利贞`，
# 否则「元」不是词、「亨利贞」也切不动，一句纯断语会被判成有内容（漏报）。
_PAD_WORDS_BY_LEN = tuple(sorted(PAD_JUDGMENT_WORDS, key=lambda word: (-len(word), word)))

# 几张卡引同一段原文才算"复用"。2 —— 契约的原话是「同一条原文在同一份输出里
# 只许用一次」（`prompts/theme_cards.md`），所以第二次出现就是违约。它的含义
# 不是"阈值"，而是"从第几张卡起算违规"；改它等于改契约，不是调参。
PAD_REUSE_MIN_CARDS = 2

# 三种凑数形态。`code` 直接进 finding，报告与离线统计都按它分组。
PAD_TOO_SHORT = "too_short"
PAD_JUDGMENT_ONLY = "judgment_only"
PAD_REUSED = "reused"


def _judgment_only(span: str) -> bool:
    """这段（已 `_compact`）是不是**只由断语词组成**：切完不剩别的字。

    切不动（剩下任何一个不属于词表的字）= 有内容 = 不是纯吉凶。这是**整段**判定：
    「利贞」是，「利贞者万物之始」不是——后半句里有"内容"两个字，判据就不开口。
    """
    rest = str(span or "")
    if not rest:
        return False
    while rest:
        for word in _PAD_WORDS_BY_LEN:
            if rest.startswith(word):
                rest = rest[len(word):]
                break
        else:
            return False
    return True


def _padding_span(slot: str, segments) -> dict | None:
    """这段槽里**被引的那一段原文**是谁；一段都没引到返回 `None`。

    返回 `{"label", "source", "quoted", "chars"}`，`chars` 是 `_quote_hit` 给的
    连续对齐字数（与 `quote:not_verbatim` / `quote:slot_missing` 同一份口径、
    同一个阈值，不另定义"引了多长"）。多段同时命中时取**对齐最长**的那一段：
    写手选了哪一句来当依据，报告就要指那一句。

    `quoted` 给的是**原文的归一化切片**（`_compact(source)` 全段，标点去掉），
    不是槽里的那几个字：判定只保证归一化后逐字相等，正文标点可能不同，
    贴正文切片会让读的人以为原文长那样（与 `quote_truncation` 的 `quoted` 同一种处理）。
    """
    best: dict | None = None
    for label, quote in segments or ():
        ok, run = _quote_hit(str(quote), slot)
        if not ok:
            continue
        if best is None or run > best["chars"]:
            best = {"label": str(label), "source": str(quote),
                    "quoted": _compact(quote), "chars": run}
    return best


def quote_padding(slot: str, segments) -> dict | None:
    """这条「依据」里引的原文是不是**凑数**的；不是返回 `None`，是则返回定位 dict。

    `slot` 与 `segments` 的含义与 `quote_slot` 完全一致（卡片路径给依据行与该卡的
    锚点体系原文段，三段式路径给依据段与全部体系的原文段）。返回

        {"code", "label", "source", "quoted", "chars", "pure", "short"}

    - `code`：`PAD_TOO_SHORT` / `PAD_JUDGMENT_ONLY`（两条同时成立时报后者）；
    - `label` / `source`：被当依据的那一段原文（标签与原文，报告里贴出来给写手看）；
    - `quoted`：它的归一化全文；`chars`：实际引到的字数；
    - `pure` / `short`：两条判据各自的结论（`code` 取哪一个由上面那条规则决定）。

    ### 闸门（顺序就是语义顺序）

    1. **槽里得引了原文**（`_padding_span` 不为 `None`）。一个字都没引到、
       或只重合三五个字的槽**不判**——那是 `quote:slot_missing` 的地盘。
       这条闸门也是与那一条**互斥**的来源：同一格不会既报"你没引"又报"你引得短"。
       **不调 `quote_slot`**：它的 `SLOT_QUOTED` 早退会把"弃权语里顺带提到原文"的槽
       也判成 `quoted`（真样本里恰恰就是那两格），而本判据要在这两格上闭嘴（见下一条）。
       `_padding_span` 与它同一份实现（逐段 `_quote_hit`、同一份 `_compact`、
       同一个阈值），差别只在"谁先开口"：它先问"是不是弃权"，本判据先问"引了什么"。
    2. **槽里出现了弃权语（`SLOT_ABSTAIN_RE`）→ 不判**。P5-46 允许"不引但说明理由"，
       而解释"为什么不能引"时**顺带提到原文**是合规写法（真样本：
       「本盘无合适可引原文，原因：卦辞『利女贞』只讲一家之内的持守之道…」——
       里面的「利女贞」是它在解释，不是它的依据）。不豁免这一条，本判据会在
       **合规弃权**上误报，而那正是 P5-48 刚修完的那类误报。
       代价记在这里：把这句弃权语当护身符、后面再贴一句没内容的原文，本判据看不见；
       但那种写法在 `quote_slot` 那边同样按 `SLOT_QUOTED` 过（弃权语只认理由，
       不认"顺便引了一句"），所以本判据并没有放宽任何既有口径。
    3. **过短**：`chars < PAD_SHORT_CHARS`（真引用最短 8 字，见那个常数的注释）；
    4. **纯吉凶**：被引的那一段整段都能被断语词切完（`_judgment_only`）。

    不折 ASCII 大小写（`_fold` 那一层）：本条只看**长度**与**词表**，与"引全没引全"
    无关；而唯一有大小写问题的是塔罗英文原文，它长到不可能落进短档。

    ### 什么情况下会误判 / 漏判（写给人看）

    - **不判语义相关性**：这是本判据最明写的边界。「元亨利贞」在一张讲"该不该
      换工作"的卡上也许是写手能引的最相关的一句，本判据照样报——它不判断"相关"，
      只判断"这一段有没有内容可承载"。反过来说，引了 20 字但与你结论无关的原文，
      本条**一个字都不报**（那是采样人眼的事）。
    - **短原文整段被引用**：材料里只有那一小段（例如大壮卦辞只有「利贞」2 字）时照样报。这是契约的取舍：那种卦"能引"的原文本身不足以当依据，
      正确写法是走弃权路线（"原文只有利贞二字，没有可承载的内容"），或者改引爻辞。
      **这不是漏了豁免，而是判据想让写手看见它**——真样本里没有出现这种卡
      （24 份里 0 条），所以它今天只可能是构造样本。
    - **跨卡复用的 `reused` 不看"引在哪一段"**：两张卡的依据行引同一段原文就报，
      与那两句的措辞差多远无关。同一张卡在自己正文里重复引两次**不报**——
      契约禁的是"同一份输出里多张卡拿它凑数"，不是"写手重复了自己一句"。
    - **`reused` 只在卡片路径上判**：三段式只有一段依据（`SLOT_SEGMENT`），
      结构上不可能"两张卡引同一句"。
    """
    text = str(slot or "").strip()
    if not text:
        return None
    # 闸门 2：槽里在解释"为什么不能引"→ 它在交代弃权，不是在凑数。
    if SLOT_ABSTAIN_RE.search(text):
        return None
    span = _padding_span(text, segments)      # 闸门 1
    if span is None:
        return None
    pure = _judgment_only(span["quoted"])
    short = span["chars"] < PAD_SHORT_CHARS
    if not pure and not short:
        return None
    return {**span,
            "code": PAD_JUDGMENT_ONLY if pure else PAD_TOO_SHORT,
            "pure": pure, "short": short}


def quote_padding_reuse(rows, *, min_cards: int = PAD_REUSE_MIN_CARDS) -> list[dict]:
    """跨卡复用：同一份输出里，同一段原文被 `min_cards` 张以上卡的依据行当依据。

    `rows` 是 `[(卡名, 依据行, 该卡的原文段)]`——"这一张卡挂了哪个体系的锚点、
    因此该拿哪几段原文来比"是调用方（`cards._padding_reuse_problems`）的事，
    本模块只管聚合口径（与本模块其他函数同一种分工）。

    返回 `[{"code", "label", "source", "quoted", "cards"}]`，命中为零时返回空列表。
    `code` 固定是 `PAD_REUSED`（与另外两种形态共用一套出口与文案）。

    为什么这条必须**整份一起判**：`check_card` 是逐卡跑的，而"两张卡引了同一句"
    单看一张卡永远发现不了——每一张卡自己都只引了一次（与 `frame_counts`
    判句式复用同一条理由，`cards.check_cards` 那边才是它的落点）。

    闸门与 `quote_padding` 完全一致（`_padding_span` 同一份实现）：弃权语在场的槽、
    以及一个字都没引到的槽都不算"把它当依据"。**一个槽里引了几段就算几段**：
    两张卡都引了卦辞和爻辞 → 两段各报一条，因为它们各自都违反了"只许用一次"。
    """
    seen: dict[tuple[str, str], dict] = {}
    for title, slot, segments in rows or ():
        text = str(slot or "").strip()
        if not text or SLOT_ABSTAIN_RE.search(text):
            continue
        hit = _padding_span(text, segments)
        if hit is None:
            continue
        # 键带上原文本身，不只用标签：不同体系的标签可能撞名（「正位」在塔罗里
        # 每张牌都有），只按标签聚合会把两段不同的原文算成同一段。
        key = (hit["label"], hit["quoted"])
        row = seen.setdefault(key, {**hit, "code": PAD_REUSED, "cards": []})
        if str(title) not in row["cards"]:
            row["cards"].append(str(title))
    return [row for row in seen.values() if len(row["cards"]) >= min_cards]


