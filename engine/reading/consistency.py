"""跨次一致性：同一张盘，几次解读给出的盘面事实必须一致。

为什么这是最该被自动化的指标（用户 2026-11-26 第七点）
----------------------------------------------------
"准不准"没有外部真值，也没法用单一主观评分衡量；但**同一张盘两次解读说出两个不同的
日主强弱**，是用户可以当场发现、并且会立刻摧毁信任的错误。它不依赖用户主观判断，
可以在产品层面持续监控。

定义（刻意窄）
--------------
只比对**正文锚点里带值的那部分**（`[八字.日主.强弱=身弱]` 的 `身弱`）：
- 锚点值来自确定性引擎，同一个盘必须恒定。
- 措辞不同（"较吃力" vs "偏紧"）不算冲突——那不是事实层。
- 没带 `=` 的锚点（只指路不给值）不参与：它没有可比的断言。

三类结论（**列表值必须分三类，否则全是误报**）
-----------------------------------------------
闸门对列表值用子集判定（`wanted <= items`，见 `verify._value_matches`），
所以「夫妻宫辅星=火星」与「夫妻宫辅星=禄存,天马,火星」**不是矛盾**，是详略不同。
真跑测第一次就撞上这个坑：`神煞.absent` 一轮列 3 个、另一轮列 5 个，被旧算法判成冲突。

- `consistent`：值相同（`水,木` 与 `木,水` 视为同一个值，顺序不是信息）
- `partial`：有交集但不等 → **信息量差异**，不是矛盾，单独计数
- `conflict`：**没有交集** → 真矛盾（一轮说身强、一轮说身弱）
"""

from __future__ import annotations

import re

from engine.reading.verify import ANCHOR_RE


def _normalise(value: str) -> frozenset[str]:
    """把锚点值拆成可比集合：`水,木` == `木,水`；空白与全角逗号一并归一。"""
    parts = re.split(r"[,，、/\s]+", (value or "").strip())
    return frozenset(p for p in parts if p)


def anchor_claims(text: str) -> dict[str, set[str]]:
    """抽出一段文本里的 `字段 → 声称值`（只收带 `=` 的锚点）。"""
    claims: dict[str, set[str]] = {}
    for match in ANCHOR_RE.finditer(text or ""):
        body = match.group(2)
        if "=" not in body:
            continue
        key, value = body.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or not value:
            continue
        claims.setdefault(key, set()).add(value)
    return claims


def _compare(texts: list[str]) -> dict[str, dict]:
    """逐字段比较各轮的声称值，分成 一致 / 详略不同 / 真矛盾。"""
    seen: dict[str, dict[frozenset[str], str]] = {}
    for text in texts:
        for key, values in anchor_claims(text).items():
            for value in values:
                seen.setdefault(key, {})[_normalise(value)] = value

    out: dict[str, dict] = {}
    for key, variants in seen.items():
        sets = list(variants)
        if len(sets) == 1:
            out[key] = {"state": "consistent", "values": [variants[sets[0]]]}
            continue
        common = set(sets[0]).intersection(*sets[1:])
        # 展示顺序：短的在前（读者先看到"某轮只提了一个"，再看"另一轮提了三个"）
        ordered = [variants[s] for s in sorted(sets, key=lambda s: (len(s), sorted(s)))]
        out[key] = {"state": "partial" if common else "conflict", "values": ordered}
    return out


def conflicts(texts: list[str]) -> dict[str, list[str]]:
    """真矛盾（无交集）的字段。"""
    return {k: v["values"] for k, v in _compare(texts).items() if v["state"] == "conflict"}


def partial(texts: list[str]) -> dict[str, list[str]]:
    """详略不同（有交集但不等）的字段——不是错，是信息量差异。"""
    return {k: v["values"] for k, v in _compare(texts).items() if v["state"] == "partial"}


def report(texts: list[str]) -> dict:
    """一份可放进监控面板的摘要。"""
    compared = _compare(texts)
    bad = {k: v["values"] for k, v in compared.items() if v["state"] == "conflict"}
    diff = {k: v["values"] for k, v in compared.items() if v["state"] == "partial"}
    return {
        "runs": len(texts),
        "anchor_keys": len(compared),
        "consistent_keys": len(compared) - len(bad) - len(diff),
        "partial_keys": len(diff),
        "conflict_keys": len(bad),
        "conflicts": bad,
        "partial": diff,
        # 单人一次跑不出冲突时，"0/0" 不说明任何事——如实标出来
        "verdict": ("no_anchors" if not compared else
                    "conflict" if bad else "consistent"),
    }
