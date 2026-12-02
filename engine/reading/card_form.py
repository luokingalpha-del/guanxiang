# -*- coding: utf-8 -*-
"""卡片路径的整篇判据：**卡片骨架同形**（`form:identical_card_shape`）。

## 判什么

同一份输出里，所有主题卡的「场景」条数**完全相同**——不是"都等于 3"，就是"每张一样多"。
读者能察觉到的是这种**填空感**：四张卡都是「观察一句 / 三个场景 / 张力一句 / 尝试一句 /
反思一句」，第二张卡还没读，形状就已经猜到了；于是内容再真，读起来也像同一个模板换了几组词。

## 口径：判"完全相同"，不判"等于某个数"

实测（官方 deepseek-flash，`mode=chart`，4 张真实盘）：每张盘内各卡的场景条数分别是

| 盘 | 卡片数 | 各卡场景条数 |
|---|---|---|
| 1 | 4 | 3, 3, 3, 3 |
| 2 | 3 | 2, 2, 2 |
| 3 | 3 | 3, 3, 3 |
| 4 | 6 | 2, 2, 2, 2, 2, 2 |

"所有卡完全一样"在 4/4 张盘上都成立，但那个共同值有时是 3、有时是 2。
所以判据只能钉在**同形**上：读者能察觉的是"每张卡的场景条数一样多"，
而不是"必须等于 3"这个具体数字；把 3 写进判据会把口径钉死在一个偶然值上，
并且直接漏掉两个样本（场景全是 2 的那两张盘）。

## 边界（什么情况不报）

1. **只有一张卡不报**：一张卡谈不上"每张都一样"，没有跨卡可比的东西。
   两张起判（`MIN_CARDS`）：卦的契约是 2–3 张，门槛抬到 3 会让整块卦盘悄悄失效。
2. **条数不同不报**：`3, 2, 4` 这种正是希望看到的样子——每张卡按自己的主题长出自己的长度。
3. **共同值是 0 不报**：0 个场景 = 字段缺失，`cards.check_card` 的 `card:missing_field`
   已经把它判成 fatal；在这里再说一句"读者会看出这是填空"是错的表述——
   读者看到的是"这张卡没写完"，不是"每张都填了三格"。

## 为什么长在这个新模块里，而不是 `cards.py` / `form.py`

`cards.check_card` / `check_cards` 判的是**一张卡内的缺陷**与**文档级形态**（卡数、洞察、
句式复用）。骨架同形是跨卡比较，最终要挂到 `stream_cards` 的**整篇形态事件**
（`ev.SEG_FORM`）上，与 `engine/reading/form.py` 的其他形态判据走同一个出口。
放进 `cards.py` 会让"卡片自检"和"整篇形态"两个出口各自持有对方的判据；
放进 `form.py` 又要让 reading 层去认识 `Card` 的字段形状。
所以单独一个文件，只依赖鸭子类型（`card.scenes` 或 `card["scenes"]`）——
`cards.py` 与 `form.py` 一行都不用改。
"""

from __future__ import annotations

# 这两个 code 只在**一处**定义：`engine/reading/form.SECTION_CODES`。
# 卡片路径（这里）与三段式路径（`form.findings(shape="three_part")`）都从它取，
# 免得"哪条判据需要 `## ` 节"出现两份口径、改一处漏一处。
from engine.reading.form import SECTION_CODES

# 事件形状与 `form.findings` 一致：`kind` 带 `form:` 前缀，`answer.ADVISORY_KINDS`
# 靠这个前缀把它认成提示级（只标黄，不当硬伤、不触发重写）。
CARD_SHAPE_KIND = "form:identical_card_shape"
CARD_SHAPE_CODE = "identical_card_shape"

# 两张起判：一张卡没有"跨卡"可言。
MIN_CARDS = 2
# 共同值至少得有一个场景才叫"同形"。0 个场景是缺字段（`card:missing_field` 已判 fatal），
# 不是"每张都填了几格"——这里报出来的理由会与事实不符（见模块说明的边界 3）。
MIN_COMMON_SCENES = 1


def _scenes(card) -> list[str]:
    """一张卡的场景条目。

    鸭子类型：`Card` 对象与 `to_dict()` 出来的 dict 都认——本模块属于 reading 层，
    不 import `engine.orchestrator.cards`（那会让 reading 反向依赖 orchestrator，
    `form.py` 为了同一个理由也把段名重报成字面量）。
    空串不算一条：模型偶尔写成「场景：」后面留白。
    """
    value = card.get("scenes") if isinstance(card, dict) else getattr(card, "scenes", None)
    if not isinstance(value, (list, tuple)):
        value = [value] if value else []
    return [str(item) for item in value if str(item).strip()]


def scene_counts(cards) -> list[int]:
    """每张卡的场景条数，按卡片顺序。空文档返回 `[]`。"""
    return [len(_scenes(card)) for card in (cards or ())]


def identical_card_shape(cards) -> bool:
    """所有卡的场景条数是否完全相同（够判的话）。判据本体，只有这三个条件。"""
    counts = scene_counts(cards)
    if len(counts) < MIN_CARDS:
        return False
    if len(set(counts)) != 1:
        return False
    return counts[0] >= MIN_COMMON_SCENES


def findings(cards) -> list[dict]:
    """事件形状的 findings（空列表＝这条判据没意见）。

    与 `engine/reading/form.findings` 同形：`kind` / `code` / `reason` / `detail` /
    `severity="advisory"`。`reason` 要能让写的人知道**该改什么**，不只是"你错了"。
    """
    counts = scene_counts(cards)
    if not identical_card_shape(cards):
        return []
    common = counts[0]
    return [{
        "kind": CARD_SHAPE_KIND,
        "code": CARD_SHAPE_CODE,
        "reason": (f"{len(counts)} 张卡的场景条数完全一样（都是 {common} 条）："
                   "读者会看出这是按模板填空，内容再真也像换了几组词——"
                   "每张卡按自己的主题决定场景条数，能落到三四个具体场面的就写三四个，"
                   "只说得出一两个的就只写一两个"),
        # `detail` 给排查的人：哪几张卡、各几条。理由一句话说不清时，这行是证据。
        "detail": f"各卡场景条数：{' / '.join(str(count) for count in counts)}",
        "severity": "advisory",
    }]


# ── 卡片路径不适用的判据（显式豁免，不是遮起来）─────────────────────────────
# 这两条量的是**长文报告的分节结构**：`too_few_sections` 要求整篇 ≥4 个 `## ` 节，
# `section_without_bullets` 要求每个判定节 ≥2 个分点。卡片的"节"就是卡片本身，
# 3 张卡（卦是 2–3 张）永远够不到 4 节——拿报告门槛去量卡片，结果是每份输出都挂一条黄条，
# 读者再也分不出哪条值得看。
#
# 处理方式有两种，本仓只允许后一种：
#   ① 给卡片文本拼两个假小节标题（「## 总览」「## 口径」），让判据算出"合格"——
#      这是喂甜：判据闭嘴的原因不是没问题，是问题被遮住了，而且后来的人看不出遮过什么。
#   ② 显式声明这两条不适用于这种对象——就是这里。豁免是口径，能读、能审、能改。
#
# 其余形态判据在卡片路径上照常生效：`bullet_too_long`（场景一条塞太多）、
# `too_many_bold`、`bold_without_explanation`、`emoji_in_body`、
# `too_many_meta_openers`、`contrast_without_form`、`too_many_bullets`。
# 名单只有一份：`SECTION_CODES` 来自 `engine/reading/form.py`（P5-54 收拢）。


def keep(finding: dict) -> bool:
    """这条形态 finding 是否适用于卡片路径。

    按 `code` 判（`form.findings` 里每条都带 `code`），不按 `kind`：
    `kind` 带 `form:` 前缀，是用来查 `ADVISORY_KINDS` 的，不是用来判适用性的。
    没有 `code` 的 finding（目前没有这种情况）默认保留——宁可多报一条，
    不要静默吞掉一条还没量过的判据。
    """
    return finding.get("code") not in SECTION_CODES


# ── 字段集合同形（`form:identical_card_fields`）────────────────────────────
# P5-29 那条判据量的是"场景条数是否完全一样"，只是同形的一种表现；全貌是**非空字段集合**：
# 如果每张卡都恰好有「金句 + 观察 + 场景 + 张力 + 尝试 + 反思」六项，
# 那不论条数怎么变，读者看到的仍是同一个模子。
# 实测 12 张真实盘：字段集合同形 **7/12**，差异几乎全部来自金句（金句本来就是可缺字段：
# 5/12 张盘里有卡片没写金句）。而**场景条数**同形是 **12/12**——这两条的强度不一样：
# 场景条数是"被模板塑形"的铁证，字段集合是半数证据。
# 所以两条判据都留着，但要知道它们报的频率不同：条数那条几乎每份都报，
# 字段那条大约一半。报得越多越像噪声——这也是为什么条数那条要配上提示词里的实名要求。
FIELD_SHAPE_KIND = "form:identical_card_fields"
FIELD_SHAPE_CODE = "identical_card_fields"
CARD_FIELDS = ("takeaway", "observe", "scenes", "tension", "attempt", "reflect")


def field_sets(cards) -> list[tuple[str, ...]]:
    """每张卡的「非空字段集合」，按卡片顺序。

    空列表与空串都算"没写"：`scenes: []` 与 `scenes: [""]` 在读者眼里都是空白。
    """
    out: list[tuple[str, ...]] = []
    for card in cards or ():
        present = []
        for name in CARD_FIELDS:
            value = card.get(name) if isinstance(card, dict) else getattr(card, name, None)
            if isinstance(value, (list, tuple)):
                filled = any(str(item).strip() for item in value)
            else:
                filled = bool(str(value or "").strip())
            if filled:
                present.append(name)
        out.append(tuple(sorted(present)))
    return out


def identical_card_fields(cards) -> bool:
    """所有卡的非空字段集合是否完全相同（卡片 ≥2 张才判）。"""
    sets = field_sets(list(cards or ()))
    if len(sets) < MIN_CARDS:
        return False
    if len(set(sets)) != 1:
        return False
    return len(sets[0]) >= 2


def field_findings(cards) -> list[dict]:
    """字段集合同形的事件形状 findings。"""
    if not identical_card_fields(cards):
        return []
    sets = field_sets(list(cards or ()))
    return [{
        "kind": FIELD_SHAPE_KIND,
        "code": FIELD_SHAPE_CODE,
        "reason": (f"{len(sets)} 张卡的非空字段完全一样（都是 {' + '.join(sets[0])}）："
                   "读者没读第二张卡就猜到了形状——每张卡该按内容取舍字段，"
                   "只有机制和场景的就只写这两项，值得给金句和尝试的再写"),
        "detail": f"各卡字段：{' / '.join('+'.join(s) for s in sets)}",
        "severity": "advisory",
    }]
