"""能力矩阵的守卫：账本不许自我美化，也不许悄悄缩水。

三条最容易发生的漂移，各自一条测试：

1. 有人把一格改成 `implemented`，但没有测试文件 → 谎报（`problems()` 抓）；
2. 有人嫌 `out_of_scope` 的理由太长，改成「暂不支持」→ 空话（`problems()` 抓）；
3. 有人把不做的格子直接从表里删掉 → 账本缩水，外面看到的覆盖率就虚高。
   第 3 条没法靠 `problems()` 抓（删了就不存在了），所以这里把"不做清单"本身钉住：
   新增可以，**减少必须改这里的数字并写理由**。
"""

from __future__ import annotations

import dataclasses

import pytest

from engine import capability as cap

# 不做的格子数（不是"待做"的委婉说法，是账本规模）。
# 只允许增加；要减少必须先把对应格子改成 implemented 或删掉理由并在此说明原因。
# 变更记录：18 → 17（2026-02，P1）。紫微「宫干飞星四化」与「大限四化」两格真的做完了
# （图层 + 测试 tests/test_ziwei_flying.py），按上面的规则允许下调。下调后仍是 17 格明确不做，
# 不是把"不会"改写成"会"——两格都有 spec 与可跑测试。
MIN_OUT_OF_SCOPE = 17


class TestLedger:
    def test_no_problems(self):
        assert cap.problems() == []

    def test_every_state_is_known(self):
        assert {item.state for item in cap.CAPABILITIES} <= set(cap.STATES)

    def test_ids_are_unique_and_prefixed(self):
        ids = [item.id for item in cap.CAPABILITIES]
        assert len(ids) == len(set(ids))
        for item in cap.CAPABILITIES:
            assert item.id.startswith(item.system + "."), item.id

    def test_out_of_scope_ledger_does_not_shrink(self):
        out = [item for item in cap.CAPABILITIES if item.state == cap.OUT_OF_SCOPE]
        assert len(out) >= MIN_OUT_OF_SCOPE, (
            f"不做的格子从 {MIN_OUT_OF_SCOPE} 降到 {len(out)}："
            "要么是把格子改成了 implemented（那它得有 spec/oracle/测试），"
            "要么是直接删了——删掉就是账本缩水，外面看到的覆盖率会虚高")


class TestStates:
    def test_implemented_requires_spec_and_evidence(self):
        for item in cap.CAPABILITIES:
            if item.state != cap.IMPLEMENTED:
                continue
            assert item.spec.strip(), f"{item.id} 没有口径出处"
            assert item.oracle or item.tests, f"{item.id} 没有证据"

    def test_reason_is_not_empty_words(self):
        for item in cap.CAPABILITIES:
            if item.state == cap.IMPLEMENTED:
                continue
            assert item.reason.strip(), f"{item.id} 缺 reason"
            assert not any(word in item.reason for word in cap.VAGUE_REASONS), \
                f"{item.id} 的理由是空话：{item.reason}"

    def test_fake_implemented_is_caught(self, tmp_path):
        """故意造一条"测试文件不存在"的 implemented，`problems()` 必须抓。"""
        fake = cap.Capability("bazi.fake", "bazi", "假格", cap.IMPLEMENTED,
                              spec="ruleset.year_boundary",
                              tests=("tests/test_this_file_does_not_exist.py",))
        original = cap.CAPABILITIES
        try:
            cap.CAPABILITIES = (*original, fake)
            issues = cap.problems()
        finally:
            cap.CAPABILITIES = original
        assert any("谎报" in issue for issue in issues)

    def test_vague_reason_is_caught(self, tmp_path):
        fake = cap.Capability("bazi.fake2", "bazi", "假格", cap.OUT_OF_SCOPE,
                              reason="暂不支持")
        original = cap.CAPABILITIES
        try:
            cap.CAPABILITIES = (*original, fake)
            issues = cap.problems()
        finally:
            cap.CAPABILITIES = original
        assert any("空话" in issue for issue in issues)

    def test_node_selector_is_accepted(self):
        """`tests/test_gua.py::TestTexts` 这种写法要能通过存在性核对。"""
        assert cap.find("gua.texts") is not None
        assert any("::" in path for item in cap.CAPABILITIES for path in item.tests)


class TestQueries:
    def test_counts_cover_every_state_key(self):
        table = cap.counts()
        assert set(table) == {item.system for item in cap.CAPABILITIES}
        for row in table.values():
            assert set(row) == set(cap.STATES), "四个状态都要有 0 值，前端不用做空判断"

    def test_implemented_ids_filter_by_system(self):
        bazi = cap.implemented_ids("bazi")
        assert "bazi.pillars" in bazi
        assert all(cap.find(item).system == "bazi" for item in bazi)
        assert "ziwei.stars" in cap.implemented_ids()

    def test_summary_mentions_every_system(self):
        text = cap.summary()
        for system in cap.by_system():
            assert system in text


class TestHonesty:
    """账本里的几句话必须与代码/文档同源，否则就是另一套营销文案。"""

    def test_knowledge_is_not_marked_implemented(self):
        """知识库一条原文都没核过（docs/22），不许被写成 implemented。"""
        assert cap.find("knowledge.rules").state == cap.COMPUTABLE

    def test_gua_texts_declares_single_source(self):
        item = cap.find("gua.texts")
        assert "单一来源" in item.note

    def test_astro_out_of_scope_matches_constants(self):
        """占星的不做清单必须与 `astro.constants.OUT_OF_SCOPE` 对得上（至少 5 项）。"""
        from engine.astro.constants import OUT_OF_SCOPE

        assert len(OUT_OF_SCOPE) >= 5
        declared = {item.name for item in cap.CAPABILITIES if item.system == "astro"}
        # 常量里列了推运、次要相位、小行星、恒星黄道——能力矩阵必须都有对应格子。
        # 「推运」在矩阵里拆成两格：行运（transit）与次限/三限/太阳弧。
        joined = " ".join(declared)
        for keyword in ("行运", "次限", "次要相位", "小行星", "恒星黄道"):
            assert keyword in joined, f"占星不做清单里的「{keyword}」没有对应的能力格子"

    def test_ziwei_school_is_declared(self):
        """派别必须能在账本里读到，且两个派别不能混成一句。

        原来这条断言的是「宫干飞化不做，且理由里提到三合派」。P1 把它做成了图层，
        断言随之改成"两派各自申报"——注意这不是放宽：一旦有人把飞化结果并进生年四化，
        这里就再也看不到「飞星」二字，会当场红。
        """
        birth = cap.find("ziwei.sihua_birth")
        assert birth.state == cap.IMPLEMENTED
        assert "三合派" in birth.note, "生年四化那格必须说清是三合派口径"

        flying = cap.find("ziwei.sihua_palace_stem")
        assert flying.state == cap.IMPLEMENTED
        assert "图层" in flying.note, "飞化必须以图层形式存在，默认关"
        assert "未区分" in flying.note or "未做" in flying.note, (
            "自化/流年宫干这类没做的部分必须写在账本里，不能只写会的那半")

        decadal = cap.find("ziwei.dayun_sihua")
        assert decadal.state == cap.IMPLEMENTED
        assert "逐日" in decadal.note, "默认取今日大限，必须写明结果逐日变化"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))

class TestSurfaces:
    """`surfaces` 是"读者能在哪儿看到这一格"的账，写错就等于谎报交付。

    加这一组的原因是 P3：行运位置层原来 `surfaces=()`（"没有界面就不许假装有"），
    接上 /transits 之后才敢写 `("transits",)`。既然这个字段会被拿来当交付凭据，
    它就得有机器可查的判据，而不是靠人记得改。
    """

    def test_implemented_cells_all_have_a_surface(self):
        """我们会的东西，必须至少有一个界面看得见——否则只能算 computable。"""
        missing = [item.id for item in cap.CAPABILITIES
                   if item.state == cap.IMPLEMENTED and not item.surfaces]
        assert missing == [], f"这些格子说已实现，却没有任何界面：{missing}"

    def test_surfaces_use_the_declared_vocabulary(self):
        values = {value for item in cap.CAPABILITIES for value in item.surfaces}
        assert values <= set(cap.SURFACES), (
            f"surfaces 里出现了未登记的界面：{sorted(values - set(cap.SURFACES))}")

    def test_transit_layer_points_at_its_page(self):
        """行运位置层的界面在 P3 接上了：这条钉住"接了就是接了"。"""
        cell = cap.find("astro.transits_positions")
        assert cell is not None and cell.state == cap.IMPLEMENTED
        assert cell.surfaces == ("transits",), cell.surfaces
        assert "不预测事件" in cell.note

    def test_surface_check_would_catch_a_lie(self, monkeypatch):
        """反证：把某格的 surfaces 清空，自检必须报出来（否则这条校验是摆设）。

        `Capability` 是 frozen dataclass，不能改字段；所以换的是整张表的这一行。
        """
        patched = tuple(
            dataclasses.replace(item, surfaces=())
            if item.id == "astro.transits_positions" else item
            for item in cap.CAPABILITIES)
        monkeypatch.setattr(cap, "CAPABILITIES", patched)
        issues = cap.problems()
        assert any("没有任何界面" in item for item in issues), issues

