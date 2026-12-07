"""索引复核脚本自己的测试：真数据必须全绿，构造的坏数据必须逐条报错。

为什么给"检查器"写测试：上一轮刚踩过——`_quadruple()` 读了一个不存在的字段，
于是四件套里 sha256 那一列**永远报 0**，看上去像缺口，实际是量错了。
检查器本身出错时最危险：它让所有人相信"已经核过了"。所以这里既验真的，也验假的。
"""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CANON = ROOT / "engine" / "knowledge" / "data" / "canon"
KB = ROOT / "engine" / "knowledge"

# 索引键总数 = 29（P4 首版：紫微 23 ＋ 三命通會 3 ＋ 淵海子平 3）
#            + 9（A4 刑冲合会/神煞批的条目落点）
#            + 6（同一批里只供术语表用的落点，见下）
#
# 条目用的 9 个键（全部在《三命通會》，快照早已入仓，本轮才登索引）：
#   卷二·论十干合    卷二·论支元六合  卷二·论支元三合  卷二·论六害  卷二·论三刑
#   卷三·论十干禄    卷三·论金舆      卷三·论太极贵    卷三·论天月德
# 术语用的 6 个键（`build_terms_index.py` 的 url/revision 只能从同卷索引条目里取，
# 某卷没有索引键，那一卷的术语就立不了落点；其中 卷二·论冲击 同时被存量条目
# bz.chong.sizhu 的改口径引用）：
#   卷二·论冲击      卷二·论将星华盖
#   卷三·论驿马      卷三·论天乙贵人  卷三·论空亡      卷三·论孤辰寡宿
# 为什么写常量而不是 `>= 29`：松口之后，索引少一半也能绿，"全绿"就不再是证据。
# P5-1 又加 2 个（存量条目改挂原典用）：卷二·论咸池（桃花）、卷三·论天月德（天德）。
# 注意 卷三·论天月德 与 卷三·论天月德（天德）**同在【论天月德】一篇**里取两段：
# 前者给月德的术语，后者给天德那条条目，键名带括注就是为了不让人以为是两个不同的段落。
#
# P5-3 加第 4 本书《梅花易數》12 个键（卷一 3 / 卷二 4 / 卷三 5，全部是本轮新抓的快照）：
#   卷一·卦氣旺 卷一·互卦起例 卷一·年月日時起例
#   卷二·占卜總決 卷二·體用總訣 卷二·三要靈應篇 卷二·十應奧論
#   卷三·變卦式八則 卷三·體用互變之訣 卷三·體用生克之訣 卷三·體用衰旺之訣 卷三·占卦訣
# 这批只交付"底本 + 索引"，没有任何知识条目挂到梅花上（读法接进依据状态机是 P5-5），
# 所以这里的键数**只涨索引**，K1/K2 不动——数字对不上就说明有人把两件事混了。
#
# **为什么从"一个总数"改成"逐本钉住"**（P5-3 改）：总数是个加式，P5-3 与并行批次
# 同时加书时，两批各自把那行加一次，最后谁写谁赢、另一本的书就白加了；
# 本条测试的意义是"每本书的键数不许漂"，那就按书钉。加一本新书＝加一行，
# 冲突面从"同一行算术"缩到"同 dict 加一项"，而且哪个数属于哪本书在 diff 里看得出。
CANON_KEY_TOTAL_BY_BOOK = {
    # P5-70 加 27 个键（23 → 50）：卷二「三妻妾」14 星 14 键 ＋「五财帛」13 星 13 键。
    # 五财帛**没有七杀条**，所以那边只加 13 个；这笔账是"逐星分论"而不是"按宫位凑数"，
    # 少一个键正是原文缺一条的证据，不要拿别星的句子补。
    # P5-84 加 14 个键（50 → 64）：卷二「六疾厄」12 颗有独立句子的主星 ＋ 文昌/文曲。
    # 六疾厄**没有贪狼条、也没有天梁条**，所以不是 14 主星各一键；少两个键同样是
    # 原文缺两条的证据（天梁只在卷一星性段有一句「居奴僕、疾厄、相貌作豐餘之論」，
    # 不是本宫逐星分论，本轮不拿它冒充六疾厄）。
    # 学业批再加 2 个（64 → 66）：卷二「一 命宫」的文昌段与文曲段，照
    # `卷二·五财帛·紫微` 的形态命名（`卷二·一命宫·文昌` / `卷二·一命宫·文曲`）。
    # 3 条学业规则只新增 2 个键：文昌在命与「昌逢煞」两条**共用**文昌段（同一段里
    # 既讲命宫星性、也讲「加擎羊火铃巧艺之人」），不是拿两段凑数。
    "紫微斗數全書": 66,
    # P5-7 加 7 个键（20 → 27）：卷六 6 个（论正财/论偏财/论印绶/论倒食/论伤官/论食神）
    # ＋ 卷七 1 个（论六亲）。8 条条目只新增 7 个键，因为 `bz.bijian.rizhi`（比肩）与
    # `bz.zhengguan.rizhi`（正官）**共用** `卷七·论六亲`——同一段里两处都讲了。
    # P5-12 再加 1 个（27 → 28）：卷三·论羊刃，给原本停在口诀档的 `bz.yangren` 用。
    # 逐键明细见 `_tools/build_bazi_index.py` 的 ENTRIES。
    # P5-92 再加 1 个（28 → 29）：卷六·论印绶·月印纯粹，给八字学业两条共用。
    "三命通會": 29,
    # P5-21 加 2 个（3 → 5）：全書·相心赋拆成「十神性情」(271 字) 与
    # 「诸格性情」(86 字) 两键——赋文全文 453 字超单键 300 字上限，
    # 拆在题材边界（按十神 / 按格）而不是按字数硬切。`魁罡性严有操持` 在后键。
    "淵海子平": 5,
    "梅花易數": 12,
    # 滴天髓（P5-2）：维基文库实测 42 篇，挑了 10 篇、11 个键（體用論 取两段：
    # 体用正法 + 「體用之用≠用神之用」）。逐键明细见 tests/test_ditian_index.py 的 KEYS_BY_JUAN。
    # P5-21 加 1 个（11 → 12）：戰合論·動局有能合而靜，bz.ditian.tongguan 的机制落点。
    # 健康批加 3 个（12 → 15）：新增〈疾病論〉一篇三键——忌神入五臟而病凶（经文＋注文＋脏腑
    # 配对）、又看虛實（旺者有餘／衰者不足）、木不受水者血病（「不受」的机制）。
    # 这三键撑起 `rules_bazi` 的 4 条 `bz.jiankang.*`：脏腑与虚实两段被两条规则共用，
    # 所以 4 条规则只新增 3 个键。
    "滴天髓": 15,
    # 明刊本影印（P5-11）：同一本书的**影印底本**，目前只有 1 个键——天刑 n36 右半页。
    # 键少不是偷懒，是"核过的才写"（docs/66 第 1 条），其余 9 条抽样还没做。
    # 它的 `revision` 不是正整数而是「扫描批次 + 页码」；`verify_canon_index.py`
    # 对 `collation=影印本` 走另一条判据（页码必须与 url 一致），所以这里钉的是键数。
    "紫微斗數全書（明刊本影印）": 1,
    # Ptolemy《Tetrabiblos》（PG #70850，Ashmand 1822 英译）：第一本**外文可核底本**。
    # P5-80 建索引时是 20 条（I 9 / II 1 / III 4 / IV 6）；本轮补齐到 32 条
    # （I 10 / II 6 / III 8 / IV 8，每卷 ≥5），并换掉 4 条引导句/分号截断的引文。
    # 这是**底本入库**，不是知识条目：没有任何 rules_* 挂到这本书上，所以只涨索引。
    # 逐键明细与引文长度分布见 tests/test_tetrabiblos_canon.py。
    "Ptolemy's Tetrabiblos": 32,
}
CANON_KEY_TOTAL = sum(CANON_KEY_TOTAL_BY_BOOK.values())

# 这里曾经有一个 `PENDING_BOOKS`（并行批次的书写"索引已出现、键数还在动，先不钉"）。
# P5-11 落地后它被清空了：明刊本影印已在上面钉成 1 键。
# **不留空壳**——留着 `PENDING_BOOKS = {}` 会让下一个人以为"先挂个 pending 也能过"，
# 而这恰好是这条测试要防的事（一本书的键数没人管）。


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def verifier():
    return _load("verify_canon_index", ROOT / "_tools" / "verify_canon_index.py")


def _document(name: str) -> dict:
    import json

    return json.loads((CANON / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ziwei_doc() -> dict:
    return _document("ziwei-quanshu.json")


class TestRealDataPasses:
    def test_every_index_and_the_term_table_verify(self, verifier):
        """三本书 29 个键 + 30 条术语，全都要过。这是 P4 原典层的"自洽性总闸"。"""
        problems = verifier.verify_all()
        assert not problems, "\n".join(problems)

    def test_verifier_sees_the_whole_corpus(self, verifier):
        """别让"全绿"变成"什么都没检查"：键数与术语数必须与真源对得上。

        索引键数是**钉住的事实**（每本书各钉一个数，见 `CANON_KEY_TOTAL_BY_BOOK`，
        加一本就加一行）；术语数则与生成器的声明比——声明才是术语表的真源，
        写死一个数迟早会漂。
        """
        from engine.knowledge import canon

        indexes = canon.load_all_indexes()
        missing = sorted(set(CANON_KEY_TOTAL_BY_BOOK) - set(indexes))
        assert not missing, (
            f"这些书在钉住的名单里，却没有索引文件：{missing}——索引被删了？")
        for book, expected in CANON_KEY_TOTAL_BY_BOOK.items():
            assert len(indexes[book]) == expected, (
                f"{book} 的条目键数从 {expected} 变成了 {len(indexes[book])}："
                "加删键请同时改 CANON_KEY_TOTAL_BY_BOOK")
        # 反向也查：磁盘上有索引文件、名单里却没有这本书 → 谁都能加一本书而键数没人管。
        # （这里原来还要"减去 PENDING_BOOKS"，即允许并行批次先挂账；P5 四个批次全落地后
        #   挂账机制被删掉了——见上面 CANON_KEY_TOTAL_BY_BOOK 上方那段注释。）
        extra = sorted(set(indexes) - set(CANON_KEY_TOTAL_BY_BOOK))
        assert not extra, (
            f"这些索引文件没有在 CANON_KEY_TOTAL_BY_BOOK 里钉住键数：{extra}——"
            "新书请在 CANON_KEY_TOTAL_BY_BOOK 里登记键数（键数就是这个测试要守的东西）")
        assert sum(len(entries) for entries in indexes.values()) == CANON_KEY_TOTAL

        builder = _load("build_terms_index", ROOT / "_tools" / "build_terms_index.py")
        import json

        terms = json.loads((CANON / "terms.json").read_text(encoding="utf-8"))["terms"]
        assert len(terms) == len(builder.TERMS) >= 30


class TestFalsification:
    def _problems(self, verifier, doc: dict) -> list[str]:
        return verifier.verify_index_document(CANON / "ziwei-quanshu.json", doc)

    def test_one_changed_character_in_a_quote_is_caught(self, verifier, ziwei_doc):
        """改一个字：摘要对不上 + 快照里找不到，两条都该报。"""
        doc = copy.deepcopy(ziwei_doc)
        key = next(iter(doc["entries"]))
        doc["entries"][key]["quote"] = doc["entries"][key]["quote"][:-1] + "改"
        problems = self._problems(verifier, doc)
        assert any("sha256" in item for item in problems), problems
        assert any("快照里找不到" in item for item in problems), problems

    def test_wrong_slug_is_caught(self, verifier, ziwei_doc):
        doc = copy.deepcopy(ziwei_doc)
        doc["slug"] = "ziwei-doushu-pian"
        problems = self._problems(verifier, doc)
        assert any("slug" in item for item in problems), problems

    def test_missing_lineage_is_caught(self, verifier, ziwei_doc):
        """没有谱系就挡不住"同祖本换书名"——这一位不许空。"""
        doc = copy.deepcopy(ziwei_doc)
        doc["lineage"] = ""
        problems = self._problems(verifier, doc)
        assert any("lineage" in item for item in problems), problems

    def test_unknown_collation_is_caught(self, verifier, ziwei_doc):
        doc = copy.deepcopy(ziwei_doc)
        doc["collation"] = "影印本+電子本"
        problems = self._problems(verifier, doc)
        assert any("collation" in item for item in problems), problems

    def test_key_prefix_must_match_the_juan(self, verifier, ziwei_doc):
        """键即定位：`卷一·…` 与 `juan=卷一` 必须说的是同一件事。"""
        doc = copy.deepcopy(ziwei_doc)
        first = next(iter(doc["entries"]))
        doc["entries"]["卷二·假装是第二卷"] = doc["entries"].pop(first)
        problems = self._problems(verifier, doc)
        assert any("键前缀与 juan" in item for item in problems), problems

    def test_two_revisions_in_one_juan_is_caught(self, verifier, ziwei_doc):
        """revision 是整页版本号：同一卷冒出两个，说明有人把别处的坐标抄了进来。"""
        doc = copy.deepcopy(ziwei_doc)
        for entry in doc["entries"].values():
            entry["revision"] = int(entry["revision"]) + 1
            break
        problems = self._problems(verifier, doc)
        assert any("多个 (url, revision)" in item for item in problems), problems

    def test_url_encoding_does_not_matter(self, verifier, ziwei_doc):
        """回归：API 的百分号编码与人工写的原文是同一个 URL，不许因此判成"坐标不同源"。

        上一版就是在这里假红过（术语表的坐标来自 `unquote`，索引里则是编码形）。
        """
        doc = copy.deepcopy(ziwei_doc)
        for entry in doc["entries"].values():
            entry["url"] = ("https://zh.wikisource.org/wiki/"
                            "%E7%B4%AB%E5%BE%AE%E6%96%97%E6%95%B8%E5%85%A8%E6%9B%B8/%E5%8D%B7%E4%B8%80")
        assert not self._problems(verifier, doc)

    def test_overlong_quote_is_caught(self, verifier, ziwei_doc):
        doc = copy.deepcopy(ziwei_doc)
        first = next(iter(doc["entries"]))
        doc["entries"][first]["quote"] = "字" * 301
        problems = self._problems(verifier, doc)
        assert any("300" in item for item in problems), problems


class TestTermTableIsCheckedToo:
    def test_a_term_with_a_tampered_quote_is_caught(self, verifier, tmp_path):
        import json

        data = json.loads((CANON / "terms.json").read_text(encoding="utf-8"))
        term = next(iter(data["terms"]))
        data["terms"][term]["quote"] = data["terms"][term]["quote"][:-1] + "改"
        path = tmp_path / "terms.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        problems = verifier.verify_terms(path)
        assert any(term in item for item in problems), problems

    def test_missing_term_file_is_reported(self, verifier, tmp_path):
        problems = verifier.verify_terms(tmp_path / "不存在.json")
        assert problems and "不存在" in problems[0]
