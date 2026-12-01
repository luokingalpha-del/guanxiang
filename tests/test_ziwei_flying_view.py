"""紫微「宫干飞化」图层的**视图与接口**测试。

为什么与 `tests/test_ziwei_flying.py` 分开：那一套管的是"引擎算得对不对"
（宫干 → 四化表 → 落宫）；这里管的是"这一层怎么被搬到读者眼前"。
搬运最容易出三种走样，三种都不会报错：

1. **被默认打开**——默认响应多一个键，等于替用户混了派别，
   而 `tests/test_ziwei_alignment.py` 的金样本看不出这件事（它只比字段值）。
2. **视图自己又算一遍**——两处真相，迟早与本命星位对不上。
3. **界面上出现吉凶判词**——这一层只回答"哪一宫的宫干把哪颗星化到哪一宫"，
   一旦被写成"飞忌入命，凶"，就是拿没核过的说法当结论。

手算样本不需要在这里重写：落宫一律以引擎 `chart["flying"]` 为准，
这里断言的是"视图给的就是引擎那份"，而不是"视图算对了"。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.routes.chart import _place_note
from api.store import Store, set_store
from api.viewmodel import _flying_view, view_for, ziwei_view
from engine.orchestrator.replay import RealEngines
from engine.orchestrator.slots import Slots
from engine.orchestrator.summary import SUMMARY
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.flying import HUA_ORDER
from engine.ziwei.liunian import attach_liunian

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}

REQUEST = {"slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                     "time_precision": "L0", "gender": "male", "birthplace": "北京"},
           "kinds": ["ziwei"]}

# 与 `api/routes/chart.py::FIELDS` 同一张白名单：baseline 要按路由的装配方式组盘。
FIELDS = ("birth_date", "hour", "minute", "time_precision", "gender",
          "birthplace", "calendar_type", "is_leap_month")

PALACE_NAMES = {"命宫", "兄弟", "夫妻", "子女", "财帛", "疾厄",
                "迁移", "仆役", "官禄", "田宅", "福德", "父母"}

# 禁用的"判词"：这一层不判吉凶，所以正文里不该出现这几个字。
# 它们**允许**出现在明确的否定句里（"不据此判吉凶"），那条否定句本身是红线，
# 必须写出来——所以断言的方式是"把否定短语抠掉后，不许再有判词"。
JUDGMENT_CHARS = ("吉", "凶", "好", "坏")
NEGATION_PHRASES = ("判吉凶", "论吉凶", "言吉凶", "断吉凶", "作吉凶")
# 一条影印原文都没核过：这三个词不进任何页面文案。
BANNED_SOURCE_WORDS = ("典籍原文", "古籍记载", "有据可查")


def _dump(obj) -> str:
    """按键序逐字节比较：`==` 只保证集合相等，键序变了看不出。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


@pytest.fixture(scope="module")
def client():
    set_store(Store(":memory:"))
    with TestClient(create_app()) as c:
        yield c
    set_store(None)


@pytest.fixture(scope="module")
def chart_off() -> dict:
    return build_ziwei_chart(dict(PAYLOAD))


@pytest.fixture(scope="module")
def chart_on() -> dict:
    return build_ziwei_chart({**PAYLOAD, "options": {"flying_sihua": True}})


@pytest.fixture(scope="module")
def view_on(chart_on) -> dict:
    return ziwei_view(chart_on)


def _engine_rows(chart_on: dict) -> list[dict]:
    """引擎那 12 条，按它自己的顺序（palace_index 升序）。"""
    return chart_on["flying"]["palace_sihua"]["palaces"]


# ---------------------------------------------------------------- 默认不变

class TestDefaultResponseUnchanged:
    """`?flying=1` 是**按需**图层。默认请求的响应必须与"没有这个功能"时逐字节相同。"""

    def test_default_request_has_no_flying_key(self, client):
        resp = client.post("/api/chart", json=REQUEST)
        assert resp.status_code == 200
        # 连 ruleset 里那 5 个 `flying_*` 口径键一起守：口径跟能力必须同进同出。
        assert b'"flying' not in resp.content, "默认响应里出现了 flying 键"
        body = resp.json()[0]["view"]
        assert "flying" not in body
        assert not [k for k in resp.json()[0]["chart"]["ruleset"]
                    if k.startswith("flying_")]

    def test_default_response_is_byte_identical_to_baseline(self, client):
        """基准按**改动前的调用面**组：`RealEngines.build("ziwei", slots)` 不带 options。

        拿自己再比一遍自己没有意义：那条路径能通过，恰恰是因为它被改过。
        这里比的是"接口默认给的"与"不传图层时引擎+视图会产出的"，逐字节。
        """
        resp = client.post("/api/chart", json=REQUEST)
        slots = Slots(**{k: v for k, v in REQUEST["slots"].items() if k in FIELDS})
        chart = attach_liunian(RealEngines().build("ziwei", slots))
        baseline = [{
            "kind": "ziwei",
            "summary": SUMMARY["ziwei"](chart),
            "chart": chart,
            "place": _place_note(slots.birthplace),
            "warnings": [str(item) for item in (chart.get("warnings") or [])],
            "view": view_for("ziwei", chart),
        }]
        assert resp.text == _dump(baseline), "默认响应的字节变了"

    def test_explicit_off_query_equals_absent(self, client):
        absent = client.post("/api/chart", json=REQUEST)
        explicit = client.post("/api/chart?flying=0", json=REQUEST)
        assert absent.content == explicit.content, "显式关闭与不传必须逐字节相同"

    def test_flag_actually_changes_the_response(self, client):
        """上一条若因"开关根本没接上"而通过，就是假绿——所以反向钉一笔。"""
        absent = client.post("/api/chart", json=REQUEST)
        on = client.post("/api/chart?flying=1", json=REQUEST)
        assert on.status_code == 200
        assert on.content != absent.content
        view = on.json()[0]["view"]
        assert "flying" in view and view["flying"]["rows"]

    def test_other_charts_ignore_the_flag(self, client):
        """飞化读的是十二宫宫干，八字/星盘没有这一层：传了也不该多出键。"""
        slots = {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
                 "time_precision": "L0", "gender": "male", "birthplace": "北京"}
        plain = client.post("/api/chart", json={"slots": slots, "kinds": ["bazi", "astro"]})
        flagged = client.post("/api/chart?flying=1",
                              json={"slots": slots, "kinds": ["bazi", "astro"]})
        assert plain.content == flagged.content


# ---------------------------------------------------------------- 12 宫 × 4 化

class TestPalacesTable:
    def test_twelve_rows_with_four_hua_each(self, view_on):
        rows = view_on["flying"]["rows"]
        assert len(rows) == 12
        assert {row["palace"] for row in rows} == PALACE_NAMES
        for row in rows:
            assert [hua["kind"] for hua in row["hua"]] == list(HUA_ORDER), \
                f"{row['palace']} 的四化不全或顺序不对"

    def test_rows_are_a_copy_of_the_engine_output(self, view_on, chart_on):
        """视图层只搬运：宫名 / 宫干 / 星名 / 落宫 / 自化，逐项与引擎相同。"""
        expected = [{
            "palace": row["name"],
            "branch": row["branch"],
            "stem": row["heavenly_stem"],
            "palace_index": row["palace_index"],
            "hua": [{"kind": kind,
                     "star": row["sihua"][kind]["star"],
                     "palace": row["sihua"][kind]["palace_name"] or "",
                     "branch": row["sihua"][kind]["branch"] or "",
                     "self_hua": bool(row["sihua"][kind]["self_hua"])}
                    for kind in HUA_ORDER],
        } for row in _engine_rows(chart_on)]
        assert _dump(view_on["flying"]["rows"]) == _dump(expected)

    def test_every_hua_has_star_and_landing_palace(self, view_on):
        """落宫要么是十二宫之一，要么是空串（引擎查不到就留空，不猜）。"""
        for row in view_on["flying"]["rows"]:
            for hua in row["hua"]:
                assert hua["star"]
                assert hua["palace"] in PALACE_NAMES or hua["palace"] == ""
                assert isinstance(hua["self_hua"], bool)

    def test_self_hua_is_a_geometric_marker(self, view_on, chart_on):
        """自化＝所化之星落回起化本宫。这条盘面事实必须原样到达视图。"""
        flags = [hua["self_hua"] for row in view_on["flying"]["rows"] for hua in row["hua"]]
        assert any(flags), "这张盘不可能一颗自化都没有（命宫丙干权天机即自化）"
        assert any(not flag for flag in flags)
        engine_flags = [row["sihua"][kind]["self_hua"]
                        for row in _engine_rows(chart_on) for kind in HUA_ORDER]
        assert flags == engine_flags

    def test_missing_stars_passed_through(self, view_on, chart_on):
        assert view_on["flying"]["missing_stars"] == \
            list(chart_on["flying"]["palace_sihua"]["missing_stars"])

    def test_view_never_recomputes(self, monkeypatch, chart_on):
        """把引擎的飞化函数换成"再调一次就炸"，视图仍须产出完整 12 行。

        这条比"数值一致"更硬：数值一致也可能是两边算出了同一个答案，
        而两处算法一旦在某个边界上分岔（比如星不在盘上时的处理），
        报告与盘面就会各说一套，且没有任何测试会红。
        """

        def boom(*args, **kwargs):
            raise AssertionError("视图层重新算了一遍飞化")

        import engine.ziwei.flying as flying_mod
        monkeypatch.setattr(flying_mod, "palace_sihua", boom)
        monkeypatch.setattr(flying_mod, "decadal_sihua", boom)
        view = ziwei_view(chart_on)
        assert len(view["flying"]["rows"]) == 12
        assert view["flying"]["decadal"]["nominal_age"] is not None


# ---------------------------------------------------------------- 大限那一层

class TestDecadalLayer:
    def test_carries_nominal_age_and_target_date(self, view_on, chart_on):
        """不传 limit 时引擎取「今日」虚岁所属大限——**随日期变**。

        界面必须能写出"这是按哪天、几岁算的"，否则明天复现不出来。
        """
        decadal = view_on["flying"]["decadal"]
        engine_limit = chart_on["flying"]["decadal_sihua"]["limit"]
        assert decadal["target_date"] == engine_limit["target_date"]
        assert decadal["nominal_age"] == engine_limit["nominal_age"]
        assert decadal["target_date"], "默认模式必须带目标日期"
        assert isinstance(decadal["nominal_age"], int)
        assert decadal["mode"] == "current"

    def test_carries_the_starting_palace_and_range(self, view_on, chart_on):
        decadal = view_on["flying"]["decadal"]
        engine = chart_on["flying"]["decadal_sihua"]
        assert decadal["range"] == list(engine["limit"]["range"])
        assert decadal["palace"] is not None
        assert decadal["palace"]["palace"] == engine["palace"]["name"]
        assert decadal["palace"]["stem"] == engine["palace"]["heavenly_stem"]
        assert decadal["palace"]["branch"] == engine["palace"]["branch"]

    def test_four_hua_match_the_engine(self, view_on, chart_on):
        engine = chart_on["flying"]["decadal_sihua"]["sihua"]
        expected = [{"kind": kind,
                     "star": engine[kind]["star"],
                     "palace": engine[kind]["palace_name"] or "",
                     "branch": engine[kind]["branch"] or "",
                     "self_hua": bool(engine[kind]["self_hua"])}
                    for kind in HUA_ORDER]
        assert _dump(view_on["flying"]["decadal"]["hua"]) == _dump(expected)

    def test_decadal_note_says_it_moves_with_the_date(self, view_on):
        note = view_on["flying"]["decadal_note"]
        assert "日期" in note and "变" in note, "必须写清这一层会随日期变"


# ---------------------------------------------------------------- 没有图层时

class TestWithoutLayer:
    def test_flying_view_returns_none(self, chart_off):
        assert _flying_view(chart_off) is None

    def test_ziwei_view_has_no_key(self, chart_off):
        assert "flying" not in ziwei_view(chart_off)

    @pytest.mark.parametrize("broken", [
        {},
        {"flying": None},
        {"flying": {}},
        {"flying": {"palace_sihua": {}}},
        {"flying": {"palace_sihua": {"palaces": []}}},
        {"flying": {"palace_sihua": {"palaces": [{"name": "命宫"}]}}},   # 缺 sihua
    ])
    def test_malformed_or_absent_layer_does_not_raise(self, broken):
        """半成品盘面也只能得到 None，不能把视图层炸掉——盘面缺一块不该 500。"""
        assert _flying_view(broken) is None

    def test_ziwei_view_of_bare_chart_does_not_raise(self):
        """连 `palaces` 都没有的盘：视图层照旧出空壳，飞化那层缺席。"""
        view = ziwei_view({"flying": {"palace_sihua": {"palaces": []}}})
        assert "flying" not in view


# ---------------------------------------------------------------- 文案红线

class TestCopy:
    """三件红线必须写在文案里，且文案里不许出现判词。"""

    def _texts(self, view_on) -> list[str]:
        flying = view_on["flying"]
        texts = [flying["sect_note"], flying["self_hua_note"],
                 flying["decadal_note"], flying["liunian_note"]]
        texts += [str(value) for value in flying["ruleset"].values()]
        texts += [str(item) for item in flying["decadal"]["warnings"]]
        texts += [row["palace"] + row["stem"] + hua["star"] + hua["palace"]
                  for row in flying["rows"] for hua in row["hua"]]
        return texts

    def test_no_judgment_words(self, view_on):
        """抠掉"判吉凶"这类否定短语后，文案里不许再有吉/凶/好/坏。

        为什么允许否定短语：红线本身就得写成"不判吉凶"，
        把整句禁掉等于逼界面隐瞒边界。
        """
        offenders = []
        for text in self._texts(view_on):
            stripped = text
            for phrase in NEGATION_PHRASES:
                stripped = stripped.replace(phrase, "")
            for char in JUDGMENT_CHARS:
                if char in stripped:
                    offenders.append(f"{char}：{text}")
        assert offenders == [], offenders

    def test_sect_note_draws_the_sect_boundary(self, view_on):
        note = view_on["flying"]["sect_note"]
        assert "飞星派" in note and "生年四化" in note and "三合派" in note
        assert "两套" in note, "必须写明这是两套读法"

    def test_self_hua_note_says_not_judged(self, view_on):
        note = view_on["flying"]["self_hua_note"]
        assert "自化" in note
        assert "几何标记" in note and "判吉凶" in note
        assert "向心" in note and "离心" in note, "未区分向心/离心必须说出来"

    def test_liunian_note_says_what_is_not_done(self, view_on):
        assert "流年" in view_on["flying"]["liunian_note"]
        assert "未做" in view_on["flying"]["liunian_note"]

    def test_ruleset_originals_are_passed_through(self, view_on, chart_on):
        """口径原文整段透出：界面折叠展示，不改写——改过就不是复现依据。"""
        expected = {k: v for k, v in chart_on["ruleset"].items() if k.startswith("flying_")}
        assert _dump(view_on["flying"]["ruleset"]) == _dump(expected)
        assert len(expected) == 5

    def test_no_unverified_source_words(self, view_on):
        for text in self._texts(view_on):
            for word in BANNED_SOURCE_WORDS:
                assert word not in text, f"文案里出现未经核校的说法：{word}"
