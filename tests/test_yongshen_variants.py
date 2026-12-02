# -*- coding: utf-8 -*-
"""P5-34b 取用三法并列：调候、通关、扶抑各自什么时候成立、什么时候闭嘴。

## 为什么要有这一层

`yongshen` 原本只有扶抑一种取法，`note` 自己写着「调候、通关、病药等取用法未纳入」。
懂行的用户问一句「为什么不是调候」就问空——这不是措辞问题，是取用层缺一层。

## 测试要钉的口径（专业边界，不是实现细节）

1. **调候只在寒/燥成立时报**：冬月火不敌水 → 取火；夏月水不敌火 → 取水；
   春秋两季**不许**硬给一个答案（春花秋月不是调候的场合）。
2. **通关只覆盖一格**：身弱且官杀为全局最重才取印。身强不报、官杀不是最重不报。
3. **三法分歧必须显式**：`agrees` 为 False 时 `divergence` 要把每种取法的理由写出来，
   不许悄悄只留一个。
   **`agrees` 的判据在 P5-43 变过**：现在是"各法**主用神**（`favorable[0]`）是否重合"
   （`strength.primary_of`），此前是"候选集合是否相等"——后者永远为假，等于什么都没说。
   新判据的正面/反面样本与分档文案见 `tests/test_p543_yongshen_primary_agreement.py`；
   本文件仍用合成字典测"每一法什么时候出、什么时候闭嘴"，不受判据变更影响。
4. **顶层不裁决**：`favorable` 仍然是扶抑的结果（既有报告/锚点/测试都依赖它），
   调候与通关只出现在 `candidates` 里——界面不能替用户选流派。
"""
from __future__ import annotations

from engine.bazi.strength import (season_of, tiaohou_candidate, tongguan_candidate,
                                  yongshen, yongshen_variants)

WEAK = {"verdict": "身弱"}
STRONG = {"verdict": "身强"}


def _balance(**weighted) -> dict:
    base = {"木": 1.0, "火": 1.0, "土": 1.0, "金": 1.0, "水": 1.0}
    base.update(weighted)
    return {"weighted": base}


class TestSeason:
    def test_four_seasons(self):
        assert [season_of(b) for b in ("寅", "巳", "申", "亥")] == ["春", "夏", "秋", "冬"]

    def test_unknown_branch_is_empty(self):
        assert season_of("") == "" and season_of("X") == ""


class TestTiaohou:
    def test_winter_asks_for_fire(self):
        card = tiaohou_candidate(_balance(火=0.5, 水=3.0), "子")
        assert card and card["favorable"] == ["火"]
        assert "寒" in card["basis"]

    def test_summer_asks_for_water(self):
        card = tiaohou_candidate(_balance(火=3.0, 水=0.5), "午")
        assert card and card["favorable"] == ["水"]
        assert "燥" in card["basis"]

    def test_winter_with_plenty_of_fire_still_asks_for_fire(self):
        """口径改过一次：调候按月令气候取用，不按五行计数取用。

        第一版按"火不敌水才取火"判，实测漏判了一盘冬生而局中火多的盘——
        "冬生"这个事实被力量对比否掉了。现在冬月一律论暖，局中火多只写进 basis
        （说明寒得不重），不构成"不作调候论"的依据。
        """
        card = tiaohou_candidate(_balance(火=4.0, 水=1.0), "子")
        assert card and card["favorable"] == ["火"]
        assert "4" in card["basis"], "局中实际火数要写出来，让读者知道寒到什么程度"

    def test_spring_and_autumn_never_report(self):
        """春秋不是调候的场合：没有寒暖极端就不该凭空给一个用神。"""
        assert tiaohou_candidate(_balance(火=0.2, 水=5.0), "卯") is None
        assert tiaohou_candidate(_balance(火=5.0, 水=0.2), "酉") is None

    def test_scope_is_declared(self):
        card = tiaohou_candidate(_balance(火=0.5, 水=3.0), "子")
        assert "不到" in card["scope"] and "专表" in card["scope"], card["scope"]


class TestTongguan:
    def test_weak_day_master_with_heaviest_officer_uses_seal(self):
        # 日主水（水克火→ke_me=土?? 这里用木日主：ke_me=金）
        card = tongguan_candidate(WEAK, _balance(木=1.0, 金=4.0), "木")
        assert card and card["favorable"] == ["水"], card  # 金克木，取水化金生木

    def test_strong_day_master_is_not_this_case(self):
        assert tongguan_candidate(STRONG, _balance(木=1.0, 金=4.0), "木") is None

    def test_heaviest_not_officer_is_not_this_case(self):
        assert tongguan_candidate(WEAK, _balance(木=1.0, 火=4.0), "木") is None

    def test_scope_is_declared(self):
        card = tongguan_candidate(WEAK, _balance(木=1.0, 金=4.0), "木")
        assert "一格" in card["scope"], "必须写明只覆盖一格"


class TestVariants:
    def test_base_is_always_first(self):
        variants = yongshen_variants(WEAK, _balance(火=0.5, 水=3.0), "木", "子")
        assert variants["candidates"][0]["method"] == "扶抑"

    def test_agreement_when_all_point_the_same_way(self):
        """身弱取印比，冬月调候取火——两者不一致时必须报出来。"""
        variants = yongshen_variants(WEAK, _balance(火=0.5, 水=3.0), "木", "子")
        assert variants["agrees"] is False
        assert "调候" in variants["divergence"] and "扶抑" in variants["divergence"]

    def test_silent_when_no_extra_variant_fires(self):
        variants = yongshen_variants(WEAK, _balance(), "木", "卯")
        assert [c["method"] for c in variants["candidates"]] == ["扶抑"]
        assert variants["agrees"] is True and variants["divergence"] == ""

    def test_top_level_still_reports_fuyi(self):
        """顶层 `favorable` 不许被调候顶掉：既有报告、锚点、测试都依赖扶抑的结论。"""
        result = yongshen(WEAK, "木", balance=_balance(火=0.5, 水=3.0), month_zhi="子")
        fuyi = yongshen_variants(WEAK, _balance(火=0.5, 水=3.0), "木", "子")["base"]
        assert result["favorable"] == fuyi["favorable"]
        assert result["method"] == "简易扶抑法"

    def test_candidates_are_serializable(self):
        import json

        result = yongshen(WEAK, "木", balance=_balance(木=1.0, 金=4.0), month_zhi="子")
        json.dumps(result, ensure_ascii=False)   # 不许带不可序列化对象
        assert result["season"] == "冬"
        assert {c["method"] for c in result["candidates"]} >= {"扶抑", "通关"}

    def test_note_declares_what_is_not_covered(self):
        result = yongshen(WEAK, "木", balance=_balance(), month_zhi="卯")
        for word in ("调候", "通关", "病药", "从格"):
            assert word in result["note"], f"note 必须写明 {word} 的覆盖边界"

    def test_old_signature_still_works(self):
        """老调用只传两个参数时行为不变：不给季节就只出扶抑。"""
        result = yongshen(WEAK, "木")
        assert [c["method"] for c in result["candidates"]] == ["扶抑"]
        assert result["season"] == ""
