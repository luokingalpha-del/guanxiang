"""省市区三级行政区划（AreaCity）与「选到县」。

这一组测试的起点是一个真实的失败：用户填「新化县」排盘，界面回
「出生地「新化县」查不到可用坐标（经纬度）」。根因不是界面——
GeoNames 里**没有湖南娄底新化县这一条**（冷水江、涟源、双峰都有）。
所以这里的第一条断言就是「新化县必须能解出坐标」，不解释、不降级。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine.orchestrator import regions as regions_mod
from engine.orchestrator.slots import city_coords


@pytest.fixture(scope="module")
def countries() -> dict:
    payload = regions_mod.tree()
    assert payload["provinces"], "区划数据没加载到"
    return payload


@pytest.fixture()
def client():
    with TestClient(create_app()) as client:
        yield client


class TestCoverage:
    def test_xinhua_county_exists(self, countries):
        """用户实际踩到的那个县。它不在 GeoNames 里，只能靠这份。"""
        found = city_coords("新化县")
        assert found is not None
        assert found["label"] == "湖南省 娄底市 新化县"
        assert found["latitude"] == pytest.approx(27.7254, abs=1e-3)
        assert found["longitude"] == pytest.approx(111.3277, abs=1e-3)

    def test_all_three_levels_present(self, countries):
        provinces = countries["provinces"]
        assert len(provinces) == 34
        assert sum(len(p["cities"]) for p in provinces) > 350
        assert sum(len(c["counties"]) for p in provinces for c in p["cities"]) > 3000

    def test_county_names_keep_the_official_suffix(self, countries):
        """「新化县」不是「新化」：选到县要能让用户确认选对了。"""
        hunan = next(p for p in countries["provinces"] if p["name"] == "湖南省")
        loudi = next(c for c in hunan["cities"] if c["name"] == "娄底市")
        names = [county["name"] for county in loudi["counties"]]
        assert names == ["娄星区", "双峰县", "新化县", "冷水江市", "涟源市"]

    def test_every_county_has_a_pinyin_for_search(self, countries):
        missing = [county["name"] for p in countries["provinces"]
                   for c in p["cities"] for county in c["counties"]
                   if not county.get("pinyin")]
        assert len(missing) <= 5, f"拼音缺失过多，检索会退化：{missing[:5]}"


class TestResolve:
    def test_three_level_chain_is_unambiguous(self):
        found = regions_mod.resolve("湖南省 娄底市 新化县")
        assert found["matched_by"] == "chain"
        assert found["ambiguous"] == 0

    @pytest.mark.parametrize("text", ["江苏省昆山市", "江苏省 昆山市", "昆山", "昆山市"])
    def test_compact_and_loose_spellings_agree(self, text):
        """同一地名只能有一个答案：紧凑写法若解析不出来，会退到 GeoNames 拿到另一个坐标
        （实测差 2 公里）。这条就是防这个漂移。"""
        found = regions_mod.resolve(text)
        assert found, f"{text} 解不出"
        assert (found["latitude"], found["longitude"]) == pytest.approx(
            (31.385476, 120.980795), abs=1e-5)

    def test_city_prefix_without_province(self):
        """「娄底市新化县」：用户常常省掉省名。"""
        found = regions_mod.resolve("娄底市新化县")
        assert found["label"] == "湖南省 娄底市 新化县"

    def test_duplicate_names_are_counted_not_hidden(self):
        """朝阳区有 3 个（北京/长春/…）；不猜成"某地"，把同名数量交回去。"""
        found = regions_mod.resolve("朝阳区")
        assert found["label"].startswith("北京市")
        assert found["ambiguous"] >= 2

    def test_province_only_is_marked(self):
        """只给省名时坐标用的是省驻地，必须标出来。"""
        found = regions_mod.resolve("浙江省")
        assert found["approximate"] is False  # 省级自己就是匹配层
        assert found["matched_by"] == "province"

    def test_unknown_returns_empty_not_neighbour(self):
        assert regions_mod.resolve("不存在的地方") == {}

    def test_search_hits_pinyin(self):
        labels = [hit["label"] for hit in regions_mod.search("xinhua", 8)]
        assert any(label.endswith("新化县") for label in labels)

    def test_clear_cache_also_clears_the_index(self, monkeypatch, tmp_path):
        """回归：只清 `_payload` 会留下按空表建好的 `_index`，
        之后所有区划查询静默返回空（数据明明在），整站悄悄退化成 GeoNames。"""
        assert regions_mod.resolve("新化县")
        monkeypatch.setattr(regions_mod, "REGIONS_PATH", tmp_path / "缺失.json")
        regions_mod.clear_cache()
        assert regions_mod.resolve("新化县") == {}
        monkeypatch.undo()
        regions_mod.clear_cache()
        assert regions_mod.resolve("新化县"), "清缓存后必须能重新加载"


class TestApi:
    def test_regions_tree(self, client):
        resp = client.get("/api/regions")
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["source"]["license"] == "MIT"
        assert len(payload["provinces"]) == 34

    def test_places_prefers_regions_with_chain_labels(self, client):
        resp = client.get("/api/places", params={"q": "新化"})
        items = resp.json()["items"]
        assert items[0]["label"] == "湖南省 娄底市 新化县"
        assert items[0]["source"] == "regions"

    def test_places_still_answers_pinyin_through_geonames(self, client):
        resp = client.get("/api/places", params={"q": "jingdezhen"})
        items = resp.json()["items"]
        assert items, "拼音检索没了：GeoNames 那条路断了"
        assert any(item["source"] == "geonames" for item in items)

    def test_chart_accepts_a_county_name(self, client):
        """端到端：新化县要能排出星盘（有经纬度），不再停在"查不到坐标"。"""
        resp = client.post("/api/chart", json={
            "slots": {"birth_date": "1995-08-12", "hour": 6, "minute": 40,
                      "time_precision": "L0", "gender": "female",
                      "birthplace": "新化县", "calendar_type": "solar"},
            "kinds": ["astro"],
        })
        assert resp.status_code == 200, resp.text
        astro = resp.json()[0]["chart"]
        assert astro["input"]["longitude"] == pytest.approx(111.3277, abs=1e-3)
        assert astro["input"]["place"] == "新化县"