"""Prompt 组装：系统约束 + 结构化结果 + 输出要求。

硬约束：**没有 chart_json 就不生成 Prompt**。这里不允许出现"让模型自己看一下盘"的路径。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from engine.common.errors import EngineUnavailableError
from engine.llm.base import Message
from engine.reading.privacy import calendar_view, _solar_time_field, warnings_view

PROMPT_DIR = Path(__file__).parent / "prompts"

SYSTEM_PROMPT_FILE = {
    "bazi": "bazi_system.md",
    "tarot": "tarot_system.md",
    "ziwei": "ziwei_system.md",
    "astro": "astro_system.md",
}

READING_KINDS = ("bazi", "tarot", "ziwei", "astro")

# 共用语气规则：闸门 S9（灾难化断言）与提示词共用这一份口径
TONE_PROMPT = "tone_shared.md"

_DEFAULT_INSTRUCTION = {
    "bazi": "请严格按模板输出解读报告。所有盘面数据只能引用上面的 JSON。",
    "tarot": "请严格按模板输出解读报告。牌面、正逆位、比例只能引用上面的 JSON。",
    "ziwei": "请严格按模板输出解读报告。十二宫、星曜、四化、大限只能引用上面的 JSON。",
    "astro": "请严格按模板输出解读报告。行星星座、宫位、相位、平衡数据只能引用上面的 JSON。",
}


def load_prompt(name: str) -> str:
    path = PROMPT_DIR / name
    if not path.exists():
        raise EngineUnavailableError("prompt", f"找不到 Prompt 文件：{name}")
    return path.read_text(encoding="utf-8")


# 整块结构化字段不能当锚点值（校验器会判 value_shape_unsupported），
# 所以不写进给模型的清单里——写了等于教它违规。
_STRUCTURED_ALIASES = {"五行.权重", "元素.分布", "花色.分布"}

# 动态别名的模板：字段名随盘面变化（宫名、星名、位置名），别名表里没有字面条目。
_DYNAMIC_TEMPLATES = {
    "八字": ["<柱>.纳音", "<柱>.天干十神", "<柱>.藏干", "<柱>.空亡", "大运.list.<序号>.干支",
             "五行.权重.<元素>"],
    "紫微": ["宫.<宫名>.主星", "宫.<宫名>.辅星", "宫.<宫名>.地支", "宫.<宫名>.大限"],
    "占星": ["行星.<星名>.星座", "行星.<星名>.宫位", "行星.<星名>.度数", "宫.<序号>.宫头星座",
             "相位.<星A>.<星B>.类型", "相位.<星A>.<星B>.容许度"],
    "星座": [],
    "塔罗": ["位置.<位置名>.牌", "位置.<位置名>.位", "元素.分布.<元素>", "花色.分布.<花色>"],
    "合盘": ["日支关系", "年支关系", "五行差.<元素>",
             "跨盘相位.<合相|对分|三分|四分|六分>",
             "夫妻命宫.<甲|乙>.关系", "夫妻命宫.<甲|乙>.同主星",
             "四化.<星名>", "未算体系"],
}


def anchor_alias_lines(kinds: Iterable[str] | None = None) -> str:
    """把别名表**渲染成提示词里的一行行清单**，供模型逐字照抄。

    为什么必须生成而不是手写：提示词表格与 `verify.py` 的别名表是同一个契约的两半。
    手写就会漂——实测里模型写 `八字.流年.关系类型`（少一个点）、
    `塔罗.位置.现在.牌`（当时这个动态别名根本不存在），每次都换回一句
    "字段不存在"并触发整段重写。清单从真源生成，漂移就没机会发生。

    `kinds` 是**本会话真有哪几张盘**（`bazi/ziwei/astro/zodiac/tarot`）。
    不传就渲染全部——那是给"不知道会话里有什么"的场景用的兜底。
    给了就必须过滤：太阳星座模式下把占星白名单（上升/行星/宫位）摆给模型，
    等于邀请它写本盘不存在的数据——真实跑测里它就写了 `[占星.上升.星座=处女]`
    （docs/34）。白名单只列能核对的，模型才不会去引不存在的。
    """
    from engine.reading import verify as V

    tables = (("八字", V.BAZI_ALIASES), ("紫微", V.ZIWEI_ALIASES),
              ("占星", V.ASTRO_ALIASES), ("星座", V.ZODIAC_ALIASES),
              ("塔罗", V.TAROT_ALIASES), ("合盘", V.SYNASTRY_ALIASES),
              ("卦", V.GUA_ALIASES))
    if kinds is not None:
        allowed = {V.PREFIX_BY_KIND.get(kind, kind) for kind in kinds}
        tables = tuple((prefix, table) for prefix, table in tables
                       if prefix in allowed)
    out: list[str] = ["## 锚点白名单（逐字照抄，白名单外一律不认）"]
    for prefix, table in tables:
        names = [name for name in table
                 if name not in _STRUCTURED_ALIASES
                 # 纯英文尾巴是给程序用的兼容写法（如 `格局.disputed`），
                 # 写给模型的清单里只留中文写法，免得它两套混用。
                 and not name.rsplit(".", 1)[-1].isascii()]
        names += _DYNAMIC_TEMPLATES.get(prefix, [])
        padded = [f"{prefix}.{name}" for name in names]
        out.append(f"\n**{prefix}**（{len(padded)} 个）\n" + "　".join(padded))
    if len(out) == 1:      # 一张盘都没有：宁可空着，也不要把别的体系摆出来
        out.append("\n本会话没有可引用的盘面数据，不要写锚点。")
    return "\n".join(out)


# 锚点写法：所有体系共用一份真源，避免五个 Prompt 各写一遍逐渐走形。
# 每一条都对应真实模型跑出来的具体错误（见 docs/08-S8根治.md）。
ANCHOR_WRITING_RULES = """
## 锚点写法（硬约束，违反即判"事实漂移"）

1. **别名必须逐字照抄白名单**，一个字都不能省：
   ✅ `[八字.大运.方向=顺行]`　✘ `[八字.大运=顺行]`（省了子字段）
   ✅ `[八字.喜用.喜=水,木]`　✘ `[八字.喜用=水,木]`（把喜/忌混成一个字段）
   ✅ `[紫微.宫.官禄.主星=空宫]`　✘ `[紫微.宫.官禄.主星=[]]`
2. **锚点值只能是短标量**，最多 40 字：不写 JSON、不写引号/方括号/花括号、不用分号串长句。
   多个值用逗号：`[紫微.宫.命宫.主星=天机,天梁]`；数字照抄盘面（可留两位小数）。
3. **锚点值必须在本句正文里出现**——它证明的是"这句话是从这个字段读出来的"：
   ✅ `日主身弱[八字.日主.强弱=身弱]，承载偏紧`
   ✘ `你很有韧性[八字.日主.强弱=身弱]`（正文没用到"身弱"，锚点只是句尾盖章）
4. **找不到对应字段的判断句不要写**。无锚点的性格断言一律删除，或改写成有锚点的因果链。
5. 盘面字段是空列表时按体系术语写"空宫/无主星"，不要写 `[]`、`None`、`无数据`。

## 「依据」行：原典这一格也要交代（本会话给过原文时，必填二选一）

本会话给过原文（卦的 `texts`、塔罗的 `texts`、带 `quote` 的 `judgment_cards` 条目）时，
「依据：」那一行除了锚点，还必须交代「原典这一格」，**不许只贴锚点**：

- **能引就必引**——有一条与你这句结论**直接相关**的原文，就**逐字**抄进依据行
  （整句、不掐半句、不改词、不转白话），后面紧跟书名篇名；
- **不能引就说明**——确实没有对得上的原文时，写一句弃权语并**给出理由**：
  `本盘无合适可引原文，原因：<用读者能懂的话说清缺什么，不要写"本仓未收/没有底本">`。
  只有弃权语、没有理由也算不合格。

引**哪一句**：与本句结论**直接相关**的那一句。挑最没信息量的那句来凑数
（「元亨」「利贞」这种只有吉凶、没有内容的）等于没引——读者按它去查，
查到一句与结论无关的话。**同一条原文在同一份输出里只许用一次**。

「不要求每张牌/每张卡都引」这条仍然成立，但它说的是"允许弃权"，不是"允许沉默"：
不引就写弃权语＋理由。两条口径冲突时，以「能引就必引、不能引要说明」为准。
本会话没给过原文时（没有 `texts`、判据条目都没有原典落点）不用写弃权语，
也不必硬贴一句古文——那一格没有可交代的东西。

只贴锚点、既不引也不说明的，判 `quote:slot_missing`（只进质量指标，不触发重写）。

## 输出前自检（下列四类错误是真实跑测里出现频次最高的）

1. **别名被简写**：逐条对照白名单，`八字.五行.权重.木`、`八字.大运.方向` 必须写全。
2. **把结构化字段整体当锚点值**（如 `五行.权重={'木':1.25,...}`）：改为按元素逐个锚定。
3. **声称空宫/无星却没查表**：盘面该宫有星就不能写 `[]`，空与不空一律以盘面为准。
4. **提到盘面没有的对象**（龙德/截空/劫杀、将前与岁前十二神、三王星尊贵、未排的行运盘）：一律不谈。

另外：**不要对盘面数字做任何再计算**（百分比、分位、归一化、加总）。锚点值必须是盘面原值——
心算过的数字即使"差不多对"，也属于编造。不知道怎么表示时，直接引用原值或干脆不引用。

## 四类错误的对照

下面每一条左边都是真实跑测里被判失败的写法，右边是同一句话的正确写法。

**1. 别名简写**
✘ `大运顺排[八字.大运=顺行]`
✅ `大运顺排[八字.大运.方向=顺行]`
✘ `喜水木[八字.喜用=水,木]`
✅ `喜水木[八字.喜用.喜=水,木]`

**2. 结构化字段整体当值**
✘ `五行权重[八字.五行.权重={'木': 1.25, '火': 3.0}]`
✅ `木 1.25、火 3.0[八字.五行.权重.木=1.25][八字.五行.权重.火=3.0]`

**3. 自行心算**
✘ `木占 11.5%[八字.五行.权重.木=11.5]`（11.5 是换算出来的，盘面没有这个数）
✅ `木 1.25[八字.五行.权重.木=1.25]`

**4. 提到盘面没有的对象**
✘ `夫妻宫后天刑入[紫微.宫.夫妻.主星=太阳,巨门]`（天刑在盘里是杂曜，要谈必须用 `[紫微.宫.<宫名>.杂曜=天刑]` 锚到它真正所在的宫）
✘ `龙德入命[紫微.宫.命宫.杂曜=龙德]`（龙德属中州派杂曜，本盘不排）
✘ `你盘上天乙贵人坐命`（该盘 `shensha.list` 里没有天乙贵人 —— 没命中就是没有，不许说了）
✘ `子午相冲[八字.关系.六冲=子午]`（该盘四柱里没有子午这对；先看 `relations`）
✘ `水星半六合天王星`（本盘只算 0/60/90/120/180，无次要相位）
✘ `海王星落陷`（三王星不判尊贵）
✅ 只谈盘面列出的星曜、相位与字段

**5. 建议三段式（对照）**
✘ `建议多关注身体，注意休息。`
✅ `本周三 22:00 前，把睡眠时长记 5 天，看是否连续两天低于 6 小时。`
（时间窗 + 动作 + 用户自己能验证的结果，三者缺一即失败）

## 知识库条目（`knowledge` 字段）怎么用

`knowledge` 是这个盘命中的传统读法，每条带 `id` / `claim` / `counter` / `evidence` / `strength`。
它是**别人已经写好的解释**，你的活是接线，不是重写。

✘ `你七杀坐命，一生多灾[citation:zw.qisha.ming]`（把断语改写成宿命结论）
✘ `[citation:七杀在命宫]`（id 必须逐字复制 `knowledge[].id`，写中文标题算编造）
✅ `七杀在月干，压力与魄力并存[citation:bz.qisha.yuegan]`（照 claim 大意，锚 id）

三条硬规矩：

1. **id 只能从 `knowledge[].id` 里复制。** 校验器会把不存在的 id 判成编造引用并退回重写。
2. **`counter` 是这条读法的失效条件，不许省略。** 你至少要在同一段里带出它的适用边界；
   如果盘面事实正好落在 counter 描述的情形里，这条读法就不能用。
   **带出边界时用读者能懂的话**（「对方明确否定方案本身时，这条就不成立」），
   不要把 `counter` / `verdict` / `evidence` 这些字段名，或条目 id 抄进正文。
3. **`strength=旁证` 的条目不能单独支撑一段结论**，必须与十神/主星/宫位事实一起出现。
   知识库是「传统这么看」，不是「你的盘证明了」——措辞上不要混。
4. **不许写卷次页码。** `evidence.book` 只到书名，因为本盘一条原文都没核过。
   写「《紫微斗数全书》卷三」这种定位会被判出处造假并整段重写。
   要表达不确定就用「传统读法认为」「这一系里通常讲」。

## 读者可见文本里不许出现内部语言

下面这些是**给你看数据用的**，不是给读者看的话。正文、依据行、建议行、边界声明里
一个都不许出现：

- **内部字段名**：`verdict` / `counter` / `evidence` / `knowledge` / `anchors`；
- **知识条目 id**：`zd.*`（星座）、`bz.*`（八字）、`zw.*`（紫微）、`KB.*`。
  id 只有一种合法写法——放进引用外壳 `[citation:<id>]`；把它裸写进句子，
  等于把内部的库存编号递给了读者；
- **实现说明**：`本仓未收`、`无底本`、`判据卡`、`知识条目`、`没命中` 这类
  "我们系统内部怎么实现 / 怎么判定"的话。

要表达同样的意思，用读者能懂的话：

✘ `判据卡里的禄神一条 verdict 为「无对应」`
✅ `这一条没有找到能对得上的原著出处；其余几条讲的是桃花、六害与太极贵`

✘ `依据：zd.shizi.temper 的 counter`
✅ `依据：对方明确否定方案本身时，这条读法就不成立`

✘ `本盘无合适可引原文，原因：本仓未收西方占星底本，无底本可校`
✅ `本盘无合适可引原文，原因：这一条只有通行说法，找不到可逐字核对的原著出处`

一句话：读者手里应该只有他看得懂的话，和一条他核得到的出处；字段名、条目 id、
"我们没收录"都不该由他看见。

### 知识库引用**只有一个形态**

`[citation:<knowledge[].id>]`——方括号里是 `citation:` + 逐字复制的 id，别的写法都不认：

- 不加 `citation:` 之外的任何前缀、不加引号、书名号、空格，不写中文标题、不写作者与年份；
- **它和盘面锚点是两种证据，校验器分开记账**：盘面锚点核"这个值在 JSON 里"，
  知识库引用核"这条读法是本盘命中过的条目"。两者可以同句并存，但不互相顶替——
  引了知识条目并不能替你给出盘面锚点，反过来也不行。
- 核不上就是你编了条目 id（或者这条读法本盘没命中）：会被退回重写，
  所以**没有对应条目就不要引**，宁可不写这条依据。
- **本会话没有 `knowledge` 数组时（例如纯塔罗牌阵、没有知识层的星座），
  一条知识库引用都不许写。** 实测模型会照着牌名自己编一个 id
  （`[citation:tarot.wands.nine]`），那在校验器眼里就是"引用了不存在的条目"，
  整段会被打回重写。牌面依据只用 `tarot.位置.<位置名>.牌` 这类盘面锚点。

## 术语口径（两级，不要混）

**一级 · 本盘没算的概念，一个字都不能写**（写出来就是编造，会被判事实漂移并退回重写）：
推运类（流日、流月、行运、次限、三限、太阳弧、月返、水逆、行星逆行）、
合盘类（合盘、比较盘、组合盘、双人盘）。
神煞**已算**：八字 19 颗（`shensha.list`，没命中的在 `shensha.absent`）、
紫微 38 杂曜（`palaces[].adjective_stars`）都可以用，但**只能用盘上写着的那一颗那一格**；
八字侧的 红鸾/天喜 仍没有（那是紫微系星曜）。
紫微每宫另有四颗十二神（`changsheng`/`boshi`/`jiangqian`/`suiqian`）：前两颗顺逆看性别与年干阴阳，
后两颗**只按生年支定、与性别时辰无关**——它们不是"今年的流年神煞"，写成流年就是口径错误。
用户如果问起没算的，只能回答"本盘没有这项，不能替你推断"，**不许拿别的字段凑一个结论**。

**二级 · 可以提供，但必须紧跟一句白话**（只记质量提示，不退回重写）：
十神成语（伤官见官、枭神夺食、比劫夺财、七杀攻身、食神生财、财星坏印、官印相生）、
刑冲术语（天克地冲、伏吟、反吟、三刑）、排盘黑话（月令、用神、忌神、日主、身强身弱、藏干、纳音）、
紫微术语（大限、三方四正、四化）、占星术语（合相、刑相、拱相、土星四分相）。

写法：先给白话，再给术语；或用括号/破折号立刻解释，一句之内完成。
✅ `表达欲强、容易和上级或伴侣起口角（伤官见官）`
✅ `对这张盘最有帮助的是水（用神）`
✘ `你伤官见官，今年要小心口舌`（读者不知道这是什么，等于没说）
"""


# 锚点规则里有一条是"合盘类概念一个字都不能写"——那是**单人盘**的口径。
# 合盘模式下它必须松开，否则模型连自己的数据源都不能提；但只松"合盘"这一个词，
# 婚期/择日/匹配度/合婚断语仍然禁（那是产品承诺，不是口径问题，docs/36 §3）。
_FORBIDDEN_SYNASTRY_LINE = "合盘类（合盘、比较盘、组合盘、双人盘）。"
_ALLOWED_SYNASTRY_LINE = (
    "合盘类（比较盘、组合盘、双人盘）——**合盘本身已经算了**，可用 `[合盘.…]`；"
    "但婚期、择日、匹配度/契合度分数、合婚断语（天作之合、正缘、克夫克妻、旺夫）仍然一个字都不能写。"
)


# 塔罗原文（韦特 PKT）怎么用。**只在塔罗会话追加**，挂在 `anchor_rules()` 里发出去。
#
# 为什么挂在那里而不是单独加一个函数给 `prompt_view` 用：现役写手
# （`engine/orchestrator/llm_writer.py`）只从 `prompt_builder` 取两样东西——
# `anchor_rules()` 与 `anchor_alias_lines()`。另造一个入口，写手那条路就收不到，
# 又变成"提示词承诺了、payload 里没有"的老毛病。改这一节等于同时改两条路。
#
# 措辞三条（与 `engine/tarot/reference.py` 的数据口径一致，改之前先读那边）：
# 1. 引文**逐字**：引就整句照抄，不改词、不截断、不加省略号、不翻译；
# 2. **不是每张都得引**：素材是"可以引"，不是"必须引"。逼每张都引只会逼出一篇古文，
#    而原文的用处是"你这句话有原句支持"，不是装饰；
# 3. 中文只能当「我们的概括」，不许冒充原文；`provenance` 三档照抄，不许抬升。
#
# ## 第 2 条与 P5-46 的「必填二选一」冲突，以及怎么裁（写在这里，免得下次有人以为是笔误）
#
# P5-46 的契约是：**依据行必填二选一**——抄一句原文，或写一句弃权语＋理由。
# 字面上，第 2 条说"不是每张都得引"，二选一说"不引就必须说明"，两者不矛盾：
# 前者管的是**引不引**（允许不引），后者管的是**说不说**（不引要写在纸上）。
# 真正的冲突只有一处：旧措辞让人可以"什么都不写"就当作不引——那正是实测里的形状
# （6 份真样本、一句原文都没抄，弃权语 0 处）。所以本批以
# 「**能引就必引、不能引要说明**」为准，并把第 2 条改成"允许弃权，不允许沉默"。
# 没有把第 2 条删掉：删了会逼模型每张牌都贴一句英文原句，而"为了显得有原典而每张都贴"
# 是这个产品最不想要的写法（贴上去的往往是档位最低的那几张）。
TAROT_QUOTE_RULES = """
## 牌面：让读者看出这是塔罗

「依据」的第一句必须是牌面句：`牌面：<牌名>（<韦特原型：画面或关键词>）→ 所以…`。
- 牌名与关键词只能来自 `meanings` 与 `draw`，**不许自己加新牌义**；
- 术语跟一句白话：「圣杯五（看着倒下的三只杯，没看见身后两只还立着）」合格，
  「圣杯五，失落之牌」不合格（标签不是白话）；
- 逆位就写逆位那层的读法（`reversed_note` 覆盖的那一层），别把正位句搬过去。

## 塔罗原文（`texts`）怎么用

`texts.cards[]` 与 `draw.cards[]` 按位同序：每张牌一段 PKT 逐字英文原句（`quote`）、
出处（`texts.source` / `what_is_quoted`）与**档位** `provenance`
（`原典直引` / `原典部分支持` / `本工具推演`）。

- **要引就整句照抄**：`quote` 从第一个词抄到句末标点，原样搬进正文——不改词、不加省略号、
  不翻译、**不掐半句**。只抄前半句等于改写了证据：读者按你引的那半句去核对会核不上，
  而且这属于"引文被截断"，比不引更糟。引完再用中文解释它支持你那句话的哪一层。
- **不要求每张牌都引，但不许沉默**：只有这段引文真的支持你这句话时才引；引不动就用牌面与
  `meanings` 的关键词说话。**为了"显得有原典"而每张都贴一句，是最糟的写法**——
  贴上去的往往是档位最低的那几张。反过来，"这一张不引"必须在「依据」里**写出来**
  （弃权语＋理由），只贴锚点、什么都不交代会被判 `quote:slot_missing`：
  「本盘无合适可引原文，原因：这三张牌都是 `provenance=本工具推演`，PKT 没有对应原句。」
- **引哪一句**：引与这一段结论**直接相关**的那一句。挑一句只有画面、与结论无关的来凑数
  等于没引；**同一条原文在同一份输出里只许用一次**（三张牌各贴一句原文是对的，
  同一句贴三遍是填空）。
- **中文不许冒充原文**：`our_reading` 是「我们的概括」，不是译文。用它就写成
  「韦特这一句讲的是……；我们这里读作……」的两段式，不许写成「原典说：<中文>」。
- **档位照抄，不许抬升**：`provenance=本工具推演` 的牌不许说成"原典支持"；
  抽到逆位时引文只覆盖 `provenance_scope=正位` 那一层（`reversed_note` 写着这句），
  逆位读法不出自 PKT，必须说清。要对读者解释这一点时写成「这一张是我们按牌面推出来的，
  原典里没有对应这一句的原话」——`provenance` / `provenance_scope` 是给你看的字段名，
  不要抄进正文。
- **没有引文就说没有**：`available=false` 时照 `no_quote_reason` 解释，
  不许拿"通行说法"顶到原文的位置。
- **溯源坐标不进正文**：`page` / `section` / `url` / `revision` 是给你核对用的，
  读者不需要；写进正文会被判"出处造假"或变成一串没人看的坐标。
  正文里点名到书名与档位就够（`texts.source` 那一行已经是完整书名）。
"""


ANCHOR_WRITING_RULES_GENERIC = """## 锚点写法（硬约束，违反即判"事实漂移"）

1. **锚点必须写全**：`[体系.字段.子字段=值]`，子字段不许省。
   ✅ `[体系.字段.子字段=值]`　✘ `[体系.字段=值]`（省了子字段）
2. **锚点值只能是短标量**，最多 40 字：不写 JSON、不写引号/方括号/花括号、不用分号串长句。
   多个值用逗号；数字照抄盘面（可留两位小数）。
3. **锚点值必须在本句正文里出现**——它证明的是"这句话是从这个字段读出来的"：
   ✅ 盘面事实 + 锚点，且值与正文一致
   ✘ 正文没用到锚点里的值，锚点只是句尾盖章
4. **找不到对应字段的判断句不要写**。无锚点的性格断言一律删除，或改写成有锚点的因果链。
5. 盘面字段为空时按本体系术语写"空/无"，不要写 `[]`、`None`、`无数据`。
"""


def anchor_rules(kinds: Iterable[str] | None = None) -> str:
    """锚点规则按"本会话有哪套数据"改写其中的体系清单。

    只改一句，不复制整份规则：两份规则文本迟早会有一份没人更新（docs/36 §5）。

    `kinds` 里还有塔罗时追加 `TAROT_QUOTE_RULES`（原文怎么引、怎么标档位）。
    **这是唯一能同时到达两条写手路径的挂点**（`load_system_prompt` 与
    `llm_writer._system_prompt` 都调它），所以别再另开一个"给提示词加规则"的入口。
    """
    rules = ANCHOR_WRITING_RULES
    kinds_set = set(kinds or ())
    # 卦/星座/塔罗没有命盘：整段命盘锚点规则对它们是噪音，还会把"夫妻宫/官禄宫"
    # 这类禁词喂进去（审查 docs/78 §7-4）。这三条入口换成通用版，只留共性规则。
    if kinds and not (kinds_set & {"bazi", "ziwei", "astro", "synastry"}):
        rules = ANCHOR_WRITING_RULES_GENERIC
    # 示例只给本会话真有的体系（P1-3）：这段规则对所有入口注入，
    # 卦/星座/塔罗读到「[紫微.宫.官禄.主星=空宫]」会照抄成"夫妻宫/官禄宫"，
    # 而那正是它们契约里禁用的词。没有紫微就换成占位式，不出现具体宫名。
    if kinds and "ziwei" not in kinds_set:
        rules = rules.replace(
            "   ✅ `[紫微.宫.官禄.主星=空宫]`　✘ `[紫微.宫.官禄.主星=[]]`",
            "   ✅ `[体系.宫.<宫名>.主星=<星名>]`　✘ 星名写成空列表")
        rules = rules.replace(
            "   多个值用逗号：`[紫微.宫.命宫.主星=天机,天梁]`；",
            "   多个值用逗号：`[体系.宫.<宫名>.主星=星A,星B]`；")
    if kinds and "bazi" not in kinds_set:
        rules = rules.replace(
            "   ✅ `[八字.大运.方向=顺行]`　✘ `[八字.大运=顺行]`（省了子字段）",
            "   ✅ `[体系.<字段>.<子字段>=值]`　✘ 省掉子字段")
        rules = rules.replace(
            "   ✅ `[八字.喜用.喜=水,木]`　✘ `[八字.喜用=水,木]`（把喜/忌混成一个字段）",
            "   ✅ `[体系.<字段>.<子字段>=值A,值B]`　✘ 把两个子字段混成一个")
        rules = rules.replace(
            "   ✅ `日主身弱[八字.日主.强弱=身弱]`，承载偏紧",
            "   ✅ 盘面事实 + 锚点，且值与正文一致")
        rules = rules.replace(
            "   ✘ `你很有韧性[八字.日主.强弱=身弱]`（正文没用到\"身弱\"，锚点只是句尾盖章）",
            "   ✘ 正文没用到锚点里的值，锚点只是句尾盖章")
    if kinds is not None and "synastry" in tuple(kinds):
        rules = rules.replace(_FORBIDDEN_SYNASTRY_LINE, _ALLOWED_SYNASTRY_LINE)
    if kinds is not None and "tarot" in tuple(kinds):
        rules = rules + TAROT_QUOTE_RULES
    return rules


def load_system_prompt(name: str, kinds: Iterable[str] | None = None) -> str:
    """系统 Prompt = 原文 + 共用语气规则 + 共用锚点规则 + 从别名表生成的锚点白名单。

    白名单是"生成的"，不是"手写的"：手写会漂，漂了模型就写不存在的字段，
    然后每段都被判重写。见 `anchor_alias_lines` 的说明。

    `kinds` = 本会话真有哪几张盘。传了就只渲染这些体系的清单——太阳星座模式下
    摆上占星白名单，模型就会去引本盘没有的上升/行星（docs/34）。

    语气规则也走共用文件（`tone_shared.md`）：闸门里 S9 判的就是它，
    提示词与闸门必须同一份口径，否则模型不知道自己在被什么标准重写（docs/31）。
    """
    return (load_prompt(name) + "\n" + load_prompt(TONE_PROMPT) + "\n"
            + anchor_rules(kinds) + "\n" + anchor_alias_lines(kinds))


def _surrounded_view(palace: dict) -> dict | None:
    """把引擎算好的三方四正压成模型要读的形状。

    为什么不直接把 chart 里那份 dict 塞进提示词：它带 5 个英文键，
    12 宫重复一遍要多吃 2352 字符（占紫微视图 33%）。这里换成
    中文键、只留三个值，省一半，同时键名与锚点别名一致——
    模型不必在 `trine_branches` 和 `三方` 之间做一次翻译。
    """
    raw = palace.get("surrounded")
    if not isinstance(raw, dict):
        return None
    opposite = raw.get("opposite_name") or ""
    branch = raw.get("opposite_branch") or ""
    return {
        "三方": raw.get("trine_branches", ""),
        "四正": raw.get("four_branches", ""),
        "对宫": f"{opposite}（{branch}）" if opposite else branch,
    }


def _brightness_map(palace: dict) -> dict:
    """该宫星曜的亮度：{星名: 庙/旺/得/利/平/不/陷}。

    只收有值的。没有值的星不进表——"缺"本身就是信息，
    比塞一个编出来的"平"安全得多。
    """
    out: dict[str, str] = {}
    for star in (palace.get("major_stars") or []) + (palace.get("minor_stars") or []):
        name = star.get("name")
        value = star.get("brightness")
        if name and value:
            out[name] = value
    return out


def _tarot_texts_view(chart: dict) -> dict:
    """塔罗原文块：与流式页、报告页**同一份裁剪**（`texts_meta` + `display_block`）。

    为什么不在这里另拼一份：
    - `quote` 必须原样发出——截断就是把证据变成摘要（`reference.py` 模块说明第 1 条）；
    - `url` / `revision` / `keywords` 是溯源元信息，写手用不上，两个界面的展示形状
      也已经把它们丢掉了（`display_block` 的注释里写着理由）。写手看到的东西
      与读者看到的东西是同一份裁剪，才谈得上"照读者能核的方式引用"。

    盘里没有 `texts`（旧盘、手工构造的 chart）时按 `draw` 现算一遍：
    `texts_for()` 是纯函数，只读 `engine/tarot/data/waite-quotes.json`，
    不涉及"让模型自己回忆原文"。
    """
    from engine.tarot import reference as tarot_reference

    raw = chart.get("texts")
    if not isinstance(raw, dict) or not raw.get("cards"):
        raw = tarot_reference.texts_for(chart.get("draw") or {})
    return {
        **tarot_reference.texts_meta(raw),
        "available": bool(raw.get("available")),
        "cards": [tarot_reference.display_block(block) for block in raw.get("cards") or []],
    }


def prompt_view(kind: str, chart: dict) -> dict:
    """从排盘结果里裁出给模型看的视图。

    - **剔除 `normalized_input`**：里面含用户原始输入（可能带姓名等），模型不需要。
    - 大运只给前 5 步，控制 token，同时够解读当前阶段。
    """
    if kind == "bazi":
        dayun = chart.get("dayun", {}) or {}
        return {
            "ruleset": chart.get("ruleset"),
            "uncertainty": chart.get("uncertainty"),
            "calendar": chart.get("calendar"),
            "pillars": chart.get("pillars"),
            "wuxing_balance": chart.get("wuxing_balance"),
            "day_master_strength": chart.get("day_master_strength"),
            "pattern": chart.get("pattern"),
            "yongshen": chart.get("yongshen"),
            "dayun": {
                "direction": dayun.get("direction"),
                # 起运时刻的时分**原样继承出生时刻**（起运 = 出生 + 偏移），
                # 所以发全时间等于把校正后的出生时分再漏一次。解读只用到年月与起运岁数。
                "start_solar": (dayun.get("start_solar") or "")[:10],
                "start_offset": dayun.get("start_offset"),
                "list": (dayun.get("list") or [])[:5],
            },
            "liunian": chart.get("liunian"),
            "extra": chart.get("extra"),
            # 关系层与神煞：四柱之间发生了什么，以及按口诀查到的标记。
            # 神煞的 note 里写着"只作旁证"，这句必须跟着数据一起给模型，
            # 否则它会把一颗桃花当成婚姻结论的唯一依据。
            "relations": chart.get("relations"),
            "shensha": chart.get("shensha"),
            # 知识库：命中条目的读法、依据、反例。模型接线，不回忆。
            "knowledge": chart.get("knowledge"),
            **_solar_time_field(chart),
            "warnings": warnings_view(chart),
        }

    if kind == "tarot":
        from engine.tarot.meanings import describe

        cards = ((chart.get("draw") or {}).get("cards") or [])
        return {
            "ruleset": chart.get("ruleset"),
            "reproduce": chart.get("reproduce"),
            "draw": chart.get("draw"),
            # 位置语义：这一位在问什么 + 最常见的读偏。
            # 「交叉」不等于「对方的想法」、「潜力」不等于「保证成功」——这类定义
            # 是确定知识，不该让模型凭记忆复现（见 engine/tarot/spreads.py）。
            "positions": chart.get("positions") or [],
            "analysis": chart.get("analysis"),
            # 牌义底表：只给关键词，让模型的活变成"接线"而不是"回忆"。
            # 缺这张表的时候，牌义全靠模型自由发挥，等于抽牌结果没被约束。
            "meanings": [
                describe(c.get("card"), c.get("orientation"))
                for c in cards
                if c.get("card")
            ],
            # 原文与档位（P5-37 的 `build_tarot_draw.texts`）：quote 是 PKT 逐字原句，
            # provenance 是「原典直引 / 原典部分支持 / 本工具推演」三档（数据算出来的，
            # 不由写手打分）。此前这里只有 keywords + source，写手**从没见过原文**，
            # 于是"这张牌的牌义来自原典"只能靠它自己宣称（docs/62 §7）。
            "texts": _tarot_texts_view(chart),
            "warnings": chart.get("warnings"),
        }

    if kind == "ziwei":
        return {
            "ruleset": chart.get("ruleset"),
            "uncertainty": chart.get("uncertainty"),
            # 只发排盘真正用到的历法字段：农历三要素、年干支、时支。
            # 丢掉的是 `solar`（公历日期）与 `solar_for_palace`（内部换日标记）——
            # 紫微的十二宫由 农历月 + 时支 定，公历日期不参与任何一条规则，
            # 唯一的用处是让模型能把用户公历生日复述一遍，而报告头那行是程序生成的。
            # 注意：这不是匿名化——农历日期与时支本身就等于生辰，见 docs/17。
            "calendar": calendar_view(chart.get("calendar")),
            "core": chart.get("core"),
            "palaces": [
                {
                    "branch": p.get("branch"),
                    "name": p.get("name"),
                    "heavenly_stem": p.get("heavenly_stem"),
                    "is_body_palace": p.get("is_body_palace"),
                    "is_original_palace": p.get("is_original_palace"),
                    "major_stars": [s.get("name") for s in p.get("major_stars", [])],
                    "minor_stars": [s.get("name") for s in p.get("minor_stars", [])],
                    # 38 杂曜：年/月/日/时四系，全部由引擎安星（engine/ziwei/extras.py），
                    # 与 iztro 116 例逐宫对齐。杂曜不参与四化，因此只给名字。
                    "adjective_stars": [s.get("name") for s in p.get("adjective_stars", [])],
                    # 长生十二神与博士十二神：每宫各一颗，顺逆由性别与年干阴阳定。
                    "changsheng": p.get("changsheng"),
                    "boshi": p.get("boshi"),
                    # 将前/岁前十二神：每宫各一颗，**只按生年支定**（与性别时辰无关）。
                    # 模型容易把它们当成"今年的流年神煞"，两份 prompt 都点明了这一点。
                    "jiangqian": p.get("jiangqian"),
                    "suiqian": p.get("suiqian"),
                    # 亮度单独成一张小表：星名 → 亮度。没有值的星不出现
                    # （八颗辅星本盘不评，擎羊/陀罗部分宫位无值），
                    # 模型看到"不在表里"就知道不能给这颗星安亮度。
                    "brightness": _brightness_map(p),
                    "decadal": (p.get("decadal") or {}).get("range"),
                    # 三方四正由引擎算好（engine/ziwei/engine.py:_attach_surrounded）。
                    # 以前模型只能自己数 ±4/±6，算错了没人能发现——这里给它事实。
                    # 键名与锚点别名一一对应（三方/四正/对宫），省一层翻译。
                    "surrounded": _surrounded_view(p),
                }
                for p in chart.get("palaces", [])
            ],
            "sihua": chart.get("sihua"),
            "liunian": chart.get("liunian"),
            "dayun": chart.get("dayun"),
            # 知识库：命中条目的读法、依据、反例。模型接线，不回忆。
            "knowledge": chart.get("knowledge"),
            **_solar_time_field(chart),
            "warnings": warnings_view(chart),
        }

    if kind == "astro":
        return {
            "ruleset": chart.get("ruleset"),
            "uncertainty": chart.get("uncertainty"),
            # 刻意**不发** chart["input"]：那一块是出生日期/时刻/UTC/经纬度/**出生地名字**/性别。
            # 盘面（angles/houses/planets/aspects）已经是这些输入的全部推导结果，
            # 提示词与锚点表都不引用 input（verify.py 里没有任何 input 别名），
            # 报告头「出生」一行由 api/routes/report.py 从会话槽位生成，不靠模型抄写。
            # 发给第三方模型服务商只会多泄露一项身份信息，没有解读收益。
            "angles": {
                k: {"sign": v.get("sign"), "deg_in_sign": v.get("deg_in_sign")}
                for k, v in (chart.get("angles") or {}).items()
            },
            "houses": [
                {
                    "index": h.get("index"),
                    "sign": h.get("sign"),
                    "deg_in_sign": h.get("deg_in_sign"),
                    "ruler": h.get("ruler"),
                    "planets": h.get("planets"),
                }
                for h in chart.get("houses", [])
            ],
            "planets": chart.get("planets"),
            "nodes": [
                {k: n.get(k) for k in ("name", "sign", "deg_in_sign", "house")}
                for n in chart.get("nodes", [])
            ],
            "aspects": chart.get("aspects"),
            "balance": chart.get("balance"),
            # 知识库：命中条目的读法、依据、反例。与八字/紫微同一位置。
            # P5-81 起星盘也有这一层；漏发等于让写手继续凭记忆回忆。
            "knowledge": chart.get("knowledge"),
            "warnings": chart.get("warnings"),
        }

    raise EngineUnavailableError("prompt", f"不支持的解读类型：{kind}")


def build_messages(
    kind: str,
    chart: dict,
    *,
    extra_system: str = "",
    instruction: str | None = None,
) -> list[Message]:
    """组装消息。chart 为空时**直接失败**，不允许模型无盘解读。"""
    if not chart:
        raise EngineUnavailableError(
            "prompt", "缺少结构化排盘结果，不能生成解读（禁止让模型自行推算）"
        )
    if kind not in READING_KINDS:
        raise EngineUnavailableError("prompt", f"不支持的解读类型：{kind}")

    system = load_system_prompt(SYSTEM_PROMPT_FILE[kind], kinds=(kind,))
    if extra_system:
        system = system + "\n\n" + extra_system

    view = prompt_view(kind, chart)
    body = json.dumps(view, ensure_ascii=False, indent=2)
    label = {"bazi": "排盘结果", "tarot": "抽牌结果",
             "ziwei": "排盘结果", "astro": "排盘结果"}[kind]

    user = (
        f"## {label}（唯一数据源）\n"
        f"```json\n{body}\n```\n\n"
        f"{instruction or _DEFAULT_INSTRUCTION[kind]}"
    )
    return [Message("system", system), Message("user", user)]


def build_chat_messages(
    kind: str,
    chart: dict,
    history: list[Message],
    user_text: str,
) -> list[Message]:
    """追问模式：系统约束 + 追问追加约束 + 盘面上下文 + 历史 + 本轮问题。"""
    if not chart:
        raise EngineUnavailableError("prompt", "追问会话缺少盘面结果，无法继续")
    chat_append = load_prompt("chat_append.md")
    sys_msg = (load_system_prompt(SYSTEM_PROMPT_FILE[kind], kinds=(kind,))
               + "\n\n" + chat_append)

    view = prompt_view(kind, chart)
    context = (
        "## 盘面结果（唯一数据源，后续所有回答只能引用它）\n"
        f"```json\n{json.dumps(view, ensure_ascii=False, indent=2)}\n```"
    )
    return [Message("system", sys_msg), Message("user", context), *history, Message("user", user_text)]
