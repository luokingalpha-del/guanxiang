"""口径卡（`docs/57-技法口径总表.md`）的一致性测试。

这份文档是**生成物**，所以它有两种典型的腐烂方式，两种都必须在测试里红：

1. 代码加了新口径键，文档没重跑 → 文档少了键（读者以为口径就这些）；
2. 代码删了键，文档没重跑 → 文档多了键（文档在讲一个已经不存在的口径）。

所以断言不是"包含"，而是**按节比对集合，双向都不许有差**。
另外锁两件事：

- 幂等：重跑导出脚本必须逐字节产出同一份文件（否则文档内容不可复现，比对就没意义）；
- 非空壳：每个体系的键数下限，防止有人把 ruleset 精简成两三个键，测试照样绿。

「待补说明」一节是硬门禁：有口径键没有写成一句人话，就不许合。**放宽这条等于允许
文档里出现"没人看懂的口径"**，而那正是这份文档要消灭的东西。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOC_PATH = ROOT / "docs" / "57-技法口径总表.md"

# 每个体系至少要有这么多口径键。这不是"当前实际值"，是下限：
# 实际是 23 / 27 / 14 / 13，砍到 8 以下说明 ruleset 被抽空了。
MIN_KEYS = 8

ENGINES = ("bazi", "ziwei", "astro", "gua")


@pytest.fixture(scope="module")
def exporter():
    """按路径加载生成脚本（`_tools` 不是包，只能这样导）。"""
    spec = importlib.util.spec_from_file_location(
        "export_ruleset_docs", ROOT / "_tools" / "export_ruleset_docs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def doc_bytes() -> bytes:
    assert DOC_PATH.exists(), f"口径卡不存在：{DOC_PATH}（先跑 _tools/export_ruleset_docs.py）"
    return DOC_PATH.read_bytes()


@pytest.fixture(scope="module")
def doc_text(doc_bytes) -> str:
    return doc_bytes.decode("utf-8")


@pytest.fixture(scope="module")
def doc_keys(doc_text, exporter) -> dict[str, list[str]]:
    return exporter.parse_doc(doc_text)


@pytest.fixture(scope="module")
def live_rulesets(bazi_chart, ziwei_chart, astro_chart, exporter) -> dict[str, dict]:
    """代码里的真值：三引擎直接取自 `chart["ruleset"]`，卦取自 `to_dict()`。

    这里用的是 conftest 的 fixture（L0、无出生地的盘），与导出脚本用的 Slots
    **不是同一份输入**——顺带证明"键集合与输入无关"，文档不会因为换了个盘就不成立。
    """
    return {
        "bazi": bazi_chart["ruleset"],
        "ziwei": ziwei_chart["ruleset"],
        "astro": astro_chart["ruleset"],
        "gua": exporter.gua_dict(),
    }


def assert_same_key_set(documented: list[str], live: dict, label: str) -> None:
    """双向比对：文档不许漏，也不许留代码里已经没有的键。"""
    assert documented, f"文档里找不到 {label} 这一节的任何键"
    assert len(documented) == len(set(documented)), f"{label} 一节里有重复的键：{documented}"
    documented_set, live_set = set(documented), set(live)
    missing = sorted(live_set - documented_set)
    extra = sorted(documented_set - live_set)
    assert not missing, f"{label}：这些口径键没进文档（文档过时，请重跑导出脚本）：{missing}"
    assert not extra, f"{label}：文档里有代码里已经不存在的键（口径已删，请重跑导出脚本）：{extra}"


class TestDocumentedKeysMatchCode:
    """docs/57 的键集合 == 代码里的 ruleset 键集合，不多不少。"""

    @pytest.mark.parametrize("engine", ENGINES)
    def test_key_set_is_exact(self, engine, doc_keys, live_rulesets):
        assert_same_key_set(doc_keys[engine], live_rulesets[engine], engine)

    def test_doc_covers_all_four_systems(self, doc_keys):
        for engine in ENGINES:
            assert engine in doc_keys, f"文档缺少 {engine} 一节"
            assert doc_keys[engine], f"文档的 {engine} 一节没有解析到任何键"

    def test_gua_key_set_does_not_depend_on_method(self, exporter):
        """卦的键集合与起卦方式无关，所以文档取「时间卦」是站得住的。"""
        from engine.gua.record import GuaRequest, build

        payloads = {
            "时间卦": GuaRequest(method="时间卦", when="2026-11-30 15:22", place="北京"),
            "数字卦": GuaRequest(method="数字卦", when="2026-11-30 15:22", place="北京",
                                numbers=[7, 8, 5]),
            "摇卦": GuaRequest(method="摇卦", when="2026-11-30 15:22", place="北京",
                              throws=[7, 8, 9, 6, 7, 8]),
        }
        key_sets = {name: frozenset(build(request).to_dict()) for name, request in payloads.items()}
        assert len(set(key_sets.values())) == 1, f"三种起卦方式的键集合不一致：{key_sets}"


class TestIdempotent:
    """重跑导出脚本，文件必须逐字节不变（否则"比对"这件事本身站不住）。"""

    def test_rerun_writes_identical_bytes(self, exporter, doc_bytes, tmp_path):
        target = tmp_path / "57-技法口径总表.md"
        assert exporter.main(out=target) == 0
        regenerated = target.read_bytes()
        assert regenerated == doc_bytes, (
            "重跑导出脚本产出的内容与仓库里的 docs/57 不一致——文档没重跑，或有人手改了它")

    def test_render_is_a_pure_function(self, exporter):
        rulesets = exporter.collect_rulesets()
        assert exporter.render(rulesets) == exporter.render(rulesets)

    def test_file_is_utf8_without_crlf(self, doc_bytes):
        assert not doc_bytes.startswith(b"\xef\xbb\xbf"), "文档不许带 BOM"
        assert b"\r\n" not in doc_bytes, "文档必须是 LF 换行，否则无法逐字节比对"
        doc_bytes.decode("utf-8")            # 解不开就直接抛

    def test_no_timestamp_or_generated_at(self, doc_text):
        """生成时间会让文件每次都变，幂等就废了。"""
        for forbidden in ("生成于", "生成时间", "导出于", "updated at", "Generated at"):
            assert forbidden not in doc_text, f"文档里出现了会变的内容：{forbidden}"

    def test_header_says_auto_generated(self, doc_text):
        head = "\n".join(doc_text.splitlines()[:6])
        assert "本文件由 `_tools/export_ruleset_docs.py` 自动生成，改口径请改代码" in head, (
            "文档开头必须写明这是生成物，否则下一个人会手改它")


class TestRulesetNotHollow:
    """键数下限：防止 ruleset 被精简成空壳后测试照样绿。"""

    @pytest.mark.parametrize("engine", ENGINES)
    def test_at_least_min_keys(self, engine, live_rulesets):
        live = live_rulesets[engine]
        assert len(live) >= MIN_KEYS, (
            f"{engine} 的 ruleset 只有 {len(live)} 个键（下限 {MIN_KEYS}）：口径被抽空了")

    @pytest.mark.parametrize("engine", ENGINES)
    def test_documented_count_matches_live(self, engine, doc_keys, live_rulesets):
        assert len(doc_keys[engine]) == len(live_rulesets[engine])


class TestNoMissingNotes:
    """「待补说明」必须为空：每个口径键都得有一句人话。"""

    def test_pending_section_exists_but_is_empty(self, doc_text, doc_keys):
        assert "## 待补说明" in doc_text, "文档必须留「待补说明」一节（空也要留）"
        assert doc_keys["pending"] == [], (
            "这些口径键还没有人话说明，先补 `_tools/export_ruleset_docs.py` 的 NOTES："
            f"{doc_keys['pending']}")

    def test_script_reports_no_missing_notes(self, exporter):
        missing = exporter.missing_notes(exporter.collect_rulesets())
        assert missing == [], f"有口径键没有说明映射：{missing}"

    def test_script_has_no_dead_note_mapping(self, exporter):
        """反过来也要管：映射表里留着一个已经不存在的键，等于文档悄悄失真。"""
        stale = exporter.stale_notes(exporter.collect_rulesets())
        assert stale == [], f"说明映射里有代码里已不存在的键，请删掉：{stale}"
