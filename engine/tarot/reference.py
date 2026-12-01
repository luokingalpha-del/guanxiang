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
| `aligned` | 54 | 关键词的语义能在 PKT 该牌的正位条目里指到 | 有，且引文**支持**我们的读法（但支持强弱另分三档，见下节） |
| `divergent` | 5 | 校过、明确不同、是**主动**选择现代读法（见 `DIVERGENT`） | 有，但引文是**反证**：数据里标 `alignment: "divergent"`，`note` 写「原文说的是另一回事」 |
| `adapted` | 19 | 关键词在 PKT 对应条目里**指不到**（`meanings.SOURCE_SELF` 且不在 `DIVERGENT`） | **一条都不许有**。给它配原典引文等于把自撰说成原典，校验工具会挡 |

`divergent` 的五张照引，是把反向写进数据而不是藏起来：引文在、坐标在、`note` 在，
读者一眼能看见「PKT 说的和我们读的不是一回事」。

## 「对得上」也不是一个数：`english_support`

`waite-quotes.json` 给每条引文标了 `strong` / `partial` / `weak` 三档，说明
**这句英文到底支持我们那条中文读法的哪一层**：

- `strong` 26 条：原句直接说了那个意思（如节制 = moderation / accommodation）；
- `partial` 21 条：支持一层，另一层来自画面或现代读法（如「被照顾」是女皇画面的事）；
- `weak` 12 条（7 张 aligned + 5 张 divergent）：原句其实说的是另一回事。

`weak` 的 7 张 aligned 是：战车、命运之轮、倒吊人、太阳、星币七、星币九、星币国王。
**宝剑九原本也在这份名单里，现在升成了 `divergent`**——因为它的差距不是"支持弱"，
是"方向相反"：PKT 说 `Death, failure, miscarriage, delay, deception, disappointment,
despair`（事情坏了），我们读的是「失眠、过度担忧、内耗」（当事人睡不着）。
把它留在 `weak` 里等于用"支持较弱"这种温和的说法盖住一个反向结论。

## 读法出处三档（`provenance`，2026-12-01 用户拍板）

`english_support` 说的是"这句英文支持我们哪一层"，但它不是**对外**该用的档位：
读者看到的是一句中文读法，他需要知道的是"这句话是原典给的，还是本工具推的"。
所以再降一层，得到三档，且**判据只有数据**：

| `provenance` | 什么时候 | 张数 |
|---|---|---|
| `原典直引` | `aligned` 且 `english_support == "strong"` | 26 |
| `原典部分支持` | `aligned` 且 `english_support == "partial"` | 21 |
| `本工具推演` | `weak`（无论 aligned 还是 divergent）或 `adapted` | 31 |

**为什么要把 `weak` 也算「本工具推演」**：引文是真的，但引文不支持那句读法。
这时读法的真实来源是画面、现代通行讲法或我们自己，不是 PKT。继续标"原典支持"，
等于让一份 34 字的引文替一句它没说过的话作保——这正是本项目反复要挡的那种"看起来有据"。

这一档是**算出来的**，不是手写的标签：`provenance()` 只读数据（`alignment` +
`english_support`），所以改了引文或档位，它自己会跟着变，没人能"顺手"把它调好看。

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
    # P5-4 把它标成 `aligned` + `english_support: weak`，理由是"差距大但还没到反向"。
    # 2026-12-01 复核后改判：PKT 的原句是 Death, failure, miscarriage, delay, deception,
    # disappointment, despair —— 讲**事情坏了**；我们读的是「失眠、过度担忧、内耗」——
    # 讲**当事人睡不着**。这不是支持弱，是主语和方向都换了：一个说外境，一个说内耗。
    # 留在 aligned 里，等于用"支持较弱"盖住一个反向结论，所以升 divergent。
    "宝剑九": "PKT 正位是「Death, failure, miscarriage, delay, deception, disappointment, "
              "despair」（事情坏了：死亡、失败、小产、延误、欺骗、失望、绝望）；"
              "本盘读「失眠、过度担忧、内耗」（当事人睡不着、内耗自伤）——主语与方向都不同。"
              "取现代读法，并把反向写进数据（`alignment: divergent`）。",
}

# 读法出处的三档标签（2026-12-01 用户拍板：weak/divergent 一律不声称原典支持）
LABEL_VERBATIM = "原典直引"
LABEL_PARTIAL = "原典部分支持"
LABEL_SELF = "本工具推演"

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


def _quotes_index() -> dict:
    """读引文账（`engine/tarot/data/waite-quotes.json`）。

    为什么在这里读而不是在 `meanings.py` 里读：这张表是**校对产物**，不是牌义底表。
    牌义（78 张关键词）在任何情况下都要能出，引文账缺了只该让"出处档位"降级，
    不该让整个塔罗板块炸掉。所以这里对缺文件/缺牌一律按"没有引文"处理，
    再由 `tests/test_tarot_quotes.py` 去红——测试负责严格，运行时代码负责不崩。
    """
    global _QUOTES_CACHE
    if _QUOTES_CACHE is None:
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parent / "data" / "waite-quotes.json"
        try:
            _QUOTES_CACHE = json.loads(path.read_text(encoding="utf-8")).get("cards") or {}
        except (OSError, ValueError):
            _QUOTES_CACHE = {}
    return _QUOTES_CACHE


_QUOTES_CACHE: dict | None = None


def quote_coordinate(card: str) -> dict:
    """这张牌**逐字引文**的坐标：校对页、章节、引文本身、以及它支持到哪一层。

    为什么要有这个公开出口：引文账（`_quotes_index()`）是校对产物，但"这张牌的引文落在
    哪一页、支持到什么程度"是**对外要回答的问题**（报告层要点名，出处协议
    `engine.knowledge.provenance` 要按页记落点）。让调用方自己去摸私有缓存，
    等于把内部形状当接口，下次改缓存结构就会在两处各炸一次。

    没有引文的牌返回空字段——不是"取不到"，是这张牌本来就没有引文（`adapted`）。
    """
    entry = _quotes_index().get(card) or {}
    return {
        "page": str(entry.get("page") or ""),
        "section": str(entry.get("section") or ""),
        "url": str(entry.get("url") or ""),
        "revision": entry.get("revision", ""),
        "quote": str(entry.get("quote") or ""),
        "english_support": str(entry.get("english_support") or ""),
    }


def provenance(card: str) -> dict:
    """这张牌的**中文读法**是谁给的：原典直引 / 原典部分支持 / 本工具推演。

    判据全是数据，没有印象分（见模块说明那一节）：

    - `divergent` → 本工具推演（引文是反证，不是依据）；
    - `adapted`（关键词在 PKT 里指不到）→ 本工具推演；
    - `aligned` + `english_support: strong` → 原典直引；
    - `aligned` + `partial` → 原典部分支持；
    - `aligned` + `weak` → **本工具推演**（引文是真的，但不支持这句读法）。

    为什么最后一条要这么狠：引文 `in` 得到只证明**没被篡改**，不证明**同向**。
    把"引文真、方向不同"标成"原典支持"，就是拿一句它没说过的话给读法作保。
    """
    entry = alignment(card)
    status = entry["status"]
    support = (_quotes_index().get(card) or {}).get("english_support")
    if status in ("divergent", "adaptive") or status == "adapted" or status == "unknown":
        # P5-15 之后 adapted 也有引文了，所以"没有原典支撑"这句话不能一律照说：
        # `partial` 的牌是"原句只支持其中一层"，`weak` 的牌才是"原句说的是另一回事"。
        # 档位一样（都是本盘自撰，因为 P4-5 的门槛是三个关键词至少两个能指到），
        # 但理由必须说实话，否则读者点开引文会看到与说明相反的东西。
        if status == "adapted" and support == "partial":
            return {"card": card, "provenance": LABEL_SELF, "why":
                    "校对状态 adapted：原句只支持其中一层，其余来自画面与现代读法；"
                    "按「至少两个关键词可指到」的门槛仍算本盘自撰"}
        if status == "adapted" and support == "weak":
            return {"card": card, "provenance": LABEL_SELF, "why":
                    "校对状态 adapted：原句讲的是另一回事（引文照留，便于读者自己对照），"
                    "读法出自本盘"}
        return {"card": card, "provenance": LABEL_SELF, "why":
                f"校对状态 {status}：关键词没有原典支撑（或原典反着说），读法出自本盘"}
    if support == "strong":
        return {"card": card, "provenance": LABEL_VERBATIM, "why":
                "原句直接说了这句读法的意思"}
    if support == "partial":
        return {"card": card, "provenance": LABEL_PARTIAL, "why":
                "原句支持其中一层，另一层来自画面或现代读法"}
    return {"card": card, "provenance": LABEL_SELF, "why":
            f"english_support={support!r}：原句说的是另一回事，读法出自本盘"}


def provenance_counts() -> dict:
    """三档张数（78 张全算）。给报告与测试用，避免各处各算一遍。"""
    counts = {LABEL_VERBATIM: 0, LABEL_PARTIAL: 0, LABEL_SELF: 0}
    for card in MEANINGS:
        counts[provenance(card)["provenance"]] += 1
    return counts
