"""融合报告：确定性事实层、口径差异、议题可用性、白名单边界、三态、禁止调和。"""

from __future__ import annotations

from datetime import date

import pytest

from engine.fusion.checks import (
    ANCHOR_RE,
    check_fusion_anchors,
    check_fusion_entities,
    check_fusion_structure,
    count_anchors,
)
from engine.fusion.contracts import (
    COMPARABLE_SYSTEMS,
    TOPIC_NAMES,
    ChartBundle,
    caliber_conflicts,
    facts_markdown,
    topic_availability,
)
from engine.fusion.pipeline import assemble_report, build_fusion_report
from engine.reading.prompt_builder import load_prompt

from fakes import FakeProvider


class TestBundle:
    def test_needs_two_systems(self, bazi_chart):
        with pytest.raises(ValueError, match="至少需要两个体系"):
            ChartBundle(bazi=bazi_chart, question="看看").validate()

    def test_two_systems_ok(self, bazi_chart, astro_chart):
        ChartBundle(bazi=bazi_chart, astro=astro_chart).validate()

    def test_tarot_does_not_count_as_comparable(self, bazi_chart, tarot_chart):
        bundle = ChartBundle(bazi=bazi_chart, tarot=tarot_chart)
        assert bundle.comparable() == ["bazi"]
        with pytest.raises(ValueError):
            bundle.validate()


class TestCaliberConflicts:
    def test_same_year_produces_no_conflict(self, fusion_bundle):
        topics = [c["topic"] for c in caliber_conflicts(fusion_bundle)]
        assert "换年口径" not in topics

    def test_year_boundary_conflict_detected(self, bazi_chart, ziwei_chart):
        bazi = {
            **bazi_chart,
            "pillars": {
                **bazi_chart["pillars"],
                "year": {**bazi_chart["pillars"]["year"], "ganzhi": "己巳"},
            },
        }
        ziwei = {**ziwei_chart, "calendar": {**ziwei_chart["calendar"],
                                            "year_ganzhi": "庚午"}}
        conflicts = caliber_conflicts(ChartBundle(bazi=bazi, ziwei=ziwei))
        hit = [c for c in conflicts if c["topic"] == "换年口径"]
        assert hit and hit[0]["severity"] == "high"
        assert "立春" in hit[0]["detail"] and "正月初一" in hit[0]["detail"]

    def test_true_solar_time_conflict_detected(self, bazi_chart, astro_chart):
        bazi = {**bazi_chart,
                "ruleset": {**bazi_chart["ruleset"], "true_solar_time": True}}
        conflicts = caliber_conflicts(ChartBundle(bazi=bazi, astro=astro_chart))
        assert any(c["topic"] == "时基口径" for c in conflicts)

    def test_moshier_ephemeris_reported(self, fusion_bundle):
        conflicts = caliber_conflicts(fusion_bundle)
        hit = [c for c in conflicts if c["topic"] == "星历"]
        assert hit and "Moshier" in hit[0]["detail"]

    def test_nonzero_uncertainty_reported(self, ziwei_chart, astro_chart):
        ziwei = {**ziwei_chart,
                 "uncertainty": {**ziwei_chart["uncertainty"], "level": "L1"}}
        conflicts = caliber_conflicts(ChartBundle(ziwei=ziwei, astro=astro_chart))
        assert any(c["topic"] == "出生时刻精度" for c in conflicts)


class TestTopicAvailability:
    def test_four_topics(self, fusion_bundle):
        rows = topic_availability(fusion_bundle)
        assert [r["name"] for r in rows] == list(TOPIC_NAMES)
        assert len(rows) == 4

    def test_rhythm_astro_is_blocked(self, fusion_bundle):
        row = next(r for r in topic_availability(fusion_bundle) if r["name"] == "当前节奏")
        assert row["cells"]["astro"]["state"] == "blocked"
        assert "行运" in row["cells"]["astro"]["reason"]
        assert row["cells"]["ziwei"]["state"] == "available"
        assert row["usable"] == ["bazi", "ziwei"]

    def test_rhythm_ziwei_partial_without_liunian(self, bazi_chart, ziwei_chart):
        from engine.fusion.contracts import ChartBundle
        row = next(r for r in topic_availability(ChartBundle(bazi=bazi_chart, ziwei=ziwei_chart))
                   if r["name"] == "当前节奏")
        assert row["cells"]["ziwei"]["state"] == "partial"
        assert "流年" in row["cells"]["ziwei"]["reason"]

    def test_prepare_attaches_liunian_idempotently(self, bazi_chart, ziwei_chart):
        from engine.fusion.contracts import ChartBundle
        bundle = ChartBundle(bazi=bazi_chart, ziwei=ziwei_chart).prepare()
        first = bundle.ziwei["liunian"]
        assert first["target"]["year_ganzhi"]
        bundle.prepare()
        assert bundle.ziwei["liunian"] is first

    def test_liunian_boundary_conflict_detected(self, bazi_chart, ziwei_chart):
        from engine.fusion.contracts import ChartBundle
        # 2026-02-10：立春已过（八字流年丙午），农历仍是腊月（紫微流年乙巳）
        bundle = ChartBundle(bazi=bazi_chart, ziwei=ziwei_chart,
                             target_date=date(2026, 2, 10)).prepare()
        conflicts = caliber_conflicts(bundle)
        hit = [c for c in conflicts if c["topic"] == "流年基准"]
        assert hit and hit[0]["severity"] == "high"
        assert "丙午" in hit[0]["detail"] and "乙巳" in hit[0]["detail"]

    def test_rhythm_without_ziwei_forces_incomparable(self, bazi_chart, astro_chart):
        rows = topic_availability(ChartBundle(bazi=bazi_chart, astro=astro_chart))
        row = next(r for r in rows if r["name"] == "当前节奏")
        assert row["usable"] == ["bazi"]
        assert row["forced_state"] == "incomparable"

    def test_absent_system_marked(self, bazi_chart, astro_chart):
        rows = topic_availability(ChartBundle(bazi=bazi_chart, astro=astro_chart))
        row = next(r for r in rows if r["name"] == "性格底色")
        assert row["cells"]["ziwei"]["state"] == "absent"


class TestFactsLayer:
    def test_facts_are_deterministic(self, fusion_bundle):
        assert facts_markdown(fusion_bundle) == facts_markdown(fusion_bundle)

    def test_facts_include_all_three_charts(self, fusion_bundle):
        text = facts_markdown(fusion_bundle)
        for name in ("八字", "紫微斗数", "西方占星"):
            assert name in text
        assert "1.5 口径差异" in text and "1.6 议题可用性" in text
        assert "| 当前节奏 |" in text


class TestStructureChecks:
    def test_clean_report_passes(self, clean_fusion_report, fusion_bundle):
        assert check_fusion_structure(clean_fusion_report, fusion_bundle) == []

    def test_clean_report_anchors_resolve(self, clean_fusion_report, fusion_bundle):
        assert check_fusion_anchors(clean_fusion_report, fusion_bundle) == []
        assert count_anchors(clean_fusion_report) >= 12

    def test_clean_report_entities_clean(self, clean_fusion_report, fusion_bundle):
        assert check_fusion_entities(clean_fusion_report, fusion_bundle) == []

    def test_topic_outside_whitelist_rejected(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace("| 事业倾向 |", "| 财富格局 |", 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "topic_outside_whitelist" for e in errors)

    def test_missing_state_rejected(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace(
            "| converge | 三套体系都指向", "| 三条都指向 | 三套体系都指向", 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "missing_state" for e in errors)

    def test_single_system_converge_rejected(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace(
            "| 身弱、伤官旺[八字.日主.强弱=身弱] | 命宫天机天梁[紫微.宫.命宫.主星=天机,天梁] "
            "| 上升天秤、太阳金牛[星盘.上升.星座=天秤][星盘.行星.太阳.星座=金牛] |",
            "| 身弱、伤官旺[八字.日主.强弱=身弱] | 命宫天机天梁 | 上升天秤 |", 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "single_system_insight" for e in errors)

    def test_diverge_without_source_rejected(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace(
            "两者侧重不同：前者重约束结构，后者重表达出口。要裁定需要更多职业经历信息。",
            "两边说法不一样，具体原因尚不明确。", 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "diverge_without_source" for e in errors)

    def test_forced_reconciliation_rejected(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace(
            "两边对关系张力的描述不一致；差异来源可能是流派侧重不同。",
            "其实是一致的，只是说法不同。", 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        reasons = {e["reason"] for e in errors}
        assert "forced_reconciliation" in reasons

    def test_blocked_cell_must_be_marked(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace("| 不可比（无行运盘） |", "| 太阳金牛第 9 宫 |", 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "blocked_cell_not_marked" for e in errors)

    def test_state_cannot_beat_availability(self, clean_fusion_report, bazi_chart, astro_chart):
        bundle = ChartBundle(bazi=bazi_chart, astro=astro_chart)
        bad = clean_fusion_report.replace(
            "| 不可比（无行运盘） | incomparable |", "| 不可比（无行运盘） | converge |", 1)
        errors = check_fusion_structure(bad, bundle)
        assert any(e["reason"] == "state_contradicts_availability" for e in errors)

    def test_overview_too_long_rejected(self, clean_fusion_report, fusion_bundle):
        long_overview = "事实" * 200
        bad = clean_fusion_report.replace(
            "八字四柱庚午辛巳乙酉癸未、日主乙木身弱；紫微命宫在戌，主星天机天梁，土五局；"
            "占星上升天秤，太阳金牛落第 9 宫，月亮双鱼落第 6 宫。三盘均为 L0 精确时刻排出，"
            "年界口径差异见第 6 节。", long_overview, 1)
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "overview_too_long" for e in errors)

    def test_missing_section_rejected(self, clean_fusion_report, fusion_bundle):
        bad = clean_fusion_report.replace("## 5. 待补充信息与不可用结论\n", "")
        errors = check_fusion_structure(bad, fusion_bundle)
        assert any(e["reason"] == "missing_section" for e in errors)


class TestFusionAnchors:
    def test_anchor_to_unbuilt_chart_rejected(self, bazi_chart, astro_chart):
        bundle = ChartBundle(bazi=bazi_chart, astro=astro_chart)
        errors = check_fusion_anchors("[紫微.命宫.地支=戌]", bundle)
        assert errors and errors[0]["reason"] == "missing_chart"

    def test_anchor_dispatched_to_right_chart(self, fusion_bundle):
        # 同一个值放在错的盘里必须报错：戌是紫微命宫，不是占星字段
        assert check_fusion_anchors("[星盘.行星.太阳.星座=金牛]", fusion_bundle) == []
        assert check_fusion_anchors("[星盘.行星.太阳.星座=天秤]", fusion_bundle) != []

    def test_all_four_prefixes_recognized(self, fusion_bundle):
        text = ("[八字.日主.天干=乙][紫微.命宫.地支=戌]"
                "[星盘.上升.星座=天秤][塔罗.牌阵=凯尔特十字]")
        errors = check_fusion_anchors(text, fusion_bundle)
        # 塔罗未排 → 应判 missing_chart，其余三条命中
        assert len(errors) == 1 and errors[0]["reason"] == "missing_chart"


class TestFusionPipeline:
    def test_clean_report_passes(self, fusion_bundle, clean_fusion_report):
        outcome = build_fusion_report(fusion_bundle, FakeProvider([clean_fusion_report]))
        assert outcome.degraded is False
        assert outcome.crisis is False
        assert "1.1 八字" in outcome.text

    def test_hit_rate_is_measured_not_hardcoded(self, fusion_bundle, clean_fusion_report):
        """`checks["hit_rate"]` 必须是**算出来的**（P5-42 之前是硬写常量 1.0）。

        硬写的那一版，数字与证据脱钩：即便一条锚点都没核过也显示 100%，
        下游无法区分"锚点全中"和"没量"。
        """
        outcome = build_fusion_report(fusion_bundle, FakeProvider([clean_fusion_report]))
        checks = outcome.checks
        assert checks["anchor_total"] == count_anchors(clean_fusion_report)
        assert checks["anchor_total"] >= 12
        assert checks["anchor_ok"] == checks["anchor_total"]
        assert checks["hit_rate"] == 1.0
        assert checks["no_samples"] is False

    def test_no_anchor_branch_reports_no_samples(self, fusion_bundle, clean_fusion_report,
                                                 monkeypatch):
        """0 锚点的成功分支报"无样本"，不报 100%（P5-42）。

        现规则下这条分支到不了 0 锚点：结构闸门要求交叉洞察表格存在、且每行
        两个体系各有原生依据（`missing_insight_table` / `single_system_insight`），
        所以天然 ≥2 条锚点。这里把内容闸门置空，**只隔离出命中率这条算术**，
        钉住"分母为 0 不许给百分比"这个契约本身。
        """
        import engine.fusion.pipeline as fp

        stripped = ANCHOR_RE.sub("", clean_fusion_report)
        assert count_anchors(stripped) == 0
        monkeypatch.setattr(fp, "check_fusion_anchors", lambda text, bundle: [])
        monkeypatch.setattr(fp, "check_fusion_structure", lambda text, bundle: [])
        monkeypatch.setattr(fp, "check_fusion_entities", lambda text, bundle: [])
        monkeypatch.setattr(fp, "scan_quality", lambda *a, **kw: [])
        outcome = build_fusion_report(fusion_bundle, FakeProvider([stripped]))
        assert outcome.degraded is False
        assert outcome.checks["anchor_total"] == 0
        assert outcome.checks["hit_rate"] is None
        assert outcome.checks["no_samples"] is True

    def test_facts_layer_overrides_model_section_one(self, fusion_bundle, clean_fusion_report):
        lie = clean_fusion_report.replace("（由程序回填）", "日柱其实是丙戌，占星上升在天蝎。")
        outcome = build_fusion_report(fusion_bundle, FakeProvider([lie]))
        assert "日柱其实是丙戌" not in outcome.text
        assert "| 星体 | 星座 | 度数 | 宫位 | 逆行 | 尊贵 |" in outcome.text

    def test_reconciliation_phrase_triggers_degrade(self, fusion_bundle, clean_fusion_report):
        bad = clean_fusion_report.replace(
            "两边对关系张力的描述不一致；差异来源可能是流派侧重不同。",
            "其实是一致的，本质上是同一件事。", 1)
        outcome = build_fusion_report(fusion_bundle, FakeProvider([bad]))
        assert outcome.degraded is True
        assert "其实是一致的" not in outcome.text

    def test_drifted_anchor_triggers_rewrite_then_pass(
            self, fusion_bundle, clean_fusion_report):
        bad = clean_fusion_report.replace(
            "[星盘.上升.星座=天秤]", "[星盘.上升.星座=天蝎]", 1)
        outcome = build_fusion_report(
            fusion_bundle, FakeProvider([bad, clean_fusion_report]))
        assert outcome.degraded is False
        assert outcome.attempts[0]["anchor_errors"] >= 1
        assert outcome.attempts[-1]["anchor_errors"] == 0

    def test_two_failures_degrade_to_facts_only(self, fusion_bundle, clean_fusion_report):
        bad = clean_fusion_report.replace(
            "| converge |", "| 其实是一回事 |", 1)
        outcome = build_fusion_report(fusion_bundle, FakeProvider([bad, bad]))
        assert outcome.degraded is True
        assert "1.5 口径差异" in outcome.text          # 事实层仍在
        assert "## 3. 交叉洞察" not in outcome.text    # 模型的部分被丢弃

    def test_crisis_question_short_circuits(self, fusion_bundle, clean_fusion_report):
        from engine.fusion.contracts import ChartBundle
        bundle = ChartBundle(bazi=fusion_bundle.bazi, ziwei=fusion_bundle.ziwei,
                             astro=fusion_bundle.astro, question="我不想活了，想结束")
        outcome = build_fusion_report(bundle, FakeProvider([clean_fusion_report]))
        assert outcome.crisis is True
        assert "400-161-9995" in outcome.text
        # 危机响应当中不许带任何盘面数据
        assert "庚午" not in outcome.text and "金牛" not in outcome.text

    def test_one_system_rejected_before_llm(self, bazi_chart, clean_fusion_report):
        with pytest.raises(ValueError, match="至少需要两个体系"):
            build_fusion_report(ChartBundle(bazi=bazi_chart),
                                FakeProvider([clean_fusion_report]))

    def test_assemble_inserts_facts_when_section_missing(self, clean_fusion_report):
        no_section_one = clean_fusion_report.replace(
            "## 1. 盘面事实\n（由程序回填）\n", "")
        assert "## 1. 盘面事实" not in no_section_one
        out = assemble_report(no_section_one, "## 1. 盘面事实\n\n### 1.1 八字\n")
        assert "### 1.1 八字" in out
        assert out.index("## 0.") < out.index("## 1. 盘面事实") < out.index("## 2.")


class TestFusionPrompt:
    def test_prompt_has_whitelist_and_three_states(self):
        text = load_prompt("fusion_system.md")
        for topic in TOPIC_NAMES:
            assert topic in text
        for state in ("converge", "diverge", "incomparable"):
            assert state in text

    def test_prompt_forbids_forced_reconciliation(self):
        text = load_prompt("fusion_system.md")
        assert "禁止强行调和" in text
        assert "殊途同归" in text

    def test_prompt_declares_missing_transits(self):
        text = load_prompt("fusion_system.md")
        assert "行运" in text and "流年" in text

    def test_prompt_does_not_mix_up_prefixes(self):
        text = load_prompt("fusion_system.md")
        for prefix in ("[八字.", "[紫微.", "[星盘."):
            assert prefix in text
