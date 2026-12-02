"""紫微 28 条挂《紫微斗數全書》卷次段落的验收（P4-2）。

这一批做的是"定位"，不是"升档"，所以测试守的是两件事：

1. **定位是真的**：段落在索引里、引文 sha256 对得上、引文能在整卷快照里 `in` 到、
   坐标（url/revision/retrieved_at）与索引记的是同一次抓取。四条缺一条，
   "我指到某卷某段"就退化成一句自我评价。
2. **档位没动**：紫微 29 条**全部必须还是 `cited`**。这是反证式断言——谁哪天把某条
   改成 `corroborated`/`verified`，这里立刻红。理由写在 `rules_ziwei.py` 模块 docstring：
   文库只有《全書》与《紫微斗數》且疑似同祖本，凑不出第二个独立来源（docs/62 §3 决策 4）。

另外守两条"防凑数"的：

- `paragraph` 必须是索引里的键（防"自己起个像段落名的名字"，docs/62 §8-6）；
- 没挂上的条目必须**老实留在**"通行本，未校勘"，不许为了 K1 好看临时编一个落点。

不联网：`tests/test_canon.py` 里说得很清楚，联网核对只走 `_tools/` 下的手工脚本，
pytest 只验离线可验的部分（docs/62 §6-5）。
"""

from __future__ import annotations

import json

import pytest

from engine.knowledge import canon, rules_for
from engine.knowledge.schema import (COLLATION_ELECTRONIC, COLLATION_PRINT, QUOTE_LIMIT,
                                     STATUS_CITED, STATUS_CORROBORATED,
                                     STATUS_VERIFIED)
from engine.knowledge import sources

BOOK = "紫微斗數全書"
# 同一本书的**影印底本**（P5-11 起有一条条目挂在这里，见 docs/66）
MINGKAN_BOOK = "紫微斗數全書（明刊本影印）"
LINEAGE = "紫微斗數全書系"
SNAPSHOT_JUANS = ("卷一", "卷二", "卷三")
SNAPSHOT_MIN_BYTES = 10_000

# L1 的两个无许可/上游 IP 存疑的仓库：名字都不许出现在来源链里（docs/62 §6-6）。
BANNED_L1 = ("liangxiangrun", "Renhuai123", "ziwei-doushu")


def _ziwei_rules() -> tuple:
    return tuple(rules_for("ziwei"))


def _anchored() -> list[tuple]:
    """挂了原典落点的 (rule, source)。"""
    return [(rule, rule.citation.sources[0]) for rule in _ziwei_rules()
            if rule.citation.sources and rule.citation.sources[0].is_canonical]


def _index_for(book: str) -> dict:
    """按来源自己的书取索引。

    P5-11 起紫微有**两个底本**：《紫微斗數全書》（维基文库电子本，23 键）与
    《紫微斗數全書（明刊本影印）》（1 键，天刑）。所以"段落键在不在索引里"
    这类断言必须按 `source.book` 各自去查——只查一本会把另一本的键判成"自己起的名字"。
    """
    data = canon.load_index(book)
    assert data is not None, f"{book} 的原典索引没入仓"
    return data


def _books() -> dict[str, dict]:
    """本批挂上的书 → 它的索引（按书分组，供逐本断言用）。"""
    return {book: _index_for(book) for book in sorted({source.book for _, source in _anchored()})}


@pytest.fixture(scope="module")
def index() -> dict:
    data = canon.load_index(BOOK)
    assert data is not None, "《紫微斗數全書》的原典索引没入仓（P4-2 的产物）"
    return data


class TestAnchoredSourcesAreHonest:
    def test_we_anchored_a_real_batch_not_zero(self):
        """先钉住"这批到底挂上了多少"——0 条会让下面所有逐条断言都空转成绿。"""
        anchored = _anchored()
        assert len(anchored) >= 20, (
            f"只挂上 {len(anchored)} 条：要么索引丢了，要么来源没换成 canonical()。"
            "这个下界故意留松（真实值见 P4-2 报告），收紧由主代理决定")

    def test_every_anchored_source_validates(self):
        bad = {}
        for rule, source in _anchored():
            problems = source.validate()
            if problems:
                bad[rule.id] = problems
        assert not bad, bad

    def test_book_lineage_and_collation_are_the_registered_values(self):
        """书名必须与 `canon.SLUG_BY_BOOK` 的键一字不差，否则 `book_slug()` 早就抛 KeyError。

        `collation` 决定"版本栏该说什么"，两个底本各有一套**必须自证**的话：
        電子本要写明"未与影印本对校"（docs/62 §6-1），影印本要写明"人工逐字核對"（docs/66）。
        以前这条只认電子本，是因为那时影印本不存在；现在两本并存，判据改成按 collation 分支，
        而不是放宽成一个"随便哪种都行"。
        """
        for rule, source in _anchored():
            assert source.lineage == LINEAGE, (rule.id, source.lineage)
            assert source.retrieved_at.strip(), rule.id
            if source.collation == COLLATION_PRINT:
                assert source.book == MINGKAN_BOOK, (rule.id, source.book)
                assert "人工逐字核對" in source.edition, (rule.id, source.edition)
            else:
                assert source.book == BOOK, (rule.id, source.book)
                assert source.collation == COLLATION_ELECTRONIC, (rule.id, source.collation)
                assert "未与影印本对校" in source.edition, (rule.id, source.edition)

    def test_every_paragraph_key_exists_in_its_own_index(self):
        """键即定位：索引里没有的键就是自己起的名字（docs/62 §8-6）——按来源自己的书查。"""
        bad = [f"{rule.id}：{source.book} 的索引里没有 {source.paragraph!r}"
               for rule, source in _anchored()
               if source.paragraph not in _index_for(source.book)["entries"]]
        assert not bad, bad

    def test_every_entry_verifies_against_index_and_snapshot(self):
        """三件事一起核：键在索引里 + sha256 对得上 + 引文能在整卷快照里 `in` 到。"""
        problems = []
        for rule, source in _anchored():
            problems.extend(f"{rule.id}：{p}"
                            for p in canon.verify_entry(source.book, source.paragraph,
                                                        source.quote))
        assert not problems, problems

    def test_coordinates_match_the_index_exactly(self):
        """规则里的 url/revision 必须与索引记的是同一次抓取。

        不这么钉的话，索引可以换一版、规则还指着旧 revision："sha256 对得上"
        就变成两处一起改的循环自证。P5-11 起按来源自己的书取索引（两个底本各一套坐标）。
        """
        problems = []
        for rule, source in _anchored():
            entry = _index_for(source.book)["entries"][source.paragraph]
            if source.url != entry["url"]:
                problems.append(f"{rule.id}：url 与索引不一致（{source.url} vs {entry['url']}）")
            if str(source.revision) != str(entry["revision"]):
                problems.append(
                    f"{rule.id}：revision 与索引不一致"
                    f"（{source.revision} vs {entry['revision']}）")
            if source.quote != entry["quote"]:
                problems.append(f"{rule.id}：引文与索引逐字不一致")
            if canon.quote_sha256(source.quote) != entry["sha256"]:
                problems.append(f"{rule.id}：引文 sha256 与索引记录不符")
        assert not problems, problems

    def test_quotes_are_short_enough(self):
        """条目里只放自己那一条短引文，整卷在快照里（docs/62 §6-1 决策 2）。"""
        over = [f"{rule.id}：{len(source.quote)} 字"
                for rule, source in _anchored() if len(source.quote.strip()) > QUOTE_LIMIT]
        assert not over, over

    def test_quotes_are_not_rewritten_into_simplified(self):
        """繁简对照只能用于**定位**，不许把引文改写成简体（P4-2 任务书第 4 条）。

        判据取"卷快照里逐字 `in` 得到"已经由 `verify_entry` 守住；这里再加一条定位键
        的：段落键里的卷次必须是**该书自己的索引里真有的卷名**（电子本是卷一/二/三，
        影印本是 n36 这种页序）——按书分组查，不然两本书的卷名会互相判成伪造。
        """
        for book, data in _books().items():
            juans = {str(entry["juan"]) for entry in data["entries"].values()}
            for rule, source in _anchored():
                if source.book != book:
                    continue
                juan = source.paragraph.split("·", 1)[0]
                assert juan in juans, (rule.id, book, juan, sorted(juans))
                assert source.paragraph.startswith(f"{juan}·"), (rule.id, source.paragraph)


class TestStatusCeiling:
    def test_ziwei_never_goes_above_cited(self):
        """**反证**：紫微 29 条一律 `cited`（docs/62 §3 决策 4）。

        谁把它写成 corroborated/verified，这条就红——而那种升档就是造假：
        文库里的第二个"来源"疑似同祖本，拿它互校等于自证。
        """
        bad = [f"{rule.id}={rule.citation.status}" for rule in _ziwei_rules()
               if rule.citation.status != STATUS_CITED]
        assert not bad, bad

    def test_ziwei_all_validate_and_carry_one_source(self):
        """cited 恰好 1 个来源：多挂一个就要按 corroborated 申报，那是下一批的事。"""
        for rule in _ziwei_rules():
            assert rule.citation.validate() == [], rule.id
            assert len(rule.citation.sources) == 1, rule.id
            assert rule.citation.verified is False, rule.id
            assert rule.citation.status not in (STATUS_CORROBORATED, STATUS_VERIFIED), rule.id

    def test_unanchored_rules_stay_on_the_old_sample_source(self):
        """没挂上的条目必须**老实**留着"通行本，未校勘"，不许临时编落点凑 K1。

        判据是"**有没有申报原典落点**"（`is_canonical`），不是"书名是不是这本书"：
        P4-2 之后未挂原典的条目书名同样是《紫微斗數全書》（它是同一本书的通行本），
        区别只在于有没有 url + revision + 段落 + 引文。用书名判会把两者混成一堆。
        """
        unanchored = [rule for rule in _ziwei_rules()
                      if not rule.citation.sources[0].is_canonical]
        ids = sorted(rule.id for rule in unanchored)
        # 一条自撰（命宫无主星）＋ 三条挂不上原典的星曜读法（孤辰/紅鸞/空亡）。
        # **天刑 P5-11 移出了这份名单**：它现在挂的是明刊本影印的原典原文——
        # 但那不是"找到支持了"，而是"把原书的反对意见挂上去了"，见 docs/66。
        # P5-35 又把 `zw.kong.palace.guanlu` 加进来：官禄宫无主星时以迁移宫取象，
        # 与命宫空宫同构，都是**本盘的结构事实**、不是典籍原文，所以同样不许编落点。
        assert ids == ["zw.guchen.fude", "zw.hongluan.fuqi", "zw.kong.palace.guanlu",
                       "zw.kong.palace.ming", "zw.kongwang.fude"], ids
        for rule in unanchored:
            source = rule.citation.sources[0]
            assert not source.is_canonical, rule.id
            assert source.validate() == [], rule.id


class TestSnapshotsAndIndexShape:
    def test_volume_snapshots_exist_and_are_not_tiny(self):
        """决策 2 的前提：整卷入仓。小于 10KB 基本就是抓到了目录页或空壳。"""
        for juan in SNAPSHOT_JUANS:
            path = canon.snapshot_path(BOOK, juan)
            assert path.is_file(), f"{juan} 快照没入仓：{path}"
            size = path.stat().st_size
            assert size > SNAPSHOT_MIN_BYTES, f"{juan} 快照只有 {size} B"
            assert canon.read_snapshot(BOOK, juan).strip(), juan

    def test_every_entry_juan_has_a_snapshot(self, index):
        """索引里出现的卷次都必须有对应快照文件，否则那条引文离线就核不了。"""
        for key, entry in index["entries"].items():
            juan = str(entry["juan"])
            assert canon.read_snapshot(BOOK, juan), f"{key} 的 {juan} 快照缺失"

    def test_index_metadata_is_the_registered_shape(self, index):
        assert index["book"] == BOOK
        assert index["slug"] == canon.book_slug(BOOK) == "ziwei-quanshu"
        assert index["collation"] in ("影印本", "電子本", "未校勘")
        assert index["lineage"] == LINEAGE
        assert "未与影印本对校" in index["edition"]
        assert index["source_url"].startswith("https://zh.wikisource.org/wiki/")
        assert index["retrieved_at"].strip()
        for key, entry in index["entries"].items():
            for field in ("juan", "url", "revision", "quote", "sha256"):
                assert str(entry.get(field) or "").strip(), f"{key} 缺 {field}"

    def test_snapshot_text_is_not_html_or_wikitext(self):
        """快照是纯文本：混进 `[[..]]`/`{{..}}`/HTML 标签就说明去标记那步漏了。"""
        for juan in SNAPSHOT_JUANS:
            text = canon.read_snapshot(BOOK, juan)
            for token in ("[[", "]]", "{{", "}}", "<br", "<div", "&nbsp;"):
                assert token not in text, (juan, token)


class TestNoL1TextLeaked:
    def test_no_banned_repository_name_in_the_source_chain(self):
        blob_parts: list[str] = []
        for rule in _ziwei_rules():
            for source in rule.citation.sources:
                blob_parts.extend([source.book, source.edition, source.url,
                                   source.lineage, source.paragraph, source.quote])
        blob = " ".join(blob_parts).lower()
        for token in BANNED_L1:
            assert token.lower() not in blob, f"来源链里出现了 L1 仓库名 {token!r}"

    def test_no_banned_repository_name_in_the_canon_files(self):
        canon_dir = canon.index_path(BOOK).parent
        for path in [canon.index_path(BOOK),
                     *(canon_dir / "snapshots" / canon.book_slug(BOOK)).glob("*.txt")]:
            text = path.read_text(encoding="utf-8").lower()
            for token in BANNED_L1:
                assert token.lower() not in text, f"{path.name} 里出现了 {token!r}"


def test_the_sample_source_object_is_still_alive():
    """语料层的样板本身保留（别的测试还在用它当"未校勘"的例子），
    只是这 28 条里的 24 条不再引用它。
    """
    assert sources.ZIWEI_QUANSHU.validate() == []
    assert sources.ZIWEI_QUANSHU.retrieved is False
    assert sources.ZIWEI_QUANSHU.paragraph == ""


def test_every_index_entry_is_used_and_every_used_key_exists():
    """索引与规则必须一一对上：索引里没有死条目，规则里也不许有索引外的键。

    两个方向都要查。只查一个方向的话，删掉一条规则会留下"没人引用但看起来有出处"的
    死条目（K1 数不到它、读者却以为它在），而反过来写了索引外的键就是"看起来像段落名"。
    P4-2 的引文表已经并进索引（`sources.from_index`），所以这里比的是
    「规则引用的段落键」与「索引的条目键」两个集合。

    **P5-11 起按书分别比**：两个底本各有各的索引，混在一起比会让"电子本索引少一条"
    被"影印本索引多一条"抵掉，正反两个方向都失效。
    """
    for book, data in _books().items():
        keys = set(data["entries"])
        used = {source.paragraph for rule in _ziwei_rules()
                for source in rule.citation.sources
                if source.is_canonical and source.book == book}
        assert used <= keys, (book, sorted(used - keys))
        assert keys <= used, (book, sorted(keys - used))
        # JSON 文件必须能被普通解析器读（别把注释/尾逗号写进数据文件）
        json.loads(canon.index_path(book).read_text(encoding="utf-8"))
