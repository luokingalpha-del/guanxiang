"""紫微杂曜与十二神：不变量、锚点、提示词可见性。

外部正确性不在这里锁（要比对 BaziQA/iztro），分工是：
- 博士十二神 / 长生十二神与 iztro 的逐宫对齐 → `tests/test_ziwei_shishen12.py`
  （读 `_tools/iztro-oracle/shishen12_golden.json`，在 pytest 里跑）；
- 杂曜与其余各层的联网复核 → `_tools/crosscheck_baziqa_ziwei.py` 等手工脚本。
这里锁的是"再怎么改也不会静默坏掉"的那几条性质。
"""

from __future__ import annotations

import pytest

from engine.reading.prompt_builder import prompt_view
from engine.reading.verify import check_anchors
from engine.ziwei import extras
from engine.ziwei.engine import build_ziwei_chart

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}


@pytest.fixture(scope="module")
def chart():
    return build_ziwei_chart(dict(PAYLOAD))


def _chart_with(**overrides):
    payload = dict(PAYLOAD)
    payload.update(overrides)
    return build_ziwei_chart(payload)


class TestAdjectiveStars:
    def test_all_thirty_eight_are_placed_exactly_once(self, chart):
        seen: dict[str, str] = {}
        for palace in chart["palaces"]:
            for star in palace["adjective_stars"]:
                assert star["name"] not in seen, f"{star['name']} 被安了两次"
                seen[star["name"]] = palace["branch"]
        assert set(seen) == set(extras.ADJECTIVE_NAMES)
        assert len(seen) == 38

    def test_every_palace_has_at_least_one(self, chart):
        """38 颗分 12 宫，平均 3 颗多；出现空宫说明安星有漏。"""
        for palace in chart["palaces"]:
            assert palace["adjective_stars"], f"{palace['name']} 宫没有杂曜"

    def test_positions_are_stable_across_gender(self):
        """杂曜只由年月日时定，与性别无关——性别只影响长生/博士的顺逆。"""
        male = _chart_with(gender="male")
        female = _chart_with(gender="female")
        male_map = {p["branch"]: sorted(s["name"] for s in p["adjective_stars"])
                    for p in male["palaces"]}
        female_map = {p["branch"]: sorted(s["name"] for s in p["adjective_stars"])
                      for p in female["palaces"]}
        assert male_map == female_map


class TestShishen12:
    def test_changsheng_covers_twelve_names(self, chart):
        names = [p["changsheng"] for p in chart["palaces"]]
        assert sorted(names) == sorted(extras.CHANGSHENG_12)

    def test_boshi_covers_twelve_names(self, chart):
        names = [p["boshi"] for p in chart["palaces"]]
        assert sorted(names) == sorted(extras.BOSHI_12)

    def test_lucun_holds_boshi(self, chart):
        """博士必在禄存宫——这是安法定义，不是巧合。"""
        lucun = next(p for p in chart["palaces"]
                     if any(s["name"] == "禄存" for s in p["minor_stars"]))
        assert lucun["boshi"] == "博士"

    def test_changsheng_starts_from_ju(self, chart):
        """长生必须在五行局对应的起点宫（土五局在申）。"""
        start = next(p for p in chart["palaces"] if p["changsheng"] == "长生")
        assert start["branch"] == extras._CHANGSHENG_START[chart["core"]["ju"]]

    def test_direction_flips_with_yinyang(self):
        """阳男顺行、阴男逆行：同一五行局下，两者长生起点同宫但第二步方向相反。"""
        yang_male = _chart_with(gender="male", birth={"year": 1990, "month": 5,
                                                     "day": 20, "hour": 14, "minute": 30})
        # 1990 庚午为阳年；换成 1991 辛未（阴年）同年男，顺逆应相反
        yin_male = _chart_with(gender="male", birth={"year": 1991, "month": 6,
                                                    "day": 21, "hour": 14, "minute": 30})
        def order(c):
            return sorted((p["branch_index"], p["changsheng"]) for p in c["palaces"])
        def sequence(c):
            idx = {name: i for i, name in enumerate(extras.CHANGSHENG_12)}
            pairs = sorted(((idx[p["changsheng"]], p["branch_index"]) for p in c["palaces"]))
            steps = [(b - a) % 12 for (a, b), (c2, d) in zip(pairs, pairs[1:])]
            return set(steps)
        assert order  # 保留可读性
        assert sequence(yang_male) != sequence(yin_male)


class TestAnchors:
    def test_za_yao_anchor_with_correct_palace_passes(self, chart):
        palace = chart["palaces"][0]
        star = palace["adjective_stars"][0]["name"]
        text = f"{palace['name']}宫有{star}[紫微.宫.{palace['name']}.杂曜={star}]。"
        assert check_anchors(text, chart) == []

    def test_za_yao_anchor_with_wrong_palace_is_caught(self, chart):
        palace = next(p for p in chart["palaces"]
                      if not any(s["name"] == "红鸾" for s in p["adjective_stars"]))
        text = f"{palace['name']}宫有红鸾[紫微.宫.{palace['name']}.杂曜=红鸾]。"
        bad = check_anchors(text, chart)
        assert [b["reason"] for b in bad] == ["value_mismatch"]

    def test_changsheng_and_boshi_anchors_work(self, chart):
        palace = chart["palaces"][0]
        text = (f"{palace['name']}宫长生为{palace['changsheng']}"
                f"[紫微.宫.{palace['name']}.长生={palace['changsheng']}]，"
                f"博士为{palace['boshi']}[紫微.宫.{palace['name']}.博士={palace['boshi']}]。")
        assert check_anchors(text, chart) == []


class TestPromptVisibility:
    def test_prompt_carries_the_new_layers(self, chart):
        view = prompt_view("ziwei", chart)
        palace = view["palaces"][0]
        assert "adjective_stars" in palace and palace["adjective_stars"]
        assert palace["changsheng"] in extras.CHANGSHENG_12
        assert palace["boshi"] in extras.BOSHI_12

    def test_ruleset_declares_source_and_scope(self, chart):
        ruleset = chart["ruleset"]
        assert "iztro" in ruleset["adjective_stars_source"]
        # 「龙德」在本盘只作为岁前十二神存在；中州派把它当杂曜的那一路仍然不排。
        assert "龙德" in ruleset["adjective_stars_scope"]
        joined = " ".join(ruleset["out_of_scope"])
        assert "长生十二神" not in joined, "长生/博士已实现，不该再挂在 out_of_scope"
        assert "将前十二神" not in joined, "将前/岁前已实现，不该再挂在 out_of_scope"
        assert "杂曜（天刑" not in joined