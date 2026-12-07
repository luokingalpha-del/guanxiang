"""事实一致性校验器测试：锚点解析 + 实体越界 + 命中率。"""

from __future__ import annotations

import pytest

from engine.reading.verify import (
    FactResult,
    check_anchors,
    check_entities,
    fact_check,
    ratio_or_none,
    resolve_path,
)


class TestAnchorResolution:
    def test_clean_report_anchors_all_resolve(self, clean_report, bazi_chart):
        assert check_anchors(clean_report, bazi_chart) == []

    def test_wrong_value_is_caught(self, bazi_chart):
        errors = check_anchors("强弱为身强[八字.日主.强弱=身强]", bazi_chart)
        assert len(errors) == 1
        assert errors[0]["reason"] == "value_mismatch"
        assert "身弱" in errors[0]["detail"]

    def test_unknown_alias_is_caught(self, bazi_chart):
        errors = check_anchors("[八字.日主.寿元=八十]", bazi_chart)
        assert len(errors) == 1
        assert errors[0]["reason"] == "path_not_found"

    def test_fabricated_pillar_is_caught(self, bazi_chart):
        errors = check_anchors("[八字.年柱.干支=甲子]", bazi_chart)
        assert len(errors) == 1
        assert errors[0]["reason"] == "value_mismatch"

    def test_list_valued_alias_accepts_members(self, bazi_chart):
        assert check_anchors("[八字.喜用.喜=水,木]", bazi_chart) == []
        errors = check_anchors("[八字.喜用.喜=火]", bazi_chart)
        assert errors and errors[0]["reason"] == "value_mismatch"

    def test_numeric_alias(self, bazi_chart):
        assert check_anchors("[八字.日主.评分=-4.1]", bazi_chart) == []
        assert check_anchors("[八字.日主.评分=-9.9]", bazi_chart) != []

    def test_anchor_without_value_only_checks_existence(self, bazi_chart):
        assert check_anchors("[八字.格局.选定]", bazi_chart) == []
        assert check_anchors("[八字.格局.不存在]", bazi_chart) != []

    def test_kb_anchor_must_point_to_a_matched_rule(self, bazi_chart):
        """知识库引用现在有闸门了。

        以前 `[KB.xxx]` 一律放行（注释写着"由 KBClient 校验"，而 KBClient 并不校验锚点），
        结果等于：模型可以随便编一个书名当依据，锚点总数还会把它从命中率里扣掉——
        编造引用不但不被罚，反而把分母也变小了。
        """
        matched = [item["id"] for item in bazi_chart.get("knowledge") or []]
        assert matched, "这张盘应当至少命中一条知识库条目"
        assert check_anchors(f"[KB.{matched[0]}]", bazi_chart) == []
        errors = check_anchors("[KB.滴天髓#卷一]", bazi_chart)
        assert errors and errors[0]["reason"] == "kb_not_matched"

    def test_generic_json_path_fallback(self, bazi_chart):
        assert check_anchors("[八字.pillars.day.ganzhi=乙酉]", bazi_chart) == []


class TestEntityScope:
    def test_unknown_ganzhi_is_caught(self, bazi_chart):
        unknown = check_entities("你今年遇到甲子日", bazi_chart, "bazi")
        assert [u["value"] for u in unknown] == ["甲子"]

    def test_dayun_ganzhi_is_allowed(self, bazi_chart):
        assert check_entities("甲申大运还在后面", bazi_chart, "bazi") == []

    def test_liunian_ganzhi_is_allowed(self, bazi_chart):
        assert check_entities("丙午年", bazi_chart, "bazi") == []

    def test_unknown_nayin_is_caught(self, bazi_chart):
        unknown = check_entities("纳音是海中金", bazi_chart, "bazi")
        assert [u["type"] for u in unknown] == ["nayin"]

    def test_pillar_nayin_is_allowed(self, bazi_chart):
        assert check_entities("年柱纳音路旁土", bazi_chart, "bazi") == []

    def test_tarot_unseen_card_is_caught(self, tarot_chart):
        drawn = {c["card"] for c in tarot_chart["draw"]["cards"]}
        from engine.tarot.vendor import tarot_draw as draw
        unseen = next(c for c in draw.CARDS if c not in drawn)
        unknown = check_entities(f"你还抽到了{unseen}", tarot_chart, "tarot")
        assert [u["value"] for u in unknown] == [unseen]

    def test_tarot_drawn_card_is_allowed(self, tarot_chart):
        card = tarot_chart["draw"]["cards"][0]["card"]
        assert check_entities(f"第一张是{card}", tarot_chart, "tarot") == []


class TestTarotAnchors:
    def test_position_anchor(self, tarot_chart):
        pos = tarot_chart["draw"]["cards"][0]["position"]
        card = tarot_chart["draw"]["cards"][0]["card"]
        assert check_anchors(f"[塔罗.位置.{pos}.牌={card}]", tarot_chart) == []

    def test_seed_anchor(self, tarot_chart):
        seed = tarot_chart["draw"]["seed"]
        assert check_anchors(f"[塔罗.SEED={seed}]", tarot_chart) == []

    def test_major_ratio_anchor(self, tarot_chart):
        ratio = tarot_chart["analysis"]["major_ratio"]
        assert check_anchors(f"[塔罗.大阿卡纳.比例={ratio}]", tarot_chart) == []


class TestFactResult:
    def test_clean_report_passes(self, clean_report, bazi_chart):
        result = fact_check(clean_report, bazi_chart, "bazi")
        assert result.ok is True
        assert result.hit_rate == 1.0
        assert result.anchor_total > 5
        assert result.requires_rewrite is False

    def test_hit_rate_drops_on_mismatch(self, bazi_chart):
        text = "身弱[八字.日主.强弱=身弱] 但格局是正官格[八字.格局.选定=正官格]"
        result = fact_check(text, bazi_chart, "bazi")
        assert result.anchor_total == 2
        assert result.anchor_ok == 1
        assert result.hit_rate == pytest.approx(0.5)
        assert result.requires_rewrite is True

    def test_no_anchor_means_no_anchor_error(self, bazi_chart):
        """没写锚点不算事实漂移（由抽检与 Prompt 约束治理），但实体越界仍要拦。"""
        assert fact_check("今年还不错。", bazi_chart, "bazi").ok is True
        assert fact_check("今年遇到甲子。", bazi_chart, "bazi").ok is False

    def test_zero_anchors_reports_no_rate_not_100_percent(self, bazi_chart):
        """0 分母**不许**报 100%：没有样本 ≠ 样本全对（P5-42）。

        这不是削弱断言而是口径修正：上面那条钉的是 `ok`（语义不变，仍为 True），
        这条钉的是**数字**——`hit_rate is None` + `no_samples is True`。
        旧口径下"整份报告一条锚点都没有"与"锚点全中"算出同一个 1.0，
        于是 `hit_rate < 1.0` 这个漂移判据对前者永远不触发，"事实层干净"这句话
        其实没有任何样本支撑（`_tools/live_out/r5-bazi.md`、
        `_tools/_scratch/baseline/c10_1982_chongqing.md` 都是这种 0 锚点真实样本）。
        """
        result = fact_check("今年还不错。", bazi_chart, "bazi")
        assert result.ok is True
        assert result.anchor_total == 0
        assert result.hit_rate is None
        assert result.no_samples is True
        # 无样本不是漂移：不许因为"没数"触发重写（ok 语义与重写判据都没变）
        assert result.requires_rewrite is False
        data = result.to_dict()
        assert data["hit_rate"] is None and data["no_samples"] is True
        # 第二本账（知识库引用）同一口径：一条没引也不报 100%
        assert data["kb_hit_rate"] is None

    def test_rate_helper_is_the_single_gate_for_zero_denominator(self):
        """口径只允许有一处：`ratio_or_none(ok, total)`，0 分母 → None。"""
        assert ratio_or_none(0, 0) is None
        assert ratio_or_none(3, 3) == 1.0
        assert ratio_or_none(1, 2) == pytest.approx(0.5)
        assert ratio_or_none(0, 2) == 0.0

    def test_resolve_path_edge_cases(self):
        assert resolve_path({"a": {"b": 1}}, ["a", "b"]) == 1
        assert resolve_path({"a": [10, 20]}, ["a", "1"]) == 20
        assert resolve_path({}, ["a"]) is not None  # MISSING sentinel
        assert isinstance(fact_check("", {}, "bazi"), FactResult)


class TestAnchorsFromLiveRun:
    """真实模型跑测暴露的锚点缺陷，逐条锁死。"""

    def test_per_element_wuxing_weight_alias(self, bazi_chart):
        assert check_anchors("木 1.25[八字.五行.权重.木=1.25]", bazi_chart) == []

    def test_unknown_element_is_path_error_not_value_error(self, bazi_chart):
        errors = check_anchors("空[八字.五行.权重.雷=1]", bazi_chart)
        assert errors[0]["reason"] == "path_not_found"

    def test_percent_recalculation_is_rejected(self, bazi_chart):
        """模型把 1.25 换算成 11.5%（自行心算）必须被判漂移。"""
        errors = check_anchors("木占 11.5%[八字.五行.权重.木=11.5]", bazi_chart)
        assert errors and errors[0]["reason"] == "value_mismatch"

    def test_path_error_carries_suggestion(self, bazi_chart):
        errors = check_anchors("顺行[八字.大运=顺行]", bazi_chart)
        assert errors[0]["reason"] == "path_not_found"
        assert "大运.方向" in errors[0]["suggest"]

    def test_bracket_list_value_normalized(self, bazi_chart):
        assert check_anchors("喜水木[八字.喜用.喜=['水', '木']]", bazi_chart) == []

    def test_empty_palace_written_as_konggong(self, ziwei_chart):
        """空宫写「空宫」是行话，不能因为盘面是 [] 就判错。"""
        empty = next(p["name"] for p in ziwei_chart["palaces"] if not p["major_stars"])
        assert check_anchors(f"空宫[紫微.宫.{empty}.主星=空宫]", ziwei_chart) == []

    def test_structured_field_as_anchor_value_rejected(self, bazi_chart):
        errors = check_anchors("权重[八字.五行.权重={'木': 1.25}]", bazi_chart)
        assert errors[0]["reason"] == "value_shape_unsupported"

    def test_long_prose_anchor_value_rejected(self, bazi_chart):
        long_prose = ("特殊格局未判定；流派分歧时必须并列展示三家口径并注明依据来源以及取舍理由，"
                      "并说明每种口径对本盘的适用条件")
        errors = check_anchors(f"格局[八字.格局.选定={long_prose}]", bazi_chart)
        assert errors[0]["reason"] == "value_too_long"

    def test_outer_planet_landing_is_not_dignity(self, astro_chart):
        """「海王星落在第 4 宫」不是尊贵判定，早期正则把「落」当成了落陷。"""
        text = "土星、天王星、海王星均落在第 4 宫。"
        assert not [e for e in check_entities(text, astro_chart, "astro")
                    if e.get("type") == "outer_dignity"]

    def test_nayin_alias_per_pillar(self, bazi_chart):
        nayin = bazi_chart["pillars"]["year"]["nayin"]
        assert check_anchors(f"年柱纳音{nayin}[八字.年柱.纳音={nayin}]", bazi_chart) == []

    def test_disputed_flag_alias_both_spellings(self, bazi_chart):
        assert check_anchors("存在分歧[八字.格局.disputed=true]", bazi_chart) == []
        assert check_anchors("存在分歧[八字.喜用.分歧=true]", bazi_chart) == []

    def test_dayun_list_index_alias(self, bazi_chart):
        """`大运.list.<n>` 的 n 是人话的第几步（1 起算），不是 JSON 数组下标。

        这条测试以前写的是 `list[3]` 配 `list.3`——**它把 bug 记成了规格**：
        模型写「第 4 步乙酉[八字.大运.list.3.干支=乙酉]」会被判成"实际为甲申"，
        于是三份八字报告在真实跑测里降级（docs/27）。
        """
        fourth = bazi_chart["dayun"]["list"][3]["ganzhi"]
        assert check_anchors(f"第 4 步{fourth}[八字.大运.list.4.干支={fourth}]",
                             bazi_chart) == []
        assert check_anchors(f"第 1 步{bazi_chart['dayun']['list'][0]['ganzhi']}"
                             f"[八字.大运.list.1.干支={bazi_chart['dayun']['list'][0]['ganzhi']}]",
                             bazi_chart) == []

    def test_liunian_ganzhi_is_legal_for_ziwei(self, ziwei_chart):
        """流年干支是紫微模块自己算的字段，正文引用它不该被判成编造。"""
        from engine.ziwei.liunian import build_ziwei_liunian

        chart = {**ziwei_chart, "liunian": build_ziwei_liunian(ziwei_chart)}
        gz = chart["liunian"]["target"]["year_ganzhi"]
        assert check_entities(f"流年{gz}。", chart, "ziwei") == []

    def test_string_star_list_does_not_crash_anchor_resolution(self):
        """流年盘里星曜是字符串（本命盘是 dict）：旧代码 `s.get("name")` 直接崩，
        用户点追问会拿到 500（真样本 `s_c29676488057` 实测）。"""
        chart = {"palaces": [{"name": "夫妻", "branch": "辰",
                              "major_stars": ["天机", "天梁"], "minor_stars": []}],
                 "core": {}}
        assert check_anchors("[紫微.宫.夫妻.主星=天机]", chart) == []

    def test_aspect_anchor_aliases(self, astro_chart):
        """相位必须有锚点可用——否则模型只能拿星座给相位盖章。"""
        asp = astro_chart["aspects"][0]
        a, b = asp["a"], asp["b"]
        assert check_anchors(f"{a}{asp['type']}{b}[占星.相位.{a}.{b}.类型={asp['type']}]",
                             astro_chart) == []
        assert check_anchors(f"容许度{asp['orb']}[占星.相位.{a}.{b}.容许度={asp['orb']}]",
                             astro_chart) == []

    def test_unknown_aspect_pair_is_path_error(self, astro_chart):
        errors = check_anchors("空[占星.相位.太阳.太阳.类型=三分]", astro_chart)
        assert errors[0]["reason"] == "path_not_found"
