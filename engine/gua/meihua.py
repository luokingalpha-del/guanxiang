"""梅花易数：取卦、互卦、变卦、体用生克。

**只做确定性计算**：给定取数规则，卦是唯一解；同一份起卦记录重算必须逐字节一致
（tests/test_gua.py 有"重算两次相同"的用例）。解读不在这里。

三条取卦路径：
- 时间卦（梅花本门）：农历年支序 + 农历月 + 农历日 + 时支序；
- 数字卦：用户给的数；
- 摇卦：六次记录（六爻式记录法，见 docs/50 §5.1——起卦方式与解读体系来源不同时，
  声明卡必须分开写）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from engine.gua.constants import (
    TRIGRAM_BY_BITS,
    TRIGRAM_BY_NUMBER,
    TRIGRAMS,
    generates,
    hexagram_by_pair,
    line_label,
    overcomes,
)

MODULUS_TRIGRAM = 8
MODULUS_MOVING = 6


@dataclass(frozen=True)
class Trigram:
    name: str
    bits: tuple[int, int, int]      # 自下而上
    element: str
    image: str
    number: int

    def to_dict(self) -> dict:
        return {"name": self.name, "element": self.element, "image": self.image,
                "number": self.number, "bits": "".join(str(bit) for bit in self.bits)}


@dataclass(frozen=True)
class Hexagram:
    number: int
    name: str
    upper: Trigram
    lower: Trigram
    lines: tuple[int, ...]           # 六爻自下而上，1 阳 0 阴

    @property
    def symbol(self) -> str:
        return f"{self.upper.name}{self.lower.name}卦"

    @property
    def full(self) -> str:
        """通行叫法：上卦象 + 下卦象 + 卦名，如「火雷噬嗑」。"""
        return f"{self.upper.image}{self.lower.image}{self.name}"

    def to_dict(self) -> dict:
        return {
            "number": self.number, "name": self.name, "full": self.full,
            "upper": self.upper.to_dict(), "lower": self.lower.to_dict(),
            "lines": "".join(str(bit) for bit in self.lines),
        }


def _trigram(name: str) -> Trigram:
    row = TRIGRAMS[name]
    return Trigram(name=name, bits=tuple(row["bits"]), element=row["element"],
                   image=row["image"], number=row["number"])


def _trigram_from_bits(bits: Sequence[int]) -> Trigram:
    return _trigram(TRIGRAM_BY_BITS[tuple(bits)])


def _trigram_from_number(number: int) -> Trigram:
    return _trigram(TRIGRAM_BY_NUMBER[number])


def hexagram_from_lines(lines: Sequence[int]) -> Hexagram:
    """六爻（自下而上）→ 卦。"""
    if len(lines) != 6:
        raise ValueError(f"六爻需要 6 个值，收到 {len(lines)}")
    if any(bit not in (0, 1) for bit in lines):
        raise ValueError("爻只能是 0（阴）或 1（阳）")
    lower = _trigram_from_bits(lines[0:3])
    upper = _trigram_from_bits(lines[3:6])
    entry = hexagram_by_pair(upper.name, lower.name)
    return Hexagram(number=entry["number"], name=entry["name"], upper=upper, lower=lower,
                    lines=tuple(lines))


def hexagram_from_trigrams(upper: Trigram, lower: Trigram) -> Hexagram:
    return hexagram_from_lines(lower.bits + upper.bits)


# --- 三条起卦路径 ---------------------------------------------------------

def time_hexagram(*, year_branch_seq: int, lunar_month: int, lunar_day: int,
                  hour_branch_seq: int) -> tuple[Hexagram, int]:
    """梅花时间卦。

    上卦 =（年支序 + 月 + 日）% 8；下卦 =（年支序 + 月 + 日 + 时支序）% 8；动爻同数 % 6。
    余 0 取满数（8 / 6）——这一步不是"取整方便"，是规则本身，写错会让整盘偏一位。
    """
    base = year_branch_seq + lunar_month + lunar_day
    upper_number = base % MODULUS_TRIGRAM or MODULUS_TRIGRAM
    lower_number = (base + hour_branch_seq) % MODULUS_TRIGRAM or MODULUS_TRIGRAM
    moving = (base + hour_branch_seq) % MODULUS_MOVING or MODULUS_MOVING
    hexagram = hexagram_from_trigrams(_trigram_from_number(upper_number),
                                      _trigram_from_number(lower_number))
    return hexagram, moving


def number_hexagram(first: int, second: int, third: int | None = None) -> tuple[Hexagram, int]:
    """数字卦：上卦 %8、下卦 %8、动爻 %6。

    给了第三个数就把它并进动爻（余数同源，规则写进声明卡），不给则用两数之和。
    负数先取绝对值再取余——"报数 -3" 这种输入不该把整卦算成别的东西。
    """
    left, right = abs(int(first)), abs(int(second))
    upper_number = left % MODULUS_TRIGRAM or MODULUS_TRIGRAM
    lower_number = right % MODULUS_TRIGRAM or MODULUS_TRIGRAM
    seed = left + right + (abs(int(third)) if third is not None else 0)
    moving = seed % MODULUS_MOVING or MODULUS_MOVING
    hexagram = hexagram_from_trigrams(_trigram_from_number(upper_number),
                                      _trigram_from_number(lower_number))
    return hexagram, moving


def throws_hexagram(values: Sequence[int]) -> tuple[Hexagram, list[int]]:
    """摇卦：六次结果（6 老阴 / 7 少阳 / 8 少阴 / 9 老阳），自下而上。"""
    if len(values) != 6:
        raise ValueError(f"摇卦需要 6 次结果，收到 {len(values)}")
    if any(value not in (6, 7, 8, 9) for value in values):
        raise ValueError("每次结果只能是 6/7/8/9（老阴/少阳/少阴/老阳）")
    lines = [1 if value in (7, 9) else 0 for value in values]
    moving = [index + 1 for index, value in enumerate(values) if value in (6, 9)]
    return hexagram_from_lines(lines), moving


# --- 互卦 / 变卦 ----------------------------------------------------------

def mutual_hexagram(hexagram: Hexagram) -> Hexagram:
    """互卦：下卦取 2·3·4 爻，上卦取 3·4·5 爻（爻位自下而上编号 1–6）。"""
    lines = hexagram.lines
    lower = lines[1:4]
    upper = lines[2:5]
    return hexagram_from_lines(tuple(lower) + tuple(upper))


def changed_hexagram(hexagram: Hexagram, moving: Sequence[int]) -> Hexagram | None:
    """变卦：动爻阴阳互换。无动爻（六爻静卦）返回 None，不假装有变卦。"""
    if not moving:
        return None
    lines = list(hexagram.lines)
    for position in moving:
        if position < 1 or position > 6:
            raise ValueError(f"动爻位置必须在 1–6，收到 {position}")
        lines[position - 1] = 1 - lines[position - 1]
    return hexagram_from_lines(lines)


def moving_labels(hexagram: Hexagram, moving: Sequence[int]) -> list[str]:
    return [line_label(position, bool(hexagram.lines[position - 1])) for position in sorted(moving)]


def describe(hexagram: Hexagram) -> dict:
    """六爻逐爻的可读串：位置上、阴阳、画法。界面与折叠区共用。"""
    return {
        "label": f"第{hexagram.number}卦 {hexagram.name}（{hexagram.full}）",
        "lines": [
            {"position": index + 1,
             "label": line_label(index + 1, bool(hexagram.lines[index])),
             "yang": bool(hexagram.lines[index])}
            for index in range(6)
        ],
    }


# --- 体用 -----------------------------------------------------------------

RELATION_TONE: dict[str, dict[str, str]] = {
    "比和": {"kind": "比和", "leaning": "顺势", "gloss": "同气相求，先按现有节奏走，不必硬改"},
    "用生体": {"kind": "用生体", "leaning": "顺势", "gloss": "外部在给你递东西，可以借力推进"},
    "体生用": {"kind": "体生用", "leaning": "宜先观察", "gloss": "你在往外给，先看清回馈再加大投入"},
    "体克用": {"kind": "体克用", "leaning": "适合沟通", "gloss": "你占主动但费劲，摊开来谈比硬推省力"},
    "用克体": {"kind": "用克体", "leaning": "需谨慎", "gloss": "外部条件在压你，宜等一等再动"},
}


def relation_between(body_element: str, use_element: str) -> dict:
    if body_element == use_element:
        return dict(RELATION_TONE["比和"])
    if generates(use_element, body_element):
        return dict(RELATION_TONE["用生体"])
    if generates(body_element, use_element):
        return dict(RELATION_TONE["体生用"])
    if overcomes(body_element, use_element):
        return dict(RELATION_TONE["体克用"])
    if overcomes(use_element, body_element):
        return dict(RELATION_TONE["用克体"])
    raise AssertionError(f"五行关系未覆盖：{body_element} / {use_element}")  # pragma: no cover


def body_use(hexagram: Hexagram, moving: Sequence[int]) -> dict:
    """动者为用、静者为体。

    单动爻是标准情形；**两个以上动爻时体用不专**——上下卦都动就没有"静者为体"可言。
    这时取上卦为体、下卦为用，并把 `uncertain=True` 写出来，由边界层去说明，
    不要静默给一个看起来确定的结论。
    """
    moving = list(moving)
    if not moving:
        # 六爻静卦：无动爻 → 体用无从取。仍然给出两卦五行，但明确标"不专"。
        relation = relation_between(hexagram.upper.element, hexagram.lower.element)
        return {"body": hexagram.upper.to_dict(), "use": hexagram.lower.to_dict(),
                "relation": relation, "uncertain": True,
                "reason": "六爻皆静，没有动爻，梅花体用取法不适用；此处按上体下用列出五行关系，仅作参考"}
    in_lower = [position for position in moving if position <= 3]
    in_upper = [position for position in moving if position >= 4]
    if in_lower and in_upper:
        body, use = hexagram.upper, hexagram.lower
        uncertain, reason = True, "上下卦都有动爻，体用不专；此处取上体下用"
    elif in_lower:
        body, use = hexagram.upper, hexagram.lower
        uncertain, reason = False, "动爻在下卦，下卦为用、上卦为体"
    else:
        body, use = hexagram.lower, hexagram.upper
        uncertain, reason = False, "动爻在上卦，上卦为用、下卦为体"
    relation = relation_between(body.element, use.element)
    return {"body": body.to_dict(), "use": use.to_dict(), "relation": relation,
            "uncertain": uncertain, "reason": reason}


@dataclass
class Cast:
    """一次起卦的全部确定性结果（不含任何解读文字）。"""
    hexagram: Hexagram
    moving: list[int] = field(default_factory=list)
    mutual: Hexagram | None = None
    changed: Hexagram | None = None
    body_use: dict = field(default_factory=dict)

    @property
    def moving_labels(self) -> list[str]:
        return moving_labels(self.hexagram, self.moving)

    def to_dict(self) -> dict:
        return {
            "primary": self.hexagram.to_dict(),
            "primary_text": self.hexagram.full,
            "moving": list(self.moving),
            "moving_labels": self.moving_labels,
            "mutual": self.mutual.to_dict() if self.mutual else None,
            "changed": self.changed.to_dict() if self.changed else None,
            "lines": describe(self.hexagram)["lines"],
            "body_use": self.body_use,
        }


def build_cast(hexagram: Hexagram, moving: int | Sequence[int]) -> Cast:
    """`moving` 允许传单个动爻（时间卦/数字卦）或一串（摇卦）。"""
    moving = [moving] if isinstance(moving, int) else list(moving)
    return Cast(hexagram=hexagram, moving=sorted(moving),
                mutual=mutual_hexagram(hexagram),
                changed=changed_hexagram(hexagram, moving),
                body_use=body_use(hexagram, moving))
