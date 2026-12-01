"""把八字原典索引写进 `engine/knowledge/data/canon/`（P4-3 的一半）。

跑法：
    .\\_tools\\python311\\python.exe _tools\\build_bazi_index.py

它做三件事，顺序不能反：

1. **先从快照里验引文**：每条 `quote` 必须在对应卷的纯文本快照里 `in` 到（空白归一后）。
   验不过就中止写入——"先在索引里记一句，再让测试去发现快照里没有"是本项目最讨厌的顺序。
2. 算 `sha256`（`canon.quote_sha256`），与 `verify_entry()` 用同一个口径。
3. 写索引：书级元数据（`edition` / `collation` / `lineage` / `source_url` / `retrieved_at`）
   取自抓取日志 `_tools/_scratch/bazi/revisions.json`，**revision 就是那里的 revid**。

`ENTRIES` 里的引文是**逐字摘自快照**的短句（≤300 字），不是转述、不是拼接、不是意译。
改字会让 `tests/test_knowledge_canon_link.py` 直接红——那是故意的。
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.knowledge import canon, sources  # noqa: E402
from engine.knowledge.schema import COLLATION_ELECTRONIC  # noqa: E402

SCRATCH = ROOT / "_tools" / "_scratch" / "bazi"
LOG = SCRATCH / "revisions.json"
EDITION = sources.EDITION_BY_COLLATION[COLLATION_ELECTRONIC]

BOOKS = {
    "三命通會": {
        "page": "三命通會",
        "lineage": "三命通會系",
        "notes": "明·萬民英輯。維基文庫按卷分頁（卷一…卷九），本文件只收了本次核過的卷。",
    },
    "淵海子平": {
        "page": "淵海子平",
        "lineage": "子平系",
        "notes": "宋元子平派編集，維基文庫單頁（本索引記作「全書」）。",
    },
}

# (书名, 段落定位键, 快照卷名, 引文)——引文逐字摘自快照
ENTRIES: list[tuple[str, str, str, str]] = [
    ("三命通會", "卷五·论正官", "卷五",
     "正官者，乃甲见辛、乙见庚之例。阴阳配合，相制有用，成其道也。"
     "故正官为六格之首，止许一位，多则不宜。"),
    ("三命通會", "卷五·论偏官", "卷五",
     "譬小人多凶暴，无忌惮，若无礼法控制之，不惩不戒，必伤其主，"
     "故有制谓之偏官，无制谓之七煞。"),
    ("三命通會", "卷六·魁罡", "卷六",
     "经云：魁罡聚众，发福非常，主为人性格聪明，文章振发，临事果断，秉权好杀。"),
    ("淵海子平", "全書·正官论", "全書",
     "既用提纲作正官，年时支干位，或有一偏官便杂矣！不可不仔细以轻重推测也。"),
    ("淵海子平", "全書·论七杀", "全書",
     "身旺有气为偏官，身弱无制为七杀。"),
    ("淵海子平", "全書·论魁罡", "全書",
     "主人性格聪明、文章振发、临事有断，惟是好杀。"),
]


def _page_url(page: str) -> str:
    """页面 URL 用**原文**（不百分号编码）写进索引。

    MediaWiki API 返回的是 `%E4%B8%89%E5%91%BD…` 那种编码形式，直接落盘会让索引里
    出现两种写法的同一个 URL（`ziwei-quanshu.json` 是人手写的原形，`sanming-tonghui.json`
    曾是编码形），人在 review 时根本认不出这两条指的是同一卷。
    读的时候统一走 `canon.page_url()`（unquote），所以这里存可读形才是主形态。
    """
    return "https://zh.wikisource.org/wiki/" + page.replace(" ", "_")


def main() -> int:
    log = json.loads(LOG.read_text(encoding="utf-8"))
    by_book: dict[str, dict] = {}
    problems: list[str] = []

    for book, key, juan, quote in ENTRIES:
        meta = BOOKS[book]
        page = f"{meta['page']}/{juan}" if meta["page"] != "淵海子平" else meta["page"]
        record = log.get(page)
        if not record:
            problems.append(f"{book}/{key}：抓取日志里没有 {page}")
            continue
        snapshot = canon.read_snapshot(book, record["juan"])
        if not snapshot:
            problems.append(f"{book}/{key}：快照 {canon.snapshot_path(book, record['juan'])} 不存在")
            continue
        if canon._normalize(quote) not in canon._normalize(snapshot):   # noqa: SLF001
            problems.append(f"{book}/{key}：引文在 {record['juan']} 快照里找不到（逐字核不过）")
            continue
        if len(quote) > 300:
            problems.append(f"{book}/{key}：引文 {len(quote)} 字超过 300")
            continue
        book_entry = by_book.setdefault(book, {
            "book": book,
            "slug": canon.book_slug(book),
            "edition": EDITION,
            "collation": COLLATION_ELECTRONIC,
            "lineage": meta["lineage"],
            "source_url": _page_url(meta["page"]),
            "retrieved_at": record["fetched_at"],
            "notes": meta["notes"],
            "entries": {},
        })
        book_entry["entries"][key] = {
            "juan": record["juan"],
            "url": _page_url(page),
            "revision": record["revid"],
            "retrieved_at": record["fetched_at"],
            "quote": quote,
            "sha256": canon.quote_sha256(quote),
        }

    if problems:
        print("引文核不过，未写入任何索引：")
        for line in problems:
            print("  -", line)
        return 1

    for book, data in by_book.items():
        path = canon.index_path(book)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
        print(f"[ok] {book} -> {path.relative_to(ROOT)}（{len(data['entries'])} 条）")
        for key, entry in data["entries"].items():
            print(f"     {key}  revid={entry['revision']}  sha={entry['sha256'][:12]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
