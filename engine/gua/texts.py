"""《周易》原文（卦辞/爻辞）——只读数据层。

数据来源：维基文库《周易》逐卦子页，抓取日期 2026-11-30，公有领域（先秦典籍）。
**单一来源、未做第二版本逐字对校**，这是本数据最大的可信度边界，
所以在 `disputed` 里明确列出已知的字句存疑处，并一路传到 `uncertain`。

为什么不用现成卦辞库：那些库多半带现代译注（有版权），而且它们的释义会让
解读滑向"通用卦辞文案"——正是规范里第一条禁项。这里只放原文，
生活语言的翻译交给模型，并要求它把"象"和"事"对起来。

为什么不把卦辞写成锚点：卦辞长度可达 40+ 字，锚点值只能短标量；
硬做成锚点会让"核对"变成"逐字比对长句"，误报率远高于准确性。
锚点只用于结构（本卦/动爻/互卦/变卦/体用），原文放在 `texts` 里供模型引用。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "yijing.json"


@lru_cache(maxsize=1)
def _payload() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _by_name() -> dict[str, dict]:
    return {item["name"]: item for item in _payload().get("hexagrams") or []}


def source_note() -> str:
    """给边界层用的一句话：这份原文哪来的、有什么局限。"""
    payload = _payload()
    return payload.get("edition_note") or ""


def disputed(name: str) -> list[str]:
    return list((_payload().get("disputed") or {}).get(name) or [])


def entry(name: str) -> dict | None:
    """按卦名取原文；表里没有就返回 None（不猜、不补）。"""
    return _by_name().get(name)


def hexagram_names() -> tuple[str, ...]:
    """全部卦名（数据文件次序，即通行卦序）。

    为什么要这个出口：出处协议（`engine.knowledge.provenance`）要**逐卦**问
    "这一卦的原文坐标在不在手上"，而逐卦清单只能从数据层来——
    让协议层自己去读 `yijing.json` 的形状，等于把数据文件的内部结构当接口。
    """
    return tuple(item["name"] for item in _payload().get("hexagrams") or [])


def line_texts(name: str, positions: list[int] | None = None) -> list[dict]:
    """取爻辞。`positions` 是动爻位置（1–6，自下而上）；不给就返回全部。

    爻辞数组里乾/坤有第 7 项（用九/用六），那一条不属于任何单个动爻，
    只在动爻本身就是第 6 爻时作为补充提示出现——这里不自动加，交给调用方判断，
    因为"用九"是否适用是读法问题，不是取数问题。
    """
    item = entry(name)
    if not item:
        return []
    lines = list(item.get("lines") or [])
    if positions is None:
        return [{"position": index + 1, "text": text}
                for index, text in enumerate(lines) if index < 6]
    out = []
    for position in sorted(positions):
        if 1 <= position <= len(lines):
            out.append({"position": position, "text": lines[position - 1]})
    return out


def for_cast(hexagram_name: str, moving: list[int]) -> dict:
    """一次起卦要用的原文：本卦卦辞 + 动爻爻辞 + 来源与存疑。

    静卦（无动爻）不给爻辞——传统上"六爻皆静"看卦辞，不该硬塞一句爻辞进来。
    """
    item = entry(hexagram_name)
    if item is None:
        return {"available": False, "reason": f"原文表里没有「{hexagram_name}」"}
    return {
        "available": True,
        "guaci": item.get("guaci") or "",
        "yaoci": line_texts(hexagram_name, moving),
        "source": "维基文库《周易》" + (item.get("source_url") or ""),
        "fetched": "2026-11-30",
        "status": "disputed" if disputed(hexagram_name) else "single_source",
        "disputed": disputed(hexagram_name),
        "note": source_note(),
    }
