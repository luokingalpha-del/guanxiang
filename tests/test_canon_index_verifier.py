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
CANON_KEY_TOTAL = 29 + 9 + 6 + 2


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

        索引键数是**钉住的事实**（三本书、手工挑的段落，改动即需改这里）；
        术语数则与生成器的声明比——声明才是术语表的真源，写死一个数迟早会漂。
        """
        from engine.knowledge import canon

        indexes = canon.load_all_indexes()
        assert len(indexes) == 3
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
