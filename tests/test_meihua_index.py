"""《梅花易數》原典索引（P5-3）的验收：三卷底本 + 12 个条目键。

这批只交付**两件东西**，测试也照这两件分：

- **底本**：`snapshots/meihua-yishu/卷{一,二,三}.txt`——整卷照录、无 wiki 标记残留、LF；
- **索引**：`canon/meihua-yishu.json`——12 个键，每个键都要走通
  "键→卷→快照→引文→摘要"（`canon.verify_entry`）与"键前缀==juan、
  同卷只有一个 `(url, revision)`、引文能在该卷快照里 `in` 到"（`verify_canon_index`）。

三条纪律，缺一条这层就白做，所以每条都有正反两侧：

1. **引文逐字**：改一个字节必须红——改用 `canon.verify_entry`（读落盘的索引）
   与生成器 `build()`（重算）两条真实路径各验一次，不 mock、不塞桩。
2. **键即定位**：键前缀与 `juan` 不一致、小节名在快照里不存在、引文跨段拼接，都必须红。
   "跨段"这条用归一化下标映回原文实现——去空白比对会把两段接起来也能 `in` 到，
   所以光有 `in` 是不够的。
3. **坐标不许手写**：`revision` / `retrieved_at` 只能来自抓取日志
   （`_tools/_scratch/meihua/revisions.json`），且 `retrieved_at` 是**该版本的时间戳**，
   不是抓取时刻。本书三卷版本差得很远，所以"两者必然不同"是能当场验的。

这批**不写**知识条目、不挂术语、不碰 `engine/gua/`：读法层接进依据状态机是 P5-5，
现在写规则只会是没人调用的死代码。所以这里也没有"某条规则引用了梅花"的断言——
那种断言会在 P5-5 变成假红。
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                                    # noqa: E402
from engine.knowledge.schema import COLLATIONS, QUOTE_LIMIT           # noqa: E402

BOOK = "梅花易數"
SLUG = "meihua-yishu"
JUANS = ("卷一", "卷二", "卷三")
CANON = ROOT / "engine" / "knowledge" / "data" / "canon"
INDEX_PATH = CANON / f"{SLUG}.json"
SNAP_DIR = CANON / "snapshots" / SLUG
BUILD_PY = ROOT / "_tools" / "build_meihua_index.py"
FETCH_PY = ROOT / "_tools" / "fetch_meihua_canon.py"
LOG_PATH = ROOT / "_tools" / "_scratch" / "meihua" / "revisions.json"

# 快照里不该出现的 wiki 标记：出现就说明抓取脚本的白名单漏了，
# "快照是原典正文"这句话就不成立（<poem> 就是本批实际踩到的那个）。
WIKI_RESIDUE = ("{{", "}}", "[[", "]]", "'''", "{|", "<ref", "<poem", "&nbsp;")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def builder():
    return _load("build_meihua_index", BUILD_PY)


@pytest.fixture(scope="module")
def verifier():
    return _load("verify_canon_index", ROOT / "_tools" / "verify_canon_index.py")


@pytest.fixture(scope="module")
def payload() -> dict:
    assert INDEX_PATH.is_file(), f"索引不存在：{INDEX_PATH}（先跑 build_meihua_index.py）"
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def entries(payload) -> dict:
    assert isinstance(payload.get("entries"), dict), "entries 必须是 {键: 记录}"
    return payload["entries"]


@pytest.fixture(scope="module")
def log() -> dict:
    assert LOG_PATH.is_file(), (
        f"抓取日志不存在：{LOG_PATH}。索引里的 revision/retrieved_at 只能从这里来，"
        "所以这份日志也是被验的对象（先跑 fetch_meihua_canon.py）")
    return json.loads(LOG_PATH.read_text(encoding="utf-8"))


def _flat_with_index(text: str) -> tuple[str, list[int]]:
    """去空白后的文本 + 每个字在原文里的下标（用来把 `in` 的位置映回原文）。"""
    chars: list[str] = []
    positions: list[int] = []
    for index, char in enumerate(text):
        if not char.isspace():
            chars.append(char)
            positions.append(index)
    return "".join(chars), positions


# ── 形状：索引是生成器的产物，不是手写文件 ──────────────────────────────────

def test_shape_and_count_match_the_declaration(payload, entries, builder):
    """键集合与脚本声明一致；键数落在任务书要求的 8–12 之间。"""
    declared = [key for key, _juan, _quote in builder.ENTRIES]
    assert len(set(declared)) == len(declared), "声明里有重复键"
    assert set(entries) == set(declared), "落盘的键集与声明不一致（有人手改过 JSON？）"
    assert list(entries) == declared, "键的顺序应与声明一致（生成器按声明顺序写）"
    assert 8 <= len(entries) <= 12, f"本批要求 8–12 个键，实际 {len(entries)}"
    assert len(entries) == 12, "键数是钉住的事实：加删键请同时改这里与生成器声明"
    assert sorted({entry["juan"] for entry in entries.values()}) == sorted(JUANS), (
        "三卷必须都有键：读法层要能按卷翻")


def test_json_is_exactly_what_the_generator_produces(payload, builder):
    """整份重算：脚本是唯一真源，JSON 是产物。

    这条比"数条数"狠：引文被润色一个字、url 被换掉、revision 被填个新数、或者
    `retrieved_at` 被手改成"今天"，都会红。
    """
    rebuilt, problems = builder.build()
    assert problems == [], problems
    assert rebuilt == payload, (
        "meihua-yishu.json 与 _tools/build_meihua_index.py 的声明不一致："
        "改引文请改脚本再重跑，不要手改 JSON")
    assert INDEX_PATH.read_text(encoding="utf-8") == builder.render(rebuilt)


def test_generator_uses_only_the_standard_library(builder):
    """标准库 only：`requirements.txt` 一行都不许为这批动。

    写法上不猜：读生成器的 import 语句，白名单之外的模块名一律算违规。
    """
    allowed = {"__future__", "hashlib", "json", "sys", "pathlib", "engine"}
    tree = ast.parse(BUILD_PY.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert imported <= allowed, f"生成器引入了白名单外的模块：{sorted(imported - allowed)}"


# ── 书级元数据 ──────────────────────────────────────────────────────────────

def test_book_metadata_is_registered_and_complete(payload):
    assert payload["book"] == BOOK
    assert payload["slug"] == canon.book_slug(BOOK) == SLUG
    assert payload["collation"] in COLLATIONS
    assert payload["edition"].strip() and payload["lineage"].strip()
    assert payload["lineage"] == "梅花易數系"
    assert payload["source_url"] == "https://zh.wikisource.org/wiki/梅花易數"
    assert payload["retrieved_at"].endswith("Z")
    assert payload["notes"].strip(), "notes 要写清版本差异与讹字照录，不然下一个读索引的人会去'修'"


# ── 每个键：键→卷→快照→引文→摘要 ──────────────────────────────────────────

def test_each_entry_has_the_four_coordinates(entries):
    for key, entry in entries.items():
        for field in ("juan", "url", "revision", "retrieved_at", "quote", "sha256"):
            assert str(entry.get(field) or "").strip(), f"{key} 缺 {field}"
        assert entry["url"].startswith("https://zh.wikisource.org/wiki/")
        assert isinstance(entry["revision"], int) and not isinstance(entry["revision"], bool)
        assert entry["revision"] > 0, f"{key} 的 revision 不是正整数：{entry['revision']!r}"
        assert entry["retrieved_at"].endswith("Z"), f"{key} 的 retrieved_at 不是 ISO Z"


def test_each_key_prefix_matches_its_juan(entries):
    """键即定位：`卷一·…` 与 `juan=卷一` 必须是同一件事。"""
    for key, entry in entries.items():
        assert key.startswith(f"{entry['juan']}·"), f"{key} 的键前缀与 juan 不一致"


def test_each_key_names_a_real_section_in_its_snapshot(entries):
    """键的后半截必须是该卷快照里真有的 `【小节】`——否则"键"只是看起来像段落名。"""
    for key, entry in entries.items():
        section = key.split("·", 1)[1]
        snapshot = canon.read_snapshot(BOOK, entry["juan"])
        assert f"【{section}】" in snapshot, (
            f"{key}：{entry['juan']} 快照里没有【{section}】这个小节标题")


def test_each_quote_is_verbatim_in_its_snapshot(entries):
    for key, entry in entries.items():
        snapshot = canon.read_snapshot(BOOK, entry["juan"])
        assert snapshot, f"{key} 指向的 {BOOK}/{entry['juan']} 快照没入仓"
        assert canon._normalize(entry["quote"]) in canon._normalize(snapshot), (
            f"{key} 的引文在 {entry['juan']} 快照里找不到："
            "引文必须逐字照录，改标点、改异体字、拼接两段都会这样")


def test_each_quote_lives_inside_one_paragraph(entries):
    """段内连续：去空白比对会把相邻两段接起来也能 `in` 到，所以这里映回原文再查。

    做法：把快照去空白时同时记下每个字在原文的下标，找到引文后看原文那一段里
    有没有空行（段与段的分界）。有就是跨段拼接。
    """
    for key, entry in entries.items():
        snapshot = canon.read_snapshot(BOOK, entry["juan"])
        flat, positions = _flat_with_index(snapshot)
        needle = canon._normalize(entry["quote"])
        at = flat.find(needle)
        assert at >= 0, f"{key} 的引文在快照里找不到"
        span = snapshot[positions[at]: positions[at + len(needle) - 1] + 1]
        assert "\n\n" not in span, f"{key} 的引文跨了段（原文那一段里有空行）"


def test_each_quote_hash_matches(entries):
    for key, entry in entries.items():
        assert entry["sha256"] == canon.quote_sha256(entry["quote"]), (
            f"{key} 的 sha256 与落库引文不一致：引文被改过却没重算摘要")


def test_each_quote_is_within_the_limit(entries):
    for key, entry in entries.items():
        assert len(entry["quote"]) <= QUOTE_LIMIT, (
            f"{key} 的引文 {len(entry['quote'])} 字超过 {QUOTE_LIMIT} 字上限")


def test_every_entry_passes_verify_entry(entries):
    """三方核对（键在索引里 + sha256 对得上 + 引文在快照里）：这本书每条都要过。"""
    for key, entry in entries.items():
        problems = canon.verify_entry(BOOK, key, entry["quote"])
        assert problems == [], f"{key}：{problems}"


def test_one_url_and_revision_per_juan(entries, log):
    """revision 是**整页**版本号：同卷出现两个，说明有人把别处的坐标抄了进来。

    并且必须与抓取日志里那一页的 revid 相同——索引里的数不许自己长出来。
    """
    seen: dict[str, set[tuple[str, int]]] = {}
    for entry in entries.values():
        seen.setdefault(entry["juan"], set()).add((entry["url"], entry["revision"]))
    for juan, pairs in seen.items():
        assert len(pairs) == 1, f"{juan} 出现多个 (url, revision)：{sorted(pairs)}"
        url, revision = next(iter(pairs))
        assert url == f"https://zh.wikisource.org/wiki/{BOOK}/{juan}", (
            f"{juan} 的 url 不是那一卷的页面：{url}")
        recorded = log[f"{BOOK}/{juan}"]["revid"]
        assert revision == recorded, f"{juan} 的 revision 与抓取日志不一致：{revision} != {recorded}"


def test_retrieved_at_is_the_revision_timestamp_not_the_fetch_time(entries, log):
    """四件套里的 `retrieved_at` 是**该版本的时间戳**（docs/63 §2-3），不是抓取时刻。

    这条能当场分辨两种口径：本书卷二/卷三是 2018 年的版本、2026 年才抓，
    所以"按抓取时刻写"会立刻被抓到。
    """
    for key, entry in entries.items():
        record = log[f"{BOOK}/{entry['juan']}"]
        assert entry["retrieved_at"] == record["timestamp"], (
            f"{key} 的 retrieved_at {entry['retrieved_at']} 不是该版本的时间戳 "
            f"{record['timestamp']}")
    # 三卷里至少有一卷的版本时间与抓取时刻不同——否则这条测试不能分辨口径
    distinct = [juan for juan in JUANS
                if log[f"{BOOK}/{juan}"]["timestamp"] != log[f"{BOOK}/{juan}"]["fetched_at"]]
    assert distinct, "抓取时刻与版本时间戳全都相同：这条断言失去了分辨力"


def test_the_repo_verifier_reports_nothing_for_this_book(verifier, payload):
    """与复核器同口径跑一遍（键前缀/同卷坐标/快照/摘要/逐字），空列表＝可核。"""
    problems = verifier.verify_index_document(INDEX_PATH, payload)
    assert problems == [], "\n".join(problems)


# ── 底本：整卷、无 markup、与抓取日志同一份 ────────────────────────────────

def test_three_snapshots_are_whole_volumes(log):
    for juan in JUANS:
        path = canon.snapshot_path(BOOK, juan)
        assert path.is_file(), f"缺快照：{path}"
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        assert raw[:3] != b"\xef\xbb\xbf", f"{juan} 带 BOM：UTF-8 无 BOM 是约定"
        assert b"\r" not in raw, f"{juan} 含 CR：换行必须是 LF"
        assert text.startswith(f"【{juan}】"), f"{juan} 开头不是卷名标题：{text[:20]!r}"
        assert len(text) > 9000, (
            f"{juan} 只有 {len(text)} 字，不像整卷正文（抓取被截断？）")
        assert text.strip().endswith("。"), (
            f"{juan} 的结尾不像一段话的收束，可能被截断：{text[-20:]!r}")
        assert len(raw) == log[f"{BOOK}/{juan}"]["snapshot_bytes"], (
            f"{juan} 的字节数与抓取日志不一致（快照在抓取后被动过）")
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() \
            == log[f"{BOOK}/{juan}"]["snapshot_sha256"], f"{juan} 的摘要与抓取日志不一致"


def test_snapshots_carry_no_wiki_markup():
    """去标记去干净了才叫"原典正文"：`<poem>` 是本批实际踩到的那个。"""
    for juan in JUANS:
        text = canon.read_snapshot(BOOK, juan)
        residue = [token for token in WIKI_RESIDUE if token in text]
        assert not residue, f"{juan} 还残留 wiki 标记 {residue}"


def test_every_line_of_a_snapshot_survives_in_the_raw_response():
    """快照是原文的子序列：逐行去空白后必须能在落盘的 API 响应里按顺序找到。

    这条挡的是"抓取脚本顺手改了一个字/并了两句"——摘要对不上只是其中一种表现，
    行序错位是另一种。原始响应在 `_tools/_scratch/meihua/*.wikitext`。
    """
    for juan in JUANS:
        raw_path = LOG_PATH.parent / f"{BOOK}_{juan}.wikitext"
        assert raw_path.is_file(), f"缺落盘的 API 响应：{raw_path}"
        raw_flat = canon._normalize(raw_path.read_text(encoding="utf-8"))
        checked = 0
        for line in canon.read_snapshot(BOOK, juan).splitlines():
            needle = canon._normalize(line)
            if len(needle) < 8 or needle.startswith("【"):
                continue          # 标题是我们加的【…】包装，短行没分辨力
            assert needle in raw_flat, (
                f"{juan} 的这一行在 API 响应里找不到（抓取时改过字？）：{line[:40]}")
            checked += 1
        assert checked >= 50, f"{juan} 只核到 {checked} 行，闸门形同虚设"


# ── 反证：全部走真实代码路径（生成器 / canon / 复核器），不 mock ────────────

class TestFalsification:
    def _mutate(self, quote: str) -> str:
        """插一个快照里不可能有的字：既改字又改长度，摘要必然变。"""
        return quote[:5] + "＃" + quote[5:]

    def test_real_declaration_passes(self, builder):
        """先证明校验不是恒红，否则下面几条反证是空的。"""
        document, problems = builder.build()
        assert problems == [], problems
        assert document["entries"]

    def test_one_changed_character_is_caught_by_the_generator(self, builder):
        entries = [(key, juan, self._mutate(quote))
                   for key, juan, quote in builder.ENTRIES]
        document, problems = builder.build(entries=entries)
        assert document == {}, "改了一个字还写出了索引：生成器没有先验后写"
        assert any("快照里找不到" in item for item in problems), problems

    def test_one_changed_character_is_caught_by_verify_entry(self, builder, entries):
        """读落盘索引那条路径也要红：摘要是拿 JSON 里的旧值比的。"""
        key = next(iter(entries))
        problems = canon.verify_entry(BOOK, key, self._mutate(entries[key]["quote"]))
        assert any("sha256" in item for item in problems), problems
        assert any("快照里找不到" in item for item in problems), problems

    def test_key_on_the_wrong_juan_is_caught(self, builder):
        """键挂错卷：前缀与 juan 打架，且引文在另一卷里根本没有。"""
        key, juan, quote = builder.ENTRIES[0]
        wrong = ("卷二" if juan != "卷二" else "卷三")
        _document, problems = builder.build(entries=[(key, wrong, quote)])
        assert any("键前缀与 juan" in item for item in problems), problems

    def test_fabricated_key_is_caught(self, builder):
        """编造键：小节名在快照里不存在——前缀对、引文真也不行。"""
        _key, juan, quote = builder.ENTRIES[0]
        document, problems = builder.build(entries=[(f"{juan}·這一節不存在", juan, quote)])
        assert document == {}
        assert any("小节标题" in item for item in problems), problems

    def test_overlong_quote_is_caught(self, builder):
        """超过 300 字：引文必须取自快照，所以样例也从快照里切——只是切长了 301 字。"""
        snapshot = canon.read_snapshot(BOOK, "卷一")
        quote = snapshot[1000:1301]
        assert len(quote) == 301 and quote in snapshot
        document, problems = builder.build(entries=[("卷一·卦氣旺", "卷一", quote)])
        assert document == {}
        assert any("300" in item for item in problems), problems

    def test_a_tampered_snapshot_is_caught_by_the_fetch_log_digest(self, builder):
        """快照与抓取日志的摘要对不上（有人事后改了快照）→ 不许写出索引。"""
        log = json.loads(LOG_PATH.read_text(encoding="utf-8"))
        page = f"{BOOK}/卷一"
        tampered = copy.deepcopy(log)
        tampered[page]["snapshot_sha256"] = "0" * 64
        document, problems = builder.build(log=tampered)
        assert document == {}
        assert any("快照摘要与抓取日志不一致" in item for item in problems), problems

    def test_hand_edited_revision_is_caught_by_regeneration(self, builder, payload):
        """手改 JSON 里的 revision（别处的 revid 抄进来）→ 重算对不上。"""
        doc = copy.deepcopy(payload)
        first = next(iter(doc["entries"].values()))
        first["revision"] = int(first["revision"]) + 1
        rebuilt, problems = builder.build()
        assert problems == []
        assert rebuilt != doc, "手改了 revision 却仍与生成器一致：那条重算断言是假的"

    def test_two_revisions_in_one_juan_are_caught_by_the_verifier(self, verifier, payload):
        doc = copy.deepcopy(payload)
        first = next(iter(doc["entries"].values()))
        first["revision"] = int(first["revision"]) + 1
        problems = verifier.verify_index_document(INDEX_PATH, doc)
        assert any("多个 (url, revision)" in item for item in problems), problems
