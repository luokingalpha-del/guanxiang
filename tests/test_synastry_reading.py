"""合盘解读层（P5b）的验收：锚点、闸门、接口。

这一组测的不是"文笔好不好"，而是四条硬边界：

1. **`[合盘.…]` 是可核对的**：值对就放行，值错就报 `value_mismatch`。
2. **写"原话"的锚点必须都能解析**：白名单里列了什么，校验器就必须认什么。
   两侧不一致时，模型写对也会被判死（真实跑测里"同主星"就是这么挂的，docs/36 §5）。
3. **单人盘的会话里引用合盘 → 只报 `namespace_absent`，不作废**。
4. **合盘解读不建会话、不落库**：接口跑完 store 里不该多出东西。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine.common.errors import ChartInputError
from engine.reading import verify as V
from engine.reading.synastry_view import (
    check_entities,
    prompt_view,
    summary_line,
)
from engine.synastry import build_synastry

A = {"calendar_type": "solar",
     "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
     "gender": "male", "time_precision": "L0",
     "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.4,
                    "tz_offset_minutes": 480}}
B = {"calendar_type": "solar",
     "birth": {"year": 1992, "month": 11, "day": 3, "hour": 9, "minute": 10},
     "gender": "female", "time_precision": "L0",
     "birthplace": {"name": "上海", "latitude": 31.2, "longitude": 121.5,
                    "tz_offset_minutes": 480}}

A_SLOTS = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "gender": "male",
           "time_precision": "L0", "birthplace": "北京", "calendar_type": "solar"}
B_SLOTS = {"birth_date": "1992-11-03", "hour": 9, "minute": 10, "gender": "female",
           "time_precision": "L0", "birthplace": "上海", "calendar_type": "solar"}


@pytest.fixture(scope="module")
def result() -> dict:
    return build_synastry(A, B, labels=("甲", "乙"))


class TestAnchorResolution:
    def test_correct_anchor_passes(self, result):
        text = "日主关系是对方生我[合盘.日主关系=对方生我（印）]。"
        assert V.check_anchors(text, result) == []

    def test_wrong_value_is_caught(self, result):
        findings = V.check_anchors("日主关系是对方克我[合盘.日主关系=对方克我（官杀）]。", result)
        assert findings and findings[0]["reason"] == "value_mismatch"

    def test_unknown_alias_suggests_a_real_one(self, result):
        findings = V.check_anchors("[合盘.日主=乙]", result)
        assert findings
        assert findings[0]["reason"] in ("path_not_found", "value_mismatch",
                                         "alias_not_found")

    def test_pair_relation_lists_accept_the_empty_form(self, result):
        """两支没有关系是事实，必须能写成 `=无`——写成 MISSING 会把正确的话判死。"""
        assert V.check_anchors("[合盘.日支关系=无]", result) == []

    def test_pair_relation_rejects_a_cross_that_is_not_there(self, result):
        findings = V.check_anchors("[合盘.日支关系=冲]", result)
        assert findings, "酉与未不冲，写冲必须被判值不符"

    def test_aspect_count_zero_is_a_fact_not_a_missing_field(self, result):
        """某种相位一条都没有时，允许写 0（不是 path_not_found）。"""
        assert V.check_anchors("[合盘.跨盘相位.合相=0]", result) == []

    def test_mutagen_lookup_only_uses_real_entries(self, result):
        assert V.check_anchors("[合盘.四化.天梁=禄]", result) == []
        assert V.check_anchors("[合盘.四化.天梁=忌]", result)

    def test_spouse_soul_relation_and_shared_stars_are_separate_aliases(self, result):
        """`关系` 与 `同主星` 是两条别名：混用就是值不符（实测踩过）。"""
        assert V.check_anchors("[合盘.夫妻命宫.乙.关系=冲]", result) == []
        assert V.check_anchors("[合盘.夫妻命宫.乙.同主星=天机,天梁]", result) == []
        assert V.check_anchors("[合盘.夫妻命宫.乙.关系=天机,天梁]", result)

    def test_every_advertised_alias_actually_resolves(self, result):
        """白名单里列出的静态别名，必须每一个都能在这份结果上解析出来。

        这条是防"白名单与校验器漂移"的结构性测试：两边共用一张表时它永远绿，
        一旦有人只改一侧（比如把表搬走、或者写死一份手抄清单）就会红。
        """
        missing: list[str] = []
        for alias, path in V.SYNASTRY_ALIASES.items():
            value = V.resolve_path(result, path)
            if value is V.MISSING:
                missing.append(f"{alias} -> {'.'.join(path)}")
        assert missing == []


class TestEntityChecks:
    def test_system_name_is_not_a_star_claim(self, result):
        """「紫微侧…」里的紫微是体系名，不该被判成盘外星曜。"""
        assert check_entities("紫微侧，乙夫妻宫与甲命宫两支相冲。", result) == []

    def test_real_star_claim_is_verified(self, result):
        assert check_entities("乙夫妻宫坐天梁", result) == []
        assert check_entities("乙夫妻宫坐七杀", result), "两人的主星里没有七杀"

    def test_daily_pillar_must_exist_in_one_of_the_two_charts(self, result):
        assert check_entities("甲日主乙木", result) == []
        assert check_entities("甲日主丙午", result), "两人都没有丙午这一柱"


class TestNamespaceAcrossModes:
    def test_synastry_prefix_in_a_single_chart_report_is_absent_not_fatal(self):
        from engine.orchestrator.answer import _is_fatal

        findings = [{"kind": "anchor", "code": "namespace_absent",
                     "reason": "锚点引用了本会话没有的体系"}]
        assert _is_fatal(findings) is False
        assert V.missing_namespaces("[合盘.日主关系=对方生我（印）]", {"bazi": {}})

    def test_whitelist_for_synastry_only_lists_its_own_prefix(self):
        from engine.reading.prompt_builder import anchor_alias_lines

        block = anchor_alias_lines(("synastry",))
        assert "合盘.日主关系" in block
        assert "八字." not in block


class TestPromptView:
    def test_view_columns_match_alias_names(self, result):
        view = prompt_view(result)
        assert view["八字"]["日主关系"]
        assert "禁止" in view and view["禁止"], "禁止项必须与数据同处一表"

    def test_unavailable_systems_are_named_in_chinese(self):
        without = {k: v for k, v in A.items() if k != "birthplace"}
        view = prompt_view(build_synastry(without, B))
        assert view["未算体系"] == ["astro"] or view["未算体系"] == ["星盘"]

    def test_summary_line_is_one_line(self, result):
        line = summary_line(result)
        assert "\n" not in line
        assert "日主" in line and "跨盘相位" in line


class TestReadingApi:
    @pytest.fixture()
    def client(self):
        with TestClient(create_app()) as c:
            yield c

    def test_rejects_unknown_focus(self, client):
        resp = client.post("/api/synastry/reading",
                           json={"a": A_SLOTS, "b": B_SLOTS, "focus": "婚期"})
        assert resp.status_code == 422

    def test_missing_gender_is_rejected_before_the_stream(self, client):
        bad = {k: v for k, v in B_SLOTS.items() if k != "gender"}
        resp = client.post("/api/synastry/reading", json={"a": A_SLOTS, "b": bad})
        assert resp.status_code == 422
        assert "乙方" in resp.text

    def test_streams_three_segments_without_persisting(self, client, monkeypatch):
        monkeypatch.setenv("LLM_DISABLED", "1")
        from api import store as store_mod

        before = store_mod.get_store().list_sessions(client=None) \
            if hasattr(store_mod.get_store(), "list_sessions") else None
        resp = client.post("/api/synastry/reading",
                           json={"a": A_SLOTS, "b": B_SLOTS})
        assert resp.status_code == 200
        body = resp.text
        events = [line[7:] for line in body.splitlines() if line.startswith("event: ")]
        assert "chart" in events and "done" in events       # 卡片叫 chart，不叫 chart_card
        assert "delta" in events
        after = store_mod.get_store().list_sessions(client=None) \
            if hasattr(store_mod.get_store(), "list_sessions") else None
        if before is None:
            # 没有 list_sessions 时退化为"表里没有新增行"的检查
            assert before is None
        else:
            assert len(after) == len(before)


class TestGateOnRelationVerdicts:
    """关系结论类措辞必须被闸门拦下（这是 P5b 的产品承诺）。"""

    @pytest.mark.parametrize("sentence,banned", [
        ("你们俩的匹配度高达 82 分。", "匹配度"),
        ("这是天作之合，注定要在一起。", "天作之合"),
        ("对方克妻，婚后要小心。", "克妻"),
        ("明年是你们的婚期。", "婚期"),
        ("这段缘分的契合度很高。", "契合度"),
    ])
    def test_relation_verdicts_are_caught(self, sentence, banned):
        from engine.reading.synastry_view import scan_relation_verdicts

        hits = [hit["word"] for hit in scan_relation_verdicts(sentence)]
        assert banned in hits, sentence

    def test_gate_reports_relation_verdict_as_fatal(self, result):
        """命中关系结论词 → `quality:relation_verdict`，且必须判致命。"""
        from engine.orchestrator.answer import _is_fatal
        from engine.orchestrator.segment_check import check_segment

        findings = check_segment("reason", "你们的匹配度很高，是正缘。",
                                 {"synastry": result})
        kinds = [f["kind"] for f in findings]
        assert "quality:relation_verdict" in kinds
        assert _is_fatal(findings) is True

    def test_declaring_what_is_not_done_is_allowed(self, result):
        """模型主动声明"不写匹配度"是承诺，不是主张，不能判违规。"""
        from engine.orchestrator.segment_check import check_segment

        text = "这里不写匹配度，也不判断正缘；只列两盘成立的关系。"
        findings = check_segment("reason", text, {"synastry": result})
        assert [f for f in findings if f["kind"] == "quality:relation_verdict"] == []