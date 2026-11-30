"""「这张盘按哪个地方、按什么口径算的」必须在接口里可见。

这一组来自一次同类问题排查（见 `docs/39-同类问题排查.md`）：
数据出错或口径不同时，**盘照样算得出来**，只是算的是另一个东西。
这类失败不会报错，只会让用户觉得"这盘怎么不像我"。所以凡是"算得出来但可能不是你想的"，
都要在返回里显式写出来：

- 出生地解析失败 → 八字缺真太阳时、星盘算不了（以前只有 astro 报错，八字静默按钟表时间算）
- 出生地按上级驻地估算 → 差几十公里
- 同名地（开平：河北唐山 / 广东江门）→ 差 17 个经度，时柱差一小时
- 晚子时口径、闰月归属、真太阳时精度 → 引擎一直在产 warnings，界面从没显示
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


@pytest.fixture()
def client():
    with TestClient(create_app()) as client:
        yield client


def slots(birthplace: str | None, hour: int = 6, minute: int = 40) -> dict:
    return {"birth_date": "1995-08-12", "hour": hour, "minute": minute,
            "time_precision": "L0", "gender": "female",
            "birthplace": birthplace, "calendar_type": "solar"}


def chart_of(client, birthplace: str | None, kinds=("bazi",), **kwargs) -> dict:
    resp = client.post("/api/chart", json={"slots": slots(birthplace, **kwargs),
                                           "kinds": list(kinds)})
    assert resp.status_code == 200, resp.text
    return resp.json()[0]


class TestPlaceNote:
    def test_resolved_place_carries_the_chain_and_coords(self, client):
        place = chart_of(client, "新化县")["place"]
        assert place["resolved"] is True
        assert place["label"] == "湖南省 娄底市 新化县"
        assert place["latitude"] == pytest.approx(27.7254, abs=1e-3)
        assert place["approximate"] is False
        assert place["source"] == "regions"

    def test_missing_place_is_explicit_not_silent(self, client):
        """以前：八字静默按钟表时间算（少了真太阳时），界面上什么提示都没有。"""
        place = chart_of(client, "查无此地")["place"]
        assert place["resolved"] is False
        assert "查不到" in place["reason"]
        assert "真太阳时" in place["consequence"]

    def test_ambiguous_name_tells_the_other_candidate(self, client):
        """「开平」= 河北唐山开平区 还是 广东江门开平市？差 17 个经度。"""
        place = chart_of(client, "开平")["place"]
        assert place["ambiguous"] == 2
        assert any("开平市" in item for item in place["alternatives"])

    def test_approximate_flag_survives_the_api(self, client):
        """台湾区县没有中心点，坐标退回市驻地——必须带出来，不能装成县驻地。"""
        astro = chart_of(client, "台北市 大安区", kinds=("astro",))
        place = astro["place"]
        assert place["approximate"] is True
        assert place["label"].endswith("大安区")

    def test_every_kind_reports_the_same_place(self, client):
        rows = client.post("/api/chart", json={"slots": slots("昆山"),
                                               "kinds": ["bazi", "ziwei", "astro"]}).json()
        labels = {row["place"]["label"] for row in rows}
        assert labels == {"江苏省 苏州市 昆山市"}, "同一请求的三张盘按不同的地方算"


class TestWarnings:
    def test_late_zi_warning_reaches_the_client(self, client):
        """晚子时口径（日柱取当日、时干按次日）是引擎的口径选择，用户有权知道。"""
        row = chart_of(client, "北京", hour=23, minute=30)
        assert any("23:00" in item for item in row["warnings"])

    def test_lunar_input_message_does_not_mix_the_two_calendars(self, client):
        """回归：这条文案曾经把**公历日**写成农历日
        （输入农历五月廿五 → "农历5月15日已换算为公历 2020-07-15"，两个 15 一个是公历日）。
        """
        resp = client.post("/api/chart", json={
            "slots": {**slots("北京"), "birth_date": "2020-05-25", "calendar_type": "lunar"},
            "kinds": ["bazi"]})
        assert resp.status_code == 200, resp.text
        text = next(item for item in resp.json()[0]["warnings"] if "已换算为公历" in item)
        assert "农历5月25日" in text
        assert "2020-07-15" in text

    def test_leap_month_can_be_expressed_and_matters(self, client):
        """2020 有闰四月：不传 is_leap_month 会按普通四月算，差 30 天、月柱整整差一位。

        以前链路里没有这个字段（Slots / FIELDS / UI 都没有），
        闰月出生的人只能填公历，或者填农历然后拿到一张错盘——而且是静默的。
        """
        plain = client.post("/api/chart", json={
            "slots": {**slots("北京"), "birth_date": "2020-04-25", "calendar_type": "lunar"},
            "kinds": ["bazi"]}).json()[0]["chart"]
        leap = client.post("/api/chart", json={
            "slots": {**slots("北京"), "birth_date": "2020-04-25", "calendar_type": "lunar",
                      "is_leap_month": True},
            "kinds": ["bazi"]}).json()[0]["chart"]
        assert leap["calendar"]["is_leap_month"] is True
        assert leap["calendar"]["lunar_month"] == -4
        assert leap["pillars"]["month"]["ganzhi"] != plain["pillars"]["month"]["ganzhi"]
        assert any("闰月归属口径" in item for item in leap["warnings"])

    def test_nonexistent_leap_month_is_refused_not_guessed(self, client):
        """2020 的闰月是四月，写闰五月必须报错，不能悄悄按五月算。"""
        resp = client.post("/api/chart", json={
            "slots": {**slots("北京"), "birth_date": "2020-05-25", "calendar_type": "lunar",
                      "is_leap_month": True},
            "kinds": ["bazi"]})
        assert resp.status_code == 422
        assert "闰月" in resp.text

    def test_warnings_default_to_empty_list(self, client):
        row = chart_of(client, "北京", hour=10, minute=0)
        assert isinstance(row["warnings"], list)