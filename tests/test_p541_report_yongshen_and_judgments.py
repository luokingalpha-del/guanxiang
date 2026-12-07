"""报告页「取用三法」与「原典判据」两块（P5-41）：并列展示，不替用户裁决。

## 这一批在修什么（Fact）

- 三法（扶抑 / 调候 / 通关）引擎早就算好了（`engine/bazi/strength.py::yongshen_variants`），
  但**没有任何页面专门讲它**：分歧只由 `engine/orchestrator/answer.py` 补一行到「边界」。
- 卡片侧的「原典依据（N）」只在解读页（`web/components/ThemeCards.tsx`），报告页没有。
- 报告页刚补完塔罗原文（`490c9e1`）：展示形状只定义一次、两页逐字段相等。这一批照那套写法。

## 为什么断言写成这样

1. **引文一字不改**：判据的 `quote` 与盘里 `knowledge[].evidence.sources[0].quote`
   （**原书逐字原文**）相等，而我们的读法另占 `reading`（= `evidence.text`）。
   以前这一条比的是 `evidence.text`——那是我们写的概括，被当成"原典原文"发了出去。
   所以这里比的是"等于原文"，不是"包含关键词"；省略号只可能来自裁剪，也不许出现。
2. **不替用户裁决**：断言三法**各自**的原话都在（`basis` / `scope` 逐字来自候选），
   并且断言这一块里没有"最终/综合/结论/推荐"这类字段或字眼，产品口径句逐字等于
   `summary.VERDICT_LINE`。有人把它改成"综合来看建议取水"这条就会红。
3. **两页同一字段形状相等**：`yongshen_methods` 只有一处定义
   （`summary.yongshen_methods`），报告页的 `appendix.views.bazi` 与 `/api/chart`
   走的 `view_for` 是同一个函数——所以断言"view 里那份 == 单一定义函数的返回值"
   加"两条入口产出逐字节相同"。判据那块则是**两条不同的代码路径**在比：
   解读页走 `answer._resolve_judgments`（卡片事件），报告页走 `summary.judgment_rows`，
   逐字段必须相等。
4. **跨语言守卫**：Python 侧的字段集合与 `web/lib/*.ts` 的 interface 对账。
   少一个字段＝界面少一栏，而 Python 测试抓不到；这条是那一层的唯一守卫。

样本是两个真盘（都是 `build_bazi_chart` 现算，不是手搭的字典）：
- 分歧：1985-06-25 夏生 → 扶抑取火/土、调候取水（正是 docs/68 里点名的那个盘）；
- 单法：1990-09-18 秋生 → 只有扶抑出候选。
  **这个"只有一法"曾经被写成了"一致"**：P5-43 之前 `agrees` 是"去重后只有一种答案"，
  而扶抑给 2–3 个五行、调候/通关各给 1 个，两种候选永远不可能相等——于是
  `agrees=true` 在当时**等价于"只有一法出了候选"**。P5-43 把判据换成"各法主用神
  是否重合"（`strength.primary_of`），这句文案也跟着分成"多法主用神一致"与
  "只有一法、无从对照"两句，分档断言见
  `tests/test_p543_yongshen_primary_agreement.py`；本文件只留"单法不说一致"这一条。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.report import build_report_sections                  # noqa: E402
from api.viewmodel import view_for                            # noqa: E402
from engine.astro.engine import build_astro_chart             # noqa: E402
from engine.bazi.engine import build_bazi_chart               # noqa: E402
from engine.orchestrator import summary as sm                 # noqa: E402
from engine.reading import judgment_cards as jc               # noqa: E402

# 分歧样本：夏生，扶抑取火/土 而 调候取水（docs/68 §4 点名的那个盘）。
DIVERGING = {"year": 1985, "month": 6, "day": 25, "gender": "male"}
# 一致样本：秋生，春秋不作调候论、也不触发通关，只有扶抑出候选。
AGREEING = {"year": 1990, "month": 9, "day": 18, "gender": "female"}

BEIJING = {"name": "北京", "latitude": 39.9, "longitude": 116.4, "tz_offset_minutes": 480}


def _bazi(spec: dict) -> dict:
    return build_bazi_chart({
        "calendar_type": "solar",
        "birth": {"year": spec["year"], "month": spec["month"], "day": spec["day"],
                  "hour": 14, "minute": 30},
        "gender": spec["gender"],
        "time_precision": "L0",
        "query_year": 2026,
    })


@pytest.fixture(scope="module")
def diverging() -> dict:
    return _bazi(DIVERGING)


@pytest.fixture(scope="module")
def agreeing() -> dict:
    return _bazi(AGREEING)


def _report_views(charts: dict) -> dict:
    """报告页真正画的那份：`/session/{id}/report` 返回的 `appendix.views`。"""
    report = build_report_sections(
        session_id="p541", slots={}, charts=charts,
        summaries={kind: sm.SUMMARY[kind](chart) for kind, chart in charts.items()},
        messages=[])
    return report["appendix"]["views"]


def _block(chart: dict) -> dict:
    return _report_views({"bazi": chart})["bazi"]["yongshen_methods"]


def _engine_candidates(chart: dict) -> dict:
    return {c["method"]: c for c in chart["yongshen"]["candidates"]}


def _ts_interface_fields(name: str) -> set[str]:
    """从 `web/lib/charttypes.ts` 读一个 interface 的字段名。

    与 `tests/test_tarot_report_texts.py::_ts_interface_fields` 同一份实现
    （P5-37 立的那条守卫）。抄一份而不是 import：那个文件是另一批的测试，
    让两个批次因为一个 8 行工具函数互相牵制不划算；语义必须一致，实现照抄。
    """
    text = (ROOT / "web" / "lib" / "charttypes.ts").read_text(encoding="utf-8")
    marker = f"export interface {name} {{"
    assert marker in text, f"charttypes.ts 里没有 {name}"
    body = text.split(marker, 1)[1]
    body = re.split(r"^\}", body, flags=re.M)[0]
    return set(re.findall(r"^\s{2}(\w+)\??:", body, re.M))


# ---------------------------------------------------------------- 取用三法：并列

class TestTheThreeMethodsAreShownSideBySide:
    @pytest.mark.parametrize("fixture", ["diverging", "agreeing"])
    def test_all_three_methods_keep_a_row_even_when_the_engine_declines(
            self, fixture, request):
        """三法（扶抑/调候/通关）各占一行。

        只列引擎真给出的那几法，读者会以为其余取法不存在；而真相是
        **判过但本盘不出**（条件写在 `scope` 里）。所以缺席也占一行。
        """
        chart = request.getfixturevalue(fixture)
        rows = _block(chart)["rows"]
        assert [row["method"] for row in rows] == list(sm.YONGSHEN_METHODS)

    def test_every_available_row_is_the_engine_candidate_verbatim(self, diverging):
        """取什么 / 依据 / 边界逐字来自 `yongshen.candidates`，不概括、不重写。"""
        candidates = _engine_candidates(diverging)
        for row in _block(diverging)["rows"]:
            if not row["available"]:
                continue
            source = candidates[row["method"]]
            assert row["favorable"] == list(source["favorable"]), row["method"]
            assert row["basis"] == source["basis"], row["method"]
            assert row["scope"] == source["scope"], row["method"]
            assert row["basis"], f"{row['method']} 的依据不能是空的"

    def test_an_absent_method_says_why_and_does_not_invent_a_yongshen(self, agreeing):
        """本盘不出的那一法：空 `favorable` + 引擎的判定条件，绝不补造一个用神。"""
        rows = {row["method"]: row for row in _block(agreeing)["rows"]}
        assert rows["扶抑"]["available"] is True
        for method in ("调候", "通关"):
            row = rows[method]
            assert row["available"] is False, method
            assert row["favorable"] == [] and row["basis"] == ""
            assert row["scope"] == sm.METHOD_ABSENT_SCOPE[method]

    def test_the_diverging_sample_really_diverges_on_the_engine_side(self, diverging):
        """先钉住样本本身：引擎侧确实是"扶抑取火土 / 调候取水"。

        这条不是在测视图，是在测**样本没被换掉**。样本漂了，下面所有关于
        分歧的断言都会变成在测一个不存在的情形。
        """
        candidates = _engine_candidates(diverging)
        assert candidates["扶抑"]["favorable"] == ["火", "土"]
        assert candidates["调候"]["favorable"] == ["水"]
        assert diverging["yongshen"]["agrees"] is False
        assert diverging["yongshen"]["season"] == "夏"

    def test_the_block_shape_is_exactly_the_declared_fields(self, diverging):
        block = _block(diverging)
        assert set(block) == set(sm.YONGSHEN_FIELDS)
        for row in block["rows"]:
            assert set(row) == set(sm.YONGSHEN_METHOD_FIELDS)


# ---------------------------------------------- 分歧要说出来，但不说"该听谁的"

class TestDivergenceIsShownButNotArbitrated:
    def test_the_divergence_is_the_engine_sentence_verbatim(self, diverging):
        block = _block(diverging)
        assert block["agrees"] is False
        assert block["divergence"] == diverging["yongshen"]["divergence"]
        assert block["divergence"], "有分歧时 divergence 不能是空的"
        # 分歧句里两种取法都要出现：读者得看到"扶抑取火/土"和"调候取水"两句话
        assert "扶抑" in block["divergence"] and "调候" in block["divergence"]

    def test_the_product_line_refuses_to_arbitrate(self, diverging):
        """产品口径逐字固定：谁主谁从是流派主张，本报告不替你裁定。

        不许改写成"综合来看建议""最终取水为用"之类——那是替读者做主张，
        而三种取法都成立（docs/68 §5 第 2 条已按「永不裁决」处理）。
        """
        block = _block(diverging)
        assert block["verdict_note"] == sm.VERDICT_LINE == "谁主谁从是流派主张，本报告不替你裁定。"
        for banned in ("综合", "建议", "最终", "推荐", "应当", "应该"):
            assert banned not in block["verdict_note"], banned

    def test_the_block_carries_no_field_that_could_read_as_a_final_answer(self, diverging):
        """结构上不给"裁决"留位置：没有 final / selected / conclusion 这类字段。"""
        block = _block(diverging)
        banned = {"final", "selected", "conclusion", "recommend", "advice", "verdict"}
        assert not (set(block) & banned)
        for row in block["rows"]:
            assert not (set(row) & banned)
        # 每一行的"取什么"就是它自己那一法的，不是三法合并后的一个集合
        for row in block["rows"]:
            if row["available"]:
                assert row["favorable"] == list(
                    _engine_candidates(diverging)[row["method"]]["favorable"])

    def test_an_agreeing_chart_does_not_get_an_invented_divergence(self, agreeing):
        """这张盘只有扶抑一法出候选：不许硬造分歧，也**不许**把一法说成"一致"。

        P5-41 时这里断言的是"等于 `AGREES_LINE`（已出的取法结论一致）"。P5-43 换了
        `agrees` 的判据之后，同一张盘的 `agrees` 仍是 True，但那是**空真**（没有第二个
        说法可以不一致），旧文案把空真说成了"一致"。所以断言换成单法那一句，并加钉
        "这一句里不许出现主用神一致"——不是放宽，是把原来那句**说得过头**的话收回来。
        """
        block = _block(agreeing)
        assert block["agrees"] is True
        assert block["divergence"] == ""
        assert block["verdict_note"] == sm.SINGLE_METHOD_LINE.format(method="扶抑")
        assert "主用神一致" not in block["verdict_note"], "一法出候选不许说成一致"
        dumped = json.dumps(block, ensure_ascii=False)
        assert "取法不一致" not in dumped
        # `SINGLE_METHOD_LINE` 自己也带「一致」二字（"这不是三法一致"），所以这里查的是
        # 有没有把它写成"有不一致"——查字面会被自己的口径句绊倒。
        assert "不一致" not in block["verdict_note"]


# ------------------------------------------------- 两页：同一份数据、同一个形状

class TestBothPagesShareOneShape:
    def test_the_report_appendix_is_the_chart_endpoint_view(self, diverging):
        """报告页读的 `appendix.views.bazi` 与 `/api/chart` 的 `view` 必须逐字节相同。

        两边都走 `api/viewmodel.view_for`；这条挡的是"报告层再裁一次"——
        以前塔罗原文就是这么漂的（`tests/test_tarot_report_texts.py`）。
        """
        views = _report_views({"bazi": diverging})
        assert views["bazi"] == view_for("bazi", diverging)

    def test_the_http_route_gives_the_same_block_as_the_report(self, diverging):
        """真入口的那一条：POST /api/chart → `view.yongshen_methods` / `view.judgments`。

        上面那条比的是两个 Python 调用，这条比的是**路由**——`/api/chart` 会先
        `RealEngines.build` 再 `view_for`，中间多了排盘一层。少一环字段就掉。
        """
        from fastapi.testclient import TestClient

        from api.main import create_app
        from api.store import Store, set_store

        set_store(Store(":memory:"))
        try:
            with TestClient(create_app()) as client:
                resp = client.post("/api/chart", json={
                    "slots": {"birth_date": "1985-06-25", "hour": 14, "minute": 30,
                              "time_precision": "L0", "gender": "male"},
                    "kinds": ["bazi"]})
            assert resp.status_code == 200, resp.text
            served = resp.json()[0]
        finally:
            set_store(None)

        assert served["view"]["yongshen_methods"] == sm.yongshen_methods(served["chart"])
        assert served["view"]["yongshen_methods"]["rows"] == _block(diverging)["rows"]
        assert (served["view"].get("judgments") or []) == (
            _report_views({"bazi": diverging})["bazi"].get("judgments") or [])

    def test_the_view_is_the_single_definition_not_a_second_cut(self, diverging):
        """视图只搬运 `summary.yongshen_methods` 的结果，不在视图层另裁一份。"""
        assert _block(diverging) == sm.yongshen_methods(diverging)

    def test_a_stored_chart_round_trips_through_json(self, diverging):
        """会话里存的是 JSON 文本；取用块要能过一遍序列化（中文与全角括号都在里面）。"""
        restored = json.loads(json.dumps(diverging, ensure_ascii=False))
        assert _block(restored) == _block(diverging)


# --------------------------------------------------------- 原典判据：不设上限

class TestTheSessionJudgmentsAreOnTheReportPage:
    def test_every_card_is_listed_with_no_cap(self, diverging):
        """报告页不设条数上限（写手那份才是每体系 ≤MAX_PER_SYSTEM）。

        用样本自己证明这两件事不一样：报告条数 > 写手那份的条数，
        而写手那份不超过上限。若哪天报告也退化成上限，这条会红。
        """
        rows = _report_views({"bazi": diverging})["bazi"]["judgments"]
        sent = jc.cards_from({"bazi": diverging})
        assert len(rows) == len(jc.index_of({"bazi": diverging}))
        assert 0 < len(sent) <= jc.MAX_PER_SYSTEM
        assert len(rows) > len(sent)

    def test_the_quote_is_the_source_quote_verbatim(self, diverging):
        """`quote` 与盘里 `knowledge[].evidence.sources[0].quote` 一字不差。

        比的是**原书原文**，不是 `evidence.text`（那是我们的读法，单独放 `reading`）。
        加钉三条：`reading` 必须逐条等于 `evidence.text`；`quote` 不许被裁
        （省略号只可能来自裁剪）；样本里至少有一条 `reading != quote`——
        否则"两者是两件事"在这张盘上就是空话。旧实现正是把两者混成了一个字段。
        """
        by_id = {item["id"]: item for item in diverging["knowledge"]}
        rows = _report_views({"bazi": diverging})["bazi"]["judgments"]
        assert rows
        for row in rows:
            evidence = by_id[row["id"]]["evidence"]
            assert row["quote"] == evidence["sources"][0]["quote"], row["id"]
            assert row["reading"] == evidence["text"], row["id"]
            assert row["quote"].strip()
            # 省略号只可能来自裁剪；回退号也只可能来自截断
            assert "…" not in row["quote"] and "..." not in row["quote"], row["id"]
        # 样本里至少有一条"读法 ≠ 原文"，否则上面的区分在这张盘上是空谈
        assert any(row["reading"] != row["quote"] for row in rows)

    def test_the_source_verdict_and_grade_come_from_the_chart(self, diverging):
        """出处 = 书名·卷次；同向性取 `origin.verdict`；档位取 `origin.grade`。"""
        by_id = {item["id"]: item for item in diverging["knowledge"]}
        for row in _report_views({"bazi": diverging})["bazi"]["judgments"]:
            evidence = by_id[row["id"]]["evidence"]
            assert row["source"] == f"{evidence['book']}·{evidence['paragraph']}"
            assert row["verdict"] == by_id[row["id"]]["origin"]["verdict"]
            assert row["grade"] == by_id[row["id"]]["origin"]["grade"]
            # 证据坐标（url/revision）不进展示形状：报告页要的是"可查"，不是镜像底库
            assert "evidence" not in row and "when" not in row

    def test_the_report_row_is_the_row_the_reading_page_shows(self, diverging):
        """**两条不同代码路径**逐字段相等：解读页 resolve vs 报告页 judgment_rows。

        这不是自己比自己：解读页那份由 `answer._resolve_judgments`（卡片事件）给，
        报告页那份由 `summary.judgment_rows` 给。同一字段在两页长得不一样，
        读者会以为其中一处更权威。
        """
        from engine.orchestrator.answer import _resolve_judgments

        charts = {"bazi": diverging}
        report_rows = {row["id"]: row for row in
                       _report_views(charts)["bazi"]["judgments"]}
        assert report_rows
        for ident, report_row in report_rows.items():
            stream_row = _resolve_judgments([ident], charts)[0]
            assert set(stream_row) == set(report_row), ident
            assert stream_row == report_row, ident

    def test_merging_the_views_gives_exactly_index_of(self, diverging, agreeing):
        """报告页把各盘那几份合成一块：合并结果必须等于 `index_of(charts)` 里**能核**的那几条。

        合并规则在 `web/lib/report.ts::sessionJudgments`（按视图顺序拼接、同 id 只留
        第一份——与 `index_of` 的 `setdefault` 同义）。这里用同一规则对账：
        报告页最终列出的条数与顺序，就是 `index_of` 里 `verbatim` 为真的那一份。

        `index_of` 不过滤、`resolve` 过滤（只有通行说法的条目留在写手材料里，
        不进读者侧的「原典判据」），所以这里显式算出 `verbatim` 那一列**并把被滤掉的
        点名**：过滤是被看见的，不是"少了几条也没人发现"。
        """
        charts = {"bazi": diverging, "ziwei": _ziwei_chart()}
        views = _report_views(charts)

        merged: list[dict] = []
        seen: set[str] = set()
        for view in views.values():
            for row in view.get("judgments") or []:
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                merged.append(row)

        index = jc.index_of(charts)
        verbatim = [ident for ident, card in index.items() if card["verbatim"]]
        hidden = [ident for ident in index if ident not in verbatim]
        # 样本里必须真有一条没有底本的判据，否则下面这条过滤断言是空对空
        assert hidden, "紫微样本里应有一条没有 `source.quote` 的判据"
        assert all(not index[ident]["quote"] for ident in hidden)
        assert [row["id"] for row in merged] == verbatim
        assert merged == jc.resolve(list(index), charts)


def _ziwei_chart() -> dict:
    """紫微盘：本会话另一个会带判据的体系（合并逻辑需要两个来源都非空）。"""
    from engine.ziwei.engine import build_ziwei_chart

    return build_ziwei_chart({
        "calendar_type": "solar",
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male",
        "time_precision": "L0",
    })


def _astro_chart_with_knowledge() -> dict:
    return build_astro_chart({
        "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
        "gender": "male",
        "time_precision": "L0",
        "birthplace": dict(BEIJING),
    })


class TestSessionsWithoutJudgmentsDoNotDrawAnEmptyDrawer:
    def test_an_astro_session_now_has_judgments(self):
        """星盘也有原典层了（P5-81）：样本盘命中 4 条，视图必须带 judgments。

        改的是事实不是断言强度：这条此前钉的是"星盘 0 条判据"，
        条目建好之后那个事实不再成立；"没有判据就不画空抽屉"这半条由下一条继续守。
        """
        chart = _astro_chart_with_knowledge()
        ids = [item["id"] for item in chart.get("knowledge") or []]
        assert ids, "星盘 12 条里样本盘应至少命中一条"
        assert all(ident.startswith("astro.") for ident in ids), ids
        view = _report_views({"astro": chart})["astro"]
        rows = view.get("judgments") or []
        assert [row["id"] for row in rows] == ids
        assert all(row["quote"] and row["claim"] for row in rows)

    def test_an_astro_session_without_knowledge_still_has_no_key(self):
        """反证：同一张盘去掉 knowledge 后视图照旧，只是没有判据块——不是 500。"""
        chart = _astro_chart_with_knowledge()
        stripped = {key: value for key, value in chart.items() if key != "knowledge"}
        view = _report_views({"astro": stripped})["astro"]
        assert "judgments" not in view
        assert jc.index_of({"astro": stripped}) == {}

    def test_tarot_and_zodiac_never_grow_a_judgment_key(self):
        assert "judgments" not in view_for("zodiac", {"sign": "处女", "traits": []})
        assert "judgments" not in view_for("tarot", {"draw": {}})

    def test_a_chart_with_no_knowledge_has_no_key_but_still_renders(self, diverging):
        """反证：同一张盘去掉 knowledge 后视图照旧，只是没有判据块——不是 500。"""
        stripped = {k: v for k, v in diverging.items() if k != "knowledge"}
        view = view_for("bazi", stripped)
        assert "judgments" not in view
        assert view["pillars"] and view["yongshen_methods"]["rows"]


# --------------------------------------------------------- 老会话：不编、不崩

class TestOlderSessionsDoNotBreak:
    def test_a_pre_variants_chart_only_shows_fuyi_and_says_so(self):
        """并列取法（P5-34b）之前存进会话的老盘只带顶层 `favorable`。

        顶层按口径就是扶抑（`strength.yongshen` 的 docstring），所以照它填一行；
        另两法那时**没算过**，不替它补"本盘不出"——那是另一种谎。
        """
        old = {"yongshen": {"favorable": ["水", "木"], "basis": "日主木偏弱，取印（水）生身、比劫（木）帮身",
                            "method": "简易扶抑法", "disputed": True, "season": "夏"}}
        block = view_for("bazi", old)["yongshen_methods"]
        assert [row["method"] for row in block["rows"]] == ["扶抑"]
        assert block["rows"][0]["favorable"] == ["水", "木"]
        assert block["rows"][0]["scope"] == sm.FUYI_SCOPE
        # `agrees` 三态：旧盘是 None（不是 False——"不知道"不等于"不一致"）
        assert block["agrees"] is None
        assert block["divergence"] == ""
        assert block["verdict_note"] == ""
        assert block["note"] == sm.LEGACY_NOTE

    def test_a_chart_without_yongshen_has_no_block_at_all(self):
        assert "yongshen_methods" not in view_for("bazi", {"pillars": {}})


# ----------------------------------------------------------- 跨语言：字段对账

class TestTheFieldSetsMatchTheTypeScript:
    """Python 的字段集合 ⇔ `web/lib/charttypes.ts` 的 interface。

    少一个字段就是界面少一栏，Python 侧跑绿也发现不了（`.get` 静默给空串）；
    多一个字段就是后端没发、组件永远拿到 undefined。两边都不报错，只能在这里钉住。
    """

    def test_the_block_fields_match_the_typescript_type(self):
        assert _ts_interface_fields("YongshenMethods") == set(sm.YONGSHEN_FIELDS)

    def test_the_row_fields_match_the_typescript_type(self):
        assert _ts_interface_fields("YongshenMethod") == set(sm.YONGSHEN_METHOD_FIELDS)

    def test_the_judgment_fields_match_the_typescript_type(self, diverging):
        declared = _ts_interface_fields("JudgmentRow")
        assert declared == set(sm.JUDGMENT_FIELDS)
        # 真发出去的行也必须正好是这 7 个键（声明与实际不许有一边是空话）
        rows = _report_views({"bazi": diverging})["bazi"]["judgments"]
        assert rows
        for row in rows:
            assert set(row) == declared, row["id"]

    def test_every_bazi_view_key_is_declared_in_the_typescript(self, diverging):
        """视图多一个键而 TS 没声明 = 界面少一栏，而 Python 测试不会红。"""
        view = view_for("bazi", diverging)
        declared = _ts_interface_fields("BaziView")
        missing = set(view) - declared
        assert not missing, f"BaziView 没声明这些字段：{sorted(missing)}"
