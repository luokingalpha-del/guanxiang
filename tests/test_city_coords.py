"""城市坐标表：数据完整性 + 查表行为。

两条被守住的规矩：

1. **数据可追溯**：`engine/data/cities.json` 由 `scripts/gen_cities.py` 从 GeoNames 生成，
   每条都有 `geonameid`，可以去 geonames.org 核对。测试不许出现"看起来对"的坐标。
2. **39 城不许漂**：`CITY_COORDS` 是实测校准过的一组（北京 39.90/116.41 等），
   换数据源时这些值必须原样保留——它们决定参考盘（1990-05-20 14:30 北京）的结论。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.orchestrator import slots as slots_mod
from engine.orchestrator.slots import CITY_COORDS, city_coords

DATA = Path(__file__).resolve().parent.parent / "engine" / "data" / "cities.json"


@pytest.fixture(scope="module")
def payload() -> dict:
    assert DATA.exists(), "缺少 engine/data/cities.json：先跑 scripts/gen_cities.py"
    return json.loads(DATA.read_text(encoding="utf-8"))


class TestTableIntegrity:
    def test_source_is_recorded(self, payload):
        """许可证与来源必须写在数据里，不能只写在文档里。"""
        source = payload["source"]
        assert source["license"] == "CC BY 4.0"
        assert "geonames.org" in source["attribution"]
        assert source["dataset"].startswith("GeoNames")

    def test_table_is_not_tiny(self, payload):
        """曾经只有 39 城，导致全国绝大多数城市排不了盘。"""
        assert len(payload["cities"]) > 1000

    def test_every_row_is_complete(self, payload):
        for city in payload["cities"]:
            assert isinstance(city["id"], int) and city["id"] > 0
            assert city["aliases"], f"{city['name']} 没有别名，等于查不到"
            assert -90 <= city["lat"] <= 90, city["name"]
            assert -180 <= city["lon"] <= 180, city["name"]
            assert city["tz"] in payload["tz_offsets"], city["name"]

    def test_ids_are_unique(self, payload):
        ids = [city["id"] for city in payload["cities"]]
        assert len(ids) == len(set(ids))

    def test_all_offsets_are_utc8(self, payload):
        """只收了中国与港澳台：全是 UTC+8 且无夏令时，偏移才能钉死。"""
        assert set(payload["tz_offsets"].values()) == {480}


class TestVerifiedCitiesAreFrozen:
    """39 城是实测校准值，换数据源不许改动。"""

    @pytest.mark.parametrize("name,expected", [
        ("北京", (39.90, 116.41)),
        ("上海", (31.23, 121.47)),
        ("拉萨", (29.65, 91.14)),
        ("乌鲁木齐", (43.83, 87.62)),
        ("台北", (25.03, 121.57)),
    ])
    def test_coords_unchanged(self, name, expected):
        assert CITY_COORDS[name] == expected

    def test_table_size_unchanged(self):
        assert len(CITY_COORDS) == 39


class TestLookup:
    def test_verified_city_wins_over_dataset(self):
        """北京在 39 城里是 116.41；GeoNames 给的是 116.3972 —— 以实测值优先。

        时区只给 IANA 区名，不给固定偏移：中国 1986–1991 有夏令时，
        偏移必须按出生日期算（engine/common/timezone.py）。
        """
        place = city_coords("北京")
        assert place == {"name": "北京", "latitude": 39.90, "longitude": 116.41,
                         "tz": "Asia/Shanghai", "source": "curated"}

    def test_city_suffix_is_stripped(self):
        assert city_coords("北京市")["latitude"] == 39.90
        assert city_coords("香港特别行政区")["name"] == "香港"

    def test_city_only_in_dataset(self):
        """景德镇曾是典型的失败输入。

        坐标来源已从 GeoNames 换成行政区划表（AreaCity，官方中心点）：
        两者差约 2 公里（29.2947 vs 29.2744），对时柱没有影响，但**同一地名只能有一个答案**，
        所以以区划表为准（它给的是市驻地中心点，且能一路到区县）。
        """
        place = city_coords("景德镇")
        assert place is not None
        assert place["source"] == "regions"
        assert place["latitude"] == pytest.approx(29.2744, abs=1e-4)
        assert place["longitude"] == pytest.approx(117.1849, abs=1e-3)
        assert place["tz"] == "Asia/Shanghai"

    def test_dataset_suffix_variant(self):
        """带「市」的写法要能落到同一条目上。

        断言写坐标写省名、不写 `name`：`name` 回显的是**用户自己写的那个写法**
        （写「洛阳市」就显示「洛阳市」），换成罗马字反而让人以为查错了地方。
        """
        found = city_coords("洛阳市")
        assert found["province"] == "河南"
        assert found["latitude"] == pytest.approx(34.6197, abs=1e-3)

    def test_ascii_name_works(self):
        assert city_coords("beijing") is not None
        assert city_coords("Jingdezhen") is not None

    @pytest.mark.parametrize("bad", ["", "   ", None, "火星城", "Atlantis"])
    def test_unknown_is_none_not_crash(self, bad):
        assert city_coords(bad) is None

    def test_missing_dataset_degrades_to_verified_only(self, monkeypatch):
        """数据文件缺失时不能整站崩：退回 39 城，查不到的仍返回 None。"""
        from engine.orchestrator import regions as regions_mod

        # 两份地理数据同时缺失：这才是"数据文件没带上"的真实样子
        monkeypatch.setattr(slots_mod, "_CITIES_PATH", Path("不存在.json"))
        monkeypatch.setattr(regions_mod, "REGIONS_PATH", Path("不存在.json"))
        slots_mod.clear_city_cache()
        regions_mod.clear_cache()
        try:
            assert city_coords("北京") is not None
            assert city_coords("景德镇") is None
        finally:
            slots_mod.clear_city_cache()
            regions_mod.clear_cache()