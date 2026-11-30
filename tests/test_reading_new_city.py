"""新收录的城市必须能真正排出三盘。

这是本次修复的**功能验收**：`景德镇`、`洛阳`、`东莞` 之类的城市过去直接失败，
现在要能走完"三盘合参"并产出 bazi / ziwei / astro 三张盘。

不复用 39 城做对照是故意的：39 城一直在硬编码表里，它们从来没坏过，
拿它们做验收等于没测到问题。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store, set_store


@pytest.fixture()
def client():
    store = Store(":memory:")
    set_store(store)
    with TestClient(create_app()) as c:
        c.store = store
        yield c
    set_store(None)


def parse_sse(body: str) -> list[dict]:
    events = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        etype = None
        data = None
        for line in block.split("\n"):
            if line.startswith("event: "):
                etype = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if etype:
            events.append({"type": etype, "data": data})
    return events


def slots_for(city: str) -> dict:
    return {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
            "time_precision": "L0", "gender": "male",
            "birthplace": city, "calendar_type": "solar"}


NEWLY_COVERED = ["景德镇", "洛阳", "东莞", "三亚", "绍兴"]


class TestNewlyCoveredCities:
    @pytest.mark.parametrize("city", NEWLY_COVERED)
    def test_three_charts_are_built(self, client, city):
        resp = client.post("/api/reading", json={"mode": "chart", "slots": slots_for(city)})
        assert resp.status_code == 200, f"{city} 仍被拦下"
        events = parse_sse(resp.text)
        kinds = {e["data"].get("kind") for e in events if e["type"] == "chart"}
        assert kinds == {"bazi", "ziwei", "astro"}, f"{city} 缺盘：{kinds}"

    def test_chart_endpoint_accepts_new_city(self, client):
        resp = client.post("/api/chart", json={"slots": slots_for("景德镇"),
                                               "kinds": ["bazi", "ziwei", "astro"]})
        assert resp.status_code == 200
        kinds = [item["kind"] for item in resp.json()]
        assert kinds == ["bazi", "ziwei", "astro"]

    def test_astro_uses_the_right_coordinates(self, client):
        """坐标不是"有就行"：景德镇在江西，上升度数必须与北京不同。"""
        jdz = client.post("/api/chart", json={"slots": slots_for("景德镇"),
                                              "kinds": ["astro"]}).json()[0]["chart"]
        bj = client.post("/api/chart", json={"slots": slots_for("北京"),
                                             "kinds": ["astro"]}).json()[0]["chart"]
        # 坐标来自行政区划表（AreaCity 官方中心点），不再是 GeoNames 的居民点坐标
        assert jdz["input"]["longitude"] == pytest.approx(117.1849, abs=1e-3)
        assert jdz["input"]["latitude"] == pytest.approx(29.2744, abs=1e-3)
        # 盘面里记的地名用中文（之前是 GeoNames 的罗马字 Jingdezhen）：
        # 报告是给中文用户看的，「景德镇」比 Jingdezhen 更能让人确认是不是出生的那个地方。
        assert jdz["input"]["place"] == "景德镇"
        # 同一时刻、相距 7 度经度：上升点必然落在不同的度数上
        assert jdz["angles"]["上升"]["deg_in_sign"] != pytest.approx(
            bj["angles"]["上升"]["deg_in_sign"], abs=1e-6)

    def test_true_solar_time_correction_applied(self, client):
        """有经度就该自动校正真太阳时——城市错了，四柱就可能错。"""
        bazi = client.post("/api/chart", json={"slots": slots_for("景德镇"),
                                               "kinds": ["bazi"]}).json()[0]["chart"]
        solar = bazi["solar_time"]
        assert solar["applied"] is True
        # 时区基准经度 = tz×15：夏令时 +09:00 → 135°E；
        # (117.2079-135)*4 ≈ -71.17 分（标准时 +08:00 时才是 -11.17 分）
        assert solar["longitude_correction_minutes"] == pytest.approx(-71.168, abs=0.1)
        assert any("真太阳时" in w for w in bazi["warnings"])