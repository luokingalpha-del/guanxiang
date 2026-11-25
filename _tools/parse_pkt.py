"""把 PKT（Waite 1910，公版）Part 3 的「Divinatory Meanings / Reversed」抽成 JSON。

只做一件事：给 78 张牌各配一段权威原文，用来**校对**我们自己写的中文关键词。
原版是扫描转写，行会断在任意位置，所以按"标题 → Divinatory Meanings: → Reversed: → 下一张"来切，
并把切分失败的位置显式报出来，不猜。

## 前置：原文不进仓库（见 engine/tarot/reference.py 的说明），用的时候自己抓一次

```powershell
# 维基文库的转写页（公版原著，转写页本身可能另有 CC BY-SA，只本地用）
Invoke-WebRequest "https://en.wikisource.org/wiki/The_Pictorial_Key_to_the_Tarot/Part_3" `
  -OutFile _tools\\pkt_part3.html
python _tools\\strip_html.py      # 把 html 拉平成 _tools\\pkt_part3.txt
python _tools\\parse_pkt.py       # 输出 _tools\\pkt_divinatory.json（同样不入库）
```

校对结论落在 `engine/tarot/reference.py`（78 张全部有结论，4 张有理由的偏离），
不依赖上述临时文件——所以这些临时文件可以随时删掉。
"""

import json
import re

SRC = r"_tools\pkt_part3.txt"
OUT = r"_tools\pkt_divinatory.json"

REVERSED = re.compile(r"^Reversed\s*[:;]")

RN = ["Ace", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
      "Page", "Knight", "Queen", "King"]
ZH_RANK = dict(zip(RN, ["Ace", "二", "三", "四", "五", "六", "七", "八", "九", "十",
                        "侍从", "骑士", "皇后", "国王"]))
SUITS = {"WANDS": "权杖", "CUPS": "圣杯", "SWORDS": "宝剑", "PENTACLES": "星币"}

MAJOR_VARIANTS = [
    ("愚者", ["The Fool", "Zero. The Fool"]),
    ("魔术师", ["The Magician", "The Juggler"]),
    ("女祭司", ["The High Priestess"]),
    ("女皇", ["The Empress"]),
    ("皇帝", ["The Emperor"]),
    ("教皇", ["The Hierophant"]),
    ("恋人", ["The Lovers"]),
    ("战车", ["The Chariot"]),
    ("力量", ["Strength", "Fortitude"]),
    ("隐士", ["The Hermit"]),
    ("命运之轮", ["Wheel of Fortune", "The Wheel of Fortune"]),
    ("正义", ["Justice"]),
    ("倒吊人", ["The Hanged Man"]),
    ("死神", ["Death"]),
    ("节制", ["Temperance"]),
    ("恶魔", ["The Devil"]),
    ("高塔", ["The Tower"]),
    ("星星", ["The Star"]),
    ("月亮", ["The Moon"]),
    ("太阳", ["The Sun"]),
    ("审判", ["The Last Judgment", "Judgement", "The Last Judgement"]),
    ("世界", ["The World"]),
]


def clean(chunks):
    text = re.sub(r"\s+", " ", " ".join(chunks)).strip()
    text = re.sub(r"^[\.\-—\s]+", "", text)
    text = re.sub(r"\s*[\u200b\u200e]\s*", " ", text)
    return text.strip()


def is_rank(line):
    return line.strip().rstrip(".") in RN


def suit_of(line):
    """花色标题有两种写法：段内的 `CUPS` 与段首的 `THE SUIT OF CUPS`。

    漏认后者会让解析器把"星币国王"当成"宝剑国王"写进去——
    实测就这么丢了一张牌、又悄悄覆盖了四张。
    """
    head = line.upper().strip(".:")
    if head.startswith("THE SUIT OF "):
        head = head[len("THE SUIT OF "):].strip()
    return SUITS.get(head)


def is_boundary(line):
    """牌与牌之间的任何分界：花色标题、下一个点数、小标题。

    必须认这个，否则遇到"原文没有 Reversed 段"的牌（PKT 里确有若干），
    捕获会一路吃进下一张牌，把两张牌吞成一张——实测就吞掉了圣杯Ace与星币三/国王。
    """
    return (suit_of(line) is not None or is_rank(line)
            or line == "Divinatory Meanings:" or line.startswith("§"))


def main():
    raw = open(SRC, encoding="utf-8").read()
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    data = {}

    sec2 = next(i for i, l in enumerate(lines) if l.upper() == "THE SUIT OF WANDS")
    sec3 = next(i for i, l in enumerate(lines) if "GREATER ARCANA" in l.upper())
    sec4 = next(i for i, l in enumerate(lines) if i > sec3 and l.strip() in ("§ 4", "§4"))

    # ---- 小阿卡纳：§2
    suit = None
    i = sec2
    while i < sec3:
        line = lines[i]
        head = line.upper().strip(".:")
        found = suit_of(line)
        if found:
            suit = found
            i += 1
            continue
        if suit and is_rank(line):
            rank = line.strip().rstrip(".")
            j = i
            while j < sec3 and lines[j] != "Divinatory Meanings:":
                j += 1
            if j >= sec3:
                i += 1
                continue
            buf = []
            k = j + 1
            while k < sec3 and not REVERSED.match(lines[k]) and not is_boundary(lines[k]):
                buf.append(lines[k])
                k += 1
            upright = clean(buf)
            buf = []
            if k < sec3 and REVERSED.match(lines[k]):
                k += 1
                while k < sec3 and not is_boundary(lines[k]):
                    buf.append(lines[k])
                    k += 1
            data[f"{suit}{ZH_RANK[rank]}"] = {
                "en": f"{rank} of {head.title()}",
                "upright_en": upright,
                "reversed_en": clean(buf),
            }
            i = k
            continue
        i += 1

    # ---- 大阿卡纳：§3
    i = sec3
    while i < sec4:
        line = lines[i]
        for zh, variants in MAJOR_VARIANTS:
            if not any(line == v or line.endswith(". " + v) or line.endswith("." + v) for v in variants):
                continue
            buf = []
            k = i + 1
            while k < sec4 and not REVERSED.match(lines[k]):
                buf.append(lines[k])
                k += 1
            upright = clean(buf)
            buf = []
            k += 1
            while k < sec4:
                nxt = lines[k]
                if any(nxt == v or nxt.endswith(". " + v) for _, vs in MAJOR_VARIANTS for v in vs):
                    break
                if re.match(r"^(Zero|\d+)[\.\s]", nxt):
                    break
                buf.append(nxt)
                k += 1
            data[zh] = {"en": variants[0], "upright_en": upright, "reversed_en": clean(buf)}
            i = k
            break
        else:
            i += 1

    expect = [s + z for s in ("权杖", "圣杯", "宝剑", "星币") for z in ZH_RANK.values()] + [z for z, _ in MAJOR_VARIANTS]
    missing = [c for c in expect if c not in data]
    empty = [c for c, v in data.items() if not v["upright_en"] or not v["reversed_en"]]

    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"解析 {len(data)}/78 张；缺 {len(missing)}：{missing}")
    print(f"空字段：{empty}")


if __name__ == "__main__":
    main()
