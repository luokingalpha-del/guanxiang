"""牌义底表的校对来源与取舍记录。

**校对底本**：A. E. Waite,《The Pictorial Key to the Tarot》(1910)，公版（作者 1942 年去世）。
用的是 Part III §2「四花色占卜义」与 §3「大阿卡纳占卜义」两节。
**没有把原文抄进仓库**：这里只记录"校对后怎么判"，英文原文留在我本地的对照表里，不进 git。
理由有两条——公版归公版，维基文库的转写页可能另有 CC BY-SA；而我们要的是自己的中文口径，不是译文。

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

## 那次校对实际改了什么

17 张牌的逆位关键词被改写：它们原先写成了正位的反义（"走出哀伤""化解冲突""松绑"），
既不符合本盘口径，也让牌阵读起来像许愿池。现在统一改成"同一主题的阻滞/内化/过头"。
"""

from __future__ import annotations

from engine.tarot.meanings import MEANINGS

SOURCE = {
    "work": "The Pictorial Key to the Tarot",
    "author": "A. E. Waite",
    "year": 1910,
    "license": "public domain（作者 1942 年去世）",
    "sections_used": "Part III §2（四花色占卜义）、§3（大阿卡纳占卜义）",
    "used_for": "正位语义对照",
    "not_used_for": "逆位语义（PKT 的 Reversed 多为「另有一种说法」，不是反义也不是减弱，见模块说明）",
    "text_stored_in_repo": False,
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
    """给单张牌一个可审计的校对结论。"""
    if card not in MEANINGS:
        return {"card": card, "status": "unknown", "note": "牌名不在底表里"}
    if card in DIVERGENT:
        return {"card": card, "status": "divergent", "note": DIVERGENT[card]}
    return {"card": card, "status": "aligned", "note": "与 PKT 正位语义同向"}


def coverage() -> dict:
    total = len(MEANINGS)
    divergent = [c for c in MEANINGS if c in DIVERGENT]
    unknown = [c for c in DIVERGENT if c not in MEANINGS]
    return {
        "total": total,
        "aligned": total - len(divergent),
        "divergent": len(divergent),
        "divergent_cards": sorted(divergent),
        "unknown_cards": unknown,
    }
