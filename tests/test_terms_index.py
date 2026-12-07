"""术语 ↔ 原典对照表（`canon/terms.json`）的验收：P4-7 首版。

这张表是 K5（术语挂载率）的分子。它最容易在三个地方烂掉，所以每个地方都有测试：

1. **键不在 `GLOSSARY` 里** —— `load_term_index()` 只按 JSON 数，不查术语表，
   所以这种键会被算进**分子**，而分母里没有它：比率失真、甚至超过 100%，
   并且报告永远不会要求翻这个词。这是本批最容易犯的错，单列一条。
2. **引文追不回来** —— 摘要对得上、快照里却没有；或者反过来。两条都各查一遍。
3. **JSON 被手改** —— 条数漂移、引文被顺手润色。所以这里不只数条数，而是拿
   `_tools/build_terms_index.py` 的声明**整份重算**，产物必须逐字节一致：
   改 JSON 而不改脚本，这里立刻红。

反证另有一组：真声明必须过、同一句改一个字必须红（构造样例，不碰真文件）。
最后跑一次 `_tools/knowledge_metrics.py` 的 `compute()`（`--json` 打的就是它），
确认 K5 真的数到了这些术语，并且问题清单里没有它们的名字。
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from engine.knowledge import canon, rules_for
from engine.knowledge.provenance import GUA_TERMS, split_terms
from engine.knowledge.schema import QUOTE_LIMIT
from engine.reading.lexicon import GLOSSARY

ROOT = Path(__file__).resolve().parents[1]
TERMS_PATH = ROOT / "engine" / "knowledge" / "data" / "canon" / "terms.json"
BUILD_PY = ROOT / "_tools" / "build_terms_index.py"
METRICS_PY = ROOT / "_tools" / "knowledge_metrics.py"

# 书单只从生成器取：测试自己抄一份，就是"两份真源迟早分叉"的样子。
# 注意它定义在加载 `builder` 之后，见 `_load()` 之后的那行赋值。
BOOKS: tuple[str, ...] = ()
WIKISOURCE = "https://zh.wikisource.org/wiki/"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load("build_terms_index", BUILD_PY)
BOOKS = tuple(builder.BOOKS)
metrics = _load("knowledge_metrics_terms", METRICS_PY)


@pytest.fixture(scope="module")
def payload() -> dict:
    """落盘的 terms.json（读不出来就是红，不跳过）。"""
    assert TERMS_PATH.is_file(), f"术语对照表不存在：{TERMS_PATH}"
    return json.loads(TERMS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def terms(payload) -> dict:
    table = payload.get("terms")
    assert isinstance(table, dict), "terms.json 的 terms 必须是对象（{术语: 记录}）"
    return table


# ── 形状 ────────────────────────────────────────────────────────────────────

def test_shape_and_count_match_the_declaration(payload, terms):
    """条数等于脚本里声明的条数：手改 JSON 加一条/删一条，这里就红。"""
    assert set(payload) == {"terms"}, f"terms.json 顶层只应有 terms：{sorted(payload)}"
    assert len(terms) == len(builder.TERMS)

    declared = [item["term"] for item in builder.TERMS]
    assert len(set(declared)) == len(declared), "声明里有重复术语"
    assert set(terms) == set(declared), "落盘的术语集与声明不一致（有人手改过 JSON？）"


def test_json_is_exactly_what_the_generator_produces(terms):
    """整份重算：脚本是唯一真源，JSON 是产物。

    这条比"数条数"狠：引文被润色一个字、url 被换掉、revision 被填个新数，都会红。
    """
    rebuilt, problems = builder.build()
    assert problems == [], problems
    assert rebuilt == terms, (
        "terms.json 与 _tools/build_terms_index.py 的声明不一致："
        "改术语请改脚本再重跑，不要手改 JSON")
    assert TERMS_PATH.read_text(encoding="utf-8") == builder.render(rebuilt)


def test_every_term_belongs_to_a_metrics_denominator(terms):
    """每个键都必须是**某个指标**的分母成员——分子各自 ⊆ 自己的分母。

    P5-16 之前这张表只为 K5 服务，所以判据是"键必须在 GLOSSARY 里"。
    卦板块的 12 个术语进来之后，判据必须按指标分家，否则要么漏（卦词永远挂不上：
    GLOSSARY 里根本没有"卦"这一组），要么混（把卦词塞进 GLOSSARY，K5 分母白涨 12）。
    现在的表述：

    - 在 `GLOSSARY` 里的词算 K5 一家（八字/紫微/占星），分子分母都在那张表；
    - 在 `provenance.GUA_TERMS` 里的词算 K5b 卦一家，分母就是那 12 个；
    - 两边都不在 → 仍然报错：它会被算进某个分子却永远不在任何分母里。
    """
    missing = [term for term in terms
               if term not in GLOSSARY and term not in GUA_TERMS]
    assert not missing, (
        f"这些键既不在 engine.reading.lexicon.GLOSSARY、也不在 provenance.GUA_TERMS 里：{missing}；"
        "它们会被算进 K5 的分子、却不在分母里（比率会失真），"
        "而且报告永远不要求翻这个词：等于为指标而挂")


# ── 每条都可核（离线） ──────────────────────────────────────────────────────

def test_each_record_has_the_four_fields(terms):
    for term, item in terms.items():
        for field in ("book", "juan", "quote", "url", "revision", "sha256"):
            assert str(item.get(field) or "").strip(), f"「{term}」缺 {field}"


def test_each_quote_hash_matches(terms):
    for term, item in terms.items():
        assert item["sha256"] == canon.quote_sha256(item["quote"]), (
            f"「{term}」的 sha256 与落库引文不一致：引文被改过却没重算摘要")


# 引文与术语名之间有距离的那几条，必须在 note 里说清距离在哪。
# 为什么点名钉住而不是"有 note 就行"：note 是这条对照表的**免责句**，
# 悄悄删掉一条，术语表就变回"每一条都是原典定义"的乐观版本。
NOTED_TERMS = {
    "七杀": "「七煞」",
    "羊刃": "「阳刃」",
    "正印": "定义的是印綬这一类",
    "偏印": "同一性陈述",
    "枭神": "逐字截取",
    "化禄": "简体",
    "化权": "简体",
    "化科": "简体",
    "化忌": "简体",
    # 第二批（P4-7 补 10 个辅星）：这 8 条同样与术语名有距离
    "文曲": "文车",
    "天魁": "「魁钺」合称",
    "天钺": "「魁钺」合称",
    "天马": "「驿马」",
    "右弼": "歌诀",
    "地劫": "合论",
    "火星": "歌曰",
    "铃星": "歌曰",
    # 第三批（A4 批补的神煞/关系 6 个）：两条与术语名有距离，两条是"截短会读反原意"
    "华盖": "化盖",
    "六冲": "论冲击",
    "驿马": "四局",
    "空亡": "未可便为凶论",
    # ── P5-16：卦的 12 个术语里带 note 的 7 条 ──
    "本卦": "不在索引的 12 个段位",
    "变卦": "逐字截取",
    "动爻": "不在索引的 12 个段位",
    "用生体": "共用这一句",
    "体生用": "共用这一句",
    "体克用": "共用这一句",
    "用克体": "共用这一句",
}


def test_the_awkward_entries_still_carry_their_disclaimer(terms):
    """这九条的引文与术语名不完全对齐（异写／讲作用而非定义／截取），note 不许丢。"""
    for term, needle in NOTED_TERMS.items():
        assert term in terms, f"「{term}」不该从术语表里消失"
        note = str(terms[term].get("note") or "")
        assert needle in note, f"「{term}」的 note 没写清距离在哪（应含「{needle}」）：{note!r}"


def test_notes_only_appear_where_they_are_needed(terms):
    """没距离的条目不写 note——满屏免责句＝没有免责句。"""
    noted = {term for term, item in terms.items() if str(item.get("note") or "").strip()}
    assert noted == set(NOTED_TERMS), f"带 note 的条目变了：{sorted(noted - set(NOTED_TERMS))}"


def test_each_quote_is_in_its_snapshot(terms):
    """引文必须能在对应卷快照里 `in` 到（去空白口径，与 sha256 同一处）。"""
    for term, item in terms.items():
        snapshot = canon.read_snapshot(item["book"], item["juan"])
        assert snapshot, f"「{term}」指向的 {item['book']}/{item['juan']} 快照没入仓"
        assert canon._normalize(item["quote"]) in canon._normalize(snapshot), (
            f"「{term}」的引文在 {item['book']}/{item['juan']} 快照里找不到："
            "引文必须逐字照录，改标点、改异体字、拼接两段都会这样")


def test_each_record_is_well_formed(terms):
    for term, item in terms.items():
        assert item["book"] in BOOKS, f"「{term}」的 book 不在三本之内：{item['book']}"
        assert len(item["quote"]) <= QUOTE_LIMIT, (
            f"「{term}」的引文 {len(item['quote'])} 字超过 {QUOTE_LIMIT} 字上限")
        assert item["url"].startswith(WIKISOURCE), f"「{term}」的 url 不是维基文库页面"
        revision = item["revision"]
        assert isinstance(revision, int) and not isinstance(revision, bool) \
            and revision > 0, f"「{term}」的 revision 不是正整数：{revision!r}"


def test_juan_matches_a_snapshot_file(terms):
    """卷名必须与 snapshots/<slug>/<卷>.txt 的文件名一致（否则引文无从核对）。"""
    for term, item in terms.items():
        assert canon.snapshot_path(item["book"], item["juan"]).is_file(), (
            f"「{term}」的 {item['book']}/{item['juan']} 没有对应快照文件")


def test_url_and_revision_come_from_the_canon_index(terms):
    """url / revision 只能是索引里同卷的那一份（不是自己编的）。"""
    for term, item in terms.items():
        url, revision = builder.locator(item["book"], item["juan"])
        assert (item["url"], item["revision"]) == (url, revision), (
            f"「{term}」的 url/revision 与索引里同卷条目的不一致")


def test_indexed_records_pass_verify_entry(terms):
    """声明里带 index_key 的，必须与已核过的索引条目一字不差。"""
    checked = 0
    for item in builder.TERMS:
        key = item.get("index_key")
        if not key:
            continue
        assert canon.verify_entry(item["book"], key, item["quote"]) == [], (
            f"「{item['term']}」与索引条目 {key} 不一致")
        checked += 1
    assert checked >= 10, f"只有 {checked} 条走了索引复核，太少了"


# ── 反证：改一个字必须红（构造样例，不改真文件） ────────────────────────────

class TestFalsification:
    def _item(self, term: str) -> dict:
        for item in builder.TERMS:
            if item["term"] == term:
                return item
        raise AssertionError(f"声明里没有「{term}」")

    @staticmethod
    def _mutate(quote: str) -> str:
        """插一个快照里不可能有的字：既改字又改长度，摘要必然变。"""
        return quote[:5] + "＃" + quote[5:]

    def test_real_declaration_passes(self):
        """先证明 verify 不是恒红，否则下面那条反证是空的。"""
        for item in builder.TERMS:
            assert builder.verify(item) == [], f"真实声明「{item['term']}」过不了校验"

    def test_one_changed_character_breaks_the_snapshot_check(self):
        item = self._item("紫微")
        problems = builder.verify({**item, "quote": self._mutate(item["quote"])})
        assert problems, "改了一个字还能过：说明快照比对没生效"
        assert any("快照里找不到" in p for p in problems), problems

    def test_one_changed_character_breaks_the_index_hash(self):
        item = self._item("正官")            # 这条带 index_key
        problems = canon.verify_entry(item["book"], item["index_key"],
                                      self._mutate(item["quote"]))
        assert any("sha256" in p for p in problems), problems

    def test_wrong_juan_is_reported(self):
        """卷名写错 → 快照对不上或根本不存在，不能静默通过。"""
        item = self._item("羊刃")
        problems = builder.verify({**item, "juan": "卷九"})
        assert problems, "卷次写错还能过"

    def test_a_term_outside_the_glossary_would_silently_inflate_k5(self, tmp_path):
        """反证「键必须在 GLOSSARY 里」这条为什么必须由测试来守。

        `load_term_index()` **不查术语表**：它只看 book/juan/quote/url/revision 齐不齐。
        所以挂一个术语表里没有的词，K5 的分子会涨、分母不动——比率失真。
        这一条把那个机制演示出来（造临时目录，不碰真文件）。

        「驿马」本来是这里的样例，但它现在**已经在术语表里了**（本轮补的 6 个词条之一），
        所以样例改成从一个候选池里取第一个还不在表里的——写死一个词，迟早会被下一批收编。
        """
        candidates = ("旬空", "截路", "天空", "孤辰", "红鸾", "寡宿")
        outside = [name for name in candidates if name not in GLOSSARY]
        assert outside, (
            f"候选池里已经没有表外术语了：{candidates}——请换一批还没立词条的术语，"
            "不要删掉这条反证")

        data = json.loads(TERMS_PATH.read_text(encoding="utf-8"))
        table = dict(data["terms"])
        sample = outside[0]
        table[sample] = dict(next(iter(table.values())))    # 字段齐全，只是不在术语表里
        (tmp_path / "terms.json").write_text(
            json.dumps({"terms": table}, ensure_ascii=False), encoding="utf-8")

        mounted, problems = metrics.load_term_index(tmp_path)
        assert problems == [], problems                    # 字段齐 → 不报问题
        assert sample in mounted                           # 被算进分子
        assert sample not in GLOSSARY                      # 分母里却没有它


# ── K5 真的数到了 ──────────────────────────────────────────────────────────

def test_k5_mounted_equals_the_number_of_k5_terms(terms):
    """K5 的分子 = 表里属于 K5 那一家的词（P5-16 起表里还混着 K5b 的卦词）。

    两边必须严格相等：少了说明记录缺字段（book/juan/quote/url/revision）被跳过，
    多了说明有卦词偷偷算进了 K5。
    """
    report = metrics.compute()
    # K5 的分母**只有一个真源**：`split_terms()` 把塔罗/卦的词剔掉之后的那份。
    # 直接拿 GLOSSARY 当分母会算出 56（把卦的 10 个词也算进 K5），与指标脚本分歧。
    k5_glossary, _ = split_terms(GLOSSARY)
    k5_terms = [term for term in terms if term in k5_glossary]
    assert report["K5"]["mounted"] == len(k5_terms), (
        f"K5 数到 {report['K5']['mounted']} 个，属于 K5 的词有 {len(k5_terms)} 个；"
        f"问题清单：{report['canon']['problems']}")
    assert report["K5"]["glossary"] >= report["K5"]["mounted"]
    gua_terms = [term for term in terms if term in GUA_TERMS]
    assert len(gua_terms) == len(GUA_TERMS), (
        f"卦的术语只挂上 {len(gua_terms)} / {len(GUA_TERMS)} 个：{sorted(set(GUA_TERMS) - set(gua_terms))}")


def test_no_term_shows_up_in_the_problem_list(terms):
    """`canon.problems` 里点名了某个术语，就等于说它没挂上。"""
    report = metrics.compute()
    problems = "\n".join(report["canon"]["problems"])
    named = [term for term in terms if term in problems]
    assert not named, f"这些术语出现在问题清单里（等于没挂上）：{named}\n{problems}"


def test_mounted_terms_are_used_by_the_rules(terms):
    """挂的必须是报告里**真用到**的词，不是为指标挑的高级词。

    `terms_in_rules` 是"49 条文案里实际出现过的术语"（K5 的下界）。本版 30 个词
    **全部**落在其中——这是选词时的一条硬口径，所以直接断言集合相等，不留余量。

    将来文案或术语表有意改动导致这条红，正确做法是回到
    `_tools/build_terms_index.py` 的声明里重新判断这个词还该不该挂，
    而不是把断言放宽（放宽之后"有没有为指标凑词"就没人管了）。
    """
    report = metrics.compute()
    k5_glossary, _ = split_terms(GLOSSARY)
    lower_bound = {term for term in k5_glossary if term in _rules_text()}
    assert len(lower_bound) == report["K5"]["terms_in_rules"], (
        "下界算出来与指标脚本不一致：两边的口径分叉了")

    # 只查 K5 那一家：卦的 12 个术语服务的是卦板块的读法，不在 49 条文案里，
    # 它们该不该挂由 K5b 的分母决定，不由这份文案决定。
    unused = sorted((set(terms) & set(k5_glossary)) - lower_bound)
    assert not unused, (
        f"这些术语在 49 条文案里根本没出现，挂上去不解决任何读者的困惑：{unused}")


def _rules_text() -> str:
    """与 `knowledge_metrics.compute()` 的 K5 取同一个文本口径。

    星盘（P5-81）也进这个口径：`_tools/knowledge_metrics.py` 的 `_all_rules()`
    已经含它，这里漏掉会让下界与指标的 `terms_in_rules` 分叉（本测试存在的理由）。
    """
    return "\n".join(f"{rule.citation.text}\n{rule.claim}\n{rule.counter}"
                     for kind in ("ziwei", "bazi", "astro") for rule in rules_for(kind))

