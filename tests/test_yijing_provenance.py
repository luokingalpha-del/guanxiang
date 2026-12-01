"""《周易》64 卦的**来源定位**（`revision` / `retrieved_at`）契约。

## 这个文件在防什么

`engine/gua/data/yijing.json` 是"卦辞/爻辞正文"这份数据的唯一真源。它原来只有
`source_url`——URL 只说明"我看过哪个页面"，不说明"我看的是**哪一版**"。维基文库
子页的标题不变而正文随时会被编辑，所以一条引文光有 URL 是不可复核的：
明年再打开同一个 URL，看到的是别人改过的字，而我们没有任何字段能指出
"你要的那一版是哪一版"。

`revision`（MediaWiki `revid`）补上了这个坐标：拿
`?oldid=<revision>` 就能重取到一字不差的同一版。本文件把这件事钉成 64 条断言，
并且**只验离线可验的部分**（不联网、不依赖 `_tools/_scratch`，缺失时整块跳过）。

四条容易"看起来有、其实没有"的失效方式，逐条对应一个测试：

1. **字段在但值是空的/错的**：64 卦里漏掉几卦（复制粘贴时最容易漏最后几卦），
   或有卦的 `revision` 是字符串 `"2404991"`、是 `0`、是 `null`。
2. **一个 revision 被复制到多个卦上**：这不会让任何现有断言变红，只会让
   "这一卦可重取"变成假的。故要求 64 个 revision 里至少 60 个不同值
   （留 4 个余量，是因为理论上两卦可以指向同一页；但 64 个里出现大量重复，
   只可能是复制粘贴出来的假数据）。实测当前是 64/64 全不同。
3. **`retrieved_at` 不是时间**：写成 `"2026-12-01"`（无时分秒）、
   `"2026-12-01 13:39"`（无时区）、或中文"2026年12月1日"。故用
   `datetime.fromisoformat` **直接**解析并且要求带 UTC 偏移。
4. **加了字段却把读正文的代码路径撞坏**：`engine/gua/texts.py` 按 `name` 索引、
   按 `lines` 取爻辞。加字段本身不该影响它，但"顺手重排了结构"会——
   这一条用一个**派生出新 dict**的函数（`for_cast`）反向对照 json，
   而不是拿 json 跟它自己比（后者必然相等，等于没验）。

## 不验什么（写清楚，免得后来者以为这里漏了）

- **不验 revision 与正文是否真的对得上**：那需要 `?oldid=` 重取正文并逐字比对，
  属于联网核对（`_tools/fetch_yijing_revisions.py` 的活）。本机 2026-12-01 的
  旁证是 `_tools/_scratch/pages/NN.html` 快照页脚 `oldid` 与 64 个 revid 逐个相同，
  但这依赖 gitignore 的临时目录，不能进 pytest。
- **不验字句对错**：`revision` 是**页面版本号，不是校勘结论**。这批数据仍是单一
  电子本，未与影印本/帛书本对校（见 json `edition_note` 与 `disputed`）。
- **抓不到"把某个字改了"**：读正文的用例是拿 json 与 `for_cast` 的派生结果对照，
  两边读的是同一个文件，改字会同时改两边。改字这件事本仓库另有防线
  （`docs/52` §2 的 `disputed` 清单 + `?oldid=` 重取），不在这里重复造假防线。
- **不提高档位**：本文件不碰 `engine/knowledge/**`，周易的档位上限仍是
  `cited` + 子页定位（见 `docs/62` §3：经文与注疏是同一本的不同版本，互校是自证）。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from engine.gua import texts
from engine.gua.constants import HEXAGRAM_TABLE

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "engine" / "gua" / "data" / "yijing.json"

# 抓取脚本落的原始响应缓存（.gitignore 下）。它不存在时相关测试整块跳过——
# 但"跳过"不等于"放弃校验"：那两条验的是"json 里写下的 sha256/字节数是不是真的"，
# 换台机器没有缓存文件就无从验起，硬编码一份期望值只会变成第二处真源。
CACHE_PATH = ROOT / "_tools" / "_scratch" / "zhouyi" / "revisions.json"

# 顺序也要钉住：新增字段一律追加在尾部，不许插到 guaci/lines 中间——
# diff 里应当只有"多了两行"，而不是"整个文件重排"。
EXPECTED_HEXAGRAM_KEYS = [
    "number", "name", "name_source", "guaci", "lines",
    "source_url", "revision", "retrieved_at",
]

# 只有乾、坤有第 7 项（用九 / 用六），其余六爻。写死具体卦号而不是"允许 6 或 7"，
# 因为"某卦多了一条爻辞"正是最该炸的错：cards 契约里静卦只给卦辞，
# 多一条会被模型当成第七爻引用。
EXTRA_LINE_HEXAGRAMS = {1: "乾", 2: "坤"}

PAGE_URL_RE = re.compile(r"^https://zh\.wikisource\.org/zh-hans/周易/\S+$")


@pytest.fixture(scope="module")
def payload() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def hexagrams(payload) -> list[dict]:
    return payload["hexagrams"]


# ─────────────────────── 1. 四件套：url + revision + retrieved_at ───────────────────────


class TestProvenanceFields:
    def test_sixty_four_hexagrams_in_order(self, hexagrams):
        assert len(hexagrams) == 64
        assert [item["number"] for item in hexagrams] == list(range(1, 65))

    def test_hexagram_key_order_is_append_only(self, hexagrams):
        """键集与顺序都钉住：增多一个字段要来这里改一行，不许悄悄混进来。"""
        for item in hexagrams:
            assert list(item) == EXPECTED_HEXAGRAM_KEYS, item["name"]

    def test_every_hexagram_has_url_revision_and_retrieved_at(self, hexagrams):
        for item in hexagrams:
            for field in ("source_url", "revision", "retrieved_at"):
                assert field in item, f"第 {item['number']} 卦 {item['name']} 缺 {field}"
            assert isinstance(item["source_url"], str) and item["source_url"].strip()
            assert isinstance(item["retrieved_at"], str) and item["retrieved_at"].strip()

    def test_revision_is_a_positive_integer(self, hexagrams):
        for item in hexagrams:
            revision = item["revision"]
            # bool 是 int 的子类：`True` 会被 `isinstance(x, int)` 放过去，故单独排除
            assert not isinstance(revision, bool), f"{item['name']} 的 revision 是布尔值"
            assert isinstance(revision, int), f"{item['name']} 的 revision 不是整数：{revision!r}"
            assert revision > 0, f"{item['name']} 的 revision 不是正整数：{revision}"

    def test_source_url_is_a_zh_hans_hexagram_subpage(self, hexagrams):
        for item in hexagrams:
            # 繁简两套页名指向同一页；这批取的是 zh-hans 变体（见 json source[1]）
            assert PAGE_URL_RE.match(unquote(item["source_url"])), item["source_url"]
            path = urlsplit(item["source_url"]).path
            assert path.count("/") >= 3, f"页名少了 /周易/ 前缀：{item['source_url']}"

    def test_source_urls_are_pairwise_distinct(self, hexagrams):
        urls = [item["source_url"] for item in hexagrams]
        assert len(set(urls)) == 64, "有卦共用了同一条 source_url"

    def test_at_least_sixty_distinct_revisions(self, hexagrams):
        """防"一个 revid 复制 64 遍"——那种数据能过上面所有断言。"""
        revisions = [item["revision"] for item in hexagrams]
        assert len(set(revisions)) >= 60, (
            f"64 卦只有 {len(set(revisions))} 个不同 revision；"
            "大概率是复制粘贴，不是真的逐卦查过")

    def test_retrieved_at_is_iso8601_with_timezone(self, hexagrams):
        """`retrieved_at` 的口径是**该 revision 的时间戳**（rvprop=timestamp），UTC。"""
        for item in hexagrams:
            raw = item["retrieved_at"]
            stamp = datetime.fromisoformat(raw)     # 不接受"2026年12月1日"这类写法
            assert stamp.tzinfo is not None, f"{item['name']} 的 retrieved_at 没有时区：{raw}"
            assert stamp.utcoffset() == timedelta(0), f"{item['name']} 的 retrieved_at 不是 UTC：{raw}"
            assert stamp.year >= 2001, f"{item['name']} 的 retrieved_at 早得不合理：{raw}"


# ─────────────────────────────── 2. 正文本身仍然完整 ───────────────────────────────


class TestTextStillIntact:
    def test_guaci_and_lines_are_not_empty(self, hexagrams):
        for item in hexagrams:
            assert item["guaci"].strip(), f"第 {item['number']} 卦 {item['name']} 的卦辞是空的"
            assert item["lines"], f"第 {item['number']} 卦 {item['name']} 没有爻辞"
            for index, line in enumerate(item["lines"], start=1):
                assert line.strip(), f"{item['name']} 第 {index} 条爻辞是空的"

    def test_line_counts_are_six_except_qian_and_kun(self, hexagrams):
        seven = {item["number"] for item in hexagrams if len(item["lines"]) == 7}
        assert seven == set(EXTRA_LINE_HEXAGRAMS), f"多于六爻的卦应当是乾/坤，实际 {seven}"
        for item in hexagrams:
            expected = 7 if item["number"] in EXTRA_LINE_HEXAGRAMS else 6
            assert len(item["lines"]) == expected, f"{item['name']} 的爻辞条数是 {len(item['lines'])}"

    @pytest.mark.parametrize("number,word", sorted(EXTRA_LINE_HEXAGRAMS.items()))
    def test_seventh_line_is_yong_jiu_or_yong_liu(self, hexagrams, number, word):
        item = next(row for row in hexagrams if row["number"] == number)
        assert len(item["lines"]) == 7
        assert item["lines"][6].startswith("用"), item["lines"][6]
        assert item["name"] == word

    def test_names_are_unique(self, hexagrams):
        names = [item["name"] for item in hexagrams]
        assert len(set(names)) == 64

    def test_number_matches_the_repo_hexagram_table(self, hexagrams):
        """卦号↔卦名对着 `constants.HEXAGRAM_TABLE` 验，不拿 json 自证。"""
        expected = {row[0]: row[1] for row in HEXAGRAM_TABLE}
        assert len(expected) == 64
        actual = {item["number"]: item["name"] for item in hexagrams}
        assert actual == expected


# ─────────────────────── 3. 反证：读正文的代码路径没被撞坏 ───────────────────────


class TestReadPathUnchanged:
    def test_for_cast_guaci_matches_the_json(self, hexagrams):
        """`for_cast` 会**派生新 dict**，所以这条不是拿 json 跟自己比。"""
        for item in hexagrams:
            out = texts.for_cast(item["name"], [])
            assert out["available"] is True, item["name"]
            assert out["guaci"] == item["guaci"], f"{item['name']} 的卦辞取出来变了"
            # 静卦不给爻辞：这是既有契约，加字段不许撞坏它
            assert out["yaoci"] == [], f"{item['name']} 静卦却带出了爻辞"
            # 来源仍是"维基文库《周易》 + 该卦 URL"，没有因为新增字段而漂移
            assert out["source"] == "维基文库《周易》" + item["source_url"]
            assert out["fetched"] == "2026-11-30"

    def test_line_texts_returns_the_first_six_lines(self, hexagrams):
        for item in hexagrams:
            picked = texts.line_texts(item["name"], None)
            assert [row["position"] for row in picked] == [1, 2, 3, 4, 5, 6], item["name"]
            assert [row["text"] for row in picked] == item["lines"][:6]

    def test_moving_lines_are_picked_by_position(self, hexagrams):
        for item in hexagrams:
            picked = texts.line_texts(item["name"], [2, 5])
            assert [row["text"] for row in picked] == [item["lines"][1], item["lines"][4]]

    def test_entry_is_indexed_by_name_and_unknown_returns_none(self, hexagrams):
        for item in hexagrams:
            assert texts.entry(item["name"]) is not None
        assert texts.entry("这不是卦名") is None

    def test_disputed_flag_is_consistent_with_the_json(self, payload, hexagrams):
        disputed = payload.get("disputed") or {}
        for item in hexagrams:
            out = texts.for_cast(item["name"], [])
            if item["name"] in disputed:
                assert out["status"] == "disputed"
                assert out["disputed"] == disputed[item["name"]]
            else:
                assert out["status"] == "single_source"
                assert out["disputed"] == []

    def test_known_disputed_hexagrams_are_still_listed(self, payload):
        """`disputed` 是"已知存疑、照来源保留"的清单（docs/52 §2），不许悄悄少一条。

        少了不会让任何一致性断言变红（json 与 for_cast 会一起少），但读数时
        「这卦断句各本不同」那句提示就没了——这是静默降级，正好该在这里炸。
        """
        disputed = payload.get("disputed") or {}
        assert {"讼", "剥", "坎"} <= set(disputed), sorted(disputed)
        assert len(disputed) == 3, sorted(disputed)
        for name, rows in disputed.items():
            assert rows, f"{name} 的存疑清单是空的（空清单等于标记失效）"

    def test_source_note_is_still_the_edition_note(self, payload):
        """边界层那句"单一来源、未对校"必须还在——别被新增元数据挤掉了。"""
        assert texts.source_note() == payload["edition_note"]
        assert "未做第二版本逐字对校" in texts.source_note()


# ────────────────── 4. 顶层元数据：说清 revision 是什么、不是什么 ──────────────────


class TestTopLevelMetadata:
    def test_a_source_entry_documents_the_revision_batch(self, payload):
        blob = "\n".join(
            (entry.get("url") or "") + "\n" + (entry.get("note") or "")
            for entry in payload["source"])
        # API、取哪几个字段、按什么页名、哪天取的——四样都要写出来
        assert "prop=revisions" in blob
        assert "rvprop=ids" in blob and "timestamp" in blob
        assert "revid" in blob
        assert "source_url" in blob            # 页名从哪来
        assert "2026-12-01" in blob            # 哪一天
        assert "周易/乾" in blob and "周易/未濟" in blob

    def test_a_note_says_revision_is_not_a_collation_result(self, payload):
        notes = payload["notes"]
        hits = [note for note in notes if "revision" in note and "校勘" in note]
        assert hits, "notes 里缺一条『revision 不是校勘结论』的说明"
        assert any("不是校勘结论" in note for note in notes)
        assert any("单一电子本" in note or "影印本" in note for note in notes)

    def test_edition_note_still_claims_single_source(self, payload):
        assert "单一来源" in payload["edition_note"]
        assert "未做第二版本逐字对校" in payload["edition_note"]
        # 这一批只做定位，不许借机把"未对校"改成"已对校"
        assert "帛书" not in payload["edition_note"]


# ──────────────── 5. 值对照表（可选）：缓存与 json 里的 sha256 是不是真的 ────────────────


@pytest.mark.skipif(not CACHE_PATH.exists(),
                    reason="没有 _tools/_scratch/zhouyi/revisions.json（gitignore 目录，换机器后不存在）")
class TestFetchedCacheMatches:
    """把"可离线复核"落成断言：json 里写下的 sha256/字节数必须与缓存文件一致。"""

    def test_cache_envelope_is_complete(self):
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        assert cached["page_count"] == 64
        assert cached["missing"] == []
        assert cached["failed"] == []          # 429 不许降级成"页面不存在"
        assert cached["redirects"] == []
        assert len(cached["pages"]) == 64

    def test_cache_revisions_equal_the_json(self, hexagrams):
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        by_number = {row["number"]: row for row in cached["pages"]}
        for item in hexagrams:
            row = by_number[item["number"]]
            assert item["revision"] == row["revid"], item["name"]
            assert item["retrieved_at"] == row["timestamp"], item["name"]

    def test_snapshot_oldid_crosscheck_passed(self):
        """离线旁证：快照页脚 oldid 与 revid 逐个相同（有快照时才有意义）。"""
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        check = cached["snapshot_crosscheck"]
        assert check["status"] in {"ok", "skipped", "unavailable"}
        if check["status"] == "ok":
            assert check["matched"] == 64
            assert check["mismatched"] == [] and check["absent"] == []

    def test_json_quotes_the_true_cache_sha256(self, payload):
        raw = CACHE_PATH.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        blob = "\n".join((entry.get("note") or "") for entry in payload["source"])
        assert digest in blob, "json 顶层 source 里写的缓存 sha256 与缓存文件不符"
        assert str(len(raw)) in blob, "json 顶层 source 里写的缓存字节数与缓存文件不符"
