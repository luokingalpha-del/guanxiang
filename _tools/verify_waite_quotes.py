"""PKT 逐条引文的离线复核：55 张对得上的牌，每条引文能不能从索引追回快照。

为什么需要这个脚本，而不是再写一个生成器：`fetch_waite_quotes.py` 只能证明
「我当年是这么抓的」，`author_waite_quotes.py` 只能证明「我当年是这么切的」。
两份账之间只要有人手改过 JSON，生成器与索引就会各说各话。所以复核必须独立于生成。

## 复核的十件事（顺序即失败优先级）

1. 顶层元数据：`book` 已登记 slug、`edition` / `collation` 合规、`retrieved_at` 是带 Z 的 ISO 时间；
2. 快照账：`snapshots` 里每一份都真在仓、都不是空壳，且已进 `snapshots.sha256`（摘要也对得上）；
3. 页面账：`pages` 里每一页都有 url / 正整数 revision / 带 Z 的时间戳，且
   **快照里的分隔符 `<!--source-page: "页名" revid=N -->` 与索引记的 revid 一致**
   —— 这一条是「revision 与页面快照登记一致」的落地形式；
4. 牌级覆盖：78 张**全部**要有引文（P5-15 起）。adapted 也可以有引文——
   但那正是它要证明的东西：引文在，而我们的关键词指不到它（`english_support` 只能是
   partial/weak，`strong` 就等于 P4-5 判错，该改 source 而不是留着 adapted 标 strong）；
5. 每条的 `card` 在 `meanings.MEANINGS` 里，`page_role` 在允许值内；
6. `section` / `page` 与 `card_pages` 一致（大牌条目跨页时允许 page 前移一页，但必须在
   `note` 里写明，且两页属于同一份快照）；
7. `url` / `revision` / `retrieved_at` 与 `pages[page]` 逐字一致——引文的坐标不许自己另说一套；
8. `quote` 非空、≤ `QUOTE_LIMIT` 字；`quote_sha256` 是 64 位十六进制且与重算一致（口径走
   `canon.quote_sha256`，不在这里另写一套）；
9. `quote` 能在**该页自己的**快照切片里 `in` 到（去空白口径）——只看整份快照不够：
   同一花色十几张牌挤在一份快照里，"引文在快照里"根本挡不住「把甲牌的引文挂给乙牌」；
10. 中英对应：`zh_keywords` 与 `meanings.py` 的正位关键词逐字相同（不许另编一套），
    `zh_reading_for_quote` 非空，`english_support` 在三档之内；`divergent` 的 `note`
    必须写明「原文说的是另一回事」。

跑法：
    .\\_tools\\python311\\python.exe _tools\\verify_waite_quotes.py
    .\\_tools\\python311\\python.exe _tools\\verify_waite_quotes.py --quiet
→ 有问题非零退出；`--quiet` 只打印统计行。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                                    # noqa: E402
from engine.knowledge.schema import COLLATIONS, QUOTE_LIMIT           # noqa: E402
from engine.tarot.meanings import MEANINGS, SOURCE_SELF, SOURCE_WAITE  # noqa: E402
from engine.tarot.reference import DIVERGENT                          # noqa: E402

BOOK = "The Pictorial Key to the Tarot"
INDEX = ROOT / "engine" / "tarot" / "data" / "waite-quotes.json"
MANIFEST = ROOT / "engine" / "knowledge" / "data" / "canon" / "snapshots.sha256"

PAGE_ROLES = ("divinatory-meanings",)
SUPPORT_LEVELS = ("strong", "partial", "weak")
SEPARATOR_RE = re.compile(r'<!--source-page: "(?P<title>[^"]+)" revid=(?P<revision>\d+) -->')
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _rel(path: Path) -> str:
    """相对仓库根的 POSIX 路径；路径不在仓内时原样返回（测试会把快照目录指到 tmp_path）。"""
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _iso_z(value: str) -> bool:
    text = str(value or "").strip()
    if not text.endswith("Z"):
        return False
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def load_index(path: Path | None = None) -> dict:
    file = Path(path) if path is not None else INDEX
    return json.loads(file.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- 快照与页面
def snapshot_text(group: str) -> str:
    """快照正文（走 canon 的路径口径：`<slug>/<分组>.txt`）。"""
    return canon.read_snapshot(BOOK, group)


def page_slices(group: str) -> dict[str, str]:
    """把一份快照按分隔符切成 {页名: 那一页的原文}。没有分隔符就是空表。"""
    text = snapshot_text(group)
    parts = SEPARATOR_RE.split(text)
    out: dict[str, str] = {}
    for i in range(1, len(parts) - 2, 3):
        out[parts[i]] = parts[i + 2]
    return out


def verify(document: dict | None = None) -> list[str]:
    """复核整份引文索引。空列表＝每一条都能复算。纯函数：给构造样例也能测。"""
    problems: list[str] = []
    document = load_index() if document is None else document

    # ---- 1. 顶层元数据
    if str(document.get("book") or "").strip() != BOOK:
        problems.append(f"book 必须是 {BOOK!r}：{document.get('book')!r}")
    try:
        canon.book_slug(str(document.get("book") or "").strip())
    except KeyError as exc:
        problems.append(str(exc.args[0]))
    if not str(document.get("edition") or "").strip():
        problems.append("缺 edition：不写版本就等于说「某本书」")
    if str(document.get("collation") or "").strip() not in COLLATIONS:
        problems.append(f"collation 不在 {COLLATIONS} 之内：{document.get('collation')!r}")
    if not _iso_z(document.get("retrieved_at") or ""):
        problems.append(f"retrieved_at 不是带 Z 的 ISO 时间：{document.get('retrieved_at')!r}")
    if not str(document.get("source_index") or "").startswith("https://"):
        problems.append("缺 source_index（影印本的 Index 页）：快照从哪本书的哪一版来的要指得出")

    # ---- 2/3. 快照账 + 页面账
    snapshots = document.get("snapshots") or {}
    pages = document.get("pages") or {}
    if not snapshots:
        return problems + ["缺 snapshots：没有快照账就不知道引文落在哪份底本上"]
    if not pages:
        return problems + ["缺 pages：没有页面账 revision 就无处可对"]
    manifest = _manifest()
    for group, meta in sorted(snapshots.items()):
        path = canon.snapshot_path(BOOK, group)
        if not path.is_file():
            problems.append(f"快照没入仓：{_rel(path)}")
            continue
        if path.stat().st_size < 4096:
            problems.append(f"快照 {group} 只有 {path.stat().st_size} 字节：太小了，"
                            "抓取被截断，还是存了个空壳？")
        rel = _rel(path)
        if rel not in manifest:
            problems.append(f"快照 {rel} 没进 snapshots.sha256："
                            "跑了 hash_canon_snapshots.py --write 吗？")
        elif manifest[rel] != canon_snapshot_digest(path):
            problems.append(f"快照 {rel} 的摘要是 {canon_snapshot_digest(path)[:12]}…，"
                            f"清单记的是 {manifest[rel][:12]}…：改了快照没重算清单")
        if int(meta.get("page_count") or 0) != len(meta.get("source_pages") or []):
            problems.append(f"快照 {group} 的 page_count 与 source_pages 对不上")
        missing = [t for t in (meta.get("source_pages") or []) if t not in pages]
        if missing:
            problems.append(f"快照 {group} 的 source_pages 里有 pages 没登记的页：{missing}")

    for title, meta in sorted(pages.items()):
        group = str(meta.get("snapshot") or "")
        if group not in snapshots:
            problems.append(f"{title} 的 snapshot={group!r} 不在 snapshots 账上")
            continue
        if not str(meta.get("url") or "").startswith("https://en.wikisource.org/wiki/"):
            problems.append(f"{title} 的 url 不是维基文库页面：{meta.get('url')!r}")
        revision = meta.get("revision")
        if not isinstance(revision, int) or isinstance(revision, bool) or revision <= 0:
            problems.append(f"{title} 的 revision 不是正整数：{revision!r}")
        if not _iso_z(meta.get("timestamp") or ""):
            problems.append(f"{title} 的 timestamp 不是带 Z 的 ISO 时间：{meta.get('timestamp')!r}")

    # 快照里的分隔符必须与索引的 revid 一致（「revision 与页面快照登记一致」）
    slices: dict[str, dict[str, str]] = {}
    for group in snapshots:
        if not snapshots[group].get("source_pages"):
            continue
        text = snapshot_text(group)
        found = SEPARATOR_RE.findall(text)
        if not found and text:
            problems.append(f"快照 {group} 里没有 source-page 分隔符：它还是抓下来的原文吗？")
        for title, revision in found:
            meta = pages.get(title)
            if meta is None:
                problems.append(f"快照 {group} 里的 {title} 不在 pages 账上")
            elif str(meta.get("revision")) != revision:
                problems.append(f"快照 {group} 里 {title} 的分隔符写 revid={revision}，"
                                f"索引记的是 {meta.get('revision')}：快照与索引不是同一版")
        slices[group] = page_slices(group)

    # ---- 4. 牌级覆盖
    cards = document.get("cards") or {}
    if not isinstance(cards, dict) or not cards:
        return problems + ["缺 cards：一条引文都没有"]
    card_pages = document.get("card_pages") or {}
    aligned = {c for c in MEANINGS if MEANINGS[c]["source"] == SOURCE_WAITE}
    adapted = {c for c in MEANINGS
               if MEANINGS[c]["source"] == SOURCE_SELF and c not in DIVERGENT}
    expected = aligned | set(DIVERGENT) | adapted

    for card in sorted(expected - set(cards)):
        problems.append(f"{card} 没有引文：78 张必须全覆盖（P5-15 起 adapted 也要有引文，"
                        "否则'keyword 指不到'这句话没有可核对的依据）")
    for card in sorted(set(cards) - set(MEANINGS)):
        problems.append(f"cards 里的 {card!r} 不在 meanings.MEANINGS 里：牌名写错了？")
    for card in sorted(set(cards) - expected):
        if card in MEANINGS:
            problems.append(f"{card} 不该有引文：它既不是 aligned 也不是 DIVERGENT")

    # ---- 5~10. 逐条
    for card, entry in sorted(cards.items()):
        if not isinstance(entry, dict):
            problems.append(f"cards/{card} 不是对象")
            continue
        if entry.get("card") != card:
            problems.append(f"cards/{card} 的 card 字段是 {entry.get('card')!r}：键与字段对不上")
        if entry.get("page_role") not in PAGE_ROLES:
            problems.append(f"{card} 的 page_role={entry.get('page_role')!r} 不在 {PAGE_ROLES} 内")

        # alignment 的**唯一真源**是 reference.alignment()：这里不重新判一遍，
        # 否则"数据说 aligned、代码说 adapted"这种分裂永远查不出来。
        from engine.tarot.reference import alignment as _alignment

        wanted_alignment = _alignment(card)["status"]
        if entry.get("alignment") != wanted_alignment:
            problems.append(f"{card} 的 alignment={entry.get('alignment')!r}，"
                            f"按 reference.alignment() 应该是 {wanted_alignment!r}")
        if wanted_alignment == "adapted" and entry.get("english_support") == "strong":
            problems.append(f"{card} 是 adapted 却标 english_support=strong："
                            "strong 意味着至少两个关键词能在原句里指到，"
                            "那 P4-5 就判错了，该把 source 改回 waite-1911")

        known = card_pages.get(card)
        if known is None:
            problems.append(f"{card} 不在 card_pages 里：连它落在哪一页都不知道")
            continue
        if entry.get("section") != known["section"]:
            problems.append(f"{card} 的 section={entry.get('section')!r} 与 card_pages 的 "
                            f"{known['section']!r} 不一致")
        page = str(entry.get("page") or "")
        if page != known["page"]:
            same_group = (pages.get(page, {}).get("snapshot")
                          == pages.get(known["page"], {}).get("snapshot"))
            if not entry.get("note"):
                problems.append(f"{card} 的 page={page!r} 不是条目开始页 {known['page']!r}，"
                                "又没有 note 说明为什么前移/后移")
            elif not same_group:
                problems.append(f"{card} 的 page={page!r} 与条目开始页 "
                                f"{known['page']!r} 不在同一份快照里")
        meta = pages.get(page)
        if meta is None:
            problems.append(f"{card} 的 page={page!r} 不在 pages 账上")
            continue
        for field, source in (("url", "url"), ("revision", "revision"),
                              ("retrieved_at", "timestamp")):
            if entry.get(field) != meta.get(source):
                problems.append(f"{card} 的 {field}={entry.get(field)!r} 与 pages 记的 "
                                f"{meta.get(source)!r} 不一致：坐标必须与页面登记同源")

        quote = str(entry.get("quote") or "")
        sha = str(entry.get("quote_sha256") or "")
        if not quote:
            problems.append(f"{card} 缺 quote（没有引文就没有「哪一句」）")
            continue
        if len(quote) > QUOTE_LIMIT:
            problems.append(f"{card} 的引文 {len(quote)} 字超过 {QUOTE_LIMIT} 字上限")
        if not HEX64.match(sha):
            problems.append(f"{card} 的 quote_sha256 不是 64 位十六进制：{sha!r}")
        elif sha != canon.quote_sha256(quote):
            problems.append(f"{card} 的 quote_sha256 与 quote 不一致（引文改了字没重算摘要）")

        group = str(meta.get("snapshot") or "")
        whole = canon._normalize(snapshot_text(group))
        if not whole:
            problems.append(f"{card} 的 {group} 快照没入仓（决策 2：整份入仓才谈得上离线核）")
            continue
        if canon._normalize(quote) not in whole:
            problems.append(f"{card} 的引文在 {group} 快照里找不到："
                            "引文必须逐字照录，改标点/并段/漏掉 '' 斜体标记都会这样")
        own = slices.get(group, {}).get(page, "")
        if not own:
            problems.append(f"{card} 的 {page} 在快照 {group} 里切不出来（分隔符坏了？）")
        elif canon._normalize(quote) not in canon._normalize(own):
            problems.append(f"{card} 的引文不在它自己那一页（{page}）里："
                            "挂在错的页/错的牌上，或者引文跨了好几张校对页")

        # ---- 10. 中英对应
        keywords = list(MEANINGS[card]["upright"])
        if list(entry.get("zh_keywords") or []) != keywords:
            problems.append(f"{card} 的 zh_keywords 与 meanings.py 的正位关键词不一致："
                            f"{entry.get('zh_keywords')!r} vs {keywords!r}（不许另编一套）")
        if len(str(entry.get("zh_reading_for_quote") or "").strip()) < 15:
            problems.append(f"{card} 的 zh_reading_for_quote 太短：它要说清这段英文对应哪一层读法")
        if entry.get("english_support") not in SUPPORT_LEVELS:
            problems.append(f"{card} 的 english_support={entry.get('english_support')!r} "
                            f"不在 {SUPPORT_LEVELS} 内")
        if entry.get("alignment") == "divergent":
            note = str(entry.get("note") or "")
            if "原文说的是另一回事" not in note:
                problems.append(f"{card} 标了 divergent，note 里必须写明「原文说的是另一回事」")

        paragraph = str(entry.get("paragraph") or "")
        if not paragraph.startswith(page):
            problems.append(f"{card} 的 paragraph 不以页名开头：{paragraph[:40]!r}")
        fragment = re.search(r"「(?P<text>[^」]*)」", paragraph)
        if fragment and fragment.group("text") and \
                canon._normalize(fragment.group("text")) not in whole:
            problems.append(f"{card} 的 paragraph 定位片段在快照里找不到："
                            f"{fragment.group('text')!r}")

    return problems


def _manifest() -> dict[str, str]:
    """`snapshots.sha256` → {相对路径: sha256}。格式不对的行直接抛错，不跳过。"""
    if not MANIFEST.is_file():
        return {}
    out: dict[str, str] = {}
    for number, raw in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or not HEX64.match(parts[0]):
            raise ValueError(f"snapshots.sha256 第 {number} 行格式不对：{raw!r}")
        out[parts[1].strip()] = parts[0]
    return out


def canon_snapshot_digest(path: Path) -> str:
    """与 `_tools/hash_canon_snapshots.py` 同口径：按字节算（不归一编码/行尾）。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summary(document: dict) -> dict:
    """统计：条目数、档位分布、引文长度分布。给报告与 `--quiet` 用。"""
    cards = document.get("cards") or {}
    lengths = sorted(len(str(e.get("quote") or "")) for e in cards.values())
    support: dict[str, int] = {level: 0 for level in SUPPORT_LEVELS}
    for entry in cards.values():
        level = str(entry.get("english_support") or "")
        support[level] = support.get(level, 0) + 1
    return {
        "total": len(cards),
        "aligned": sum(1 for k in cards if k not in DIVERGENT),
        "divergent": sum(1 for k in cards if k in DIVERGENT),
        "by_support": support,
        "length_min": lengths[0] if lengths else 0,
        "length_max": lengths[-1] if lengths else 0,
        "length_avg": (sum(lengths) / len(lengths)) if lengths else 0.0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PKT 逐条引文的离线复核（只读）")
    parser.add_argument("--quiet", action="store_true", help="只打印统计行")
    parser.add_argument("--index", type=Path, default=None, help="换一份索引文件来核")
    args = parser.parse_args(argv)

    document = load_index(args.index)
    problems = verify(document)
    info = summary(document)
    if not args.quiet:
        for line in problems:
            print(f"  - {line}")
    if problems:
        print(f"{len(problems)} 个问题：引文与快照/摘要/页面账对不上，先修再谈引用")
        return 1
    print(f"{info['total']} 条引文（aligned {info['aligned']} / divergent {info['divergent']}）"
          f"全部可复算；长度 min={info['length_min']} max={info['length_max']} "
          f"平均={info['length_avg']:.1f}；档位 {info['by_support']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
