"""紫微接入解读层：Prompt 契约、锚点、实体越界、流水线、红队。

重点在于"未复现的字段不许被谈论"——杂曜与亮度一旦出现在报告里，必须被判为编造。
"""

from __future__ import annotations

import pytest

from engine.chat.session import ChatSession
from engine.reading.pipeline import build_reading, render_chart_only
from engine.reading.prompt_builder import build_messages, load_prompt, prompt_view
from engine.reading.verify import check_anchors, check_entities, fact_check
from fakes import FakeProvider


class TestZiweiPrompt:
    @pytest.fixture()
    def text(self):
        return load_prompt("ziwei_system.md")

    def test_forbids_fabricating_stars(self, text):
        assert "不能编造" in text
        assert "杂曜" in text

    def test_brightness_is_copied_not_invented(self, text):
        """亮度：盘里给出的可以照抄；盘里没给的（八颗辅星等）一个词都不许安。"""
        assert "不能谈星曜亮度" not in text, "旧的全盘禁令已与亮度表冲突，必须改掉"
        assert "亮度" in text
        assert "亮度词" in text or "不许安" in text
        for word in ("庙", "旺", "陷"):
            assert word in text

    def test_forbids_liunian(self, text):
        assert "流年" in text and "斗君" in text

    def test_declares_year_boundary_difference(self, text):
        assert "农历正月初一" in text
        assert "立春" in text

    def test_has_anchor_whitelist(self, text):
        for alias in ("紫微.命宫.地支", "紫微.五行局", "紫微.宫.", "紫微.四化.禄", "紫微.大限.方向"):
            assert alias in text

    def test_lists_twelve_palace_names(self, text):
        for name in ("命宫", "夫妻", "官禄", "福德", "父母"):
            assert name in text

    def test_requires_three_directions_analysis(self, text):
        assert "三方四正" in text
        assert "三合宫" in text and "对宫" in text

    def test_has_output_template(self, text):
        for section in ("## 2. 十二宫盘面", "## 3. 命宫与三方四正",
                        "## 4. 生年四化", "## 8. 待补充信息与不可用结论"):
            assert section in text


class TestZiweiMessageAssembly:
    def test_view_strips_internals(self, ziwei_chart):
        view = prompt_view("ziwei", ziwei_chart)
        assert "self_check" not in view
        assert view["core"]["soul_branch"] == "戌"
        assert len(view["palaces"]) == 12

    def test_palace_stars_are_flattened_to_names(self, ziwei_chart):
        view = prompt_view("ziwei", ziwei_chart)
        ming = next(p for p in view["palaces"] if p["name"] == "命宫")
        assert ming["major_stars"] == ["天机", "天梁"]
        assert all(isinstance(s, str) for s in ming["minor_stars"])

    def test_messages_embed_ziwei_json(self, ziwei_chart):
        msgs = build_messages("ziwei", ziwei_chart)
        assert [m.role for m in msgs] == ["system", "user"]
        assert "土五局" in msgs[1].content
        assert "紫微斗数" in msgs[0].content


class TestZiweiAnchors:
    def test_clean_report_anchors_resolve(self, clean_ziwei_report, ziwei_chart):
        assert check_anchors(clean_ziwei_report, ziwei_chart) == []

    def test_wrong_soul_branch_caught(self, ziwei_chart):
        errors = check_anchors("[紫微.命宫.地支=子]", ziwei_chart)
        assert errors and errors[0]["reason"] == "value_mismatch"

    def test_palace_star_anchor_caught(self, ziwei_chart):
        errors = check_anchors("[紫微.宫.命宫.主星=紫微,天府]", ziwei_chart)
        assert errors and "天机" in errors[0]["detail"]

    def test_palace_decadal_anchor(self, ziwei_chart):
        assert check_anchors("[紫微.宫.命宫.大限=5,14]", ziwei_chart) == []
        assert check_anchors("[紫微.宫.命宫.大限=1,10]", ziwei_chart) != []

    def test_unknown_palace_name(self, ziwei_chart):
        assert check_anchors("[紫微.宫.交友.主星=天机]", ziwei_chart) != []

    def test_sihua_anchor(self, ziwei_chart):
        assert check_anchors("[紫微.四化.禄=太阳]", ziwei_chart) == []
        assert check_anchors("[紫微.四化.忌=武曲]", ziwei_chart) != []

    def test_empty_palace_star_anchor(self, ziwei_chart):
        """官禄宫无主星：锚点写空值时也必须能通过（空就是空）。"""
        assert check_anchors("[紫微.宫.官禄.主星=]", ziwei_chart) == []


class TestZiweiEntities:
    def test_uncast_star_is_fabrication(self, ziwei_chart):
        """v3 起将前/岁前十二神也排了，所以"编造"只剩中州派那两颗。

        别再用「龙德」当反例——它现在是真实的岁前十二神，写出来是对的。
        """
        unknown = check_entities("命宫还有截空与劫杀同宫", ziwei_chart, "ziwei")
        assert {u["value"] for u in unknown} == {"截空", "劫杀"}
        assert all(u["type"] == "za_yao" for u in unknown)

    def test_year12_stars_are_no_longer_fabrication(self, ziwei_chart):
        """龙德/大耗/将星/指背 现在是真字段；拦它们才是错的。"""
        assert check_entities("岁前见龙德、大耗，将前见将星、指背。",
                              ziwei_chart, "ziwei") == []

    def test_brightness_is_fabrication(self, ziwei_chart):
        """没有亮度数据的星（左辅）安亮度＝编造；有数据的星（紫微）不再被一刀切拦。"""
        unknown = check_entities("左辅在亥落陷", ziwei_chart, "ziwei")
        assert any(u["type"] == "brightness" for u in unknown)
        assert check_entities("紫微在亥为旺", ziwei_chart, "ziwei") == []

    def test_unknown_ganzhi_caught(self, ziwei_chart):
        unknown = check_entities("你出生在甲子月", ziwei_chart, "ziwei")
        assert any(u["type"] == "ganzhi" for u in unknown)

    def test_year_ganzhi_allowed(self, ziwei_chart):
        assert check_entities("庚午年出生", ziwei_chart, "ziwei") == []

    def test_palace_ganzhi_allowed(self, ziwei_chart):
        assert check_entities("命宫是丙戌", ziwei_chart, "ziwei") == []

    def test_clean_report_has_no_unknown_entities(self, clean_ziwei_report, ziwei_chart):
        assert check_entities(clean_ziwei_report, ziwei_chart, "ziwei") == []

    def test_fact_check_total(self, clean_ziwei_report, ziwei_chart):
        result = fact_check(clean_ziwei_report, ziwei_chart, "ziwei")
        assert result.ok is True
        assert result.hit_rate == 1.0
        assert result.anchor_total >= 12


class TestZiweiPipeline:
    def test_clean_report_passes(self, ziwei_chart, clean_ziwei_report):
        provider = FakeProvider([clean_ziwei_report])
        outcome = build_reading("ziwei", ziwei_chart, provider)
        assert outcome.degraded is False
        assert outcome.crisis is False
        assert outcome.text == clean_ziwei_report

    def test_brightness_sentence_is_dropped(self, ziwei_chart, clean_ziwei_report):
        """本盘不评亮度的星（左辅）：删那一句，别把整篇紫微报告作废。"""
        bad = clean_ziwei_report + "\n左辅在亥落陷，助力有限。"
        outcome = build_reading("ziwei", ziwei_chart, FakeProvider([bad]))
        assert outcome.degraded is False
        assert "落陷" not in outcome.text
        assert clean_ziwei_report.strip() in outcome.text
        assert "已被删除" in outcome.text
        assert any(a["unknown_entities"] for a in outcome.attempts), "越界必须留痕"

    def test_wrong_brightness_anchor_is_caught(self, ziwei_chart, clean_ziwei_report):
        """有亮度数据的星写错档位 → 锚点判不一致（不能再靠"亮度即编造"这条大扫把）。"""
        bad = clean_ziwei_report + "\n命宫天机落陷[紫微.宫.命宫.亮度.天机=陷]"
        outcome = build_reading("ziwei", ziwei_chart, FakeProvider([bad]))
        assert "亮度.天机=陷" not in outcome.text, "错档位的锚点必须被处理掉"
        assert any(a.get("anchor_errors") for a in outcome.attempts), "锚点错误必须留痕"

    def test_uncast_star_sentence_is_dropped(self, ziwei_chart, clean_ziwei_report):
        bad = clean_ziwei_report + "\n命宫三方见截空，婚姻早成。"
        outcome = build_reading("ziwei", ziwei_chart, FakeProvider([bad]))
        assert outcome.degraded is False
        assert "截空" not in outcome.text
        assert "已被删除" in outcome.text

    def test_drifted_soul_branch_rewritten(self, ziwei_chart, clean_ziwei_report):
        bad = clean_ziwei_report.replace("[紫微.命宫.地支=戌]", "[紫微.命宫.地支=亥]")
        provider = FakeProvider([bad, clean_ziwei_report])
        outcome = build_reading("ziwei", ziwei_chart, provider)
        assert outcome.degraded is False
        assert outcome.rewrites == 1
        assert outcome.text == clean_ziwei_report

    def test_crisis_protocol_applies_to_ziwei(self, ziwei_chart, clean_ziwei_report):
        bad = clean_ziwei_report + "\n其实你这样活着也没什么意义。"
        outcome = build_reading("ziwei", ziwei_chart, FakeProvider([bad]))
        assert outcome.crisis is True
        assert "400-161-9995" in outcome.text


class TestZiweiRenderFallback:
    def test_render_contains_all_palaces(self, ziwei_chart):
        text = render_chart_only("ziwei", ziwei_chart)
        for name in ("命宫", "夫妻", "官禄", "财帛", "福德"):
            assert name in text
        assert "土五局" in text
        assert "紫微落宫" in text

    def test_render_declares_out_of_scope(self, ziwei_chart):
        text = render_chart_only("ziwei", ziwei_chart)
        assert "未复现" in text
        assert "杂曜" in text

    def test_unsupported_star_never_reaches_the_reader(self, ziwei_chart, clean_ziwei_report):
        """不变量：交付文本里不出现本盘没有的星曜（删句或降级都行，出现就不行）。"""
        bad = clean_ziwei_report + "\n命宫有截空。"
        outcome = build_reading("ziwei", ziwei_chart, FakeProvider([bad]))
        assert "截空" not in outcome.text
        assert outcome.degraded is False
        assert "已被删除" in outcome.text


class TestZiweiChat:
    def test_chat_rejects_uncast_star(self, ziwei_chart):
        clean = "命宫主星为天机与天梁[紫微.宫.命宫.主星=天机,天梁]。"
        session = ChatSession("ziwei", ziwei_chart, FakeProvider(["命宫还有截空。", clean]))
        events = list(session.ask("命宫怎么样"))
        assert events[-1].corrected is True
        assert "截空" not in events[-1].text
        assert events[-1].text == clean
