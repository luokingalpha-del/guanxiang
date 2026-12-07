# -*- coding: utf-8 -*-
"""输出「套话度」指标：把"读起来重复"变成能对比的数。

## 为什么要有这个

"套话多"是个感觉，感觉没法验收，也没法证明改动有效。这个脚本把感觉拆成四个可数项：

| 指标 | 说的是什么 | 变好意味着 |
|---|---|---|
| `meta_openers` | 元话语句数（这一节 / 接下来 / 总的来说 / 需要注意的是…） | 少 → 说的是内容，不是说明书 |
| `repeat_rate` | 4-gram 重复率（去标点、去锚点后，重复出现的 4 字串占比） | 低 → 同一句式不再反复 |
| `max_value_recall` | 同一个盘面值（如「偏弱」）在**正文**里最多出现几次（锚点里的不算） | 1～2 正常；≥3 → 把事实当结论反复复述 |
| `tics` | 口头禅/凑数短语计数（某种程度上 / 其实 / 往往 / 或多或少…） | 低 → 少用不承诺的副词糊过去 |

四个都能机械算，所以能用来对比"改之前 / 改之后"。

## 口径上的两条自觉

1. **指标低不等于写得好。** 一篇全是短句、句句不同、但什么都没说的文本，四项全优。
   这些数只能证伪"套话变多"，不能证明"写得好"——后者要靠人读。
2. **指标必须有基线才有意义。** 没有真实模型输出的基线时，绝对值不可解读
   （回放占位只有一个 25 字句子，4-gram 重复率天然为 0）。所以本脚本总是成对使用：
   同一批盘、改动前后各跑一次。

用法：
    python _tools/output_metrics.py _tools/_scratch/baseline/body.md
    python _tools/output_metrics.py a.md b.md        # 对比模式
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# 元话语：交代"我要说什么"，而不是说内容。命理报告里最典型的是"这一节回答…"。
META_RE = re.compile(
    r"(这一节|本节|下一节|上面|下面(?:我们|来)?|接下来|首先|其次|最后|总的来说|总之|"
    r"综上所述|需要注意的是|值得注意|值得一提的是|换句话说|简单来说|可以说|"
    r"从这个角度看|回到|再看)")

# 凑数副词：不承诺任何东西，只让句子变软。
TIC_RE = re.compile(r"(某种程度上|多少有些|或多或少|往往|其实|相对来说|一定程度上|一般来说|基本上)")

ANCHOR_RE = re.compile(r"\[(?:citation:)?[^\[\]]+?=([^\[\]]+?)\]")
PUNCT_RE = re.compile(r"[\s\u3000，。；：、！？…—－\-（）()「」『』“”\"'’‘\[\]{}|/\\]+")


def strip_anchors(text: str) -> str:
    """锚点不是正文：`[八字.日主.五行=木]` 是给校验器看的，算进重复率会失真。"""
    return ANCHOR_RE.sub("", text)


def sentences(text: str) -> list[str]:
    parts = re.split(r"[。！？!?\n]+", strip_anchors(text))
    return [p.strip() for p in parts if p.strip()]


def ngrams(text: str, n: int = 4) -> list[str]:
    clean = PUNCT_RE.sub("", strip_anchors(text))
    return [clean[i:i + n] for i in range(max(0, len(clean) - n + 1))]


def repeat_rate(text: str, n: int = 4) -> float:
    """重复 4-gram 占全部 4-gram 的比例（同一串第 2 次起算重复）。"""
    grams = ngrams(text, n)
    if not grams:
        return 0.0
    seen: set[str] = set()
    dup = 0
    for gram in grams:
        if gram in seen:
            dup += 1
        else:
            seen.add(gram)
    return round(dup / len(grams), 4)


def max_value_recall(text: str) -> tuple[int, str]:
    """同一个盘面值在正文里被原样写了多少次（取最多的那个）。"""
    values = [v for v in ANCHOR_RE.findall(text) if v and v != "无"]
    body = strip_anchors(text)
    counts = {v: body.count(v) for v in set(values)}
    if not counts:
        return 0, ""
    value = max(counts, key=lambda k: counts[k])
    return counts[value], value


def measure(text: str) -> dict:
    body = strip_anchors(text)
    sents = sentences(text)
    long_sents = [s for s in sents if len(s) > 60]
    count, value = max_value_recall(text)
    # 套话命中数（docs/74 P2-8）：判据在产线里已经用同一份词表，
    # 这里直接借，避免"报告一套、闸门一套"。
    from engine.reading.boilerplate import measure as boilerplate_measure

    boiler = boilerplate_measure(body)
    # 场景密度：每千字里有多少条"可对号入座"的条目（列表项 + 顿号分列的情形）。
    # 不是"字越多越好"——它量的是"具体例子占多少"，太高也说明在堆例子。
    chars = len(body.strip())
    bullets = len([line for line in text.splitlines()
                   if re.match(r"^\s*(?:[-*·]|\d+[.、])", line)])
    return {
        "chars": chars,
        "sentences": len(sents),
        "avg_sentence": round(len(body) / len(sents), 1) if sents else 0.0,
        "long_sentences": len(long_sents),
        "bullets": bullets,
        "boilerplate_hits": boiler["boilerplate_hits"],
        "scene_density": round(bullets * 1000 / chars, 1) if chars else 0.0,
        "meta_openers": len(META_RE.findall(body)),
        "tics": len(TIC_RE.findall(body)),
        "repeat_rate": repeat_rate(text),
        "max_value_recall": count,
        "max_value": value,
    }


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    rows = {}
    for arg in argv:
        text = Path(arg).read_text(encoding="utf-8")
        rows[arg] = measure(text)
    if len(rows) == 1:
        path, data = next(iter(rows.items()))
        print(f"{path}")
        for key, value in data.items():
            print(f"  {key:18} {value}")
        return 0
    keys = list(next(iter(rows.values())))
    header = "指标".ljust(18) + "".join(p.ljust(26) for p in rows)
    print(header)
    for key in keys:
        print(key.ljust(18) + "".join(str(r[key]).ljust(26) for r in rows.values()))
    print()
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
