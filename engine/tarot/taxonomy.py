"""塔罗编号与牌组的**单一真源**。

为什么单独抽一个模块：编号此前有两份，而且两份不一致——

- `analysis.MAJOR_NUMBER` 是 0 基（愚者=0 … 世界=21），因为「对位牌」判定要
  `愚者0 + 世界21 == 21` 才成立；
- `meanings` 里写的是 `MAJORS.index(name) + 1`，于是愚者=1、世界=22。

同一份 JSON 里两种编号，模型照抄就会写「世界第 22 号」，而它自圆其说的
对位推理又依赖 0 基。这类矛盾不需要模型犯错就会产生，必须在数据层消掉。

## 采用的规矩

| 牌 | 编号 |
|---|---|
| 大阿卡纳 | 韦特原编号 **0–21**（愚者=0，魔术师=1，…，世界=21） |
| 小阿卡纳 Ace–十 | **1–10** |
| 宫廷牌（侍从/骑士/皇后/国王） | **不编号**（它们没有数序，给 11–14 只会被读成「11 号牌」） |

韦特 1910《The Pictorial Key to the Tarot》把愚者排在 0，世界排 21，
这是这套编号的外部依据；0 基同时也是本仓库 B1 对位判定的内部前提。
"""

from __future__ import annotations

from engine.tarot.vendor import tarot_draw as draw

# 大阿卡纳编号：0 基，愚者=0、世界=21
MAJOR_NUMBER: dict[str, int] = {name: i for i, name in enumerate(draw.MAJORS)}

# 宫廷牌：有角色，没有数序
COURT_RANKS: tuple[str, ...] = ("侍从", "骑士", "皇后", "国王")


def suit_of(card: str) -> str | None:
    """小阿卡纳的花色；大阿卡纳返回 None。"""
    return card[:2] if card[:2] in draw.SUITS else None


def rank_of(card: str) -> str | None:
    """小阿卡纳的点数/角色名；大阿卡纳返回 None。"""
    return card[2:] if card[:2] in draw.SUITS else None


def is_court(card: str) -> bool:
    return rank_of(card) in COURT_RANKS


def court_rank(card: str) -> str | None:
    """宫廷牌的角色名（侍从/骑士/皇后/国王）；非宫廷牌返回 None。"""
    rank = rank_of(card)
    return rank if rank in COURT_RANKS else None


def card_number(card: str) -> int | None:
    """牌的数字编号；宫廷牌与未知牌返回 None。

    None 而不是 0 或 11：调用方拿到 None 就会跳过这个字段，
    不会在 JSON 里留下一个能被误读成编号的值。
    """
    if card in MAJOR_NUMBER:
        return MAJOR_NUMBER[card]
    rank = rank_of(card)
    if rank is None or rank in COURT_RANKS:
        return None
    return draw.RANKS.index(rank) + 1
