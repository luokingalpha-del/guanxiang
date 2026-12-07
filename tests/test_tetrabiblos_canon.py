"""外文底本的第一份可核样本：Ptolemy《Tetrabiblos》（PG #70850，Ashmand 1822 英译）。

为什么单开一个文件，而不是并进 `test_ziwei_canon.py`：
那边守的是"中文古籍按卷/按篇"的形态——卷名「卷一」「卷三」、键「卷X·篇名」、
书名全是中文。这本书是**第一本外文底本**，它带来的新问题只有三个：

1. **卷名不是"卷X"而是 "Book I"…"Book IV"**。`canon.snapshot_path()` 会把卷名里的
   `/ . \\` 换成全角再拼文件名，所以带空格与大写罗马数字的卷名能不能落地，得有人验一次；
2. **引文是英文句子，动辄 300+ 字**。`QUOTE_LIMIT=300` 是硬上限，于是"1–3 句"这条
   中文口径在这里常常只能放**一句**，甚至一句都放不下（见下）；
3. **没有 revision id**。PG 的电子本编号 70850 顶了 `revision` 的位置——它是整数，
   `verify_canon_index.py` 对 `collation=電子本` 的那条判据能过，但它**不是**页面版本号，
   所以 `LICENSE-CANON.md` §2 专门写了一段口径差异，别把它当维基 revid 看。

## 引文长度的真实分布（不要以为下面这些是截取失误）

32 条抽样覆盖四卷：I 10 / II 6 / III 8 / IV 8（每卷 ≥5）。摘掉结尾的 PG 脚注号后，
**全部**以 `.`/`?`/`!` 收尾，**没有**分号或冒号收尾的引文——这一轮把 P5-80 留下的
4 条短引文与 2 条分号截断逐条处理过，下面的账要按新事实读：

- **仍然短的只有 2 条**：I.IV（58）、III.XVIII（97）。它们不是没抓全：紧随其后的
  句子分别是 327 / 438 字，拼成两句是 386 / 536 字，超过 300 上限，**扩不了**；
  本轮的取舍仍是"宁短不截"，只取完整的那一句。
- **换了引文的有 4 条**（键名不变）：
  - I.XXI（原 68）与 I.XXII（原 88）是"如下"式的**引导句**，本身以冒号收尾、不成完整句；
    下一句分别为 258 / 355 字且**另起一段**（跨段被硬规则禁止），拼起来 327 / 444 字
    也超限。只能换成同章的完整句：I.XXI 取三分性与黄道三角的 258 字句，I.XXII 取
    月亮擢升的 294 字句。
  - IV.II（原 144）与 IV.VII（原 162）原来的首句分别 311 / 358 字，整句超 300，
    只能停在分号处。现在换成同章以句号收尾的句子：IV.II 取"财富持续期"的 182 字句，
    IV.VII 取"以双方本命盘判友敌"的 223 字句。
- 要更饱满的引文（比如 I.IV 那句太阳性质连同下一句），需要放宽 `QUOTE_LIMIT`；
  这不是索引能自己决定的，写在这里等下一轮拍板。

## 这批条目不是知识条目

四卷快照 + 32 个键只证明"外文引文能逐字核"，**没有**任何 `rules_*` 挂到这本书上。
所以这一轮只涨索引（`CANON_KEY_TOTAL_BY_BOOK` 里钉成 32），K1/K4 不该动。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon  # noqa: E402
from engine.knowledge.schema import QUOTE_LIMIT  # noqa: E402

BOOK = "Ptolemy's Tetrabiblos"
SLUG = "tetrabiblos"
JUANS = ("Book I", "Book II", "Book III", "Book IV")

# 卷名 → 正文里的卷首大标题 / 该卷最后一章的章号。
# 头尾都要对：只验"文件非空"挡不住"把 Book III+IV 塞进一个文件"这种拆卷错误。
HEADING = {
    "Book I": "BOOK THE FIRST",
    "Book II": "BOOK THE SECOND",
    "Book III": "BOOK THE THIRD",
    "Book IV": "BOOK THE FOURTH",
}
LAST_CHAPTER = {
    "Book I": "CHAPTER XXVII",
    "Book II": "CHAPTER XIV",
    "Book III": "CHAPTER XIX",
    "Book IV": "CHAPTER X",
}

# P5-80 曾用这个白名单登记"首句超 300、只能截在分号处"的两条（IV.II / IV.VII）。
# 本轮两条都换成了以句号结尾的完整句，白名单清空；留着空集是让"再出现分号截断"立刻变红。
CLIPPED_AT_SEMICOLON: set[str] = set()


@pytest.fixture(scope="module")
def document() -> dict:
    path = canon.index_path(BOOK)
    assert path.is_file(), f"索引文件不存在：{path.name}"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def entries(document) -> dict:
    return document["entries"]


class TestIndexShape:
    def test_book_is_registered_under_its_slug(self, document):
        """书名 → slug 必须登记在 `canon.SLUG_BY_BOOK`：没登记时 `book_slug()` 会抛错，
        而快照目录名就是从 slug 来的，两边不能各写一个近似写法。"""
        assert document["book"] == BOOK
        assert document["slug"] == canon.book_slug(BOOK) == SLUG
        assert canon.index_path(BOOK).name == f"{SLUG}.json"

    def test_metadata_is_complete(self, document):
        """元数据缺一项，这本书就退化成"某本英文书"——版本、谱系、校勘深度都得写。"""
        for field in ("edition", "collation", "lineage", "source_url", "retrieved_at"):
            assert str(document.get(field) or "").strip(), f"缺 {field}"
        assert document["collation"] == "電子本"
        assert document["source_url"].startswith("https://www.gutenberg.org/")

    def test_at_least_twenty_six_entries(self, entries):
        """本轮交付 32 条抽样（每卷 ≥5，全书 ≥26 是这一轮的验收下限）。**准确键数**钉在
        `test_canon_index_verifier.py` 的 `CANON_KEY_TOTAL_BY_BOOK` 里（那边守"每本书的
        键数不许漂"），这里只守下限——同一件事不在两处各钉一个数，否则两处迟早对不上。"""
        assert len(entries) >= 26, f"只有 {len(entries)} 条，抽样不够"

    def test_every_juan_has_entries(self, entries):
        """四卷都要有落点：只有一卷有键，就说明另外三卷的快照没验过。"""
        assert {entry["juan"] for entry in entries.values()} == set(JUANS)

    def test_every_key_parses_a_juan(self, entries):
        """键即定位：`Book I·Ch. IV` 的 `·` 前必须是 `juan`，且卷名必须真有一份快照。"""
        for key, entry in entries.items():
            parts = key.split("·")
            assert len(parts) == 2, f"{key} 不能拆成「卷·章」两段"
            juan, chapter = parts
            assert juan == entry["juan"], f"{key} 的键前缀与 juan={entry['juan']!r} 不一致"
            assert juan in JUANS, f"{key} 的卷名 {juan!r} 不在 {JUANS} 里"
            assert chapter.startswith("Ch. "), f"{key} 的章号段不是 'Ch. …'"
            assert canon.snapshot_path(BOOK, juan).is_file(), f"{juan} 的快照没入仓"


class TestQuotesAreVerbatim:
    def test_every_quote_is_in_its_snapshot(self, entries):
        """**这条是整件事的意义所在**：引文必须能在对应卷快照里逐字 `in` 到。

        口径与 `canon.verify_entry()` 一致（去掉全部空白后比对），否则英文的折行
        会让每条引文都"对不上"——而折行是排版，不是改字。
        """
        for key, entry in entries.items():
            quote = entry["quote"]
            assert quote.strip(), f"{key} 的引文是空的"
            assert len(quote) <= QUOTE_LIMIT, (
                f"{key} 的引文 {len(quote)} 字超过 {QUOTE_LIMIT} 字上限")
            snapshot = canon.read_snapshot(BOOK, entry["juan"])
            assert snapshot, f"{key} 的 {entry['juan']} 快照读不到"
            assert canon._normalize(quote) in canon._normalize(snapshot), (
                f"{key} 的引文在 {entry['juan']} 快照里找不到："
                "引文必须逐字照录——改标点、改拼写、拼接不相邻的句子都会这样")

    def test_every_sha256_matches_the_quote(self, entries):
        """索引里的 `sha256` 必须是这句引文现算出来的（防"落库后被人悄悄改字"）。"""
        for key, entry in entries.items():
            assert entry["sha256"] == canon.quote_sha256(entry["quote"]), (
                f"{key} 的 sha256 与引文不一致：索引没跟着引文改，或引文被改过")

    def test_verify_entry_is_clean_for_all_keys(self, entries):
        """走生产路径再核一遍：`verify_entry()` 把三件事（键在索引、摘要、快照里找得到）
        一次做完。上面两条是分项断言，这条防的是"分项都对、合起来却没跑通"。"""
        problems = []
        for key, entry in entries.items():
            problems.extend(canon.verify_entry(BOOK, key, entry["quote"]))
        assert not problems, "\n".join(problems)

    def test_one_changed_character_is_caught(self, entries):
        """反证：真改一个字，`verify_entry()` 必须同时报摘要不符与"快照里找不到"。

        没有这条，上面几条可能是"永远绿"的假护栏（改引文的人与改快照的人不是同一个时尤其危险）。
        """
        key = next(iter(entries))
        quote = entries[key]["quote"]
        tampered = quote[:-1] + ("X" if quote[-1] != "X" else "Y")
        problems = canon.verify_entry(BOOK, key, tampered)
        assert any("sha256" in item for item in problems), problems
        assert any("快照里找不到" in item for item in problems), problems

    def test_quotes_end_at_a_sentence_or_a_documented_clause_break(self, entries):
        """引文必须收在句末标点；`;`/`:` 收尾只允许出现在白名单里，而白名单现在是空的。

        为什么值得钉住：英文首句动辄 300+ 字，句中被截的条目如果不点名，
        下一个人会以为是抓取脚本截断了；反过来，哪天有人把整句塞进来（超 300），
        这条也会先红。P5-80 的 4 条短引文与 2 条分号截断处理后，**没有任何**条目
        再停在分号/冒号上——所以这里既守"只许句号"，也守"白名单不许偷偷加人"。

        结尾的 PG 脚注号（如 `…dignity.[217]`）先摘掉再判：它是校对本的脚注引用，
        不是句读——引文本身仍然以句号收尾。
        """
        seen = set()
        for key, entry in entries.items():
            text = re.sub(r"\[\d+\]$", "", entry["quote"].rstrip())
            tail = text[-1]
            assert tail in ".!?;:", f"{key} 的引文结尾是 {tail!r}，不是句末标点或分号"
            if tail in ";:":
                seen.add(key)
        assert seen == CLIPPED_AT_SEMICOLON, (
            f"以分号/冒号收尾的条目变了：现在 {sorted(seen)}，登记的是 "
            f"{sorted(CLIPPED_AT_SEMICOLON)}——增删都要改这里并说明理由")


class TestSnapshotsAreWholeBooks:
    def test_four_snapshots_exist_and_are_not_empty(self):
        for juan in JUANS:
            path = canon.snapshot_path(BOOK, juan)
            assert path.is_file(), f"缺 {juan} 的快照"
            assert path.stat().st_size > 4096, f"{juan} 只有 {path.stat().st_size} B，更像截断"
            assert canon.read_snapshot(BOOK, juan).strip(), f"{juan} 是空文件"

    def test_each_snapshot_starts_at_its_own_book_heading(self):
        """拆卷没拆错的第一条证据：文件第一行就是该卷的卷首大标题。

        若把 PG 的书头/目录/前言也切进来，第一行会是 "PTOLEMY'S TETRABIBLOS" 或 "TABLE OF CONTENTS"。
        """
        for juan, heading in HEADING.items():
            lines = canon.read_snapshot(BOOK, juan).splitlines()
            assert lines and lines[0].strip() == heading, (
                f"{juan} 的第一行是 {lines[0][:40]!r}，不是 {heading!r}")

    def test_each_snapshot_reaches_its_last_chapter(self):
        """第二条证据：每卷都收全了——文件里能看到该卷**最后一章**的章号。"""
        for juan, chapter in LAST_CHAPTER.items():
            text = canon.read_snapshot(BOOK, juan)
            assert chapter in text, f"{juan} 里找不到 {chapter}：这一卷没拆全"

    def test_book_three_contains_the_nativities_doctrine(self):
        """Book III 是"出生/本命"那一卷（III.IV = Distribution of the Doctrine of Nativities）。

        这是书籍划分的**内容证据**：只按行号切而切错档时，NATIVITIES 会落到 Book IV 里。
        """
        assert "NATIVITIES" in canon.read_snapshot(BOOK, "Book III")
        for other in ("Book I", "Book II", "Book IV"):
            assert "NATIVITIES" not in canon.read_snapshot(BOOK, other), (
                f"{other} 里也出现了 NATIVITIES：四卷的边界切错了")

    def test_book_two_contains_the_eclipse_doctrine(self):
        """Book II 是"普遍/天象"那一卷（II.V = Mode of Particular Prediction in Eclipses）。"""
        assert "ECLIPSE" in canon.read_snapshot(BOOK, "Book II")
