"""录入页右侧「实时四柱」依赖的接口契约。

前端 `web/components/LiveBazi.tsx` 每次改动都 POST `/api/chart`（kinds=["bazi"]），
只在日期 + 时刻 + 性别齐全时发。这里钉住它的三条前提：

1. 不填出生地也能排（八字不靠经纬度，只少了真太阳时校正）；
2. 时辰未知（L3）返回三柱 + `missing_hour`，不是报错；
3. 同一份输入连续请求结果一致——预览会反复请求，排盘不能带随机性。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


@pytest.fixture()
def client():
    with TestClient(create_app()) as client:
        yield client


def slots(**overrides):
    base = {"birth_date": "1990-05-20", "hour": 6, "minute": 30,
            "time_precision": "L0", "gender": "male",
            "birthplace": None, "calendar_type": "solar", "is_leap_month": False}
    base.update(overrides)
    return base


def bazi_of(client, **overrides) -> dict:
    resp = client.post("/api/chart", json={"slots": slots(**overrides), "kinds": ["bazi"]})
    assert resp.status_code == 200, resp.text
    return resp.json()[0]


class TestLivePreviewContract:
    def test_no_birthplace_still_returns_four_pillars(self, client):
        """只填日期 + 时刻 + 性别就能看到四柱——这是实时预览的最低要求。"""
        view = bazi_of(client)["view"]
        assert view["missing_hour"] is False
        assert [p["ganzhi"] for p in view["pillars"]] == ["庚午", "辛巳", "乙酉", "己卯"]
        assert view["pillars"][3]["label"] == "时柱"

    def test_preview_says_the_truth_about_missing_place(self, client):
        """没经纬度就没有真太阳时校正：接口必须把这件事写出来，不能让界面自己编。"""
        chart = bazi_of(client)
        assert chart["place"]["resolved"] is False
        assert chart["chart"]["solar_time"]["applied"] is False

    def test_lunar_date_with_hour_still_gets_the_fourth_pillar(self, client):
        """用户实测那条路径：农历生日 + 填了 06:30 → 必须四柱，不许按"缺时刻"走。

        这条曾经被前端的状态矛盾吃掉：填了时刻、又点过「时辰未知」，
        发出去就是 L3，右栏显示「时辰未提供」。引擎侧一直是好的，
        所以这里钉的是"给了 hour + L0 就一定有四柱"，前端那条规则由
        `_tools/check_birth.mjs` 守。
        """
        row = bazi_of(client, birth_date="1997-09-09", hour=6, minute=30,
                      time_precision="L0", calendar_type="lunar")
        view = row["view"]
        assert view["missing_hour"] is False
        assert [p["label"] for p in view["pillars"]] == ["年柱", "月柱", "日柱", "时柱"]
        assert view["pillars"][3]["zhi"] == "卯"
        # 农历 → 公历的换算必须留痕：界面上要能看见"9 月 9 日是农历，换成了哪天"
        assert any("换算" in note for note in row.get("warnings", [])), row.keys()

    def test_unknown_hour_degrades_to_three_pillars(self, client):
        """点了「时辰未知」照样排：三柱 + missing_hour，而不是 422。"""
        view = bazi_of(client, hour=None, time_precision="L3")["view"]
        assert view["missing_hour"] is True
        assert len(view["pillars"]) == 3

    def test_hour_change_actually_changes_the_pillar(self, client):
        """预览的意义就在这里：06:30 → 07:30 跨时辰，时柱必须换。"""
        early = bazi_of(client, hour=6, minute=30)["view"]["pillars"][3]["ganzhi"]
        late = bazi_of(client, hour=7, minute=30)["view"]["pillars"][3]["ganzhi"]
        assert early != late

    def test_with_birthplace_the_correction_is_applied(self, client):
        """填了出生地就要做真太阳时校正——这是预览里会显示坐标的原因。"""
        chart = bazi_of(client, birthplace="乌鲁木齐")
        assert chart["place"]["resolved"] is True
        assert chart["chart"]["solar_time"]["applied"] is True

    def test_repeated_requests_are_identical(self, client):
        """预览会反复请求同一份输入；排盘一旦带随机性，四柱就会自己变。"""
        first = bazi_of(client)
        second = bazi_of(client)
        assert first["view"] == second["view"]

    def test_gender_is_required_and_not_guessed(self, client):
        """缺性别时不许默认一个：大运顺逆按性别定，默认等于替用户选了一个盘。"""
        body = {"slots": slots(gender=""), "kinds": ["bazi"]}
        resp = client.post("/api/chart", json=body)
        assert resp.status_code == 422
        assert "性别" in resp.text
