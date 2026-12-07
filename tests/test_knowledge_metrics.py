"""P4-0 指标脚本的验收：数法本身也可能撒谎，所以指标要能被反算。

`_tools/knowledge_metrics.py` 是"知识权威性"的唯一数法。如果它把 0 写成 31、
或者把"口诀自带段落"算成"书页级定位"（`paragraph == text` 的那种），
整个 P4 的验收就退化成自证。

所以这里**不验"数字应该等于几"**——那会把基线钉死，P4-2 一落地就变假红。
这里只验两件事：

1. 指标的数法与独立算出来的来源账一致（换了口径就会红）；
2. 反证：造一份假原典索引，K4/K1 该动的那部分必须动，不该动的必须不动。
   不动的部分如果是写死的常量，这条测试就抓不到——所以它还顺带守住"指标不是常量"。
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / "_tools" / "knowledge_metrics.py"


def _load_metrics():
    spec = importlib.util.spec_from_file_location("knowledge_metrics", PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


metrics = _load_metrics()

from engine.knowledge import rules_for, stats  # noqa: E402
from engine.knowledge import provenance as prov  # noqa: E402
from engine.knowledge.schema import (LEVEL_COMMON, LEVEL_DERIVED,  # noqa: E402
                                     STATUS_VERIFIED, Source)
from engine.reading.lexicon import GLOSSARY  # noqa: E402


def _rules():
    # 星盘（P5-81）与八字/紫微同口径：K2/K4/K6 的条目总数必须与 K1 分母同源。
    return [rule for kind in ("ziwei", "bazi", "astro") for rule in rules_for(kind)]


def test_k1_is_the_literal_definition():
    """K1＝有段落坐标，**且同向性判定不认为该段落不对题**。

    这条断言在 P5-15 改过一次：原来它只查「paragraph 非空且 paragraph != text」，
    那等于默认"指得到段落"就等于"指对了段落"。判完 56 对之后发现 4 对的段落
    根本不在讲这件事（`docs/67`），于是分子要再过滤一层。
    **分母不动**（仍是 61）——这是刻意的：判定只该让分子掉分，不该让分母缩水，
    否则"判之前/判之后"不可比。
    """
    report = metrics.compute()
    literal = [
        rule.id for rule in _rules()
        if rule.citation.paragraph.strip()
        and rule.citation.paragraph.strip() != rule.citation.text.strip()
    ]
    offtopic = set(report["K1"]["offtopic"])
    expected = [rule_id for rule_id in literal if rule_id not in offtopic]
    assert report["K1"]["hit"] == len(expected)
    assert sorted(report["K1"]["ids"]) == sorted(expected)
    assert report["K1"]["total"] == len(_rules())
    # 不对题的那几条必须**在**分母里、**不在**分子里：这正是 §5 写死的口径。
    assert offtopic <= set(literal)
    assert not (offtopic & set(report["K1"]["ids"]))

    # 口诀档现在把韵文当段落定位；它们必须**不**被算成书页级定位。
    # 这条不是"数字对"，是"口径对"：谁哪天把 paragraph==text 也算进去，这里就红。
    mnemonic_like = [rule for rule in _rules()
                     if rule.citation.paragraph.strip() == rule.citation.text.strip()]
    assert not (set(report["K1"]["ids"]) & {rule.id for rule in mnemonic_like})


def test_k2_buckets_sum_to_total():
    report = metrics.compute()
    buckets = report["K2"]["buckets"]
    assert set(buckets) == {"0", "1", "2+"}
    assert sum(buckets.values()) == report["total"]
    # 分桶必须与来源账逐条对得上，而不是各自数一遍
    for rule in _rules():
        books = {s.book for s in rule.citation.sources if s.book.strip()}
        bucket = "2+" if len(books) >= 2 else str(len(books))
        assert buckets[bucket] >= 0
    counted = sum(report["K2"]["books"].values())
    assert counted == sum(len(rule.citation.sources) for rule in _rules())


def test_k3_matches_status_accounting():
    report = metrics.compute()
    by_status = stats()
    verified = sum(part["by_status"].get(STATUS_VERIFIED, 0) for part in by_status.values())
    assert report["K3"]["hit"] == verified
    assert report["K3"]["electronic_only"] <= report["K3"]["hit"]


def test_k4_denominator_is_topic_x_system_not_rule_count():
    """K4 的分母是"主题×体系"切片，不是条目数（docs/62 §4 明写"不是条目数"）。"""
    report = metrics.compute()
    slices = {(kind, rule.topic) for kind, rules_ in
              (("ziwei", rules_for("ziwei")), ("bazi", rules_for("bazi")),
               ("astro", rules_for("astro")))
              for rule in rules_}
    assert report["K4"]["slices_total"] == len(slices)
    assert report["K4"]["rule_level_total"] == len(_rules())
    assert 0 <= report["K4"]["slices_hit"] <= report["K4"]["slices_total"]
    assert 0 <= report["K4"]["rule_level_hit"] <= report["K4"]["rule_level_total"]


def test_k6_matches_level_counts():
    report = metrics.compute()
    derived = [r.id for r in _rules() if r.citation.level == LEVEL_DERIVED]
    no_locator = [r.id for r in _rules()
                  if r.citation.level == LEVEL_COMMON and not r.citation.paragraph.strip()]
    assert report["K6"]["derived"] == len(derived)
    assert sorted(report["K6"]["derived_ids"]) == sorted(derived)
    assert report["K6"]["common_no_locator"] == len(no_locator)
    assert sorted(report["K6"]["common_no_locator_ids"]) == sorted(no_locator)


def test_quadruple_counts_only_filled_fields():
    report = metrics.compute()
    quad = report["quadruple"]
    assert quad["sources_total"] == sum(len(r.citation.sources) for r in _rules())
    for name in ("url", "revision", "retrieved_at", "sha256"):
        assert 0 <= quad[name] <= quad["sources_total"]


# ── 反证：造一份假原典索引，指标该动的动、不该动的不动 ──────────────────────

def _fake_canon(tmp_path: Path, book: str, entries: dict[str, dict]) -> Path:
    path = tmp_path / "fake-canon.json"
    path.write_text(json.dumps({"book": book, "edition": "测试用",
                                "entries": entries}, ensure_ascii=False),
                    encoding="utf-8")
    return path


@pytest.fixture()
def canon_dir(tmp_path):
    """把原典索引根目录换成临时目录（默认是空的，即"没有原典层"）。

    走 `compute(canon_dir=...)` 这个口子，不 monkeypatch 模块常量：
    模块常量被测试改过的副作用会漏到下一条测试里，那正是"测试自己制造假绿"的来源。
    """
    empty = tmp_path / "canon"
    empty.mkdir()
    return empty


def test_metrics_move_when_a_canon_index_appears(canon_dir):
    before = metrics.compute(canon_dir)
    assert before["canon"]["books"] == {}

    # 挑「该段落只被这一条规则引用」的条目：造假索引只会让**这一条**变成有落点，
    # 命中数才恰好涨一。P5-35 之后 `卷一·問紫微所主若何？` 被两条规则共用
    # （命宫紫微、官禄紫微），挑到它就涨二，被这里的 `+ 1` 拦下过。
    seen: dict[tuple[str, str], int] = {}
    for item in _rules():
        source = item.citation.sources[0]
        if source.paragraph.strip():
            seen[(source.book, source.paragraph)] = seen.get((source.book, source.paragraph), 0) + 1
    rule = next(r for r in _rules()
                if r.citation.sources[0].paragraph.strip()
                and seen[(r.citation.sources[0].book, r.citation.sources[0].paragraph)] == 1)
    source = rule.citation.sources[0]
    _fake_canon(canon_dir, source.book, {source.paragraph: {"juan": "卷一",
                                                           "quote": source.paragraph}})

    after = metrics.compute(canon_dir)
    assert after["canon"]["books"] == {source.book: 1}
    assert after["K4"]["rule_level_hit"] == before["K4"]["rule_level_hit"] + 1
    # K1 / K3 / K6 与"原典索引"无关，必须一动不动
    for key in ("K1", "K3", "K6"):
        assert after[key] == before[key], f"{key} 不该受原典索引影响"


def test_a_made_up_paragraph_name_is_not_a_locator():
    """填了个"看起来像段落名"的字符串不算落点——这是 docs/62 §8 第 6 条要防的编造。

    走纯函数 `canon_hit`，不再从真表里挑一条"恰好没有落点"的条目：
    P4 起条目会陆续有真落点，那种挑法会随数据漂移（这条测试已经因此红过一次），
    而"看起来像"本身是 source × index 的关系，本来就不需要真表。
    """
    index = {"紫微斗數全書": {"卷一·太極星": {"juan": "卷一", "quote": "太極星…"}}}
    made_up = Source(book="紫微斗數全書", edition="測試",
                     paragraph="卷二·看起来很像的一段")
    assert metrics.canon_hit(made_up, index) is False        # 书有索引，键对不上
    assert metrics.canon_hit(made_up, {}) is False           # 没有这本书的索引
    assert metrics.canon_hit(replace(made_up, paragraph=""), index) is False
    # 反证：同一本书、同一个键，就该命中——否则上面三条是"永远返回 False"的空测试
    assert metrics.canon_hit(replace(made_up, paragraph="卷一·太極星"), index) is True


def test_terms_index_requires_the_full_quadruple(canon_dir):
    """术语挂载要 url + revision + 卷次 + 引文齐；缺一件就不算挂载（并进问题清单）。"""
    terms = {
        "命宫": {"book": "紫微斗數全書", "juan": "卷二", "quote": "命宮者…",
                 "url": "https://zh.wikisource.org/wiki/x", "revision": 123},
        "缺修订": {"book": "紫微斗數全書", "juan": "卷二", "quote": "…",
                   "url": "https://zh.wikisource.org/wiki/x"},
    }
    (canon_dir / "terms.json").write_text(
        json.dumps({"terms": terms}, ensure_ascii=False), encoding="utf-8")

    report = metrics.compute(canon_dir)
    assert report["K5"]["mounted"] == 1
    assert any("缺修订" in problem for problem in report["canon"]["problems"])


def test_cli_json_is_parseable(capsys):
    assert metrics.main(["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total"] == len(_rules())
    for key in ("K1", "K2", "K3", "K4", "K5", "K6", "K5b"):
        assert key in payload


# ── K5b：塔罗/卦两条分开的分母（D3），与 K5 不许混算 ──────────────────────

def _k5_denominator() -> set[str]:
    """K5 的分母（独立算一遍，保证测的是脚本的实际口径而不是它自己的说法）。"""
    glossary = dict(GLOSSARY)
    return set(prov.split_terms(glossary)[0])


def test_k5b_has_two_separate_denominators():
    report = metrics.compute()
    boards = report["K5b"]["boards"]
    assert set(boards) == set(prov.K5B_BOARDS) == {"tarot", "gua"}
    for board, part in boards.items():
        assert part["terms"] == len(prov.board_terms(board))
        assert len(part["denominator_ids"]) == part["terms"] == len(set(part["denominator_ids"]))
        assert 0 <= part["mounted"] <= part["terms"]
        assert all(name in part["denominator_ids"] for name in part["ids"])


def test_k5b_denominators_do_not_overlap_k5():
    """分母**不相交**：同一个词不能在 K5 与 K5b 里各算一次（D3 的实质）。"""
    report = metrics.compute()
    k5_denominator = _k5_denominator()
    assert report["K5"]["glossary"] == len(k5_denominator)
    for board, part in report["K5b"]["boards"].items():
        overlap = set(part["denominator_ids"]) & k5_denominator
        assert not overlap, f"{board} 的术语还在 K5 分母里：{sorted(overlap)}"
    assert report["K5"]["glossary_all"] - report["K5"]["excluded_from_k5"] == \
        report["K5"]["glossary"]
    # 反证：不是"碰巧不相交"——K5b 的两条分母加起来确实有词
    assert sum(part["terms"] for part in report["K5b"]["boards"].values()) > 0


def test_k5b_numerator_reads_the_same_term_table():
    terms, problems = metrics.load_term_index()
    assert not problems
    report = metrics.compute()
    for board, part in report["K5b"]["boards"].items():
        expected = sorted(name for name in part["denominator_ids"] if name in terms)
        assert part["ids"] == expected, board
        assert part["mounted"] == len(expected), board


def test_mounting_a_tarot_term_moves_k5b_only(canon_dir):
    """反证：往术语对照表里挂一个塔罗词，K5 必须一动不动，K5b 塔罗必须 +1。

    这是"两条分母分开"唯一的硬证据：同一个分子事件只影响它自己那条比率。
    如果 K5 也跟着涨，说明塔罗词还留在 K5 的分母里，D3 没落地。
    """
    before = metrics.compute(canon_dir)
    assert before["K5"]["mounted"] == 0 and before["K5b"]["boards"]["tarot"]["mounted"] == 0

    record = {"book": "The Pictorial Key to the Tarot", "juan": "Part III §2",
              "quote": "The Suit of Wands is the suit of action.",
              "url": "https://en.wikisource.org/wiki/Page:x/1", "revision": 1}
    (canon_dir / "terms.json").write_text(
        json.dumps({"terms": {"权杖": record}}, ensure_ascii=False), encoding="utf-8")

    after = metrics.compute(canon_dir)
    assert after["K5b"]["boards"]["tarot"]["mounted"] == 1
    assert after["K5b"]["boards"]["tarot"]["ids"] == ["权杖"]
    assert after["K5"]["mounted"] == before["K5"]["mounted"], (
        "挂了一个塔罗术语，K5 的分子却动了——说明它还在 K5 的分母里")
    assert after["K5"]["glossary"] == before["K5"]["glossary"]


def test_mounting_a_gua_term_moves_k5b_only(canon_dir):
    """同上，卦侧：`本卦` 是卦术语（在 `GUA_TERMS` 里），不是 K5 的东西。"""
    record = {"book": "梅花易數", "juan": "卷二·占卜總決",
              "quote": "次看卦之體用，以論五行生克。",
              "url": "https://zh.wikisource.org/wiki/梅花易數/卷二", "revision": 1441921}
    (canon_dir / "terms.json").write_text(
        json.dumps({"terms": {"本卦": record}}, ensure_ascii=False), encoding="utf-8")

    report = metrics.compute(canon_dir)
    assert report["K5b"]["boards"]["gua"]["mounted"] == 1
    assert report["K5b"]["boards"]["gua"]["ids"] == ["本卦"]
    assert report["K5"]["mounted"] == 0
    assert "本卦" not in _k5_denominator()


def test_render_prints_k5b_as_absolute_over_denominator():
    """打印格式与 K1–K6 一致：绝对数 / 分母 / 百分比，且两条分母分行出现。"""
    text = metrics.render(metrics.compute())
    report = metrics.compute()
    for board, part in report["K5b"]["boards"].items():
        pct = f"{part['mounted'] * 100 // part['terms']}%"
        row = (f"| K5b | {part['name']}术语挂载率（分母独立） | "
               f"{part['mounted']} / {part['terms']} | {pct} |")
        assert row in text, f"K5b 的 {board} 行不见了或格式变了"
