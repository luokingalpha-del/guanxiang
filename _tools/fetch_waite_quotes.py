"""抓 PKT《The Pictorial Key to the Tarot》Part III 的**逐页原文**，落快照 + 页面坐标。

## 为什么不能抓 `The Pictorial Key to the Tarot/Part 3` 就完事

那个主命名空间页面**没有一个字的正文**（revision 15274510，size 497 字节）：

```
{{header ...}}
{{default layout|Layout 2}}
<pages index="The Pictorial Key to the Tarot.pdf" include=176 />
{{ppb}}
<pages index="The Pictorial Key to the Tarot.pdf" from=178 to=329 />
```

正文在 **Page 命名空间**（校对页）里，逐 PDF 页一条：`Page:The Pictorial Key to the Tarot.pdf/178`。
所以"引文所在页面"的真身是这些校对页，它们的 `revision` 才是"凭 url + revision 重取"能对上的东西；
主页面 `/Part 3` 的 revision 在一百多张校对页里任何一张被改时**不变**，拿它当引文坐标等于没坐标。

## 快照的粒度

一个校对页只有 200–800 字节（图像页更小），单页入仓既不像"整卷正文"，也会被
`tests/test_canon_snapshot_manifest.py::test_every_snapshot_is_large_enough_to_be_a_volume`
判定成"抓取被截断"。所以快照按**花色 / 大牌**分组，每个分组是一份连续校对页的拼接：

    snapshots/waite-pictorial-key/Lesser Arcana - Wands.txt
    snapshots/waite-pictorial-key/Lesser Arcana - Cups.txt
    snapshots/waite-pictorial-key/Lesser Arcana - Swords.txt
    snapshots/waite-pictorial-key/Lesser Arcana - Pentacles.txt
    snapshots/waite-pictorial-key/Greater Arcana.txt

拼接**不改一个字**：每张校对页原文照录，页与页之间只插一行注释分隔符

    <!--source-page: Page:The Pictorial Key to the Tarot.pdf/201 revid=15927660 -->

分隔符是 HTML 注释，落在引文之外，作用是把"这一段在哪个校对页、哪个 revid"写进快照自身——
因为一个分组快照对应几十个 revision，逐个记在索引里（`pages`）之外，快照里也要能肉眼看出页界。
校验工具 `_tools/verify_waite_quotes.py` 会核对每个分隔符的 (页名, revid) 与索引 `pages` 一致。

## 只抓被 Part III 转引的那一段

`Part 3` 只转引 `include=176` 与 `from=178 to=329`：177 页是插图书页，页面上没有文字条目。
本脚本抓 176 与 178–329，**不抓** 1–175（Part I/II）与 330+（Bibliography）——
本批没有一句引文来自那些页，抓了就是给仓库塞 40 万字节用不上的文本。

## 用法

    .\\_tools\\python311\\python.exe _tools/fetch_waite_quotes.py --dry-run
    .\\_tools\\python311\\python.exe _tools/fetch_waite_quotes.py            # 写快照 + pages
    .\\_tools\\python311\\python.exe _tools/fetch_waite_quotes.py --check    # 只核对，不写

`--check` 不联网：它只比"磁盘上的快照分隔符"与"索引里的 pages"。联网核对由
`_tools/verify_waite_quotes.py` 的离线部分负责（本仓的规矩：网络不进 CI，见 docs/62 §6-5）。

写完快照必须重算清单：

    .\\_tools\\python311\\python.exe _tools/hash_canon_snapshots.py --write
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

API = "https://en.wikisource.org/w/api.php"
UA = "guanxiang-research/1.0 (citation verification)"
INDEX_NAME = "The Pictorial Key to the Tarot.pdf"
PREFIX = "Page:" + INDEX_NAME + "/"

SCRATCH = ROOT / "_tools" / "_scratch" / "waite"
SNAPSHOT_DIR = (ROOT / "engine" / "knowledge" / "data" / "canon" / "snapshots"
                / "waite-pictorial-key")
OUT = ROOT / "engine" / "tarot" / "data" / "waite-quotes.json"

# Part 3 的转引范围是 176 + 178–329，但本批只用到 §2（小牌 56 张）与 §3（大牌 22 张）：
# §2 从 PART III 的标题页 178 起，§3 的末条（21. The World 与随后的收束段）到 300 为止，
# 301 起是 §4「SOME ADDITIONAL MEANINGS OF THE LESSER ARCANA」——Waite 自己说那批
# "additional meanings" 与前面的说法**互相矛盾**，本盘一句都不引，所以不入快照。
TRANSCLUDED = list(range(178, 301))

# 手头这 78 张牌的名字是唯一真源（与 meanings.py 同一份），不从牌名表另抄一遍。
from engine.tarot.meanings import MEANINGS as _MEANINGS            # noqa: E402
from engine.knowledge import canon                                 # noqa: E402

BOOK = "The Pictorial Key to the Tarot"
CARD_NAMES = sorted(_MEANINGS)

BASE_METADATA = {
    "book": "The Pictorial Key to the Tarot",   # canon.SLUG_BY_BOOK 的键，决定快照目录名
    "work": "The Pictorial Key to the Tarot",
    "author": "A. E. Waite",
    "year": 1910,
    "edition": "1910 年英文初版；维基文库按页首自述的「1910/1922」转录，未与影印本对校",
    "collation": "電子本",
    "license": "public domain（作者 1942 年去世）；en.wikisource 校对页的转写与校对为 CC BY-SA",
    "source_url": "https://en.wikisource.org/wiki/The_Pictorial_Key_to_the_Tarot/Part_3",
    "source_index": "https://en.wikisource.org/wiki/Index:The_Pictorial_Key_to_the_Tarot.pdf",
    "fetched_by": "_tools/fetch_waite_quotes.py",
    "page_source_note": (
        "引文的真身在校对页（Page 命名空间）。主页面 /Part 3 只有 497 字节的 "
        "<pages> 转引壳，它的 revision（15274510）在一百多张校对页里任何一张被改时都不变，"
        "所以 revision 一律取校对页自己的 revid，不取主页面的。"),
    "snapshot_note": (
        "快照按花色/大牌分五份，每份是若干连续校对页的**原样拼接**；页与页之间只多一行 "
        "<!--source-page: \"页名\" revid=N --> 注释（在引文之外），用来把页界与版本写进快照自身。"
        "引文逐字取自校对页 wikitext，斜体标记 ''…'' 也照留。"),
    "used_for": "正位语义对照（Part III §2 / §3 的 Divinatory Meanings 段）",
    "not_used_for": "逆位语义（PKT 的 Reversed 多为「另有一种说法」，见 engine/tarot/reference.py）；"
                    "§4 的 additional meanings（Waite 自述与前文互相矛盾，本盘不引）",
    "cards": {},
}

SLEEP_SECONDS = 3.0
RETRY_SECONDS = 20.0
MAX_RETRIES = 5
BATCH = 20

# 分隔符：把"这段来自哪个校对页、哪一版"写进快照自身。
# 页名里有空格，所以加引号包起来——不加引号就没法用正则把它和后面的 revid 分开。
SEPARATOR = '<!--source-page: "{title}" revid={revision} -->'
SEPARATOR_RE = re.compile(r'<!--source-page: "(?P<title>[^"]+)" revid=(?P<revision>\d+) -->')


def _call(params: dict, tag: str) -> dict:
    """一次 MediaWiki API 调用：限速 + 429/5xx 重试 + 原始响应落 scratch。"""
    query = {**params, "format": "json", "formatversion": "2"}
    url = API + "?" + urllib.parse.urlencode(query)
    last = ""
    for attempt in range(MAX_RETRIES + 1):
        if attempt:
            print(f"  第 {attempt} 次重试（上次 {last}），等 {RETRY_SECONDS:.0f}s",
                  file=sys.stderr)
            time.sleep(RETRY_SECONDS)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = resp.read().decode("utf-8")
                print(f"HTTP {resp.status} {tag}")
                data = json.loads(body)
                SCRATCH.mkdir(parents=True, exist_ok=True)
                (SCRATCH / f"{tag}.json").write_text(body, encoding="utf-8")
                time.sleep(SLEEP_SECONDS)
                return data
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            print(f"{last} {tag}", file=sys.stderr)
            if exc.code == 429 or 500 <= exc.code < 600:
                continue
            raise SystemExit(f"抓取失败：{last}（{tag}）")
        except urllib.error.URLError as exc:
            last = f"URLError {exc.reason}"
            print(f"{last} {tag}", file=sys.stderr)
            continue
    raise SystemExit(f"抓取失败：{last}（重试 {MAX_RETRIES} 次用尽，{tag}）")


def page_title(number: int) -> str:
    return f"{PREFIX}{number}"


def page_url(title: str) -> str:
    return ("https://en.wikisource.org/wiki/"
            + urllib.parse.quote(title.replace(" ", "_"), safe="/:"))


def fetch_pages(numbers: list[int]) -> dict[int, dict]:
    """逐 PDF 页抓 wikitext + revid + timestamp。分批，遇到 rvcontinue 就续抓。"""
    out: dict[int, dict] = {}
    for start in range(0, len(numbers), BATCH):
        chunk = numbers[start:start + BATCH]
        titles = [page_title(n) for n in chunk]
        tag = f"pages-{chunk[0]:03d}"
        params = {"action": "query", "prop": "revisions", "rvslots": "main",
                  "rvprop": "ids|timestamp|size|content", "titles": "|".join(titles)}
        while True:
            data = _call(params, tag)
            for page in (data.get("query") or {}).get("pages") or []:
                if "missing" in page:
                    raise SystemExit(f"校对页不存在：{page.get('title')}")
                rev = (page.get("revisions") or [{}])[0]
                content = (((rev.get("slots") or {}).get("main") or {})
                           .get("content"))
                if content is None:
                    raise SystemExit(f"拿不到正文：{page['title']}（rvslots 没生效？）")
                number = int(page["title"].rsplit("/", 1)[-1])
                out[number] = {
                    "title": page["title"],
                    "pageid": page.get("pageid"),
                    "number": number,
                    "revision": int(rev.get("revid") or 0),
                    "timestamp": rev.get("timestamp") or "",
                    "size": rev.get("size"),
                    "content": content,
                }
            if "continue" not in data:
                break
            # 续抓时把 continue 的参数原样带上（只带 rvcontinue 会丢掉其它键）
            params = {**params, **data["continue"]}
    return out


# ---------------------------------------------------------------- 页面结构与分组
# 下面这些字符串都是**从页面上读到的**（`--verify` 那套规矩：映射不许按印象写）：
# - 小牌：一页一张牌，页首是 `{{c|{{l|'''WANDS<br>Five'''}}}}`；花色小标题与第一张牌
#   （King）同页，所以"THE SUIT OF X"标记页同时也是那张牌的文字页；
# - 大牌：§ 3 之后是连续段落 `1. {{sc|The Magician}}.—…`，一页挤着五六张牌，
#   条目还会跨页——4. 皇帝跨 296/297、13. 死神跨 298/299、20. 最后审判跨 299/300，
#   而 10. 命运之轮连 "for-/tune" 都被页界切断（见交付报告的坑）。
CARD_HEADER = re.compile(r"\{\{c\|+\s*\{\{l\|+'''(?P<label>[^']+)'''\}\}\}\}?", re.S)
# 大牌条目的两种写法都在这几页上：`1. {{sc|The Magician}}.—…`（号在外）
# 与 `{{sc|Zero. The Fool}}.—…`（号在里，愚者没有序号还有这一手）。
# 末尾的 `[—\-]` 是判据：牌义条目的名字后面一定跟着破折号，别把 `{{sc|Seven Cards}}` 之类算进来。
MAJOR_ENTRY = re.compile(
    r"(?:(?P<num>Zero|\d+)\.\s*)?\{\{sc\|(?P<name>[^}|]+)\}\}[.\s]*[—\-]")


def major_entry(match: re.Match) -> tuple[str, str]:
    """`(编号, 牌名)`；编号可能是 "Zero"、数字或空串。"""
    num = (match.group("num") or "").strip()
    name = match.group("name").strip()
    if not num and ". " in name:
        head, _, rest = name.partition(". ")
        if head == "Zero" or head.isdigit():
            num, name = head, rest
    return num, name

SUIT_HEADINGS = {
    "THE SUIT OF WANDS": ("权杖", "Lesser Arcana - Wands"),
    "THE SUIT OF CUPS": ("圣杯", "Lesser Arcana - Cups"),
    "THE SUIT OF SWORDS": ("宝剑", "Lesser Arcana - Swords"),
    "THE SUIT OF PENTACLES": ("星币", "Lesser Arcana - Pentacles"),
}
GREATER_HEADING = "THE GREATER ARCANA AND THEIR DIVINATORY MEANINGS"
GREATER_GROUP = "Greater Arcana"
FIRST_GROUP = "Lesser Arcana - Wands"      # 178–182（PART III 标题页 + §1/§2 引论）并入这一份
SUIT_SNAPSHOT = {"权杖": "Lesser Arcana - Wands", "圣杯": "Lesser Arcana - Cups",
                 "宝剑": "Lesser Arcana - Swords", "星币": "Lesser Arcana - Pentacles"}
SUIT_ZH = {"WANDS": "权杖", "CUPS": "圣杯", "SWORDS": "宝剑", "PENTACLES": "星币"}

RANKS_ZH = {"Ace": "Ace", "Two": "二", "Three": "三", "Four": "四", "Five": "五",
            "Six": "六", "Seven": "七", "Eight": "八", "Nine": "九", "Ten": "十",
            "Page": "侍从", "Knight": "骑士", "Queen": "皇后", "King": "国王"}
MAJORS_ZH = {
    "The Magician": "魔术师", "The High Priestess": "女祭司", "The Empress": "女皇",
    "The Emperor": "皇帝", "The Hierophant": "教皇", "The Lovers": "恋人",
    "The Chariot": "战车", "Fortitude": "力量", "The Hermit": "隐士",
    "Wheel of Fortune": "命运之轮", "Justice": "正义", "The Hanged Man": "倒吊人",
    "Death": "死神", "Temperance": "节制", "The Devil": "恶魔", "The Tower": "高塔",
    "The Star": "星星", "The Moon": "月亮", "The Sun": "太阳",
    "The Last Judgment": "审判", "The World": "世界", "The Fool": "愚者",
}


def header_label(content: str) -> str:
    """这一页的牌名行（`WANDS Five` / `THE SUIT OF WANDS King`），没有就空串。"""
    match = CARD_HEADER.search(content)
    if not match:
        return ""
    return re.sub(r"<br\s*/?>", " ", match.group("label")).strip()


def minor_parts(label: str) -> tuple[str, str] | None:
    """`THE SUIT OF WANDS King` / `WANDS Five` → (花色英文, 点数英文)；不是小牌返回 None。"""
    words = label.split()
    if len(words) < 2:
        return None
    rank = words[-1]
    suit_words = words[:-1]
    if suit_words[0].upper() == "THE" and suit_words[1].upper() == "SUIT":
        suit_words = suit_words[2:]
    if suit_words and suit_words[0].upper() == "OF":
        suit_words = suit_words[1:]
    suit = " ".join(suit_words).upper()
    if suit not in ("WANDS", "CUPS", "SWORDS", "PENTACLES") or rank not in RANKS_ZH:
        return None
    return suit, rank


def group_markers(pages: dict[int, dict]) -> dict[int, str]:
    """每一页属于哪份快照。按页面上真有的标记走，不按位置猜。

    - 出现 "THE SUIT OF X" → 从这页起是 X 花色那一份（小标题与第一张牌同页）；
    - 出现 § 3 的标题 → 从这页起是大牌那一份；
    - 其余页跟着上一个标记；第一个标记之前的前置页并入第一份。
    """
    groups: dict[int, str] = {}
    current = FIRST_GROUP
    for number in sorted(pages):
        content = pages[number]["content"]
        for marker, (_, snapshot) in SUIT_HEADINGS.items():
            if marker in content:
                current = snapshot
        if GREATER_HEADING in content:
            current = GREATER_GROUP
        label = header_label(content)
        parts = minor_parts(label)
        if parts:
            want = SUIT_SNAPSHOT[SUIT_ZH[parts[0]]]
            if want != current:
                raise SystemExit(f"第 {number} 页的牌名 {label!r} 落在 {current} 里："
                                 "花色标记与牌名打架，映射是猜的？")
        groups[number] = current
    return groups


def build_groups(pages: dict[int, dict]) -> dict[str, list[int]]:
    """花色/大牌 → 校对页号列表（保序）。"""
    out: dict[str, list[int]] = {}
    for number, group in group_markers(pages).items():
        out.setdefault(group, []).append(number)
    return dict(sorted(out.items(), key=lambda kv: min(kv[1])))


def card_pages(pages: dict[int, dict]) -> dict[str, dict]:
    """牌名（中文，与 meanings.py 一致）→ 这一张牌的文字条目落在哪个校对页。

    小牌一页一张（页首牌名行即条目），大牌一页多张（`N. {{sc|Name}}` 分条），
    所以大牌按 `MAJOR_ENTRY` 扫全文，取**条目开始的那一页**——条目跨页时，
    引文只能取自开始页，翻页处会被页界切断（10. 命运之轮的 "for-/tune"）。
    """
    out: dict[str, dict] = {}
    for number in sorted(pages):
        content = pages[number]["content"]
        label = header_label(content)
        parts = minor_parts(label)
        if parts:
            suit, rank = parts
            suit_en = SUIT_ZH[suit]
            card = f"{suit_en}{RANKS_ZH[rank]}"
            out[card] = {
                "page": pages[number]["title"],
                "page_number": number,
                "section": (f"Part III §2 THE LESSER ARCANA / "
                            f"The Suit of {suit.title()} › {rank}"),
                "entry_label": label,
            }
        for match in MAJOR_ENTRY.finditer(content):
            num, name = major_entry(match)
            card = MAJORS_ZH.get(name)
            if card is None:
                raise SystemExit(f"第 {number} 页的大牌条目 {name!r} 没有中文名——"
                                 "MAJORS_ZH 缺一条，别让它悄悄漏掉")
            out.setdefault(card, {
                "page": pages[number]["title"],
                "page_number": number,
                "section": (f"Part III §3 THE GREATER ARCANA AND THEIR "
                            f"DIVINATORY MEANINGS / {num}. {name}"),
                "entry_label": f"{num}. {name}",
            })
    return out


def render_snapshot(numbers: list[int], pages: dict[int, dict]) -> str:
    """一个分组的快照文本：逐页原样 + 一行注释分隔符（不改正文一个字）。"""
    blocks = []
    for number in numbers:
        page = pages[number]
        blocks.append(SEPARATOR.format(title=page["title"], revision=page["revision"]))
        blocks.append(page["content"].rstrip("\n"))
    return "\n".join(blocks) + "\n"


def write_snapshots(groups: dict[str, list[int]], pages: dict[int, dict]) -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    for name, numbers in groups.items():
        path = SNAPSHOT_DIR / f"{name}.txt"
        text = render_snapshot(numbers, pages)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"  写出 {path.relative_to(ROOT)}（{len(numbers)} 页 / {len(text)} 字节）")


def build_pages_registry(groups: dict[str, list[int]],
                         pages: dict[int, dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name, numbers in groups.items():
        for number in numbers:
            page = pages[number]
            out[page["title"]] = {
                "page_number": number,
                # 只记分组名，路径由 canon.snapshot_path() 推出来——
                # 索引里再抄一遍路径，就等于给"快照到底在哪"留了第二个说法。
                "snapshot": name,
                "url": page_url(page["title"]),
                "revision": page["revision"],
                "timestamp": page["timestamp"],
                "bytes": len(page["content"].encode("utf-8")),
                "card_header": header_label(page["content"]),
                "proofread_level": (re.search(r'<pagequality level="(\d)"',
                                              page["content"]) or [None, ""])[1],
            }
    return dict(sorted(out.items(), key=lambda kv: kv[1]["page_number"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓 PKT Part III 的逐页原文并落快照")
    parser.add_argument("--dry-run", action="store_true", help="只打印抓取范围")
    parser.add_argument("--check", action="store_true",
                        help="不联网：只核对磁盘快照的分隔符与索引 pages 是否一致")
    parser.add_argument("--metadata-only", action="store_true",
                        help="不联网：只按 BASE_METADATA 重写顶层元数据（不动 pages/cards/时间）")
    args = parser.parse_args(argv)

    if args.metadata_only:
        payload = load_index()
        if not payload:
            raise SystemExit(f"{OUT.relative_to(ROOT)} 还不存在：先跑一次抓取")
        payload.update({key: value for key, value in BASE_METADATA.items()
                        if key != "cards"})
        payload.setdefault("cards", {})
        save_index(payload)
        print(f"重写 {OUT.relative_to(ROOT)} 的顶层元数据（pages/cards/retrieved_at 未动）")
        return 0

    if args.dry_run:
        print(f"要抓 {len(TRANSCLUDED)} 个校对页：{page_title(TRANSCLUDED[0])} … "
              f"{page_title(TRANSCLUDED[-1])}（177 是插图书页，Part 3 不转引）")
        for start in range(0, len(TRANSCLUDED), BATCH):
            print(f"  batch {start // BATCH + 1}: "
                  f"{TRANSCLUDED[start]}–{TRANSCLUDED[min(start + BATCH, len(TRANSCLUDED)) - 1]}")
        return 0

    if args.check:
        return check_offline()

    pages = fetch_pages(TRANSCLUDED)
    if len(pages) != len(TRANSCLUDED):
        raise SystemExit(f"少了校对页：要 {len(TRANSCLUDED)}，拿到 {len(pages)}")
    print(f"抓到 {len(pages)} 个校对页")

    groups = build_groups(pages)
    cards = card_pages(pages)
    missing = [c for c in CARD_NAMES if c not in cards]
    if missing:
        raise SystemExit(f"这些牌在 Part III 上找不到自己的条目：{missing}")
    write_snapshots(groups, pages)
    registry = build_pages_registry(groups, pages)

    payload = load_index()
    # 元数据重写，但**不碰 cards**：那里是逐条人工挑的引文，重抓一次不该把它抹掉。
    payload.update({key: value for key, value in BASE_METADATA.items()
                    if key != "cards"})
    payload.setdefault("cards", {})
    # 抓取时刻用与 en.wikisource 的 timestamp 同一种写法（带 Z 的 UTC），
    # 免得同一份文件里两种时间格式并存。
    payload["retrieved_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload["pages"] = registry
    payload["card_pages"] = dict(sorted(cards.items(), key=lambda kv: kv[1]["page_number"]))
    payload["snapshots"] = {
        name: {
            "group": name,
            "path": str(canon.snapshot_path(BOOK, name).relative_to(ROOT)).replace("\\", "/"),
            "source_pages": [pages[n]["title"] for n in numbers],
            "page_count": len(numbers),
        }
        for name, numbers in groups.items()
    }
    save_index(payload)
    print(f"写出 {OUT.relative_to(ROOT)}：{len(registry)} 个页面坐标 / "
          f"{len(cards)} 张牌的条目页 / {len(payload.get('cards') or {})} 条牌级引文")
    return 0


def load_index() -> dict:
    if OUT.is_file():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {}


def save_index(payload: dict) -> None:
    """按固定次序写出：先「这是什么书」，再元数据，最后才是账与引文。

    顺序不影响语义，但影响下一个人第一次翻这份文件时看不看得懂——
    `book` 是被后加的字段，不排一下就会掉在 cards 后面。
    """
    order = ["book", "work", "author", "year", "edition", "collation", "license",
             "source_url", "source_index", "fetched_by", "retrieved_at",
             "page_source_note", "snapshot_note", "used_for", "not_used_for",
             "snapshots", "pages", "card_pages", "cards"]
    ordered = {key: payload[key] for key in order if key in payload}
    ordered.update({key: value for key, value in payload.items() if key not in ordered})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")


def check_offline() -> int:
    """不联网的核对：磁盘快照里的分隔符 (页名, revid) 必须与索引 pages 一一对上。"""
    payload = load_index()
    problems: list[str] = []
    registry = payload.get("pages") or {}
    if not registry:
        problems.append(f"{OUT.relative_to(ROOT)} 没有 pages：先跑一次抓取")
    for group in sorted({p["snapshot"] for p in registry.values()}):
        path = canon.snapshot_path(BOOK, group)
        if not path.is_file():
            problems.append(f"快照不存在：{path.relative_to(ROOT)}")
            continue
        text = path.read_text(encoding="utf-8")
        found = SEPARATOR_RE.findall(text)
        if not found:
            problems.append(f"{path.name} 里没有 source-page 分隔符：它还是抓下来的原文吗？")
        for title, revision in found:
            entry = registry.get(title)
            if entry is None:
                problems.append(f"{path.name} 里有 {title}，索引 pages 里没有")
            elif str(entry["revision"]) != revision:
                problems.append(f"{path.name} 里 {title} 的 revid={revision}，"
                                f"索引记的是 {entry['revision']}")
    for line in problems:
        print(f"  - {line}")
    if problems:
        return 1
    print(f"快照分隔符与索引 pages 一致（{len(registry)} 个校对页）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
