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

    ### 判据边界（四道闸门，顺序就是语义顺序）

    1. **必须已经"引到了"**：`_quote_hit(source, card_text)` 为 False 时一律判不了。
       那是 `quote:not_verbatim` 的地盘（"一句没抄"），不是这条判据的事。这条闸门
       让两条判据**互斥**：同一段正文不会既报"没引"又报"没引全"。
    2. **引的必须是原文开头**：只量前缀（`_prefix_match`），不量任意位置的片段。
       开头没引到时不算（理由见"误判"第一条）。
    3. **被砍掉的尾巴至少 `QUOTE_MIN_CHARS` 个（归一化后）**：少引三五个字，可能是
       句尾收笔、也可能是标点差异的残留，字面上分不开。引全了（`tail == ""`）自然
       走这一条返回 `None`。同一个数在这里有两层意思——"短段不足为证"，与
       `_quote_hit` 里"短段不算引"是同一条原则，不是第二个阈值。
    4. **断点之后不许再接着引原文的尾巴**：被砍掉那截里若有 ≥ `QUOTE_MIN_CHARS` 个
       **连续**字出现在正文里，说明写手是**挑着引**（引前半句、写自己的话、再引后半
       句），不是掐断。这是"选引 vs 掐断"的唯一分界线，也是这条判据最容易出错的地方。

    ### 选引 vs 掐断，怎么分（本判据最脆弱的一步）

    两个字面形状完全一样：**正文里只有原文的前半段**。区别在正文后面还有没有原文。
    所以判的不是"断点在哪"，而是"断点之后原文还出现过没有"：

    - **掐断**：`[原文开头 A][写手自己的话，再也不提原文]`。被砍掉的那截 `tail`
      和正文的最长连续公共段短于 `QUOTE_MIN_CHARS` → 报。
    - **选引**：`[原文开头 A][写手自己的话][原文的后半段 B]`。`B` 是 `tail` 的一段，
      连续长度 ≥ `QUOTE_MIN_CHARS` → 不报。中间用「……」明示省略也算选引：写手把
      "我省了"写在了纸上，读者看得见，那不是"掐"。

    反过来说：**不允许**用"断点落在原文某个逗号上"来判选引。真样本那一刀正好切在
    `one has` 后面的逗号上，它仍然是掐断——"挑了一句"和"该说的没说"在标点上看不出
    差别，只有"后面还接不接"看得看出差别。

    ### 什么情况下会误判（这是给人看的，不是免责声明）

    - **引了中间一句、后面没有别的引文** → 不报。这是**故意的漏报**：`_prefix_match`
      量的是原文开头，写手若只引第二句（`卦辞「不利君子贞，大往小来」` 这种合法写法），
      前缀很短甚至为 0，这条判据根本不开工。拿"没从头引"当截断，等于禁止引整句里
      的任意一句，而契约（`prompts/gua_cards.md:59`）明确允许那样引。
    - **尾巴短于 6 字** → 不报。否卦卦辞 13 字，引「否之匪人不利君子贞」（9 字，够
      `QUOTE_RATIO`）丢掉「大往小来」（4 字）：这在字面上与"只引这一句"完全同形，
      判它就是逐条误报。**已知漏报**：原文短于约 15 字时这条判据基本不生效。
    - **换词复述尾巴** → 会报。判据只认逐字、不做词形还原（`has` 与 `hath`、
      `possessions` 与 `possession` 都是两个词），认不出"改了词但意思在"，所以在
      "掐断 + 顺手把剩下半句改写成自己的话"这种最常见的写法上它会报。这是判据的
      立场（要引就整句照抄），不是 bug——但报的时候要交出 `tail`，说清砍掉的是哪
      半句，否则写手会以为自己的改写被无视了。
    - **空格** → 不在误判之列：`_compact` 去空白。**大小写**也被 `_fold` 折掉了
      （那是排版）；但 `_quote_hit` 那道闸门仍按原口径（折大小写之前）判，
      所以"只差大小写"的引文照样过闸门。
    - **正文把原文引了两遍**（一次全、一次半）→ 不报：全的那次让 `tail` 落空。
    - **同一个体系里另一段原文偶然撞上尾巴** → 不报（`tail` 长得像别人的句子时，
      连续 6 字命中就足以骗过第 4 道闸门）。概率低但存在，尤其两段古文同源时。
    - **原文在正文里被"倒装"引用**（先引后半句、再引前半句）→ 报了也白报：闸门 4
      只看"后面接没接"，不看先后。实测没遇到，但它属于已知的粗糙处。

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
    covered = _prefix_match(want, got)
    tail = want[covered:]
    if len(tail) < QUOTE_MIN_CHARS:
        return None

    # 闸门 1：得先算"引到了"。没引到就是 `quote:not_verbatim` 那一格，不是这一格。
    # （开头一个字都没引到时 `covered == 0`，`tail` 就是全文；若正文里有一段 ≥6 字的
    # 原文，它会被闸门 4 认成选引，否则在这里被这条闸门挡掉。）
    if not _quote_hit(source, card_text)[0]:
        return None

    # 闸门 4：断点之后还接着引了原文的尾巴 → 选引，不是掐断。
    if _longest_common_run(tail, got) >= QUOTE_MIN_CHARS:
        return None

    text = str(source or "")
    end = _raw_prefix_end(text, covered)
    return {"source": text,
            "quoted": text[:end],
            "tail": text[end:],
            "quoted_chars": covered,
            "tail_chars": len(tail),
            "ratio": round(covered / len(want), 3)}
