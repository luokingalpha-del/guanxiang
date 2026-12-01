"""原典索引的可重跑复核：29 个条目键逐个走一遍"键→卷→快照→引文→摘要"。

为什么需要这个脚本（而不是再写一个"生成器"）：
`ziwei-quanshu.json` 的 23 个键是人工从快照里挑的段落，没有生成器；
`sanming-tonghui.json` / `yuanhai-ziping.json` 有生成器（`_tools/build_bazi_index.py`），
但生成器只能证明"我当年是这么写的"，不能证明"现在仓库里的索引还站得住"。
两份账之间一旦有一个人手改过 JSON，生成器与索引就会各说各话。所以复核要独立于生成：

- **幂等**：只读，不写任何文件；随时可跑；
- **逐条**：给出问题就指名道姓（哪本书、哪个键、哪一项不对），不汇总成一个数；
- **口径唯一**：摘要与快照比对全部走 `engine.knowledge.canon`，不在这里另写一套。

复核的六件事（顺序即失败优先级）：

1. 顶层元数据：`book` 已登记 slug、`slug` 与登记一致、`edition`/`lineage` 非空、
   `collation` 在三值之内、`retrieved_at` 是带 Z 的 ISO 时间；
2. 每条都要有 `juan`/`url`/`revision`/`quote`/`sha256`，且 `quote` ≤ 300 字；
3. `juan` 的快照必须在仓（决策 2：整卷入仓才谈得上离线核）；
4. `sha256 == canon.quote_sha256(quote)`；
5. `quote` 能在该卷快照里 `in` 到（去空白口径）；
6. 同一卷的所有条目共用同一个 `url` 与 `revision`——revision 是**整页**的版本号，
   同卷里出现两个 revision，说明有人把别处的坐标抄了进来（这是"错的 revid 比缺 revid 危险"那条）。
   另外：键的前缀必须是卷名（`卷一·…` 对应 `juan=卷一`），否则键与卷次互相打架。

`terms.json`（术语对照表）也一并复核：它的不变量与索引条目完全一样，
只是没有"卷内 revision 一致"这一条要单独看（它有自己的一组键）。

跑法：`python _tools/verify_canon_index.py`  → 有问题非零退出。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                                  # noqa: E402
from engine.knowledge.schema import (COLLATION_PRINT, COLLATIONS,     # noqa: E402
                                     QUOTE_LIMIT)

CANON_DIR = ROOT / "engine" / "knowledge" / "data" / "canon"
TERMS = CANON_DIR / "terms.json"


def _iso_z(value: str) -> bool:
    text = str(value or "").strip()
    if not text.endswith("Z"):
        return False
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def verify_index_document(path: Path, document: dict) -> list[str]:
    """复核一份索引文件。空列表＝可核（纯函数：给构造样例也能测）。"""
    problems: list[str] = []
    name = path.name

    book = str(document.get("book") or "").strip()
    if not book:
        return [f"{name} 缺 book"]
    try:
        slug = canon.book_slug(book)
    except KeyError as exc:
        return [f"{name}: {exc.args[0]}"]
    if str(document.get("slug") or "").strip() != slug:
        problems.append(f"{name} 的 slug 与 canon.SLUG_BY_BOOK 不一致："
                        f"文件写 {document.get('slug')!r}，登记的是 {slug!r}")
    if not str(document.get("edition") or "").strip():
        problems.append(f"{name} 缺 edition：没有版本说明就等于说'某本书'")
    if str(document.get("collation") or "").strip() not in COLLATIONS:
        problems.append(f"{name} 的 collation 不在 {COLLATIONS} 之内："
                        f"{document.get('collation')!r}")
    collation = str(document.get("collation") or "").strip()
    if not str(document.get("lineage") or "").strip():
        problems.append(f"{name} 缺 lineage：没有谱系就挡不住'同祖本换书名'")
    if not _iso_z(document.get("retrieved_at") or ""):
        problems.append(f"{name} 的 retrieved_at 不是带 Z 的 ISO 时间："
                        f"{document.get('retrieved_at')!r}")

    entries = document.get("entries")
    if not isinstance(entries, dict) or not entries:
        return problems + [f"{name} 的 entries 为空：索引没有条目键就不是索引"]

    by_juan: dict[str, set[tuple[str, int]]] = {}
    for key, entry in entries.items():
        if not isinstance(entry, dict):
            problems.append(f"{name}/{key} 不是对象")
            continue
        juan = str(entry.get("juan") or "").strip()
        url = canon.page_url(entry.get("url") or "")
        revision = entry.get("revision")
        quote = str(entry.get("quote") or "").strip()
        sha = str(entry.get("sha256") or "").strip()

        if not juan:
            problems.append(f"{name}/{key} 缺 juan：快照按卷存，没卷次就找不到底本")
            continue
        if not key.startswith(f"{juan}·"):
            problems.append(f"{name}/{key} 的键前缀与 juan={juan} 不一致："
                            "键即定位，前缀和卷次必须是同一件事")
        if not url.startswith("https://"):
            problems.append(f"{name}/{key} 的 url 不是 https：{url!r}")
        if collation == COLLATION_PRINT:
            # 影印本的「版本」不是一个 id，而是 (扫描件批次, 页码) 这一对。
            # schema.py 早就写明 `revision` 是字符串、影印本的版本"可能是文字"，
            # 所以这里不能套维基的"正整数 revid"判据——那会把唯一一类真核过的证据挡在门外。
            # 但也不能就此放空：要求 revision 里**带上同一页页码**，
            # 否则 url 指向第 36 页、revision 说第 40 页，两边各说各话，没人看得出来。
            revision_text = str(revision or "").strip()
            page_token = url.rstrip("/").rsplit("/", 1)[-1]          # 形如 n36.jpg
            page_key = page_token.rsplit(".", 1)[0]                   # n36
            if not revision_text:
                problems.append(f"{name}/{key} 是影印本却没写 revision（扫描批次 + 页码）")
            elif page_key and page_key not in revision_text:
                problems.append(f"{name}/{key} 的 revision 没带上页码 {page_key!r}："
                                f"{revision_text!r}——影印本的坐标是「哪一批扫描 + 第几页」，"
                                "页码必须在 revision 里，否则重取时对不上")
            else:
                by_juan.setdefault(juan, set()).add((url, revision_text))
        elif not isinstance(revision, int) or isinstance(revision, bool) or revision <= 0:
            problems.append(f"{name}/{key} 的 revision 不是正整数：{revision!r}")
        else:
            by_juan.setdefault(juan, set()).add((url, revision))
        if not quote:
            problems.append(f"{name}/{key} 缺 quote（没有引文就没有'哪一句'）")
        elif len(quote) > QUOTE_LIMIT:
            problems.append(f"{name}/{key} 的引文 {len(quote)} 字超过 {QUOTE_LIMIT} 字上限")
        if not sha:
            problems.append(f"{name}/{key} 缺 sha256：没有摘要就防不住改字")
        elif quote and sha != canon.quote_sha256(quote):
            problems.append(f"{name}/{key} 的 sha256 与 quote 不一致（引文改了字没重算摘要）")

        snapshot = canon.read_snapshot(book, juan)
        if not snapshot:
            problems.append(f"{name}/{key} 的 {juan} 快照没入仓（决策 2）")
        elif quote and canon._normalize(quote) not in canon._normalize(snapshot):
            problems.append(f"{name}/{key} 的引文在 {book}/{juan} 快照里找不到："
                            "引文必须逐字照录，改标点/异体字/拼接两段都会这样")

    for juan, pairs in sorted(by_juan.items()):
        if len(pairs) > 1:
            problems.append(f"{name} 的 {juan} 出现多个 (url, revision) 组合："
                            f"{sorted(pairs)}——revision 是整页版本号，同卷只能有一个")
    return problems


def verify_terms(path: Path = TERMS) -> list[str]:
    """复核术语对照表：与索引条目同一套不变量（除'卷内 revision 一致'）。"""
    if not path.is_file():
        return [f"{path.name} 不存在：术语对照表尚未建立（P4-7 起）"]
    data = json.loads(path.read_text(encoding="utf-8"))
    terms = data.get("terms")
    if not isinstance(terms, dict) or not terms:
        return [f"{path.name} 缺 terms 或为空"]

    problems: list[str] = []
    lookup = {book: entries for book, entries in canon.load_all_indexes().items()}
    for term, item in sorted(terms.items()):
        if not isinstance(item, dict):
            problems.append(f"terms.json/{term} 不是对象")
            continue
        book = str(item.get("book") or "").strip()
        juan = str(item.get("juan") or "").strip()
        quote = str(item.get("quote") or "").strip()
        sha = str(item.get("sha256") or "").strip()
        url = str(item.get("url") or "").strip()
        revision = item.get("revision")

        if book not in lookup:
            problems.append(f"terms.json/{term} 的 book {book!r} 没有索引文件")
            continue
        if not juan:
            problems.append(f"terms.json/{term} 缺 juan")
            continue
        if not url.startswith("https://"):
            problems.append(f"terms.json/{term} 的 url 不是 https：{url!r}")
        if not isinstance(revision, int) or isinstance(revision, bool) or revision <= 0:
            problems.append(f"terms.json/{term} 的 revision 不是正整数：{revision!r}")
        if not quote:
            problems.append(f"terms.json/{term} 缺 quote")
            continue
        if len(quote) > QUOTE_LIMIT:
            problems.append(f"terms.json/{term} 的引文超过 {QUOTE_LIMIT} 字")
        if sha != canon.quote_sha256(quote):
            problems.append(f"terms.json/{term} 的 sha256 与 quote 不一致")
        snapshot = canon.read_snapshot(book, juan)
        if not snapshot:
            problems.append(f"terms.json/{term} 的 {book}/{juan} 快照没入仓")
        elif canon._normalize(quote) not in canon._normalize(snapshot):
            problems.append(f"terms.json/{term} 的引文在 {book}/{juan} 快照里找不到")
        # url/revision 必须来自同书同卷的索引条目（生成器的规矩，这里复核）。
        # 比之前先过 `canon.page_url()`：索引里可能是 API 的百分号编码形，
        # 术语表里是可读形，两者指同一卷，不该因为写法不同被判定为"坐标不同源"。
        same_juan = {(canon.page_url(e.get("url") or ""), e.get("revision"))
                     for e in lookup[book].values()
                     if str(e.get("juan") or "").strip() == juan}
        if same_juan and (canon.page_url(url), revision) not in same_juan:
            problems.append(f"terms.json/{term} 的 (url, revision) 不在 {book}/{juan} 的"
                            f"索引条目里：{(canon.page_url(url), revision)} —— 坐标必须与索引同源")
    return problems


def verify_all(canon_dir: Path | None = None, terms: Path | None = None) -> list[str]:
    base = Path(canon_dir) if canon_dir is not None else CANON_DIR
    problems: list[str] = []
    for path in sorted(base.glob("*.json")):
        if path.name == "terms.json":
            continue
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{path.name} 不是合法 JSON：{exc}")
            continue
        if not isinstance(document, dict) or "entries" not in document:
            problems.append(f"{path.name} 不是索引文件（缺 entries）："
                            "canon 目录下的 JSON 要么是索引，要么是 terms.json")
            continue
        problems.extend(verify_index_document(path, document))
    problems.extend(verify_terms(Path(terms) if terms is not None else TERMS))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="原典索引可重跑复核（只读）")
    parser.add_argument("--canon-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    problems = verify_all(args.canon_dir)
    for line in problems:
        print(f"  - {line}")
    if problems:
        print(f"\n{len(problems)} 个问题：索引与快照/摘要对不上，先修索引再谈引文")
        return 1

    indexes = canon.load_all_indexes(args.canon_dir)
    total = sum(len(entries) for entries in indexes.values())
    terms = 0
    if TERMS.is_file():
        terms = len(json.loads(TERMS.read_text(encoding="utf-8")).get("terms") or {})
    print(f"索引 {len(indexes)} 本 / {total} 个条目键，术语 {terms} 条——全部可核")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
