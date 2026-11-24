"""西方本命盘接入解读层：Prompt 契约、锚点、越界、流水线、降级。"""

from __future__ import annotations

import pytest

from engine.chat.session import ChatSession
from engine.reading.pipeline import build_reading, render_chart_only
from engine.reading.prompt_builder import build_messages, load_prompt, prompt_view
from engine.reading.verify import check_anchors, check_entities, fact_check
from fakes import FakeProvider


class TestAstroPrompt:
    @pytest.fixture()
    def text(self):
        return load_prompt("astro_system.md")

    def test_forbids_unsupported_objects(self, text):
        for word in ("凯龙", "小行星", "福点", "宿命点"):
            assert word in text

    def test_forbids_minor_aspects(self, text):
        for word in ("半六合", "半四分", "补十二分"):
            assert word in text

    def test_forbids_progressions(self, text):
        for word in ("次限", "太阳弧", "行运"):
            assert word in text

    def test_forbids_outer_planet_dignity(self, text):
        assert "三王星" in text

    def test_declares_time_basis(self, text):
        assert "真太阳时" in text and "UTC" in text

    def test_has_anchor_whitelist(self, text):
        for alias in ("占星.行星.", "占星.上升.星座", "占星.宫.", "占星.平衡.元素.火"):
            assert alias in text

    def test_requires_three_luminaries_method(self, text):
        assert "上升" in text and "太阳" in text and "月亮" in text
        assert "三主" in text

    def test_has_output_template(self, text):
        for section in ("## 1. 三主", "## 3. 主要相位", "## 5. 尊贵与逆行",
                        "## 7. 待补充信息与不可用结论"):
            assert section in text


class TestAstroMessageAssembly:
    def test_view_shape(self, astro_chart):
        view = prompt_view("astro", astro_chart)
        assert "self_check" not in view
        assert len(view["planets"]) == 10
        assert len(view["houses"]) == 12
        assert view["angles"]["上升"]["sign"] == "天秤"

    def test_messages_embed_astro_json(self, astro_chart):
        msgs = build_messages("astro", astro_chart)
        assert [m.role for m in msgs] == ["system", "user"]
        assert "Placidus" in msgs[1].content
        assert "西方占星" in msgs[0].content


class TestAstroAnchors:
    def test_clean_report_anchors_resolve(self, clean_astro_report, astro_chart):
        assert check_anchors(clean_astro_report, astro_chart) == []

    def test_wrong_ascendant_sign_caught(self, astro_chart):
        errors = check_anchors("[占星.上升.星座=天蝎]", astro_chart)
        assert errors and errors[0]["reason"] == "value_mismatch"

    def test_planet_degree_anchor_matches_computed_value(self, astro_chart):
        sun = next(p for p in astro_chart["planets"] if p["name"] == "太阳")
        ok = f"[占星.行星.太阳.度数={sun['deg_in_sign']}]"
        assert check_anchors(ok, astro_chart) == []
        assert check_anchors("[占星.行星.太阳.度数=0]", astro_chart) != []

    def test_house_anchor(self, astro_chart):
        assert check_anchors("[占星.宫.4.宫头星座=摩羯]", astro_chart) == []
        assert check_anchors("[占星.宫.4.宫头星座=白羊]", astro_chart) != []

    def test_house_ruler_anchor(self, astro_chart):
        assert check_anchors("[占星.宫.1.宫主星=金星]", astro_chart) == []

    def test_balance_anchor(self, astro_chart):
        assert check_anchors("[占星.平衡.元素.土=5]", astro_chart) == []
        assert check_anchors("[占星.平衡.元素.土=1]", astro_chart) != []

    def test_unknown_planet_name(self, astro_chart):
        assert check_anchors("[占星.行星.凯龙星.星座=白羊]", astro_chart) != []

    def test_house_index_out_of_range(self, astro_chart):
        assert check_anchors("[占星.宫.13.宫头星座=白羊]", astro_chart) != []

    def test_fact_check_total(self, clean_astro_report, astro_chart):
        result = fact_check(clean_astro_report, astro_chart, "astro")
        assert result.ok is True
        assert result.hit_rate == 1.0
        assert result.anchor_total >= 12


class TestAstroEntities:
    def test_chiron_is_unsupported(self, astro_chart):
        unknown = check_entities("凯龙星落在第 4 宫", astro_chart, "astro")
        assert any(u["type"] == "unsupported_object" for u in unknown)

    def test_minor_aspect_is_unsupported(self, astro_chart):
        unknown = check_entities("太阳与月亮成半四分相", astro_chart, "astro")
        assert any(u["type"] == "minor_aspect" for u in unknown)

    def test_outer_planet_dignity_is_fabrication(self, astro_chart):
        unknown = check_entities("天王星在摩羯为庙", astro_chart, "astro")
        assert any(u["type"] == "outer_dignity" for u in unknown)

    def test_traditional_planet_dignity_allowed(self, astro_chart):
        assert check_entities("土星在摩羯为庙", astro_chart, "astro") == []

    def test_house_number_out_of_range(self, astro_chart):
        unknown = check_entities("行星落在第 15 宫", astro_chart, "astro")
        assert any(u["type"] == "house_number" for u in unknown)

    def test_normal_house_numbers_allowed(self, astro_chart):
        assert check_entities("太阳在第 9 宫，月亮在第 6 宫", astro_chart, "astro") == []

    def test_clean_report_has_no_unknown_entities(self, clean_astro_report, astro_chart):
        assert check_entities(clean_astro_report, astro_chart, "astro") == []


class TestAstroPipeline:
    def test_clean_report_passes(self, astro_chart, clean_astro_report):
        outcome = build_reading("astro", astro_chart, FakeProvider([clean_astro_report]))
        assert outcome.degraded is False
        assert outcome.crisis is False
        assert outcome.text == clean_astro_report

    def test_chiron_sentence_is_dropped_not_the_whole_report(self, astro_chart, clean_astro_report):
        """一句凯龙星 → 删这一句，报告留着；不许因为一句话作废整篇。"""
        bad = clean_astro_report + "\n凯龙星落在第 4 宫，说明童年有创伤。"
        outcome = build_reading("astro", astro_chart, FakeProvider([bad]))
        assert outcome.degraded is False
        assert "凯龙" not in outcome.text, "越界句必须删掉"
        assert clean_astro_report.strip() in outcome.text, "干净的部分必须留下"
        assert "已被删除" in outcome.text
        assert outcome.facts["dropped_sentences"] == 1

    def test_minor_aspect_sentence_is_dropped(self, astro_chart, clean_astro_report):
        bad = clean_astro_report + "\n太阳与海王星成半四分相。"
        outcome = build_reading("astro", astro_chart, FakeProvider([bad]))
        assert outcome.degraded is False
        assert "半四分" not in outcome.text
        assert "已被删除" in outcome.text

    def test_drifted_ascendant_rewritten(self, astro_chart, clean_astro_report):
        bad = clean_astro_report.replace("[占星.上升.星座=天秤]", "[占星.上升.星座=天蝎]")
        outcome = build_reading("astro", astro_chart,
                                FakeProvider([bad, clean_astro_report]))
        assert outcome.degraded is False
        assert outcome.rewrites == 1
        assert outcome.text == clean_astro_report

    def test_crisis_protocol_applies(self, astro_chart, clean_astro_report):
        bad = clean_astro_report + "\n其实你这样活着也没什么意义。"
        outcome = build_reading("astro", astro_chart, FakeProvider([bad]))
        assert outcome.crisis is True
        assert "400-161-9995" in outcome.text


class TestAstroRender:
    def test_render_contains_planets_and_angles(self, astro_chart):
        text = render_chart_only("astro", astro_chart)
        assert "上升" in text and "天顶" in text
        for planet in ("太阳", "月亮", "土星", "冥王星"):
            assert planet in text
        assert "Placidus" in text

    def test_render_declares_out_of_scope(self, astro_chart):
        text = render_chart_only("astro", astro_chart)
        assert "本盘未复现" in text
        assert "次要相位" in text

    def test_shipped_text_never_contains_unsupported_objects(self, astro_chart, clean_astro_report):
        """不变量：交付的文本里不出现本盘没有的对象（无论走哪条路径）。"""
        bad = clean_astro_report + "\n凯龙星与福点需要一并考虑。"
        outcome = build_reading("astro", astro_chart, FakeProvider([bad]))
        assert "凯龙" not in outcome.text
        assert "福点" not in outcome.text


class TestAstroChat:
    def test_chat_rejects_chiron(self, astro_chart):
        clean = "上升在天秤[占星.上升.星座=天秤]。"
        session = ChatSession("astro", astro_chart, FakeProvider(["凯龙星在第 4 宫。", clean]))
        events = list(session.ask("上升是什么"))
        assert events[-1].corrected is True
        assert "凯龙" not in events[-1].text
        assert events[-1].text == clean
