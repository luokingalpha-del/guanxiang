"""合盘（P5）：把两个人的盘放在一起做**确定性交叉计算**。

这个包只做一件事：算"两张盘合在一起时几何与关系上确定成立的东西"——
日主生克、地支六合冲害刑、跨盘相位、元素分布差、夫妻宫与命宫的对应。
它**不打分、不写合婚断语、不给婚期**，理由见 `RULESET["not_computed"]` 与 docs/35。

为什么另起一个包而不塞进 `engine/fusion`：fusion 是"一个人的三套体系合参"
（八字＋紫微＋星盘互相印证），合盘是"两个人、每套体系各自交叉"。
两者输入数量不同、可信度口径不同（合参是同一人的三个侧面，合盘是两个独立样本），
混在一起会让人误以为"合参＝合婚"，那是两个完全不同的产品承诺。
"""

from __future__ import annotations

from engine.synastry.engine import RULESET, build_synastry
from engine.synastry.zodiac import (
    build_zodiac_synastry,
    summary_line as zodiac_summary_line,
)

__all__ = ["RULESET", "build_synastry", "build_zodiac_synastry",
           "zodiac_summary_line"]
