"""星座合盘：两个太阳星座的交叉事实。

和生辰合盘（test_synastry.py）分开测，因为**它们承诺的内容不一样**：
那边能算跨盘相位、宫位互看；这边只有星座距离、元素、形态、阴阳。
这里钉四件事：

1. 距离与相位是纯查表，同样的输入永远同样的输出；
2. 相位按整格（30°）算，没有容许度——1 格与 11 格都"无相位"，不是"擦边";
3. 自合（同一个星座）也是合法输入，且必须落到 0 格 / 合相 / 同元素；
4. 仍然没有分数，理由写在 `score_absent_reason` 里。
"""

from __future__ import annotations

import itertools

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engine.synastry.zodiac import (
    ANGLE_TO_ASPECT,
    ORDER,
    build_zodiac_synastry,
    summary_line,
)


class TestDeterminism:
    def test_same_input_same_output(self):
        first = build_zodiac_synastry("白羊", "天秤")
        second = build_zodiac_synastry("白羊", "天秤")
        assert first == second

    def test_no_clock_dependency(self, monkeypatch):
        import datetime as _dt

        class FrozenDate(_dt.date):
            @classmethod
            def today(cls):
                return cls(1999, 1, 1)

        monkeypatch.setattr(_dt, "date", FrozenDate)
        assert build_zodiac_synastry("白羊", "天秤")["distance"]["steps"] == 6


class TestGeometry:
    @pytest.mark.parametrize("a,b,steps,aspect", [
        ("白羊", "天秤", 6, "对分"),
        ("白羊", "狮子", 4, "三分"),
        ("白羊", "巨蟹", 3, "四分"),
        ("白羊", "双子", 2, "六分"),
        ("白羊", "金牛", 1, "无"),
        ("白羊", "白羊", 0, "合相"),
        ("双鱼", "白羊", 1, "无"),
    ])
    def test_forward_distance(self, a, b, steps, aspect):
        result = build_zodiac_synastry(a, b)
        assert result["distance"]["steps"] == steps
        assert result["distance"]["angle"] == steps * 30
        assert result["distance"]["aspect"] == aspect

    def test_distance_is_directional_but_aspect_is_symmetric(self):
        for a, b in itertools.product(ORDER, ORDER):
            forward = build_zodiac_synastry(a, b)["distance"]
            backward = build_zodiac_synastry(b, a)["distance"]
            assert (forward["steps"] + backward["steps"]) % 12 == 0
            assert forward["aspect"] == backward["aspect"]

    def test_every_pair_has_a_known_aspect(self):
        for a, b in itertools.product(ORDER, ORDER):
            result = build_zodiac_synastry(a, b)
            # 相位看短弧：angle 是方向性的（0–330），separation 才是查表用的那个
            assert result["distance"]["separation"] == min(
                result["distance"]["angle"], 360 - result["distance"]["angle"])
            assert result["distance"]["separation"] in ANGLE_TO_ASPECT
            assert result["distance"]["family"] in ("hard", "soft", "none")


class TestRelations:
    def test_same_element_is_first_class(self):
        """同元素不在 ELEMENT_AFFINITY 那张表里（那张表只写异元素对），不能抛 KeyError。"""
        result = build_zodiac_synastry("白羊", "狮子")
        assert result["element"]["relation"] == "同元素"

    def test_fire_wind_is_mutual(self):
        assert build_zodiac_synastry("白羊", "双子")["element"]["relation"] == "互助"
        assert build_zodiac_synastry("双子", "白羊")["element"]["relation"] == "互助"

    def test_fire_water_is_friction(self):
        result = build_zodiac_synastry("白羊", "巨蟹")
        assert result["element"]["relation"] == "摩擦"

    def test_polarity_follows_element(self):
        assert build_zodiac_synastry("白羊", "狮子")["polarity"]["relation"] == "同极性"
        assert build_zodiac_synastry("白羊", "金牛")["polarity"]["relation"] == "异极性"

    def test_modality_note_exists_for_every_combination(self):
        for a, b in itertools.product(ORDER, ORDER):
            result = build_zodiac_synastry(a, b)
            assert result["modality"]["note"], f"{a}/{b} 缺形态说明"

    def test_unknown_sign_is_rejected(self):
        with pytest.raises(ValueError):
            build_zodiac_synastry("蛇夫", "白羊")


class TestNoScore:
    def test_score_field_is_null_with_a_reason(self):
        result = build_zodiac_synastry("白羊", "天秤")
        assert result["score"] is None
        assert "匹配度" not in result["score_absent_reason"] or result["score_absent_reason"]
        assert len(result["score_absent_reason"]) > 30

    def test_differences_cover_the_four_claims(self):
        items = [row["item"] for row in build_zodiac_synastry("白羊", "天秤")["differences"]]
        assert items == ["星座距离", "相位", "元素", "形态", "阴阳", "守护星"]

    def test_not_computed_names_the_gaps(self):
        gaps = build_zodiac_synastry("白羊", "天秤")["ruleset"]["not_computed"]
        joined = "".join(gaps)
        for keyword in ("月亮", "上升", "宫位", "容许度"):
            assert keyword in joined


class TestSummary:
    def test_summary_is_one_line(self):
        line = summary_line(build_zodiac_synastry("白羊", "天秤", labels=("甲", "乙")))
        assert "\n" not in line
        assert "甲 白羊" in line and "乙 天秤" in line


class TestApi:
    @pytest.fixture()
    def client(self):
        with TestClient(create_app()) as c:
            yield c

    def test_returns_result_and_ruleset(self, client):
        resp = client.post("/api/synastry/zodiac", json={"a": "白羊", "b": "天秤"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["chart_source"] == "zodiac-table"
        assert body["ruleset"]["engine"] == "zodiac-diff"
        assert body["result"]["distance"]["aspect"] == "对分"

    def test_labels_are_used(self, client):
        resp = client.post("/api/synastry/zodiac",
                           json={"a": "白羊", "b": "天秤", "labels": ["甲", "乙"]})
        assert [p["label"] for p in resp.json()["result"]["parties"]] == ["甲", "乙"]

    def test_unknown_sign_is_422(self, client):
        resp = client.post("/api/synastry/zodiac", json={"a": "白羊", "b": "蛇夫"})
        assert resp.status_code == 422
        assert "蛇夫" in resp.text

    def test_three_labels_rejected(self, client):
        resp = client.post("/api/synastry/zodiac",
                           json={"a": "白羊", "b": "天秤", "labels": ["甲", "乙", "丙"]})
        assert resp.status_code == 422

    def test_works_without_a_model_key(self, client, monkeypatch):
        monkeypatch.setenv("LLM_DISABLED", "1")
        assert client.post("/api/synastry/zodiac",
                           json={"a": "白羊", "b": "天秤"}).status_code == 200