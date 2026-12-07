"""《滴天髓》原典层（整篇快照 + 索引）的自检与反证（P5-2）。

这一批只交付"底本 + 索引"，**没有任何知识条目挂到滴天髓上**（条目要用的旺衰/用神谓词
引擎里还没有）。所以这里的断言全部针对语料侧：索引能不能被独立复核、快照是不是整篇照录、
生成器与落库的索引有没有各说各话。

三层，顺序即失败优先级：

1. **正数据必须过**：11 个键逐个走 `canon.verify_entry()`——键在索引里 + sha256 对得上 +
   引文能在该篇快照里 `in` 到；同一篇只许有一个 (url, revision)；快照是 UTF-8 + LF。
    # P5-21 加 1 个（11 → 12）：戰合論·動局有能合而靜——`bz.ditian.tongguan` 的
    # 机制落点。〈通隔論〉只给「通关」这个名字与三种手段，
    # 「合站错边就增凶势」这一层只在〈戰合論〉里说，两条落点各承担一半。
   键数**钉成常量**（`KEYS_BY_JUAN`）：失掉一半也全绿，就等于什么都没验。
2. **生成器与索引必须一致**：`_tools/build_ditian_index.py` 的 `ENTRIES` 是引文的书写处，
   `ditiansui.json` 是落库结果。人改过 JSON 而没跑生成器（或反过来），这里立刻报。
3. **反证**：改一个字节、把键挂到别的篇的引文上、把键指向错的页、编一个不存在的键、
   同一篇塞两个 revision——每条都必须被真实代码路径抓到，不许 mock。

为什么不在这里联网核 revid：docs/62 §6-5 明确"网络核对不是 pytest 的事"。索引里的 revision
是抓取当时从 API 响应落盘的（`_tools/_scratch/ditiansui/api/*.json`，已 gitignore），
测试只负责"仓内这份账自洽"。
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                                    # noqa: E402
from engine.knowledge.schema import COLLATIONS, QUOTE_LIMIT           # noqa: E402

BOOK = "滴天髓"
SLUG = "ditiansui"
CANON = ROOT / "engine" / "knowledge" / "data" / "canon"
INDEX = CANON / f"{SLUG}.json"

# 每篇（＝维基文库的一个子页）各几个键。**钉住**，不是 `>= 8`：
# 松口之后索引少一半也能绿，"全绿"就不再是证据。
# 12 键 / 11 篇：體用論 取两段（体用正法 + 體用之用≠用神之用），其余一篇一键。
# 健康批再加 3 键（12 → 15 键 / 12 篇）：〈疾病論〉三键——忌神入五臟而病凶、
# 又看虛實、木不受水者血病。三条 `bz.jiankang.*` 的落点全在这里。
KEYS_BY_JUAN = {
    "衰旺論": 1,
    "月令論": 1,
    "地支論": 1,
    "眾寡論": 1,
    "體用論": 2,
    "通隔論": 1,
    "中和論": 1,
    "順逆論": 1,
    "從化論－真": 1,
    "從化論－假": 1,
    "戰合論": 1,
    "疾病論": 3,
}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def index() -> dict:
    return canon.load_index(BOOK)


@pytest.fixture(scope="module")
def builder():
    return _load("build_ditian_index", ROOT / "_tools" / "build_ditian_index.py")


@pytest.fixture(scope="module")
def verifier():
    return _load("verify_canon_index", ROOT / "_tools" / "verify_canon_index.py")


class TestRealDataPasses:
    def test_top_level_metadata_is_complete(self, index):
        """书级元数据：slug 已登记、collation 在三值内、retrieved_at 是带 Z 的版本时间。"""
        assert index is not None, f"{INDEX.name} 不存在：索引没建就等于这批没交付"
        assert index["book"] == BOOK
        assert index["slug"] == canon.book_slug(BOOK) == SLUG
        assert index["collation"] in COLLATIONS
        assert index["lineage"].strip(), "没有谱系就挡不住『同祖本换书名』"
        assert index["edition"].strip(), "不写版本等于不说是哪一版"
        assert index["source_url"] == "https://zh.wikisource.org/wiki/滴天髓"
        stamp = str(index["retrieved_at"]).strip()
        assert stamp.endswith("Z")
        datetime.fromisoformat(stamp.replace("Z", "+00:00"))   # 不是 ISO 就抛

    def test_key_count_is_pinned_per_pian(self, index):
        """键数按篇钉住：既防"少了一半还全绿"，也防"多挂了几段没人知道"。
        """
        assert set(index["entries"]) and len(index["entries"]) == sum(KEYS_BY_JUAN.values())
        counted: dict[str, int] = {}
        for key, entry in index["entries"].items():
            counted[entry["juan"]] = counted.get(entry["juan"], 0) + 1
        assert counted == KEYS_BY_JUAN

    def test_every_key_passes_the_three_way_check(self, index):
        """键∈索引 + sha256 对得上 + 引文能在该篇快照里逐字 `in` 到。11 条逐个走。"""
        problems: list[str] = []
        for key, entry in index["entries"].items():
            assert len(entry["quote"]) <= QUOTE_LIMIT, f"{key} 的引文超过 {QUOTE_LIMIT} 字"
            problems.extend(canon.verify_entry(BOOK, key, entry["quote"]))
        assert not problems, "\n".join(problems)

    def test_key_prefix_and_url_tell_the_same_story(self, index):
        """键前缀＝juan；url 必须指回维基文库的**一个子页**（键即定位，两者不许各说各话）。

        注意 url 末尾是子页编号（`滴天髓/12`），不是篇名——篇名只出现在 `juan` 与快照文件名里。
        所以这里只能钉"是编号子页"这件事；"同一篇只有一个 url+revision"由下一条守。
        """
        for key, entry in index["entries"].items():
            juan = entry["juan"]
            assert key.startswith(f"{juan}·"), key
            url = canon.page_url(entry["url"])
            prefix = "https://zh.wikisource.org/wiki/滴天髓/"
            assert url.startswith(prefix), (key, url)
            assert re.fullmatch(r"\d{2}", url[len(prefix):]), (key, url)

    def test_one_revision_per_pian(self, index):
        """revision 是**整页**的版本号：同一篇出现两个，就是把别处的坐标抄了进来。"""
        by_juan: dict[str, set[tuple[str, int]]] = {}
        for key, entry in index["entries"].items():
            assert isinstance(entry["revision"], int) and entry["revision"] > 0
            assert entry["retrieved_at"] == entry["retrieved_at"].strip()
            by_juan.setdefault(entry["juan"], set()).add(
                (canon.page_url(entry["url"]), entry["revision"]))
        for juan, pairs in by_juan.items():
            assert len(pairs) == 1, f"{juan} 有多个 (url, revision)：{sorted(pairs)}"

    def test_snapshots_are_utf8_with_lf_and_hold_their_quotes(self, index):
        """整篇快照：UTF-8、LF、非空，且引文确实在文件里（不是只在 JSON 里长得像）。"""
        for juan in KEYS_BY_JUAN:
            path = canon.snapshot_path(BOOK, juan)
            assert path.is_file(), f"{juan} 的快照没入仓：{path}"
            raw = path.read_bytes()
            assert b"\r" not in raw, f"{juan} 的快照里有 CR：这批要求 UTF-8 + LF"
            text = raw.decode("utf-8")
            assert text.strip(), f"{juan} 的快照是空的"
            for key, entry in index["entries"].items():
                if entry["juan"] == juan:
                    assert canon._normalize(entry["quote"]) in canon._normalize(text), key

    def test_two_conghua_pages_do_not_share_a_snapshot_file(self):
        """《從化論－真》与《從化論－假》靠全角连字符区分：路径换算若吃掉它，两篇就撞成一个文件。"""
        real = canon.snapshot_path(BOOK, "從化論－真")
        fake = canon.snapshot_path(BOOK, "從化論－假")
        assert real != fake
        assert real.is_file() and fake.is_file()
        assert real.read_text(encoding="utf-8") != fake.read_text(encoding="utf-8")

    def test_generator_entries_match_the_checked_in_index(self, index, builder):
        """生成器声明的 11 条与落库的索引逐字段一致（引文、摘要、篇名）。

        这条反的是"人改了 JSON 没跑生成器"：两份账各说各话时，索引就只是一份手抄件。
        """
        declared = {}
        for juan, locator, quote in builder.ENTRIES:
            declared[f"{juan}·{locator}"] = (juan, quote)
        assert set(declared) == set(index["entries"]), (
            "生成器的键与落库的键不一致：" + repr(sorted(set(declared) ^ set(index["entries"]))))
        for key, (juan, quote) in declared.items():
            entry = index["entries"][key]
            assert entry["juan"] == juan, key
            assert entry["quote"] == quote, f"{key} 的引文与生成器声明的不一致"
            assert entry["sha256"] == canon.quote_sha256(quote), key

    def test_generator_quotes_are_verbatim_in_the_snapshots(self, builder):
        """生成器里的每条引文都必须在快照里 `in` 到——先核引文再写索引，顺序不能反。"""
        for juan, locator, quote in builder.ENTRIES:
            snapshot = canon.read_snapshot(BOOK, juan)
            assert snapshot, f"{juan} 没有快照"
            assert canon._normalize(quote) in canon._normalize(snapshot), f"{juan}·{locator}"

    def test_repo_verifier_accepts_this_document(self, index, verifier):
        """仓库的独立复核脚本对这份索引不报问题（含键前缀与卷内 revision 一致两条）。"""
        problems = verifier.verify_index_document(INDEX, index)
        assert not problems, "\n".join(problems)


class TestFalsification:
    """每条都打真实代码路径：`canon.verify_entry` 与仓库复核器，没有 mock。"""

    def test_one_changed_byte_in_a_quote_is_caught(self, index):
        """改一个字：摘要对不上 **且** 快照里找不到，两条都该报。"""
        key = "衰旺論·旺則宜洩宜傷"
        quote = index["entries"][key]["quote"]
        tampered = quote[:-1] + "改"
        problems = canon.verify_entry(BOOK, key, tampered)
        assert any("sha256" in item for item in problems), problems
        assert any("快照里找不到" in item for item in problems), problems

    def test_a_key_carrying_another_pages_quote_is_caught(self, index):
        """把《月令論》的键配上《衰旺論》的引文：键是定位，配错页必须报错。"""
        key = "月令論·令星乃命之至要"
        foreign = index["entries"]["衰旺論·旺則宜洩宜傷"]["quote"]
        problems = canon.verify_entry(BOOK, key, foreign)
        assert any("sha256" in item for item in problems), problems
        assert any("月令論" in item and "快照里找不到" in item for item in problems), problems

    def test_a_key_moved_to_the_wrong_pian_is_caught(self, index, verifier):
        """文档级：把一条 entry 的 juan 改成别的篇，键前缀与卷次立刻打架。"""
        document = copy.deepcopy(index)
        key = "通隔論·關隔與通關"
        document["entries"][key]["juan"] = "衰旺論"
        problems = verifier.verify_index_document(INDEX, document)
        assert any("键前缀与 juan" in item for item in problems), problems

    def test_a_fabricated_key_is_caught(self, index):
        """编一个不存在的键：索引里没有它，就不许拿来当段落定位。"""
        problems = canon.verify_entry(
            BOOK, "衰旺論·本輪沒有這一段",
            index["entries"]["衰旺論·旺則宜洩宜傷"]["quote"])
        assert problems and "没有条目键" in problems[0], problems

    def test_a_second_revision_in_one_pian_is_caught(self, index, verifier):
        """同一篇塞两个 revision：复核器必须报出来（说明有人把别处的坐标抄了进来）。

        只能拿《體用論》试——它是这批唯一一篇取了两个键的；单键篇改一个 revision
        仍然是"一篇一个坐标"，不该报错（那正是这条判据的分辨率）。
        """
        document = copy.deepcopy(index)
        twin = [key for key, entry in document["entries"].items()
                if entry["juan"] == "體用論"]
        assert len(twin) == 2, twin
        document["entries"][twin[0]]["revision"] = int(
            document["entries"][twin[0]]["revision"]) + 1
        problems = verifier.verify_index_document(INDEX, document)
        assert any("多个 (url, revision)" in item for item in problems), problems
        assert any("體用論" in item for item in problems), problems

    def test_a_tampered_snapshot_breaks_the_quote_check(self, tmp_path, monkeypatch):
        """快照被改一个字也要红：把 SNAPSHOT_DIR 指到临时目录，放一份改过字的《月令論》。

        这里不是 mock：`read_snapshot()` 与 `verify_entry()` 走的仍是仓库代码，
        只是把"快照根目录"换成临时目录——否则要动真快照才能测出这条。
        """
        juan = "月令論"
        original = canon.snapshot_path(BOOK, juan).read_text(encoding="utf-8")
        doctored = original.replace("令星，乃命之至要", "令星，乃命之至要!!", 1)
        assert doctored != original

        fake_dir = tmp_path / "snapshots"
        (fake_dir / SLUG).mkdir(parents=True)
        (fake_dir / SLUG / f"{juan}.txt").write_text(doctored, encoding="utf-8")
        monkeypatch.setattr(canon, "SNAPSHOT_DIR", fake_dir)

        problems = canon.verify_entry(
            BOOK, "月令論·令星乃命之至要",
            canon.load_index(BOOK)["entries"]["月令論·令星乃命之至要"]["quote"])
        # 插入的字落在引文里，引文不再是快照的连续子串
        assert any("快照里找不到" in item for item in problems), problems
