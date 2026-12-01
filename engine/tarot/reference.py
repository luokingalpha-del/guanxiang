"""牌义底表的校对来源与取舍记录。

**校对底本**：A. E. Waite,《The Pictorial Key to the Tarot》(1910)，公版（作者 1942 年去世）。
用的是 Part III §2「四花色占卜义」与 §3「大阿卡纳占卜义」两节。

## 引文已入仓（P5-4 改了这条）

上一版这一段写的是「**没有把原文抄进仓库**，英文原文留在我本地的对照表里，不进 git」。
那句话现在**不成立**，所以整段重写——留在原地比错着更糟：

- 55 张 aligned 的牌，每张一条**逐字**英文引文，落在 `engine/tarot/data/waite-quotes.json`；
- 引文所在的校对页有快照：`engine/knowledge/data/canon/snapshots/waite-pictorial-key/`
  （5 份、123 个 Page 命名空间校对页），并进了 `snapshots.sha256`；
- 每条引文的 `quote_sha256` 由 `_tools/verify_waite_quotes.py` **离线**复算
  （去空白口径走 `canon.quote_sha256`，与中文侧同一条），引文还要能在
  **它自己那一页**的快照切片里 `in` 到。

为什么引文指向「校对页」而不是 `The Pictorial Key to the Tarot/Part 3`：那个主页面是
`<pages>` 转引壳，只有 497 字节，它的 revision 在一百多张校对页里任何一张被改时都**不变**。
拿它当引文坐标等于没有坐标——这是本批最大的一个坑，详见 `_tools/fetch_waite_quotes.py`。

## 三种状态各自声明了什么（别把三档混成一句「对得上」）

| 状态 | 张数 | 声称 | 引文 |
|---|---|---|---|
| `aligned` | 55 | 关键词的语义能在 PKT 该牌的正位条目里指到 | 有，且引文**支持**我们的读法 |
| `divergent` | 4 | 校过、明确不同、是**主动**选择现代读法（见 `DIVERGENT`） | 有，但引文是**反证**：数据里标 `alignment: "divergent"`，`note` 写「原文说的是另一回事」 |
| `adapted` | 19 | 关键词在 PKT 对应条目里**指不到**（`meanings.SOURCE_SELF` 且不在 `DIVERGENT`） | **一条都不许有**。给它配原典引文等于把自撰说成原典，校验工具会挡 |

`divergent` 的四张照引，是把反向写进数据而不是藏起来：引文在、坐标在、`note` 在，
读者一眼能看见「PKT 说的和我们读的不是一回事」。

## 「对得上」也不是一个数：`english_support`

`waite-quotes.json` 给每条引文标了 `strong` / `partial` / `weak` 三档，说明
**这句英文到底支持我们那条中文读法的哪一层**：

- `strong` 26 条：原句直接说了那个意思（如节制 = moderation / accommodation）；
- `partial` 21 条：支持一层，另一层来自画面或现代读法（如「被照顾」是女皇画面的事）；
- `weak` 12 条（含 4 张 divergent）：原句其实说的是另一回事。

这一栏是给自己留的反方证据。交付报告里点名了 8 张 aligned 的 `weak`：
战车、命运之轮、倒吊人、太阳、宝剑九、星币七、星币九、星币国王。

## 一条必须写下来的结论：PKT 的「逆位」不能当现代逆位的来源

逐张比对后发现，PKT 的 Reversed 段**大多不是正位的反面，也不是减弱**，而是"另有一种说法"：

- 太阳逆位：The same in a lesser sense.（同一件事，程度轻些）
- 女皇逆位：Light, truth, the unravelling of involved matters, public rejoicings.（几乎全是正面词）
- 星币Ace逆位：The evil side of wealth…; also great riches. In any case it shews prosperity.
- 宝剑三逆位：Mental alienation, error, loss, distraction, disorder, confusion.（比正位更糟）
- 圣杯二干脆**没有** Reversed 段。

所以 v1 的逆位口径（同一主题的内化 / 阻滞 / 过头）**不来自 PKT**，而是现代通行读法；
这一点必须在代码里写清楚，否则下一个人会以为我们在"按韦特原义"解释，而事实不是。
正位语义才是 PKT 真正能校的地方，`DIVERGENT` 记的就是那些**明确知道不同、仍然选择现代读法**的牌。
入仓的 55 条引文全部取自**正位**段落——逆位一句都没引（引了就等于说我们的逆位是从书里来的）。

## 那次校对实际改了什么

17 张牌的逆位关键词被改写：它们原先写成了正位的反义（"走出哀伤""化解冲突""松绑"），
既不符合本盘口径，也让牌阵读起来像许愿池。现在统一改成"同一主题的阻滞/内化/过头"。
"""

from __future__ import annotations

from engine.tarot import meanings
from engine.tarot.meanings import MEANINGS

SOURCE = {
    "work": "The Pictorial Key to the Tarot",
    "author": "A. E. Waite",
    "year": 1910,
    "license": "public domain（作者 1942 年去世）",
    "sections_used": "Part III §2（四花色占卜义）、§3（大阿卡纳占卜义）",
    "used_for": "正位语义对照",
    "not_used_for": "逆位语义（PKT 的 Reversed 多为「另有一种说法」，不是反义也不是减弱，见模块说明）",
    # P5-4 之前这里是 False（"照过但没抄进来"）。现在 55 条引文 + 校对页快照入仓，
    # 改 True 不是措辞问题：它决定"别人能不能不联网把这条引文复算一遍"。
    "text_stored_in_repo": True,
    "stored_where": "engine/tarot/data/waite-quotes.json（55 条逐字引文）"
                    "＋ engine/knowledge/data/canon/snapshots/waite-pictorial-key/（5 份快照、"
                    "123 个校对页）",
    "verified_by": "_tools/verify_waite_quotes.py（离线复算：引文能在它自己那一页的快照里 in 到、"
                   "quote_sha256 重算一致、revision 与页面账/ snapshot 分隔符一致；"
                   "快照 sha 由 _tools/hash_canon_snapshots.py 记账）",
    "what_is_quoted": "只引正位段的 Divinatory Meanings 原句；逆位段一句不引",
    "support_scale": "english_support 三档（strong / partial / weak）记「这句英文支持我们哪一层读法」，"
                     "weak 的 8 张 aligned 在模块说明里点名",
}

REVERSED_DOCTRINE = (
    "逆位 = 同一主题的内化、阻滞或过头；不写成正位的反义词，"
    "因为「问题已解决」式的逆位会让牌阵读起来像许愿池。"
)

# 与 PKT 正位口径明显不同、且是**主动**选择现代主流读法的牌。
# 不是"漏了没校"，是"校过、不同、记下理由"。
DIVERGENT: dict[str, str] = {
    "教皇": "PKT 正位首义是「婚姻、结盟、束缚、奴役」，现代主流读作「规则、传统、求教」；"
            "本盘用后者（问事业/选择时前者没有落点）。",
    "星星": "PKT 正位自身两说：一说「损失、被弃、盗劫」，一说「希望与光明前景」；取后者。",
    "宝剑皇后": "PKT 正位是「寡居、女性的悲伤、不育、哀悼」，带强烈的维多利亚式人身指向；"
                "取现代「理性、边界清晰、一针见血」。",
    "宝剑Ace": "PKT 以「力量、征服、过度」为主；现代主流读作「看清真相、一句话点破」；取后者。",
}

# 逆位无从对照的牌：PKT 没有 Reversed 段，逆位关键词属自定，需单独说明。
NO_REFERENCE_REVERSED: dict[str, str] = {
    "圣杯二": "PKT 的圣杯二没有 Reversed 段，逆位关键词（失衡/猜疑/疏远）是本盘自定。",
}


def alignment(card: str) -> dict:
    """给单张牌一个可审计的校对结论。

    三档，判据全部来自数据而不是印象：

    - `divergent`：`DIVERGENT` 里点名的牌——校过、明确不同、留了取舍理由；
    - `adapted`：P4-5 逐张复核后落在 `self-authored` 的牌——关键词在 PKT 对应条目里
      **指不到**（或者只对得上画面描述，而画面描述不是 Waite 的判断）。这一档是本轮新增的：
      旧版把这类牌一律报成 "aligned / 与 PKT 正位语义同向"，那是在没有逐张对照时
      做出的乐观判断，而 P4-5 复核发现 23 张并不成立。**"没记进 DIVERGENT" ≠ "同向"**，
      所以两个状态必须分开——统一报 aligned 会让覆盖表看起来比实际干净。
    - `aligned`：关键词能在 PKT 正位对应条目里指到。

    P5-4 之后，`aligned` 与 `divergent` 都有逐字引文（见 `waite-quotes.json`），
    `adapted` 一条都没有——这三档现在不只是标签，各有一条可复算的数据形态。
    """
    if card not in MEANINGS:
        return {"card": card, "status": "unknown", "note": "牌名不在底表里"}
    if card in DIVERGENT:
        return {"card": card, "status": "divergent", "note": DIVERGENT[card]}
    if meanings.source_of(card) == meanings.SOURCE_SELF:
        return {"card": card, "status": "adapted",
                "note": "本盘取现代读法：关键词在 PKT 对应条目里指不到"
                        "（P4-5 逐张复核，逐条理由见 meanings.SELF_AUTHORED_WHY）"}
    return {"card": card, "status": "aligned",
            "note": "关键词能在 PKT 正位对应条目里指到"}


def coverage() -> dict:
    """覆盖表：三档必须相加等于 78，缺一档就等于把"没核对"算成了"核对过"。"""
    total = len(MEANINGS)
    divergent = [c for c in MEANINGS if c in DIVERGENT]
    adapted = [c for c in MEANINGS
               if c not in DIVERGENT and meanings.source_of(c) == meanings.SOURCE_SELF]
    unknown = [c for c in DIVERGENT if c not in MEANINGS]
    return {
        "total": total,
        "aligned": total - len(divergent) - len(adapted),
        "divergent": len(divergent),
        "adapted": len(adapted),
        "divergent_cards": sorted(divergent),
        "adapted_cards": sorted(adapted),
        "unknown_cards": unknown,
    }
