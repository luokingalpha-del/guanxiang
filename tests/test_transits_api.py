"""`POST /api/astro/transits` 的接口契约。

这一组守五件事（都在路由层，不碰引擎内部）：

1. **响应就是引擎输出**：直接拿 `transits()` 的返回值比整份 body。路由层若改名、
   裁剪或重算（四舍五入、删警告、targets→points），界面上显示的数字与证据链上的
   数字就是两份东西，而这类分叉肉眼不可见。
2. **缺省 `when` 可用**，且走"带时区的此刻"这条路（`tz_source=embedded`）：
   这时不该出现那条"可能差 1 小时"的退化警告——现在几点钟不需要猜。
3. **输入问题一律 4xx**，不是 500。本仓库的统一契约是 422（`api/main.py`
   的 `chart_input_error` 处理器），所以这里断的是"4xx 且带 code/message"，
   而不是另造一个 400 出口。
4. **时区退化警告是条件的**：不给 `tz_offset_minutes` 时出现、给了就不出现。
   这条警告是这一层最重要的不确定性说明，不许被吞也不许无差别常驻。
5. **`ruleset` 15 键原样透出**：前端要逐键展示口径，少一个键就等于口径被吞。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from api.deps import get_engines
from api.main import create_app
from engine.astro.transits import SLOW_PLANETS, transits
from engine.orchestrator.slots import Slots

BIRTH = {"birth_date": "1990-05-20", "hour": 14, "minute": 30, "time_precision": "L0",
         "gender": "male", "birthplace": "北京", "calendar_type": "solar"}
WHEN = "2026-03-01 12:00"

# 引擎自己产这条警告（engine/astro/transits.py::_resolve_offset）；
# 断言它的**特征短语**而不是整句，免得改措辞时测试变成复读机。
DEGRADED_TZ = "可能差 1 小时"


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as c:
        yield c


def _json(value):
    """引擎输出 → JSON 形状（元组变数组、浮点走 repr）。response_model 也做同样的事。"""
    return json.loads(json.dumps(value, ensure_ascii=False))


def _engine_expected(when=WHEN, **kwargs) -> dict:
    """照路由的同一条路排出本命盘，再算行运——不在测试里重写一遍路由逻辑。"""
    slots = Slots(**{k: v for k, v in BIRTH.items()
                     if k in ("birth_date", "hour", "minute", "time_precision",
                              "gender", "birthplace", "calendar_type")})
    natal = get_engines().build("astro", slots)
    return _json(transits(natal, when, **kwargs))


def _post(client, **extra):
    return client.post("/api/astro/transits", json={"slots": BIRTH, "when": WHEN, **extra})


# ---------------------------------------------------------------- 结构与引擎一致

class TestMatchesEngine:
    def test_body_equals_engine_output(self, client):
        resp = _post(client)
        assert resp.status_code == 200, resp.text
        assert resp.json() == _engine_expected()

    def test_top_level_keys_are_not_renamed(self, client):
        body = _post(client).json()
        assert set(body) == set(_engine_expected()), sorted(body)
        assert body["transit_source"] == "engine"
        assert body["layer"] == "position"

    def test_five_slow_planets_in_engine_order(self, client):
        planets = _post(client).json()["planets"]
        assert [row["name"] for row in planets] == list(SLOW_PLANETS)
        for row in planets:
            # 位置层要能当场核对：星座 + 度数 + 落本命第几宫 + 顺逆，缺一项就退回"信我"
            assert row["sign"] and 0.0 <= row["deg_in_sign"] < 30.0
            assert 1 <= row["house"] <= 12
            assert row["retrograde"] is (row["speed"] < 0)

    def test_natal_points_are_a_readable_table(self, client):
        """本命关键点要能被单独读懂（上升/天顶 + 十行星），不必回本命盘页面。"""
        targets = _post(client).json()["targets"]
        names = [row["name"] for row in targets]
        assert len(targets) == 13, names
        assert {"上升", "天顶"} <= set(names)
        assert sum(1 for row in targets if row["kind"] == "planet") == 10
        for row in targets:
            assert row["sign"] and row["kind"] in ("planet", "node", "angle")

    def test_aspects_carry_phase_and_orb(self, client):
        aspects = _post(client).json()["aspects"]
        assert aspects, "北京 1990-05-20 的盘在 2026-03-01 应当有成相的行（否则测试前提就错了）"
        for row in aspects:
            assert row["transit"] in SLOW_PLANETS
            assert row["phase"] in ("入相", "出相", "unknown")
            assert row["orb"] <= row["orb_limit"]
            # unknown 是"变化极小，不判"，不许被默认成入相
            if row["applying"] is None:
                assert row["phase"] == "unknown"
            else:
                assert row["phase"] == ("入相" if row["applying"] else "出相")

    def test_two_calls_are_identical(self, client):
        assert _post(client).json() == _post(client).json()


# ---------------------------------------------------------------- 缺省 when

class TestDefaultWhen:
    def test_omitted_when_uses_now_with_an_exact_offset(self, client):
        body = client.post("/api/astro/transits", json={"slots": BIRTH}).json()
        when = body["when"]
        assert when["date_only"] is False
        # 带时区的此刻：偏移由系统时区库给，不是"按地名推断"
        assert when["tz_source"] == "embedded"
        assert len(body["planets"]) == len(SLOW_PLANETS)
        stamps = body["warnings"]
        assert not any(DEGRADED_TZ in item for item in stamps), (
            "缺省 when 是绝对时刻，不该带「可能差 1 小时」这条退化警告")

        # 与真实时间对齐（宽松 10 分钟：跑测试的机器可能慢，但不能慢到换一天）
        utc = datetime.strptime(when["utc"], "%Y-%m-%d %H:%M")
        drift = abs((datetime.now(timezone.utc).replace(tzinfo=None) - utc).total_seconds())
        assert drift < 600, f"缺省 when 与当前时间差了 {drift:.0f} 秒"

    def test_empty_string_is_treated_as_now(self, client):
        body = client.post("/api/astro/transits", json={"slots": BIRTH, "when": ""}).json()
        assert body["when"]["tz_source"] == "embedded"

    def test_date_only_when_means_local_noon(self, client):
        body = _post(client, when="2026-03-01").json()
        assert body["when"]["date_only"] is True
        assert body["when"]["local"] == "2026-03-01 12:00"
        assert body["planets"] == _engine_expected("2026-03-01")["planets"]


# ---------------------------------------------------------------- 时区退化警告

class TestTransitTimezone:
    """行运时刻的偏移必须按**行运日期**解，不能沿用出生那一刻的偏移。

    这两条是根因修掉之后的形状（`engine/astro/engine.py::_require_place` 现在把 IANA
    区名带进 `input`，行运层因此走得到 IANA 分支）：
    - 北京出生、行运取 2026-03-01：出生时 +540（1990 年夏令时），行运时 +480，
      `utc` 必须是 04:00 而不是 03:00；
    - 区名缺失（直接调引擎、`input` 里没有 `tz`）时，退化路径与它的警告仍原样保留，
      由 `tests/test_astro_transits.py` 覆盖——本类只负责证明接口这一侧不再撞上它。
    写这条时特意保留了一条"出生偏移 ≠ 行运偏移"的断言：如果哪天有人图省事把
    `natal_input["tz_offset_minutes"]` 当行运偏移用，这里会红。
    """

    def test_offset_is_resolved_for_the_transit_date_not_birth(self, client):
        body = _post(client).json()
        assert body["when"]["tz_source"] == "iana"
        assert body["when"]["tz_offset_minutes"] == 480
        assert body["when"]["utc"] == "2026-03-01 04:00"
        assert not any(DEGRADED_TZ in item for item in body["warnings"]), body["warnings"]

    def test_birth_offset_and_transit_offset_really_differ(self, client):
        slots = Slots(**{k: v for k, v in BIRTH.items()
                         if k in ("birth_date", "hour", "minute", "time_precision",
                                  "gender", "birthplace", "calendar_type")})
        natal = get_engines().build("astro", slots)
        assert natal["input"]["tz_offset_minutes"] == 540
        assert natal["input"]["tz"] == "Asia/Shanghai"
        assert _post(client).json()["when"]["tz_offset_minutes"] == 480

    def test_warning_disappears_with_explicit_offset(self, client):
        body = _post(client, tz_offset_minutes=480).json()
        assert body["when"]["tz_source"] == "explicit"
        assert body["when"]["utc"] == "2026-03-01 04:00"
        assert not any(DEGRADED_TZ in item for item in body["warnings"]), body["warnings"]

    def test_warning_is_a_separate_layer_not_inside_ruleset(self, client):
        body = _post(client).json()
        assert isinstance(body["warnings"], list)
        assert all(isinstance(item, str) for item in body["warnings"])
        assert not any(DEGRADED_TZ in item for item in body["ruleset"]["not_computed"])


# ---------------------------------------------------------------- 口径原样透出

class TestRuleset:
    def test_all_fifteen_keys_are_passed_through(self, client):
        ruleset = _post(client).json()["ruleset"]
        expected = _engine_expected()["ruleset"]
        assert len(ruleset) == 15, sorted(ruleset)
        assert ruleset == expected
        assert ruleset["engine"] == "astro-transits"

    def test_boundary_list_is_not_truncated(self, client):
        ruleset = _post(client).json()["ruleset"]
        assert len(ruleset["not_computed"]) >= 3
        assert list(ruleset["not_computed"]) == list(_engine_expected()["ruleset"]["not_computed"])
        joined = "".join(ruleset["not_computed"])
        assert "事件预测" in joined

    def test_note_states_the_product_boundary(self, client):
        body = _post(client).json()
        assert "位置层" in body["note"] and "不含事件预测" in body["note"]


# ---------------------------------------------------------------- 输入校验

class TestInvalidInput:
    def _assert_client_error(self, resp, *, contract: bool = True):
        assert 400 <= resp.status_code < 500, f"{resp.status_code}: {resp.text}"
        payload = resp.json()
        if contract:
            assert payload.get("code") and payload.get("message"), payload
        assert "Traceback" not in resp.text

    def test_unparsable_when(self, client):
        resp = _post(client, when="下周三")
        self._assert_client_error(resp)
        assert "when" in resp.text or "时刻" in resp.text

    def test_offset_out_of_range(self, client):
        self._assert_client_error(_post(client, tz_offset_minutes=999))

    def test_missing_birth_date(self, client):
        bad = {k: v for k, v in BIRTH.items() if k != "birth_date"}
        self._assert_client_error(
            client.post("/api/astro/transits", json={"slots": bad, "when": WHEN}))

    def test_missing_gender(self, client):
        bad = {k: v for k, v in BIRTH.items() if k != "gender"}
        resp = client.post("/api/astro/transits", json={"slots": bad, "when": WHEN})
        self._assert_client_error(resp)
        assert "性别" in resp.text

    def test_unknown_birthplace(self, client):
        bad = {**BIRTH, "birthplace": "火星城"}
        self._assert_client_error(
            client.post("/api/astro/transits", json={"slots": bad, "when": WHEN}))

    def test_unknown_hour_is_refused_not_guessed(self, client):
        """本命盘少了时刻就没有上升点与宫位，行运的"落第几宫"也就无从谈起。"""
        bad = {**BIRTH, "hour": None, "time_precision": "L3"}
        self._assert_client_error(
            client.post("/api/astro/transits", json={"slots": bad, "when": WHEN}))

    def test_slots_must_be_an_object(self, client):
        """`slots` 不是对象时由 Pydantic 拦下（框架形状 `detail`）。

        这里只断 4xx：请求体类型错误走的是 FastAPI 的 RequestValidationError，
        全仓库端点（`/api/chart`、`/api/synastry`）都用同一个框架形状。
        若要把它也收进 `code/message` 契约，得在 `api/main.py` 加一个全局处理器——
        那是全端点行为变更，不在这个端点里顺手做（见回报里列的待拍板项）。
        """
        self._assert_client_error(
            client.post("/api/astro/transits", json={"slots": "1990-05-20"}),
            contract=False)

    def test_unknown_field_is_ignored_not_fatal(self, client):
        """出生信息按白名单取字段（同 /api/chart）：多带的键不参与排盘，也不报错。"""
        resp = _post(client, slots={**BIRTH, "nickname": "某某"})
        assert resp.status_code == 200, resp.text
