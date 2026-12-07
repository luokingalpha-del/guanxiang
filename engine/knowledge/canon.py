"""原典索引与整卷快照的读写（P4-1 地基）。

这一层只做一件事：**把"某书某卷某段"变成机器可查的坐标**，并让"引文确实出自这卷"
这条断言在离线 CI 里可验。它是 docs/62 决策 2（整卷快照入仓）换来的收益：
不联网也能证明引文出处在哪，也不受维基文库限速影响。

## 落仓布局

    engine/knowledge/data/canon/<slug>.json                 每书一份索引
    engine/knowledge/data/canon/snapshots/<slug>/<卷>.txt   整卷原文快照（逐字照录）
    engine/knowledge/data/canon/snapshots/LICENSE-CANON.md  快照目录的单独许可声明

`snapshots/` 单独放一份许可声明，因为它装的是**别人数字化过的文本**：
古籍本身是公有领域，数字化页面（中文维基文库）是 CC BY-SA 3.0。
两个许可混在同一个声明里，等于对本仓库其余部分（AGPL-3.0）说错话。

## 索引形状

    {"book": "紫微斗數全書",
     "slug": "ziwei-quanshu",
     "edition": "维基文库电子本，未与影印本对校",
     "collation": "電子本",
     "lineage": "紫微斗數全書系",
     "source_url": "https://zh.wikisource.org/wiki/紫微斗數全書",
     "retrieved_at": "2026-01-01T00:00:00Z",
     "entries": {
       "卷一·太極星": {"juan": "卷一", "url": "https://…/卷一", "revision": 123456,
                      "quote": "…", "sha256": "…"},
       …}}

`entries` 的键就是条目里 `Source.paragraph` 的取值——**键即定位**。
所以这张表是"段落定位"的唯一真源：条目里写了个索引里没有的键，就是编造，
`check_entry()` 会当场说出来。

## 为什么 sha256 在索引里而不在 `Source` 上

`Source` 只装"去哪里找"，`sha256` 是"找到的东西有没有被悄悄改字"，它属于**语料侧**的
账（同一句引文可能被多条条目引用，摘要不该跟着条目复制多份）。条目侧只留短引文，
校验靠 `verify_quote()` 三件事：键在索引里、摘要对得上、引文能在快照里 `in` 到。
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
from pathlib import Path

CANON_DIR = Path(__file__).resolve().parent / "data" / "canon"
SNAPSHOT_DIR = CANON_DIR / "snapshots"

# 书名 → 目录/文件名 slug。**必须显式登记**：让人肉把《紫微斗數》和《紫微斗數全書》
# 映射成两个 slug 是靠不住的，而这两个恰好疑似同祖本（docs/62 §9-B 第 1 条）。
SLUG_BY_BOOK: dict[str, str] = {
    # ── 八字 ──
    "三命通會": "sanming-tonghui",
    "淵海子平": "yuanhai-ziping",
    "滴天髓": "ditiansui",
    # ── 紫微 ──
    "紫微斗數全書": "ziwei-quanshu",
    "紫微斗數": "ziwei-doushu-pian",
    # 明刊本影印：**同一本书的另一个底本**，所以书名带括注单列。
    # 不并进 `紫微斗數全書` 的原因：那个索引的 `collation` 是「電子本」，
    # 而这个底本是「影印本」；同一个索引文件里混两种校勘深度，
    # `collation` 这个字段就等于摆设（一条条目说电子本、另一条说影印本，文档级只能写一个）。
    "紫微斗數全書（明刊本影印）": "ziwei-mingkan",
    # ── 周易 / 梅花 ──
    "周易": "zhouyi",
    "梅花易數": "meihua-yishu",
    # ── 塔罗 / 占星 ──
    "The Pictorial Key to the Tarot": "waite-pictorial-key",
    "Christian Astrology": "lilly-christian-astrology",
    "Ptolemy's Tetrabiblos": "tetrabiblos",
}


def book_slug(book: str) -> str:
    """书名 → slug。没登记就报错，不猜。"""
    slug = SLUG_BY_BOOK.get(book.strip())
    if not slug:
        raise KeyError(
            f"书名 {book!r} 没有登记 slug：新增原典要先在 canon.SLUG_BY_BOOK 里登记，"
            "否则索引文件会落到两个名字都能指到的地方")
    return slug


def index_path(book: str) -> Path:
    return CANON_DIR / f"{book_slug(book)}.json"


def snapshot_path(book: str, juan: str) -> Path:
    """`<slug>/<卷>.txt`。卷名里的路径符号与点换成全角，避免造出子目录或 `..`。"""
    safe = (juan.strip().replace("/", "／").replace("\\", "＼")
            .replace(".", "．"))
    return SNAPSHOT_DIR / book_slug(book) / f"{safe}.txt"


def quote_sha256(quote: str) -> str:
    """引文摘要：**去掉全部空白**之后算。

    古籍排版会在句中断行（快照按卷整录，引文按句截取），把换行算进摘要会让
    "同一句话换个折行就不一样"。空白在中文古籍引文里是排版噪声，不是内容——
    所以摘要与快照比对都按"去空白"口径，口径写在 `_normalize()` 一处。
    """
    return hashlib.sha256(_normalize(quote).encode("utf-8")).hexdigest()


def load_index(book: str) -> dict | None:
    """读一本书的索引；文件不存在返回 None（不是"空索引"，那会被读成"这书没内容"）。"""
    path = index_path(book)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("entries"), dict):
        raise ValueError(f"{path.name} 缺 entries：索引文件里没有条目键，就不是索引")
    return data


def load_all_indexes(directory: Path | None = None) -> dict[str, dict[str, dict]]:
    """{书名: {条目键: 条目}}，供指标脚本与测试盘点。坏文件抛错，不静默跳过。

    `directory` 只给测试与指标脚本换根目录用；生产路径永远走 `CANON_DIR`。
    """
    base = Path(directory) if directory is not None else CANON_DIR
    out: dict[str, dict[str, dict]] = {}
    if not base.is_dir():
        return out
    for path in sorted(base.glob("*.json")):
        if path.name == "terms.json":
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        book = str(data.get("book") or "").strip()
        entries = data.get("entries")
        if not book or not isinstance(entries, dict):
            raise ValueError(f"{path.name} 缺 book 或 entries")
        out[book] = entries
    return out


def read_snapshot(book: str, juan: str) -> str:
    """读整卷快照；没有就返回空串（调用方据此判断"这卷没入仓"）。"""
    path = snapshot_path(book, juan)
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def page_url(url: str) -> str:
    """页面 URL 的**读取口径**：统一 unquote，只留原文形态。

    为什么需要这一层：维基类站点的 API 返回 `%E4%B8%89%E5%91%BD…` 这种百分号编码，
    而人写索引时写的是 `三命通會`。同一个 URL 两种写法混在仓里，review 时认不出
    "这两条是同一卷"，而且 `Source.url` 会一半可读一半不可读（页面上就是这么显示的）。
    生成器现在存可读形，读取端仍然过一道 unquote —— 两边都归一，才不会因为
    "某个文件是用 old 生成器写的"再分叉一次。
    """
    return urllib.parse.unquote(str(url or "").strip())


def _normalize(text: str) -> str:
    """比对口径：去掉全部空白（见 `quote_sha256` 的说明）。"""
    return re.sub(r"\s+", "", text)


def verify_entry(book: str, key: str, quote: str) -> list[str]:
    """核对一条条目引文是否真的能从索引与快照里追回来。空列表＝可核。

    三件事，缺一不可（docs/62 §8 第 2 条）：

    1. `key` 在索引里（防"填了个看起来像的段位名"）；
    2. 索引里记的 `sha256` 与条目里这句引文一致（防落库后被人悄悄改字）；
    3. 引文能在对应卷的快照里 `in` 到（防"摘要对得上但根本没这句话"）。
    """
    problems: list[str] = []
    index = load_index(book)
    if index is None:
        return [f"{book} 没有原典索引（{index_path(book).name} 不存在）"]
    entry = index["entries"].get(key)
    if entry is None:
        return [f"{book} 的索引里没有条目键 {key!r}：段落定位必须是索引里的键，不能自己起名"]

    recorded = str(entry.get("sha256") or "").strip()
    actual = quote_sha256(quote)
    if not recorded:
        problems.append(f"{book}/{key} 的索引条目没有记 sha256：没有摘要就无法防改字")
    elif recorded != actual:
        problems.append(
            f"{book}/{key} 的 sha256 对不上：索引记 {recorded[:12]}…，这句算出来 "
            f"{actual[:12]}…（要么引文改了字，要么索引没跟着改）")

    juan = str(entry.get("juan") or "").strip()
    if not juan:
        problems.append(f"{book}/{key} 的索引条目没有卷次：快照按卷存，没卷次就找不到底本")
        return problems
    snapshot = read_snapshot(book, juan)
    if not snapshot:
        problems.append(
            f"{book} 的 {juan} 快照没入仓（{snapshot_path(book, juan).name}）："
            "决策 2 就是把整卷放进仓里，靠它离线验证引文，缺了就等于没有这层校验")
    elif _normalize(quote) not in _normalize(snapshot):
        problems.append(
            f"{book}/{juan} 的快照里找不到这条引文：引文必须逐字照录，"
            "改标点、改异体字、拼接两段都会导致这里对不上")
    return problems


def find_in_snapshot(book: str, juan: str, needle: str, context: int = 60) -> str:
    """在快照里按子串找一段并带上下文返回（给人工核引用时用；找不到返回空串）。

    抓引文时用它比自己数行可靠：先把原句贴进来，再取上下文确认没跨句拼接。
    """
    snapshot = read_snapshot(book, juan)
    if not snapshot:
        return ""
    flat = _normalize(snapshot)
    target = _normalize(needle)
    at = flat.find(target)
    if at < 0:
        return ""
    return flat[max(0, at - context): at + len(target) + context]
