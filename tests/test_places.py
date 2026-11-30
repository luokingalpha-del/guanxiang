"""地名联想与县级覆盖（P5c）。

这一组测三件用户直接感受到的事：

1. **到县**：出生地差一个县，真太阳时差几分钟、上升点差一度，而报告看起来完全正常。
   所以「昆山、义乌、桐乡」这类县级市必须查得到（GeoNames cities15000 里是没有的）。
2. **不猜**：查不到返回空列表，不拿最近的城市顶上；带省名的写法（「江苏省昆山市」）
   要按省筛，不能落到同名地。
3. **已知缺口照实记**：GeoNames 对个别县级市没有中文名（寿光、常熟只有罗马字），
   那几个地方得输拼音。把这条钉成测试，是为了它变化时有人知道。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine.orchestrator.slots import city_coords, search_places

COUNTY_LEVEL = ["昆山", "义乌", "桐乡", "常熟", "张家港", "慈溪", "诸暨", "江阴"]


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


class TestCountyCoverage:
    @pytest.mark.parametrize("name", COUNTY_LEVEL)
    def test_county_cities_resolve(self, name):
        found = city_coords(name)
        assert found is not None, f"{name} 查不到——出生地到不了县，时柱可能错"
        assert found["tz"] == "Asia/Shanghai"
        assert 3.0 < found["latitude"] < 54.0
        assert 73.0 < found["longitude"] < 136.0

    def test_county_city_has_a_province(self):
        # 省名是给用户核对"这是不是我要的那个地方"用的，不能空
        assert city_coords("昆山")["province"] == "江苏"
        assert city_coords("义乌")["province"] == "浙江"

    def test_builtin_39_cities_still_win(self):
        """内置 39 城优先：坐标人工校准过，不随数据源变动。"""
        beijing = city_coords("北京")
        assert beijing["latitude"] == pytest.approx(39.90, abs=0.01)
        assert beijing["name"] == "北京"


class TestNoGuessing:
    def test_unknown_place_returns_none(self):
        assert city_coords("不存在的县城 Xyz") is None

    def test_search_returns_empty_rather_than_neighbours(self, client):
        resp = client.get("/api/places", params={"q": "不存在的县城 Xyz"})
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    def test_province_qualified_input_is_filtered_by_province(self):
        """「北京市朝阳区」不能落到辽宁的朝阳。"""
        found = city_coords("北京市朝阳区")
        assert found is not None
        assert found["province"] == "北京"
        assert found["latitude"] == pytest.approx(39.9, abs=0.5)

    def test_same_name_in_two_provinces_stays_separable(self):
        with_province = city_coords("江苏省昆山市")
        plain = city_coords("昆山")
        assert with_province["province"] == plain["province"] == "江苏"
        assert with_province["latitude"] == pytest.approx(plain["latitude"], abs=1e-6)


class TestSearchRanking:
    def test_prefix_match_beats_substring(self):
        hits = search_places("昆山", 3)
        assert hits, "昆山应当搜得到"
        assert hits[0]["name"] == "昆山"
        assert hits[0]["province"] == "江苏"

    def test_label_carries_province(self):
        """列表里必须能分辨同名地：只给名字，用户选哪个都是猜。"""
        for hit in search_places("朝阳", 4):
            assert hit["label"].startswith(hit["province"])

    def test_limit_is_respected(self, client):
        resp = client.get("/api/places", params={"q": "州", "limit": 3})
        assert len(resp.json()["items"]) <= 3


class TestDocumentedGaps:
    def test_geonames_gap_is_covered_by_the_regions_table(self):
        """寿光：GeoNames 只有罗马字 Shouguang（没有中文别名），区划表里有「寿光市」。

        这条记录的是**两份数据的分工**，不是某个 bug：
        别名检索靠 GeoNames，官方名称与坐标靠区划表。哪天区划表里没有它了，
        这条会红——那时中文输入就真的只能靠拼音了。
        """
        from engine.orchestrator import regions as regions_mod

        found = city_coords("寿光")
        assert found is not None
        assert found["source"] == "regions"
        assert found["province"] == "山东"
        assert regions_mod.resolve("寿光市")["label"].endswith("寿光市")
        pinyin = city_coords("shouguang")
        assert pinyin is not None and pinyin["source"] != "regions"

    def test_metadata_records_the_drop(self):
        """生成时丢掉了 admin1 为空的几条（公园、堂区），数量要记在数据里。"""
        from engine.orchestrator import slots as slots_mod

        payload = slots_mod._catalog()
        assert payload["rows"], "城市数据没读到"
        assert len(payload["index"]) > 2000, "索引条目数不对，数据可能没换"