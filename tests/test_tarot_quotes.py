"""PKT 逐条引文的测试：55 条齐、每条可复算，且改坏一处检查必须红。

这一批要防的不是「写错一个词」，而是**四件更贵的事**：

1. 引文看着对、实际是模型「整理」过的原文（改标点、补字、把 `''` 斜体标记删掉）；
2. 引文本身没问题，但**挂在错的牌/错的页**上——那时 sha 对得上，只有底本能说话；
3. 给 19 张 self-authored 的牌凑一条原典引文（把自撰说成原典，统计立刻好看）；
4. 快照没入仓或被人改过，于是「能在快照里 `in` 到」变成一句没人验过的话。

所以每个正向断言都配一条反证，反证走的是**真代码路径**（`verify()` 这个函数本身），
不 mock、不另写一套检查：如果反证里那份坏数据能被 `verify()` 放过，说明检查器是假的。
"""

from __future__ import annotations

import copy
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                                    # noqa: E402
from engine.knowledge.schema import QUOTE_LIMIT                       # noqa: E402
from engine.tarot import reference                                    # noqa: E402
from engine.tarot.meanings import MEANINGS, SOURCE_SELF, SOURCE_WAITE  # noqa: E402

BOOK = "The Pictorial Key to the Tarot"
INDEX = ROOT / "engine" / "tarot" / "data" / "waite-quotes.json"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def verifier():
    """校验工具本体（与命令行跑的是同一个文件，不是复写一份逻辑）。"""
    return _load("verify_waite_quotes", ROOT / "_tools" / "verify_waite_quotes.py")


@pytest.fixture(scope="module")
def index() -> dict:
    return verifier_index()


def verifier_index() -> dict:
    import json

    assert INDEX.is_file(), f"引文索引不存在：{INDEX.relative_to(ROOT)}"
    return json.loads(INDEX.read_text(encoding="utf-8"))


@pytest.fixture()
def doctored(index) -> dict:
    """每个反证都拿一份独立副本改坏，绝不动仓库里的真数据。"""
    return copy.deepcopy(index)


def _aligned_cards() -> list[str]:
    return sorted(c for c in MEANINGS if MEANINGS[c]["source"] == SOURCE_WAITE)


def _adapted_cards() -> list[str]:
    return sorted(c for c in MEANINGS
                  if MEANINGS[c]["source"] == SOURCE_SELF and c not in reference.DIVERGENT)


def _page_slice(index: dict, page: str) -> str:
    """某一校对页在快照里的原文切片（与校验工具同一口径）。"""
    meta = index["pages"][page]
    text = canon.read_snapshot(BOOK, meta["snapshot"])
    marker = f'<!--source-page: "{page}" revid={meta["revision"]} -->'
    start = text.find(marker)
    assert start >= 0, f"{page} 在快照里没有分隔符"
    body_start = start + len(marker)
    nxt = text.find("<!--source-page:", body_start)
    return text[body_start:nxt if nxt > 0 else len(text)]


# 一页之内"下一张牌开始了"的标记：大牌是 `N. {{sc|Name}}`，小牌是页首牌名行。
# 有它才能分清"这条引文在逆位段里"和"这条引文属于同页的下一张牌"。
CARD_BOUNDARY = re.compile(r"\{\{sc\|(?:Zero\. )?[A-Z]|\{\{c\|")


def _quotes_from_reversed_section(index: dict) -> list[str]:
    """引文取自逆位段的牌（应该一张都没有）。

    不能粗判成"页面上出现过 Reversed 就把后面的句子全算逆位"——大牌一页挤着六七张，
    那样会把每一张大牌都冤枉成逆位。判据是：引文之前**最近**那个 `''Reversed:''`
    与引文之间，有没有出现下一张牌的边界。没有 = 它确实在逆位段里。
    """
    flagged: list[str] = []
    for card, entry in index["cards"].items():
        body = _page_slice(index, entry["page"])
        assert "\n" not in entry["quote"], f"{card} 的引文里有换行，这条检查的定位假设不成立"
        position = body.find(entry["quote"])
        if position < 0:
            continue                      # 找不到由别的检查去报，这里只管"逆位/正位"
        rev = body.rfind("''Reversed:''", 0, position)
        if rev < 0:
            continue
        between = body[rev + len("''Reversed:''"):position]
        if not CARD_BOUNDARY.search(between):
            flagged.append(card)
    return sorted(flagged)


class TestIndexShape:
    def test_the_index_exists_and_covers_all_78(self, index):
        """78 张牌**全部**有引文（P5-15 起）。

        历史：P5-4 时是 59 条（54 aligned + 5 divergent），19 张 adapted 没有引文。
        P5-15 把那 19 张的 PKT 判语也抽了进来——不是为了给它们升档，
        而是为了让"关键词指不到"这句话**有可核对的依据**：引文在，读者自己看得见
        原句讲的是什么、我们多说了哪一层。
        """
        cards = index["cards"]
        assert set(cards) == set(_aligned_cards()) | set(reference.DIVERGENT) \
            | set(_adapted_cards())
        assert len(_aligned_cards()) == 54
        assert len(reference.DIVERGENT) == 5
        assert len(_adapted_cards()) == 19
        aligned = [c for c in cards if cards[c]["alignment"] == "aligned"]
        assert len(aligned) == 54
        assert len(cards) == 78

    def test_adapted_cards_carry_a_quote_but_never_a_strong_one(self, index):
        """19 张 adapted 现在**必须**有引文，而且绝不能标 `strong`。

        两半都是硬约束：
        - 没有引文 → "关键词在原书里指不到"就只是我们的一面之词；
        - 标 `strong` → 等于说"至少两个关键词能在原句里指到"，那 P4-5 当初就该判
          `waite-1911`，而不是留着 `self-authored`。两者不能同时真。
        """
        adapted = _adapted_cards()
        assert len(adapted) == 19
        missing = [c for c in adapted if c not in index["cards"]]
        assert missing == [], f"这些 adapted 牌没有引文：{missing}"
        strong = [c for c in adapted if index["cards"][c]["english_support"] == "strong"]
        assert strong == [], f"这些 adapted 牌标了 strong：{strong}"
        wrong = [c for c in adapted if index["cards"][c]["english_support"]
                 not in ("partial", "weak")]
        assert wrong == [], f"这些 adapted 牌的 english_support 不在 partial/weak：{wrong}"

    def test_every_quote_recomputes(self, index):
        """每条引文：sha 对得上、且能在**它自己那一页**里逐字找到。"""
        bad_sha, not_found = [], []
        for card, entry in index["cards"].items():
            if canon.quote_sha256(entry["quote"]) != entry["quote_sha256"]:
                bad_sha.append(card)
            if canon._normalize(entry["quote"]) not in canon._normalize(
                    _page_slice(index, entry["page"])):
                not_found.append(card)
        assert bad_sha == [], f"这些牌的 quote_sha256 与引文不一致：{bad_sha}"
        assert not_found == [], f"这些牌的引文在它自己那一页里找不到：{not_found}"

    def test_quotes_respect_the_300_char_limit(self, index):
        too_long = {card: len(entry["quote"]) for card, entry in index["cards"].items()
                    if len(entry["quote"]) > QUOTE_LIMIT}
        assert too_long == {}, f"引文超过 {QUOTE_LIMIT} 字：{too_long}"

    def test_no_quote_comes_from_the_reversed_section(self, index):
        """入仓的是**正位**原句。逆位一句都不引——引了就等于说我们的逆位是从书里来的。"""
        assert _quotes_from_reversed_section(index) == []

    def test_zh_keywords_are_the_ones_in_meanings_py(self, index):
        """中英对应必须显式，且中文关键词不许在这里另编一套。"""
        wrong = {card: entry.get("zh_keywords") for card, entry in index["cards"].items()
                 if list(entry.get("zh_keywords") or []) != list(MEANINGS[card]["upright"])}
        assert wrong == {}, f"这些牌的 zh_keywords 与 meanings.py 不一致：{sorted(wrong)}"
        thin = [card for card, entry in index["cards"].items()
                if len(str(entry.get("zh_reading_for_quote") or "").strip()) < 15]
        assert thin == [], f"这些牌的 zh_reading_for_quote 太短，等于没写：{thin}"

    def test_divergent_entries_mark_themselves_as_evidence_against_us(self, index):
        for card in reference.DIVERGENT:
            entry = index["cards"][card]
            assert entry["alignment"] == "divergent"
            assert "原文说的是另一回事" in entry.get("note", ""), (
                f"{card} 是 divergent，note 里必须写明原文说的是另一回事")

    def test_weak_aligned_cards_are_the_ones_named_in_the_module_docstring(self, index):
        """`english_support: weak` 是给自己留的反方证据，账不能悄悄变。

        reference.py 的模块说明点名了 12 张 aligned（宝剑九已升 divergent；
        P5-72 按 docs/72 的尺子把世界/命运之轮/审判/权杖三/圣杯八/宝剑十降回 weak，
        皇帝从 partial 降下来）——这里拿数据反过来对那串名字，改了档位就必须同时改说明，
        否则这份「承认对不上」的清单会先烂在文档里。
        """
        weak = sorted(card for card, entry in index["cards"].items()
                      if entry["alignment"] == "aligned"
                      and entry["english_support"] == "weak")
        stated = ["世界", "倒吊人", "命运之轮", "圣杯八", "太阳", "宝剑十", "审判",
                  "战车", "星币七", "星币九", "权杖三", "皇帝"]
        assert weak == sorted(stated), f"弱支持的牌变了：数据 {weak} / 说明 {sorted(stated)}"
        missing = [card for card in stated if card not in (reference.__doc__ or "")]
        assert missing == [], f"reference.py 的说明里没点名这些弱支持的牌：{missing}"

    def test_divergent_cards_are_excluded_from_原典支持(self, index):
        """**反证**：weak / divergent 的中文读法一律不许标「原典支持」。

        2026-12-01 用户拍板的那条口径，落地就是这个函数：
        `provenance()` 只看数据（alignment + english_support），
        所以谁想把某张牌的档位"调好看"，就得同时改数据与这里，改不动就红。

        2026-12-03 P5-71：命运之轮曾 `weak`→`partial`；同日 P5-72 定下统一尺子
        （`docs/72`）后又降回 `weak`，所以这组数字是 42 / 36。**降级不是放宽**：
        P5-72 的尺子是「支撑片段覆盖至少两个关键词」，指不出来就只能是推演；
        同日第三次改判把被数的对象换成 `meanings.MEANINGS[牌]["assertion"]` 那一句断言
        （54 张 aligned 内部 strong 20→10、partial 22→32，合计仍是 42），
        两轮的判据都记在 `engine/tarot/reference.py` 的模块说明里。
        同日的收窄试点（高塔 / 权杖六 / 圣杯五）曾把高塔从 partial 抬到 strong
        （strong 10→11、partial 32→31），**当晚按 `docs/72` §8 回退了两张**：
        高塔删掉的是这张牌唯一的出口、权杖六没换到档位。所以现在是 10 / 32，
        收窄只留下圣杯五（档位没动，修掉的是"读法与原句相抵"）。
        合计仍是 42 / 36——升的降的都是 aligned 内部那几张，没有把推演说成原典。
        """
        counts = reference.provenance_counts()
        assert sum(counts.values()) == 78, counts
        assert counts[reference.LABEL_VERBATIM] + counts[reference.LABEL_PARTIAL] == 42
        assert counts[reference.LABEL_SELF] == 36
        for card in reference.DIVERGENT:
            assert reference.provenance(card)["provenance"] == reference.LABEL_SELF, card
        for card, entry in index["cards"].items():
            if entry["english_support"] == "weak":
                assert reference.provenance(card)["provenance"] == reference.LABEL_SELF, card
            if entry["alignment"] == "divergent":
                assert reference.provenance(card)["provenance"] == reference.LABEL_SELF, card

    def test_every_support_level_is_one_of_three(self, index):
        levels = {entry["english_support"] for entry in index["cards"].values()}
        assert levels <= {"strong", "partial", "weak"}, levels

    def test_snapshots_are_registered_in_the_manifest(self, index):
        """快照入仓还不够：`-diff` 把改动藏起来了，清单是唯一能看见它的地方。"""
        manifest = {}
        for line in (ROOT / "engine" / "knowledge" / "data" / "canon"
                     / "snapshots.sha256").read_text(encoding="utf-8").splitlines():
            if line.strip():
                digest, rel = line.split(None, 1)
                manifest[rel.strip()] = digest
        missing, mismatched = [], []
        import hashlib

        for group in index["snapshots"]:
            path = canon.snapshot_path(BOOK, group)
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
            if rel not in manifest:
                missing.append(rel)
            elif manifest[rel] != hashlib.sha256(path.read_bytes()).hexdigest():
                mismatched.append(rel)
        assert missing == [], f"这些快照没进 snapshots.sha256：{missing}"
        assert mismatched == [], f"这些快照的摘要与清单不一致：{mismatched}"

    def test_the_whole_index_passes_the_verifier(self, verifier, index):
        problems = verifier.verify(index)
        assert problems == [], "\n".join(problems)


class TestFalsification:
    """改坏一处，`verify()` 必须指名道姓。反证不过 = 检查器是假的。"""

    def test_the_reversed_section_detector_actually_bites(self, doctored):
        """反证：把一条引文换成同一页的逆位词表，检测器必须点名。

        没有这一条，「引文不取自逆位段」就可能是个永远绿的空转——大牌一页挤着六七张牌，
        「页面上有 Reversed 段」这种粗判会把每一张大牌都冤枉成逆位，于是一放松就没人管了。
        """
        card = "权杖五"
        body = _page_slice(doctored, doctored["cards"][card]["page"])
        cut = body.find("''Reversed:''")
        assert cut > 0
        reversed_text = body[cut + len("''Reversed:''"):].split("{{")[0].strip()
        assert reversed_text and "\n" not in reversed_text
        doctored["cards"][card]["quote"] = reversed_text
        doctored["cards"][card]["quote_sha256"] = canon.quote_sha256(reversed_text)
        assert _quotes_from_reversed_section(doctored) == [card]

    def test_one_changed_character_is_reported(self, verifier, doctored):
        card = "魔术师"
        entry = doctored["cards"][card]
        assert "," in entry["quote"]
        entry["quote"] = entry["quote"].replace(",", ".", 1)     # 改一个标点
        problems = verifier.verify(doctored)
        assert any(card in p and "quote_sha256" in p for p in problems), problems
        assert any(card in p and "找不到" in p for p in problems), problems

    def test_quote_attached_to_the_wrong_card_is_reported(self, verifier, doctored):
        """引文与摘要都自洽，但挂到了别的牌上——只有底本能发现。

        挑一对**不在同一页**的牌：同页的两张牌（大牌一页六七张）"引文在页里"是真话，
        那种情况由 `section` / `paragraph` 去管，这里要验的是跨页错挂。
        """
        donor, victim = "魔术师", "世界"
        assert doctored["cards"][donor]["page"] != doctored["cards"][victim]["page"]
        doctored["cards"][victim]["quote"] = doctored["cards"][donor]["quote"]
        doctored["cards"][victim]["quote_sha256"] = canon.quote_sha256(
            doctored["cards"][donor]["quote"])
        problems = verifier.verify(doctored)
        assert any(victim in p and "不在它自己那一页" in p for p in problems), problems

    def test_adapted_card_claiming_strong_is_reported(self, verifier, doctored):
        """把 adapted 的牌标成 `english_support=strong` = 声称原句支持了它没支持的读法，必须报。

        这是 P5-15 之后真正的造假方式：引文本来就有（不再靠"没有引文"来证明指不到），
        所以造假只能发生在**档位上**。
        """
        victim = _adapted_cards()[0]
        assert victim in doctored["cards"]
        doctored["cards"][victim]["english_support"] = "strong"
        problems = verifier.verify(doctored)
        assert any(victim in p and "strong" in p for p in problems), problems

    def test_deleting_an_adapted_quote_is_reported(self, verifier, doctored):
        """反过来：把 adapted 的引文删掉也要报——那会让"指不到"变成不可核对的一面之词。"""
        victim = _adapted_cards()[0]
        doctored["cards"].pop(victim)
        problems = verifier.verify(doctored)
        assert any(victim in p and "没有引文" in p for p in problems), problems

    def test_missing_snapshot_is_reported(self, verifier, doctored, monkeypatch, tmp_path):
        """快照没入仓时，「能在快照里找到」这句话必须塌掉，而不是静默通过。"""
        monkeypatch.setattr(canon, "SNAPSHOT_DIR", tmp_path)
        problems = verifier.verify(doctored)
        assert any("快照没入仓" in p for p in problems), problems

    def test_a_missing_aligned_card_is_reported(self, verifier, doctored):
        doctored["cards"].pop("世界")
        problems = verifier.verify(doctored)
        assert any("世界" in p and "没有引文" in p for p in problems), problems

    def test_a_wrong_revision_is_reported(self, verifier, doctored):
        """revision 抄错一个数字 = 这条引用重取时指到别的版本。"""
        card = "权杖五"
        doctored["cards"][card]["revision"] = int(doctored["cards"][card]["revision"]) + 1
        problems = verifier.verify(doctored)
        assert any(card in p and "revision" in p for p in problems), problems

    def test_a_divergent_entry_without_note_is_reported(self, verifier, doctored):
        card = "教皇"
        doctored["cards"][card].pop("note", None)
        problems = verifier.verify(doctored)
        assert any(card in p and "原文说的是另一回事" in p for p in problems), problems

    def test_rewritten_keywords_are_reported(self, verifier, doctored):
        """中文关键词另编一套 → 中英对应就断了，必须报。"""
        card = "节制"
        doctored["cards"][card]["zh_keywords"] = ["调和", "平衡", "随便写的"]
        problems = verifier.verify(doctored)
        assert any(card in p and "zh_keywords" in p for p in problems), problems

    def test_an_entry_lifted_out_of_its_page_is_reported(self, verifier, doctored):
        """把 page 换到同一份快照里的另一页：整份快照里还找得到，但它不在自己那页。"""
        card = "宝剑十"
        page = doctored["cards"][card]["page"]
        others = [title for title, meta in doctored["pages"].items()
                  if meta["snapshot"] == doctored["pages"][page]["snapshot"]
                  and title != page]
        target = others[0]
        doctored["cards"][card].update(
            page=target, url=doctored["pages"][target]["url"],
            revision=doctored["pages"][target]["revision"],
            retrieved_at=doctored["pages"][target]["timestamp"])
        problems = verifier.verify(doctored)
        assert any(card in p and ("不在它自己那一页" in p or "不是条目开始页" in p)
                   for p in problems), problems
