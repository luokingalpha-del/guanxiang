"""原典层（`engine.knowledge.canon`）的机制测试：索引 + 快照 + 三分校验。

这一层是 P4-2/P4-3 的地基，也是"引文确实出自这卷"唯一**离线可验**的地方
（docs/62 决策 2 的收益）。所以它的失败模式必须被逐条钉住：

1. 索引里没有这个条目键 → 报（防"自己起个像段落名的名字"）；
2. sha256 对不上 → 报（防落库后改字）；
3. 快照缺卷 → 报（决策 2 的前提是整卷入仓，缺了等于没有这层校验）；
4. 引文在快照里找不到 → 报（防拼接、改标点、改异体字）。

另有三条"工具自己"的：slug 未登记要报错（不猜）、卷名里的斜杠不能造出子目录、
空白归一后算摘要（否则换行 vs 空格会产出两条等价摘要）。

真数据的完整性由 `tests/test_knowledge_canon_link.py` 守；这里只用临时目录造样本。
"""

from __future__ import annotations

import json

import pytest

from engine.knowledge import canon

BOOK = "紫微斗數全書"
KEY = "卷一·太極星"
JUAN = "卷一"
QUOTE = "太極星在命宮，主一生之貴顯。"
SNAPSHOT_TEXT = "紫微斗數全書\n\n" + QUOTE + "\n\n南北斗星各有所屬。\n"


@pytest.fixture()
def roots(tmp_path, monkeypatch):
    """把 canon 的根目录换成临时目录（函数在调用时才读这两个常量）。"""
    base = tmp_path / "canon"
    base.mkdir()
    monkeypatch.setattr(canon, "CANON_DIR", base)
    monkeypatch.setattr(canon, "SNAPSHOT_DIR", base / "snapshots")
    return base


def _write_index(base, entries: dict | None = None) -> dict:
    entry = {"juan": JUAN, "url": "https://example.invalid/卷一",
             "revision": 123456, "quote": QUOTE,
             "sha256": canon.quote_sha256(QUOTE)}
    data = {"book": BOOK, "slug": canon.book_slug(BOOK),
            "edition": "测试电子本", "collation": "電子本",
            "lineage": "紫微斗數全書系", "source_url": "https://example.invalid/",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "entries": entries if entries is not None else {KEY: entry}}
    path = base / f"{canon.book_slug(BOOK)}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def _write_snapshot(text: str = SNAPSHOT_TEXT) -> None:
    path = canon.snapshot_path(BOOK, JUAN)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class TestHappyPath:
    def test_index_and_snapshot_line_up(self, roots):
        _write_index(roots)
        _write_snapshot()
        assert canon.verify_entry(BOOK, KEY, QUOTE) == []

    def test_load_all_indexes_returns_book_keyed_entries(self, roots):
        _write_index(roots)
        assert list(canon.load_all_indexes()) == [BOOK]
        assert KEY in canon.load_all_indexes()[BOOK]

    def test_find_in_snapshot_returns_context(self, roots):
        _write_snapshot()
        context = canon.find_in_snapshot(BOOK, JUAN, "主一生之貴顯")
        assert QUOTE in context.replace(" ", "") or "貴顯" in context


class TestThreeChecks:
    def test_unknown_entry_key_is_reported(self, roots):
        _write_index(roots)
        _write_snapshot()
        problems = canon.verify_entry(BOOK, "卷一·看起來很像的一段", QUOTE)
        assert any("索引里没有" in p for p in problems), problems

    def test_changed_quote_breaks_the_hash(self, roots):
        _write_index(roots)
        _write_snapshot()
        problems = canon.verify_entry(BOOK, KEY, QUOTE.replace("貴顯", "富貴"))
        assert any("sha256" in p for p in problems), problems

    def test_missing_snapshot_is_reported(self, roots):
        _write_index(roots)
        problems = canon.verify_entry(BOOK, KEY, QUOTE)
        assert any("快照没入仓" in p for p in problems), problems

    def test_quote_not_in_snapshot_is_reported(self, roots):
        """摘要对得上（索引就是按这句算的），但快照里没有这句话 → 必须报。

        这一条防的是"索引和条目一起被改"，那时摘要对得上、只有底本会说话。
        """
        _write_index(roots)
        _write_snapshot(SNAPSHOT_TEXT.replace(QUOTE, "太極星在身宮，主一生之勞碌。"))
        problems = canon.verify_entry(BOOK, KEY, QUOTE)
        assert any("快照里找不到" in p for p in problems), problems

    def test_entry_without_sha_is_reported(self, roots):
        _write_index(roots, {KEY: {"juan": JUAN, "url": "u", "revision": 1, "quote": QUOTE}})
        _write_snapshot()
        problems = canon.verify_entry(BOOK, KEY, QUOTE)
        assert any("没有记 sha256" in p for p in problems), problems

    def test_entry_without_juan_stops_early(self, roots):
        _write_index(roots, {KEY: {"quote": QUOTE, "sha256": canon.quote_sha256(QUOTE)}})
        problems = canon.verify_entry(BOOK, KEY, QUOTE)
        assert any("没有卷次" in p for p in problems), problems

    def test_book_without_index_is_reported(self, roots):
        problems = canon.verify_entry("三命通會", KEY, QUOTE)
        assert any("没有原典索引" in p for p in problems), problems


class TestToolItself:
    def test_unknown_book_is_a_loud_error(self):
        with pytest.raises(KeyError, match="没有登记 slug"):
            canon.book_slug("某本没登记的书")

    def test_snapshot_path_does_not_escape_its_directory(self, roots):
        path = canon.snapshot_path(BOOK, "卷一/../越界")
        assert path.parent == canon.SNAPSHOT_DIR / canon.book_slug(BOOK)
        assert ".." not in path.name

    def test_sha_ignores_whitespace_differences(self):
        """折行/缩进是排版噪声：去空白后同摘要；字不同则摘要不同。"""
        assert canon.quote_sha256("甲 乙\n丙") == canon.quote_sha256("甲乙丙")
        assert canon.quote_sha256("甲乙丙") != canon.quote_sha256("甲乙丁")

    def test_two_ziwei_titles_get_two_slugs(self):
        """《紫微斗數》与《紫微斗數全書》疑似同祖本，但**文件必须分开**。"""
        assert canon.book_slug("紫微斗數") != canon.book_slug("紫微斗數全書")

    def test_snapshot_missing_returns_empty_string(self, roots):
        assert canon.read_snapshot(BOOK, "卷九") == ""
