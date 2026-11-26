"""「锚点值必须在正文里」这条纪律，必须在**提示词里**，不能只在闸门里。

背景（docs/28）：真跑测里 `anchor_not_used` 是首版第一大问题，24 次生成 35 条。
逐条复核后发现三成因：

1. 提示词从来没写过这条规则——它只活在 `scan_barnum` 和"重写指令"里，
   模型第一次写时根本不知道；
2. 讲"空"时没有合法的锚点写法：占星 `尊贵` 在没有庙旺落陷时是**空字符串**，
   模型写 `[占星.行星.太阳.尊贵=无]` 反而被判 `value_mismatch`，
   于是它退而用星座去盖空章；
3. 讲数字时不写数字（"同宫"而不是"第 4 宫"）。

这一组测试钉住 1 与 2（3 靠提示词示例 + 真跑测）。
"""

from __future__ import annotations

import pytest

from engine.reading.barnum import scan_barnum
from engine.reading.prompt_builder import load_system_prompt
from engine.reading.verify import _value_matches, check_anchors


class TestEmptyValueAnchors:
    """空值必须能合法地写"空"，否则模型只能拿别的字段盖章。"""

    def test_empty_string_accepts_absence_tokens(self):
        assert _value_matches("", "无") is True
        assert _value_matches("", "空") is True
        assert _value_matches(None, "无") is True

    def test_empty_string_still_rejects_a_real_dignity(self):
        """空值不等于"什么都对"：写 `=庙` 仍然必须判错。"""
        assert _value_matches("", "庙") is False
        assert _value_matches("", "旺") is False

    def test_astro_no_dignity_anchor_is_legal(self, astro_chart):
        names = [p["name"] for p in astro_chart["planets"] if not p.get("dignity")]
        assert names, "测试盘里应当有没判尊贵的行星"
        text = f"- {names[0]}无庙旺落陷标记[占星.行星.{names[0]}.尊贵=无]。"
        assert check_anchors(text, astro_chart) == []
        # 同一句也要过"锚点被用到"这条质量判据（正文里有"无"）
        assert [f.kind for f in scan_barnum(text)] == []

    def test_empty_house_anchor_is_legal(self, astro_chart):
        empty = [h["index"] for h in astro_chart["houses"] if not h.get("planets")]
        assert empty, "测试盘里应当有空宫"
        n = empty[0]
        text = f"- 第 {n} 宫没有行星[占星.宫.{n}.行星=无]，不硬解。"
        assert check_anchors(text, astro_chart) == []
        assert [f.kind for f in scan_barnum(text)] == []

    def test_ziwei_empty_palace_anchor_is_legal(self, ziwei_chart):
        empty = [p["name"] for p in ziwei_chart["palaces"] if not p.get("major_stars")]
        assert empty, "测试盘里应当有空宫"
        text = f"- {empty[0]}宫是空宫[紫微.宫.{empty[0]}.主星=空宫]。"
        assert check_anchors(text, ziwei_chart) == []


class TestAbsentShenshaAnchors:
    """算过但没命中的神煞，也要有合法写法。

    引擎给出的是 `shensha.absent`（清单）。以前 `八字.神煞.<名>` 只认命中的，
    没命中的直接 `path_not_found` —— 而提示词又要求模型声明"本盘没有这几颗星"，
    于是它唯一想写的句子必然被判错（docs/28）。
    """

    def test_three_ways_to_say_absent(self, bazi_chart):
        absent = (bazi_chart.get("shensha") or {}).get("absent") or []
        assert absent, "测试盘里应当有没命中的神煞"
        x = absent[0]
        for anchor in (f"[八字.神煞.{x}=无]", f"[八字.神煞.{x}=absent]",
                       f"[八字.神煞.absent={x}]"):
            assert check_anchors(f"- 盘上没有{x}{anchor}。", bazi_chart) == [], anchor

    def test_absent_list_resolves(self, bazi_chart):
        absent = (bazi_chart.get("shensha") or {}).get("absent") or []
        text = f"- 没命中的神煞：[八字.神煞.absent={','.join(absent[:2])}]。"
        assert check_anchors(text, bazi_chart) == []

    def test_claiming_an_absent_star_for_a_pillar_is_still_wrong(self, bazi_chart):
        absent = (bazi_chart.get("shensha") or {}).get("absent") or []
        x = absent[0]
        errors = check_anchors(f"- {x}在年支午[八字.神煞.{x}=年支午]。", bazi_chart)
        assert [e["reason"] for e in errors] == ["value_mismatch"]


class TestAnchorContractIsInThePrompt:
    """规则写在提示词里，模型才可能在**首版**就做到。"""

    FILE = {"bazi": "bazi_system.md", "ziwei": "ziwei_system.md",
            "astro": "astro_system.md", "fusion": "fusion_system.md"}

    @pytest.mark.parametrize("kind", ["bazi", "ziwei", "astro", "fusion"])
    def test_every_prompt_states_value_must_appear_in_text(self, kind):
        prompt = load_system_prompt(self.FILE[kind])
        assert "值在文中" in prompt, f"{kind} 的提示词没写「锚点值必须出现在正文里」"

    @pytest.mark.parametrize("kind", ["bazi", "ziwei", "astro", "fusion"])
    def test_every_prompt_has_a_good_and_a_bad_example(self, kind):
        prompt = load_system_prompt(self.FILE[kind])
        assert "✅" in prompt and "❌" in prompt, f"{kind} 缺正例/反例"

    def test_astro_prompt_documents_empty_anchors(self):
        prompt = load_system_prompt(self.FILE["astro"])
        assert "行星=无" in prompt, "空宫写法必须给出（`宫.<n>.行星=无`）"
        assert "尊贵=无" in prompt, "无尊贵写法必须给出"

    def test_ziwei_prompt_documents_empty_palace(self):
        prompt = load_system_prompt(self.FILE["ziwei"])
        assert "主星=空宫" in prompt

    def test_rewrite_instruction_mentions_empty_anchors(self):
        from engine.reading.pipeline import _quality_instruction

        class _F:
            kind = "anchor_not_used"
            text = "示例句"
            reason = "理由"

        text = _quality_instruction([_F()])
        assert "空值锚点" in text
        assert "第 4 宫" in text


@pytest.fixture(scope="module")
def astro_chart():
    from engine.astro.engine import build_astro_chart

    return build_astro_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                       "tz_offset_minutes": 480},
    })


@pytest.fixture(scope="module")
def ziwei_chart():
    from engine.ziwei.engine import build_ziwei_chart

    return build_ziwei_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male", "time_precision": "L0",
        "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                       "tz_offset_minutes": 480},
    })
